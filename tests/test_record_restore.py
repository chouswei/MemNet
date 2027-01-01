"""Records come back from a backup, also after a rollback to 0.24.0.

MN-REQ-21.1 (MN-VER-21-S01) and MN-REQ-20.16.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tarfile
from io import BytesIO
from pathlib import Path

import pytest

from memnet import upgrade
from memnet.checkpoint import run_checkpoint, verify_checkpoint
from memnet.registry import get_entry
from memnet_mcp.product_gateway import ProductGateway
from record_fixtures import Desk, delete, node, parse_history, sha256
from test_oplog import _forget
from test_record_lifecycle import (
    OTHER_RID,
    RID,
    TOKEN,
    close,
    later,
    live_ids,
    open_record,
    record_json,
)

REPO = Path(__file__).resolve().parents[1]
OLD_COMMIT = "cfdbdc52"  # released 0.24.0

# Run by the old release: restart restore, head snapshots and strict op-log replay.
OLD_READER = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import memnet
from memnet import oplog, snapshot, upgrade
from memnet.config import Caps
from memnet.output import capture_request_stdio
from memnet.registry import list_entries
from memnet.session import SessionStore

assert Path(memnet.__file__).is_relative_to(sys.argv[1]), memnet.__file__
state = Path(sys.argv[2])
got = {"version": memnet.__version__, "sessions": {}, "heads": {}, "logs": {}}
with capture_request_stdio(None):
    upgrade.startup_restore_or_exit(state)
    for sid in [entry.meta.session_id for entry in list_entries()]:
        got["sessions"][sid] = snapshot.snapshot_text(SessionStore(sid, Caps()))
    for folder in (state / "records").iterdir():
        got["logs"][folder.name] = oplog.verify_log(folder.name, state / "records")
        head = folder / "head.snap"
        if head.is_file():
            loaded = snapshot.load_snapshot_text(head.read_text(encoding="utf-8"), keep_id=True)
            got["heads"][folder.name] = snapshot.snapshot_text(loaded)
print(json.dumps(got))
"""


@pytest.fixture
def desk(memnet_temp, tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def _body(lines: list[str]) -> list[str]:
    return [line for line in lines if line and not line.startswith(("@SNAP:", "#"))]


def _history(desk: Desk, rid: str) -> tuple[int, list[dict]]:
    argv = ["query", "history", "--record", rid, "--from-rev", "0"]
    stat, ops = parse_history(desk.ok(argv).stdout)
    assert stat["more"] == "0"
    return int(stat["head"]), ops


def _build(desk: Desk) -> tuple[str, dict]:
    """An attached permanent record and a detached one, each with a retired id."""
    attached = open_record(desk, RID, "--permanent", "--stable-ids")
    desk.write(attached, node("A"), node("B"))
    desk.write(attached, delete("B"))
    detached = open_record(desk, OTHER_RID, "--stable-ids")
    desk.write(detached, node("C"), node("D"))
    desk.write(detached, delete("D"))
    want = {
        "state": {RID: _body(desk.state_lines(attached))},
        "history": {rid: _history(desk, rid) for rid in (RID, OTHER_RID)},
    }
    want["state"][OTHER_RID] = _body(desk.state_lines(detached))
    close(desk, detached)
    return attached, want


def _restore(desk: Desk, backup: Path) -> None:
    """Lose the state dir, copy the backup back and start as a serve does."""
    for sid in live_ids():
        _forget(sid)
    desk.stop_persist()
    shutil.rmtree(desk.state)
    shutil.copytree(backup, desk.state)
    upgrade.startup_restore_or_exit(desk.state)
    desk.start_persist()
    desk.gateway = ProductGateway.load(str(desk.config))


def _check(desk: Desk, attached: str, want: dict) -> None:
    assert live_ids() == {attached}
    assert {rid: _history(desk, rid) for rid in (RID, OTHER_RID)} == want["history"]
    assert record_json(desk, RID)["permanent"] is True
    assert record_json(desk, OTHER_RID)["permanent"] is False
    assert record_json(desk, RID)["session"] == attached
    assert record_json(desk, OTHER_RID)["session"] is None
    sessions = {RID: attached, OTHER_RID: open_record(desk, OTHER_RID)}
    for rid, retired in ((RID, "B"), (OTHER_RID, "D")):
        sid, head = sessions[rid], want["history"][rid][0]
        assert _body(desk.state_lines(sid)) == want["state"][rid]
        result = desk.commit(sid, [node(retired)])
        assert result.exit_code != 0 and "id_stable|retired" in result.stderr, result.stderr
        desk.write(sid, node("E"))
        assert _history(desk, rid)[0] == head + 1
    assert get_entry(attached).meta.expires_at.startswith("9999-12-31")
    later(24 * 60)
    assert attached in live_ids()


def test_backup_restore_brings_records_back(desk, monkeypatch):
    monkeypatch.setenv("MEMNET_ADMIN_TOKEN", TOKEN)
    attached, want = _build(desk)
    result = run_checkpoint(TOKEN)
    assert result.exit_code == 0, result.stderr_text()
    backup = desk.tmp_path / "backup"
    shutil.copytree(desk.state, backup)
    copied = backup / result.manifest_path.parent.relative_to(desk.state)
    assert verify_checkpoint(copied, TOKEN).exit_code == 0

    desk.write(attached, node("LATE"))
    desk.write(open_record(desk, OTHER_RID), node("LATE"))
    _restore(desk, backup)
    _check(desk, attached, want)


def _old_source(root: Path) -> Path:
    """The 0.24.0 package from git history, or skip when this clone lacks it."""
    git = ["git", "-C", str(REPO)]
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    probe = [*git, "cat-file", "-e", f"{OLD_COMMIT}^{{commit}}"]
    if subprocess.run(probe, capture_output=True, timeout=60).returncode != 0:
        pytest.skip(f"commit {OLD_COMMIT} (0.24.0) is not in this clone")
    argv = [*git, "archive", "--format=tar", OLD_COMMIT, "parts/common/memnet"]
    archive = subprocess.run(argv, capture_output=True, check=True, timeout=60)
    with tarfile.open(fileobj=BytesIO(archive.stdout)) as tar:
        tar.extractall(root, filter="data")
    return root / "parts/common/memnet"


def test_rollback_to_0_24_0_reads_records_and_saved_copy_restores(desk):
    source = _old_source(desk.tmp_path / "src-0.24.0")
    attached, want = _build(desk)
    saved = desk.tmp_path / "saved"
    shutil.copytree(desk.state, saved)
    desk.stop_persist()

    script = desk.tmp_path / "old_reader.py"
    script.write_text(OLD_READER, encoding="utf-8")
    argv = [sys.executable, "-I", str(script), str(source), str(desk.state)]
    run = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    got = json.loads(run.stdout.splitlines()[-1])
    assert got["version"] == "0.24.0"
    assert _body(got["sessions"][attached].split("\n")) == want["state"][RID]
    assert _body(got["heads"][sha256(OTHER_RID)].split("\n")) == want["state"][OTHER_RID]
    for rid in (RID, OTHER_RID):
        assert _body(got["logs"][sha256(rid)]) == want["state"][rid]

    shutil.rmtree(desk.state / "records")  # only the saved copy can bring them back
    _restore(desk, saved)
    _check(desk, attached, want)
