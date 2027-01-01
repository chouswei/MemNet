"""MN-REQ-06.27 shared expired-session store (MN-VER-06-S30, MN-VER-06-S31).

Real serves on 127.0.0.1: node A is the store node, node B reaches it through A's serve.
Ports come from the OS (port 0). The store token below is a test value, not a secret.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from memnet import __version__
from memnet.config import Caps
from memnet.registry import contains
from memnet.serve import send_command
from memnet.serve_pool import POOL
from memnet.session import (
    expire_hold_count,
    open_session,
    purge_expired,
    recall_expired_from_store,
    set_now_override,
)
from memnet_mcp.product_gateway import ProductGateway

HOST = "127.0.0.1"
TOKEN = "store-test-token"  # noqa: S105 - a test value
ROOT = Path(__file__).resolve().parents[1]
ROW = "@PLR: PLR99|Test|1|0|0|0|bag"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def _env(tmp: Path, name: str, port: int, extra: dict[str, str]) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("MEMNET_EXPIRE_")
        and k
        not in {
            "MEMNET_SNAPSHOT_DIR",
            "MEMNET_TEST_INLINE",
            "MEMNET_SESSION",
            "MEMNET_CALLER",
            "MEMNET_ADMIN_TOKEN",
            "MEMNET_SAVE_ON_EXPIRE",
            "MEMNET_RELOAD_EXPIRED",
        }
    }
    env.update(
        MEMNET_SERVE_HOST=HOST,
        MEMNET_SERVE_PORT=str(port),
        MEMNET_STATE_DIR=str(tmp / name / "state"),
        MEMNET_SAVE_ON_EXPIRE="1",
        MEMNET_MAX_SESSIONS="1",
        PYTHONUNBUFFERED="1",
    )
    env.update(extra)
    return env


def _argv(port: int) -> list[str]:
    return [sys.executable, "-m", "memnet", "serve", "--host", HOST, "--port", str(port)]


@dataclass
class Node:
    name: str
    port: int
    proc: subprocess.Popen[str]
    state: Path

    def send(self, args: list[str], stdin: str | None = None) -> dict:
        return send_command(args, stdin=stdin, host=HOST, port=self.port, timeout=30.0, retry_s=0.0)

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=10)
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream is not None:
                stream.close()


def _spawn(tmp: Path, name: str, extra: dict[str, str]) -> Node:
    port = _free_port()
    proc = subprocess.Popen(
        _argv(port),
        env=_env(tmp, name, port, extra),
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"serve {name} exited: {proc.stderr.read() if proc.stderr else ''}")
        try:
            with socket.create_connection((HOST, port), timeout=0.2):
                return Node(name, port, proc, tmp / name / "state")
        except OSError:
            time.sleep(0.05)
    proc.kill()
    raise RuntimeError(f"serve {name} did not start")


def _refused(tmp: Path, extra: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Start a serve that must refuse: it exits at once, naming the setting."""
    port = _free_port()
    return subprocess.run(
        _argv(port),
        env=_env(tmp, "refused", port, extra),
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


@dataclass
class Cluster:
    store: Node  # node A: holds the store directory
    other: Node  # node B: reaches the store through A's serve
    store_dir: Path
    schema: Path

    def open(self, node: Node) -> str:
        reply = node.send(["session", "open", "--map-file", str(self.schema)])
        assert reply["exit_code"] == 0, reply
        return _sid(reply)

    def snaps(self) -> list[Path]:
        return sorted(self.store_dir.glob("*.snap"))

    def leftovers(self) -> list[Path]:
        return sorted(p for p in self.store_dir.iterdir() if not p.name.endswith(".snap"))


def _sid(reply: dict) -> str:
    for line in (reply.get("stdout") or "").splitlines():
        if line.startswith("@SESSION:"):
            return line.split("|", 1)[0].replace("@SESSION:", "").strip()
    raise AssertionError(f"no session in reply: {reply!r}")


@pytest.fixture
def cluster(tmp_path: Path, schema_file: Path) -> Iterator[Cluster]:
    store_dir = tmp_path / "store"
    store_dir.mkdir(mode=0o700)
    a = _spawn(
        tmp_path,
        "a",
        {
            "MEMNET_EXPIRE_STORE_NODE": "1",
            "MEMNET_EXPIRE_SNAPSHOT_DIR": str(store_dir),
            "MEMNET_EXPIRE_STORE_TOKEN": TOKEN,
        },
    )
    try:
        b = _spawn(
            tmp_path,
            "b",
            {
                "MEMNET_EXPIRE_STORE_REMOTE": f"{HOST}:{a.port}",
                "MEMNET_EXPIRE_STORE_TOKEN": TOKEN,
            },
        )
    except BaseException:
        a.stop()
        raise
    try:
        yield Cluster(a, b, store_dir, schema_file)
    finally:
        b.stop()
        a.stop()


def _content(node: Node, sid: str) -> str:
    reply = node.send(["query", "pin-map", "--cue", "PLR99", "--session", sid])
    assert reply["exit_code"] == 0, reply
    return reply["stdout"]


def _acl_line(path: Path) -> str:
    return next(line for line in path.read_text().splitlines() if line.startswith("#@ACL:"))


# --- MN-VER-06-S30 (1): cross-node recall both directions, same content, same ACL -------


def test_evicted_on_other_node_recalled_on_store_node_and_back(cluster: Cluster):
    a, b = cluster.store, cluster.other
    sid_b = cluster.open(b)
    assert b.send(["add", "--stdin", "--session", sid_b], stdin=ROW)["exit_code"] == 0
    before = _content(b, sid_b)
    cluster.open(b)  # cap 1: the first session is evict-saved into the one store
    assert [p.stem for p in cluster.snaps()] == [sid_b], "node B's evict-save lands in the store"
    assert not any((b.state / "expire-snapshots").rglob("*.snap")), "no per-node file on node B"

    loaded = a.send(["session", "load", "--session", sid_b])
    assert loaded["exit_code"] == 0, loaded
    assert _content(a, sid_b) == before, "the store node recalls what node B expired"

    sid_a = cluster.open(a)  # cap 1 on A: the recalled session is evict-saved in the store
    assert [p.stem for p in cluster.snaps()] == [sid_b]
    back = b.send(["session", "load", "--session", sid_b])
    assert back["exit_code"] == 0, back
    assert _content(b, sid_b) == before, "node B recalls what the store node expired"
    assert sid_a != sid_b


def test_recall_restores_the_same_acl(cluster: Cluster):
    b = cluster.other
    sid = cluster.open(b)
    assert b.send(["session", "acl-enable", "--session", sid])["exit_code"] == 0
    grant = ["session", "acl-grant", "--caller", "alice", "--session", sid]
    assert b.send(grant)["exit_code"] == 0
    cluster.open(b)  # evicts sid into the store
    stored_acl = _acl_line(cluster.store_dir / f"{sid}.snap")
    assert "alice" in stored_acl, "the store file carries the ACL line"
    loaded = cluster.store.send(["session", "load", "--session", sid])
    assert loaded["exit_code"] == 0, loaded
    assert "@ACL: loaded|enabled=1|callers=1|bind=0" in loaded["stdout"]


# --- (2) the loader becomes the one owner; the store copy is gone ----------------------


def test_recall_removes_store_copy_and_loader_is_sole_owner(cluster: Cluster):
    a, b = cluster.store, cluster.other
    sid = cluster.open(a)
    cluster.open(a)  # evicts sid into the store (A is the store node: local directory)
    assert [p.stem for p in cluster.snaps()] == [sid]
    # B's cap is 1 and it is empty: the recall fits.
    assert b.send(["session", "load", "--session", sid])["exit_code"] == 0
    assert cluster.snaps() == [], "the store copy is removed after the load"
    assert cluster.leftovers() == [], "no claim file is left behind"
    assert sid in b.send(["session", "list"])["stdout"], "the loading node holds it"
    assert sid not in a.send(["session", "list"])["stdout"], "no second owner"
    again = a.send(["session", "load", "--session", sid])
    assert again["exit_code"] != 0, "the session is not both live and expired"


def test_gateway_registry_records_the_loading_node(cluster: Cluster, tmp_path: Path):
    a, b = cluster.store, cluster.other
    token = "gateway-test-token"  # noqa: S105 - a test value
    gw = ProductGateway.from_dict(
        {
            "state_path": str(tmp_path / "owners.json"),
            "version_cache_s": 0,
            "backends": {
                "a": {"host": HOST, "port": a.port},
                "b": {"host": HOST, "port": b.port},
            },
            "products": {
                "p": {
                    "backends": ["a", "b"],
                    "houses": {},
                    "pinned_version": __version__,
                    "credentials": [
                        {
                            "id": "c1",
                            "sha256": hashlib.sha256(token.encode()).hexdigest(),
                            "revoked": False,
                        }
                    ],
                }
            },
        }
    )

    def call(args: list[str], backend: str):
        body = json.dumps({"args": args, "backend": backend}).encode()
        return gw.handle(method="POST", path=gw.path, authorization=f"Bearer {token}", body=body)

    opened = call(["session", "open", "--map-file", str(cluster.schema)], "a")
    assert opened.exit_code == 0, opened.stderr
    sid = _sid({"stdout": opened.stdout})
    assert gw.owners[sid].backend == "a"
    call(["session", "open", "--map-file", str(cluster.schema)], "a")  # evicts sid
    assert [p.stem for p in cluster.snaps()] == [sid]
    recalled = call(["session", "load", "--session", sid], "b")
    assert recalled.exit_code == 0, recalled.stderr
    assert gw.owners[sid].backend == "b", "the registry records the loading node as owner"
    assert json.loads((tmp_path / "owners.json").read_text())["sessions"][sid]["backend"] == "b"
    assert cluster.snaps() == []


# --- (3) store down: fail loud, no per-node file, no dual write -----------------------


def test_store_down_evict_and_recall_fail_loudly_without_local_files(cluster: Cluster):
    a, b = cluster.store, cluster.other
    sid = cluster.open(b)
    a.stop()  # the store node is down
    refused = b.send(["session", "open", "--map-file", str(cluster.schema)])
    assert refused["exit_code"] != 0, "evict-save to a dead store must not succeed"
    assert "limit_exceeded" in refused["stderr"]
    assert sid in b.send(["session", "list"])["stdout"], "the session stays in RAM"
    assert not any((b.state / "expire-snapshots").rglob("*.snap")), "no per-node fallback file"
    assert not any(b.state.rglob("*.claim")), "no stray store file on node B"


def test_store_down_recall_fails_loudly(cluster: Cluster):
    a, b = cluster.store, cluster.other
    sid = cluster.open(a)
    cluster.open(a)  # sid is now in the store
    a.stop()
    reply = b.send(["session", "load", "--session", sid])
    assert reply["exit_code"] != 0
    assert "expire_store_unreachable" in reply["stderr"]
    assert sid not in b.send(["session", "list"])["stdout"]
    assert not any(b.state.rglob("*.snap"))


def test_expire_save_with_store_down_keeps_session_in_ram(
    memnet_temp, schema_file, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_STORE_REMOTE", f"{HOST}:{_free_port()}")  # nobody listens
    monkeypatch.setenv("MEMNET_EXPIRE_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("MEMNET_STATE_DIR", str(tmp_path / "state"))
    caps = Caps()
    ss = open_session(map_file=str(schema_file), ttl_minutes=1, caps=caps)
    sid = ss.session_id
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    purge_expired(caps)
    assert contains(sid), "expireSaveFailureKeepsRam: the session stays live"
    assert expire_hold_count() == 1
    assert not (tmp_path / "state").exists() or not list((tmp_path / "state").rglob("*.snap"))


def test_expire_save_lands_in_the_store_and_recalls(
    memnet_temp, cluster: Cluster, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("MEMNET_SAVE_ON_EXPIRE", "1")
    monkeypatch.setenv("MEMNET_EXPIRE_STORE_REMOTE", f"{HOST}:{cluster.store.port}")
    monkeypatch.setenv("MEMNET_EXPIRE_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("MEMNET_STATE_DIR", str(tmp_path / "node-c"))
    caps = Caps()
    ss = open_session(map_file=str(cluster.schema), ttl_minutes=1, caps=caps)
    sid = ss.session_id
    set_now_override(datetime.now(UTC) + timedelta(minutes=5))
    purge_expired(caps)
    set_now_override(None)
    assert not contains(sid)
    assert [p.stem for p in cluster.snaps()] == [sid], "expire-save lands in the one store"
    assert not (tmp_path / "node-c").exists() or not list((tmp_path / "node-c").rglob("*.snap"))
    recall_expired_from_store(sid, caps)
    assert contains(sid), "the loading node holds the session"
    assert cluster.snaps() == [], "the store copy is removed after the load"


# --- (4) bad ACL refused on recall; files 0600 ----------------------------------------


def test_store_files_are_mode_0600(cluster: Cluster):
    b = cluster.other
    sid = cluster.open(b)
    cluster.open(b)
    mode = stat.S_IMODE((cluster.store_dir / f"{sid}.snap").stat().st_mode)
    assert mode == 0o600


@pytest.mark.parametrize("damage", ["missing", "malformed"])
def test_snapshot_with_bad_acl_line_is_refused_on_recall(cluster: Cluster, damage: str):
    a, b = cluster.store, cluster.other
    sid = cluster.open(b)
    cluster.open(b)
    path = cluster.store_dir / f"{sid}.snap"
    lines = path.read_text().splitlines()
    if damage == "missing":
        lines = [ln for ln in lines if not ln.startswith("#@ACL:")]
    else:
        lines = [("#@ACL: {not json" if ln.startswith("#@ACL:") else ln) for ln in lines]
    path.write_text("\n".join(lines) + "\n")
    path.chmod(0o600)
    for node in (a, b):
        reply = node.send(["session", "load", "--session", sid])
        assert reply["exit_code"] != 0, "a snapshot without a sound ACL line is refused"
        assert "bad_snapshot" in reply["stderr"]
    assert path.is_file(), "a refused recall leaves the store copy where it was"
    assert cluster.leftovers() == []


def test_store_verbs_need_the_token_and_a_store_node(cluster: Cluster):
    a, b = cluster.store, cluster.other
    body = {"expire_store": {"op": "exists", "sid": "mn_aaaa1111"}}
    bad = POOL.send(HOST, a.port, {**body, "store_token": "wrong"}, 10.0, retry_s=0.0)
    assert bad["exit_code"] != 0 and "expire_store_denied" in bad["stderr"]
    none = POOL.send(HOST, a.port, body, 10.0, retry_s=0.0)
    assert none["exit_code"] != 0 and "expire_store_denied" in none["stderr"]
    not_node = POOL.send(HOST, b.port, {**body, "store_token": TOKEN}, 10.0, retry_s=0.0)
    assert not_node["exit_code"] != 0 and "expire_store_not_node" in not_node["stderr"]
    put = {"expire_store": {"op": "put", "sid": "mn_aaaa1111", "text": "x"}}
    denied = POOL.send(HOST, a.port, {**put, "store_token": "wrong"}, 10.0, retry_s=0.0)
    assert denied["exit_code"] != 0
    assert cluster.snaps() == []


# --- MN-VER-06-S31: the deployment declares one store ---------------------------------


def test_cluster_node_without_a_store_refuses_to_start_and_names_the_setting(tmp_path: Path):
    done = _refused(tmp_path, {"MEMNET_EXPIRE_STORE_CLUSTER": "1"})
    out = done.stdout + done.stderr
    assert done.returncode != 0
    assert "MEMNET_EXPIRE_STORE_REMOTE" in out
    assert str(tmp_path) not in out, "the refusal prints no path"


def test_store_node_without_a_directory_refuses_to_start(tmp_path: Path):
    done = _refused(tmp_path, {"MEMNET_EXPIRE_STORE_NODE": "1", "MEMNET_EXPIRE_STORE_TOKEN": TOKEN})
    assert done.returncode != 0
    assert "MEMNET_EXPIRE_SNAPSHOT_DIR" in done.stdout + done.stderr


def test_second_different_store_is_refused(tmp_path: Path):
    other = tmp_path / "second"
    done = _refused(
        tmp_path,
        {
            "MEMNET_EXPIRE_STORE_REMOTE": f"{HOST}:{_free_port()}",
            "MEMNET_EXPIRE_STORE_TOKEN": TOKEN,
            "MEMNET_EXPIRE_SNAPSHOT_DIR": str(other),
        },
    )
    out = done.stdout + done.stderr
    assert done.returncode != 0
    assert "different stores" in out
    assert str(other) not in out


def test_remote_store_needs_the_token(tmp_path: Path):
    done = _refused(tmp_path, {"MEMNET_EXPIRE_STORE_REMOTE": f"{HOST}:{_free_port()}"})
    assert done.returncode != 0
    assert "MEMNET_EXPIRE_STORE_TOKEN" in done.stdout + done.stderr


def test_single_node_default_is_the_declared_store_and_works(tmp_path: Path, schema_file: Path):
    node = _spawn(tmp_path, "solo", {})  # save-on-expire on, no store setting at all
    try:
        sid = _sid(node.send(["session", "open", "--map-file", str(schema_file)]))
        assert node.send(["add", "--stdin", "--session", sid], stdin=ROW)["exit_code"] == 0
        node.send(["session", "open", "--map-file", str(schema_file)])  # cap 1: evict-save
        default_dir = node.state / "expire-snapshots"
        assert [p.stem for p in default_dir.glob("*.snap")] == [sid]
        reply = node.send(["session", "load", "--session", sid])
        assert reply["exit_code"] == 0, reply
        assert (
            "identity: 'Test'"
            in node.send(["query", "pin-map", "--cue", "PLR99", "--session", sid])["stdout"]
        )
    finally:
        node.stop()


def test_single_node_save_on_expire_off_starts_without_store(tmp_path: Path, schema_file: Path):
    # MN-REQ-06.27.5 (owner Q2, 2026-12-20) + MN-REQ-01.3: a single node with
    # MEMNET_SAVE_ON_EXPIRE=0 and no store declared starts cleanly with no default store.
    # At cap 1, opening a second session refuses limit_exceeded (MN-REQ-05.5: unsaveable
    # sessions are never dropped) and nothing is written under the state dir.
    # Persist off too, so that any file under the state dir would be an expire snapshot.
    node = _spawn(tmp_path, "solo-off", {"MEMNET_SAVE_ON_EXPIRE": "0", "MEMNET_PERSIST": "off"})
    try:
        sid = _sid(node.send(["session", "open", "--map-file", str(schema_file)]))
        assert node.send(["add", "--stdin", "--session", sid], stdin=ROW)["exit_code"] == 0
        second = node.send(["session", "open", "--map-file", str(schema_file)])
        assert second["exit_code"] != 0, second
        assert "limit_exceeded" in second["stderr"]
        assert not node.state.exists() or not any(node.state.rglob("*.snap"))
        assert not (node.state / "expire-snapshots").exists()
    finally:
        node.stop()


def test_cluster_node_declaring_the_shared_store_starts(cluster: Cluster, tmp_path: Path):
    extra = {
        "MEMNET_EXPIRE_STORE_CLUSTER": "1",
        "MEMNET_EXPIRE_STORE_REMOTE": f"{HOST}:{cluster.store.port}",
        "MEMNET_EXPIRE_STORE_TOKEN": TOKEN,
    }
    node = _spawn(tmp_path, "c", extra)
    try:
        assert node.send(["version"])["exit_code"] == 0
    finally:
        node.stop()


def test_deploy_docs_name_the_store_settings():
    docs = [
        (ROOT / "README.md").read_text(),
        (ROOT / "docs" / "operations" / "shared-expire-store.md").read_text(),
    ]
    for text in docs:
        for name in (
            "MEMNET_EXPIRE_STORE_NODE",
            "MEMNET_EXPIRE_STORE_REMOTE",
            "MEMNET_EXPIRE_STORE_TOKEN",
        ):
            assert name in text, name
    ops = docs[1]
    for step in ("0700", "/srv/labraid/memnet-expired", "tailnet", "MEMNET_EXPIRE_STORE_CLUSTER"):
        assert step in ops, step
    assert "not a mount" in ops or "no network filesystem" in ops.lower()
