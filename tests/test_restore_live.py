"""Restart restore from the live dir, with per-session fallback (MN-REQ-06.17 (13); MN-VER-06-S22).

Each matrix case builds a state root in this process (sessions, an admin
checkpoint, live persist passes), forgets the registry, then restarts: once
through ``startup_restore_or_exit`` in-process and once as a fresh
``memnet serve`` on the same files. Restored content is checked by the sha256
of ``session save``: equal to the live base or to the checkpoint row file.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from memnet import persist
from memnet.checkpoint import run_checkpoint
from memnet.config import Caps
from memnet.mutate_gate import MutateGate
from memnet.output import capture_request_stdio
from memnet.persist import MANIFEST_NAME, STATE_NAME, PersistConfig, PersistWorker
from memnet.registry import get_entry, list_entries
from memnet.serve import send_command
from memnet.session import (
    SessionStore,
    close_session,
    open_session,
    reset_registry,
    set_session_limits,
)
from memnet.snapshot import write_snapshot
from memnet.upgrade import RESTORE_NAME, reset_drain_gate, startup_restore_or_exit

TESTS = Path(__file__).resolve().parent
TOKEN = "test-admin-token"
MAP = ["SCHEMA PRT ; fields=id name role"]
CKPT = Path("checkpoint") / "checkpoint-manifest.json"
_RESTORE_LINE = re.compile(r"^@(WARN|STAT|ERR): (restore_|upgrade_restore)")


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _nodes(prefix: str, n: int) -> list[str]:
    return [f"CREATE (:PRT {{id: '{prefix}{i}', name: 'n{i}', role: 'r'}})" for i in range(n)]


def _save_bytes(sid: str, tmp: Path) -> bytes:
    path = tmp / "probe.snap"
    with capture_request_stdio(None):
        write_snapshot(SessionStore(sid, Caps()), path)
    return path.read_bytes()


class Box:
    """A state root with named sessions, checkpoints and a persist worker driven by passes."""

    def __init__(self, tmp_path: Path, monkeypatch, *, max_rows: int = 20000) -> None:
        self.tmp = tmp_path
        self.state = tmp_path / "state"
        self.state.mkdir()
        self.live = self.state / "live"
        monkeypatch.setenv("MEMNET_STATE_DIR", str(self.state))
        monkeypatch.setenv("MEMNET_ADMIN_TOKEN", TOKEN)
        monkeypatch.delenv("MEMNET_PERSIST", raising=False)
        self.clock = Clock()
        cfg = PersistConfig("full", self.live, 1000, 60, max_rows, 0)
        self.worker = PersistWorker(cfg, clock=self.clock)
        self.worker.prepare()
        self.sid: dict[str, str] = {}

    def open(self, name: str, rows: int = 3, **kw) -> str:
        ss = open_session(map_lines=list(MAP), **kw)
        self.sid[name] = ss.session_id
        self.add(name, rows, prefix=f"{name}0_")
        return ss.session_id

    def add(self, name: str, rows: int, prefix: str | None = None) -> None:
        ss = SessionStore(self.sid[name], Caps())
        with capture_request_stdio(None), ss.lock(exclusive=True):
            MutateGate(ss).apply(_nodes(prefix or f"{name}{time.time_ns()}_", rows), mode="mutate")

    def close(self, name: str) -> None:
        close_session(self.sid[name])

    def persist(self) -> None:
        self.clock.t += 10  # past the 5 s heartbeat rate limit
        self.worker.run_pass()

    def checkpoint(self) -> None:
        assert run_checkpoint(TOKEN, directory=self.state).saved >= 0

    def dir(self, name: str) -> Path:
        return self.live / self.sid[name]

    def live_sha(self, name: str) -> str:
        return json.loads((self.dir(name) / MANIFEST_NAME).read_text())["base"]["sha256"]

    def ckpt_sha(self, name: str) -> str:
        rows = json.loads((self.state / CKPT).read_text())["sessions"]
        return next(r["checksum_sha256"] for r in rows if r["session_id"] == self.sid[name])

    def set_state(self, **changes) -> None:
        path = self.live / STATE_NAME
        data = json.loads(path.read_text())
        data.update(changes)
        path.write_text(json.dumps(data))

    def aside(self, kind: str) -> list[str]:
        return sorted(n for n in os.listdir(self.live) if f".{kind}." in n)


# --- corruptions of one live dir ----------------------------------------------------


def _bad_sha(d: Path) -> None:
    man = json.loads((d / MANIFEST_NAME).read_text())
    base = d / man["base"]["file"]
    data = bytearray(base.read_bytes())
    data[-5] ^= 1
    base.write_bytes(bytes(data))


def _garbage_manifest(d: Path) -> None:
    (d / MANIFEST_NAME).write_text("{not json")


def _missing_base(d: Path) -> None:
    man = json.loads((d / MANIFEST_NAME).read_text())
    (d / man["base"]["file"]).unlink()


def _unloadable_base(d: Path) -> None:
    """A base whose sha matches its MANIFEST but which does not load."""
    path = d / MANIFEST_NAME
    man = json.loads(path.read_text())
    base = d / man["base"]["file"]
    lines = base.read_text().splitlines(keepends=True)
    data = "".join(lines[:1]).encode() + b"@SNAP: 2|broken\n"
    base.write_bytes(data)
    man["base"]["sha256"] = _sha(data)
    path.write_text(json.dumps(man))


CORRUPT = {
    "bad_sha": (_bad_sha, "persist_checksum"),
    "garbage_manifest": (_garbage_manifest, "persist_manifest"),
    "missing_base": (_missing_base, "snapshot_not_found"),
    "unloadable_base": (_unloadable_base, "bad_snapshot"),
}


# --- the matrix ---------------------------------------------------------------------


@dataclass
class Expect:
    source: str
    from_live: set[str]
    from_set: set[str]
    live_stat: tuple[int, int, int]  # ok, fallback, stale
    warns: list[str] = field(default_factory=list)
    failed_dirs: int = 0
    stale_dirs: int = 0


def _authoritative(box: Box) -> None:
    for name in "ABC":
        box.open(name, product="gateapp" if name == "A" else None)
    box.persist()
    box.checkpoint()
    box.add("A", 2)  # live A is newer than its checkpoint row
    box.persist()


def case_authoritative(box: Box) -> Expect:
    _authoritative(box)
    return Expect("live", {"A", "B", "C"}, set(), (3, 0, 0))


def _corrupt_case(kind: str):
    def build(box: Box) -> Expect:
        _authoritative(box)
        fn, code = CORRUPT[kind]
        fn(box.dir("A"))
        return Expect("live", {"B", "C"}, {"A"}, (2, 1, 0), [code], failed_dirs=1)

    return build


def case_corrupt_without_set_row(box: Box) -> Expect:
    _authoritative(box)
    box.open("D")  # after the checkpoint: live only
    box.persist()
    _bad_sha(box.dir("D"))
    return Expect("live", {"A", "B", "C"}, set(), (3, 1, 0), ["persist_checksum"], failed_dirs=1)


def case_closed_after_checkpoint(box: Box) -> Expect:
    for name in "ABC":
        box.open(name)
    box.persist()
    box.checkpoint()
    box.close("C")
    box.persist()  # removes C's live dir; heartbeat after the checkpoint
    return Expect("live", {"A", "B"}, set(), (2, 0, 0))


def case_oversize(box: Box) -> Expect:
    box.open("A")
    box.open("B", rows=6)  # over max_rows=4: skipped MANIFEST
    box.persist()
    box.checkpoint()
    box.open("D", rows=6)  # oversize and not in any set: lost, said loudly
    box.persist()
    return Expect("live", {"A"}, {"B"}, (1, 1, 0), ["persist_oversize"])


def case_not_complete(box: Box) -> Expect:
    for name in "ABC":
        box.open(name)
    box.persist()
    box.checkpoint()
    box.add("A", 2)
    box.open("D")
    box.persist()
    box.set_state(complete=False)  # a crash before the first complete pass
    return Expect("checkpoint", {"A", "D"}, {"B", "C"}, (2, 0, 2), stale_dirs=2)


def case_heartbeat_older(box: Box) -> Expect:
    for name in "ABC":
        box.open(name)
    box.persist()
    # Persist was off from here: A changes and C closes, then a checkpoint.
    box.add("A", 2)
    box.close("C")
    box.checkpoint()
    return Expect("checkpoint", set(), {"A", "B"}, (0, 0, 3), stale_dirs=3)


def case_no_set(box: Box) -> Expect:
    box.open("A")
    box.open("B")
    box.persist()
    return Expect("live", {"A", "B"}, set(), (2, 0, 0))


CASES = {
    "authoritative": case_authoritative,
    **{f"corrupt_{k}": _corrupt_case(k) for k in CORRUPT},
    "corrupt_without_set_row": case_corrupt_without_set_row,
    "closed_after_checkpoint": case_closed_after_checkpoint,
    "oversize": case_oversize,
    "not_complete": case_not_complete,
    "heartbeat_older": case_heartbeat_older,
    "no_set": case_no_set,
}


# --- restart runners ----------------------------------------------------------------


@dataclass
class Restarted:
    code: int
    lines: list[str]  # restore lines, in order
    shas: dict[str, str]  # sid -> sha256 of session save
    flushes: int | None = None  # persist_flush count after start (serve only)
    log: str = ""


def _cold() -> None:
    reset_registry()
    reset_drain_gate()
    persist.reset_for_test()


def restart_inproc(box: Box, capsys, monkeypatch, mode: str = "full") -> Restarted:
    _cold()
    monkeypatch.setenv("MEMNET_PERSIST", mode)
    capsys.readouterr()
    code = 0
    try:
        startup_restore_or_exit(box.state)
    except SystemExit as exc:
        code = int(exc.code or 0)
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if _RESTORE_LINE.match(ln)]
    shas = {
        e.meta.session_id: _sha(_save_bytes(e.meta.session_id, box.tmp)) for e in list_entries()
    }
    return Restarted(code, lines, shas, log=out)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve_env(box_tmp: Path, state: Path, port: int, mode: str = "full", **extra: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
    env.update(
        HOME=str(box_tmp),
        XDG_RUNTIME_DIR=str(box_tmp),
        MEMNET_STATE_DIR=str(state),
        MEMNET_SERVE_HOST="127.0.0.1",
        MEMNET_SERVE_PORT=str(port),
        MEMNET_ADMIN_TOKEN=TOKEN,
        MEMNET_PERSIST=mode,
        MEMNET_PERSIST_INTERVAL_MS="60000",
        PYTHONUNBUFFERED="1",
    )
    env.update(extra)
    return env


def start_serve(env: dict, log: Path) -> subprocess.Popen:
    port = int(env["MEMNET_SERVE_PORT"])
    handle = log.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "memnet", "serve"], env=env, stdout=handle, stderr=subprocess.DEVNULL
    )
    handle.close()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return proc
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return proc
        except OSError:
            time.sleep(0.05)
    proc.kill()
    raise AssertionError(log.read_text())


def cmd(port: int, args: list[str], stdin: str | None = None, admin: bool = False) -> dict:
    return send_command(
        args,
        stdin=stdin,
        host="127.0.0.1",
        port=port,
        admin_token=TOKEN if admin else None,
        timeout=60,
        retry_s=0,
    )


def serve_sids(port: int) -> set[str]:
    got = cmd(port, ["session", "list"])
    assert got["exit_code"] == 0, got
    return {
        ln.split("|", 1)[0].replace("@SESSION: ", "").strip()
        for ln in got["stdout"].splitlines()
        if ln.startswith("@SESSION: ")
    }


def serve_save(port: int, sid: str, tmp: Path) -> bytes:
    """``session save`` over the wire (slides the TTL first, as every access does)."""
    path = tmp / f"save-{sid}-{time.time_ns()}.snap"
    got = cmd(port, ["session", "save", "--file", str(path), "--session", sid])
    assert got["exit_code"] == 0, got
    return path.read_bytes()


def serve_probe(port: int, tmp: Path) -> dict[str, str]:
    """sid -> sha256 of the session's save bytes, read without a TTL slide.

    ``admin checkpoint`` serialises each session under its lock with the same
    emitter as ``session save`` and does not touch it; a ``session save``
    request would first slide expires_at (a meta-only change).
    """
    probe = tmp / f"probe-{time.time_ns()}"
    probe.mkdir()
    got = cmd(port, ["admin", "checkpoint", "--state-dir", str(probe)], admin=True)
    assert got["exit_code"] == 0, got
    rows = json.loads((probe / CKPT).read_text())["sessions"]
    return {r["session_id"]: r["checksum_sha256"] for r in rows}


def serve_flushes(port: int) -> int:
    got = cmd(port, ["session", "expire-status"])
    hit = re.search(r"@STAT: persist_flush\|count\|(\d+)", got["stdout"])
    return int(hit.group(1)) if hit else -1


def wait_start_pass(port: int, timeout: float = 30.0) -> None:
    """Wait until the worker's start pass has finished (#320).

    The worker starts its first pass in a thread just before the serve listens, so
    a fixed sleep raced it on a slow disk or a loaded machine: the flush count was
    read before the pass had saved the set-row sessions. ``persist_health`` reports
    ``complete|1`` only at the end of a pass that left every session current.
    """
    deadline = time.monotonic() + timeout
    while True:
        got = cmd(port, ["session", "expire-status"])
        if re.search(r"@STAT: persist_health\|.*\|complete\|1(\||$)", got["stdout"], re.M):
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"start pass not complete after {timeout} s: {got['stdout']}")
        time.sleep(0.05)


def restart_serve(box: Box, mode: str = "full") -> Restarted:
    port = _free_port()
    env = serve_env(box.tmp, box.state, port, mode)
    log = box.tmp / f"serve-{port}.log"
    proc = start_serve(env, log)
    try:
        if proc.poll() is not None:
            out = log.read_text()
            return Restarted(
                proc.returncode,
                [ln for ln in out.splitlines() if _RESTORE_LINE.match(ln)],
                {},
                log=out,
            )
        wait_start_pass(port)
        flushes = serve_flushes(port)
        shas = serve_probe(port, box.tmp)
        assert set(shas) == serve_sids(port)
    finally:
        proc.send_signal(signal.SIGKILL)
        proc.wait(10)
    out = log.read_text()
    lines = [ln for ln in out.splitlines() if _RESTORE_LINE.match(ln)]
    return Restarted(0, lines, shas, flushes, out)


def _check(box: Box, exp: Expect, got: Restarted, runner: str) -> None:
    sid = box.sid
    assert got.code == 0, got.log
    want = {sid[n] for n in exp.from_live | exp.from_set}
    assert set(got.shas) == want, (runner, got.lines)
    for n in exp.from_live:
        assert got.shas[sid[n]] == box.live_sha(n), f"{n} must come from its live base"
    for n in exp.from_set:
        assert got.shas[sid[n]] == box.ckpt_sha(n), f"{n} must come from its checkpoint row"
    ok, fallback, stale = exp.live_stat
    assert got.lines[-1] == f"@STAT: restore_live|ok|{ok}|fallback|{fallback}|stale|{stale}"
    assert any(ln.startswith(f"@STAT: restore_source|{exp.source}|") for ln in got.lines)
    total = len(exp.from_live) + len(exp.from_set)
    assert f"@STAT: upgrade_restore|ok|{total}|failed|0" in got.lines
    warns = [ln for ln in got.lines if ln.startswith("@WARN: restore_fallback|live|")]
    assert [w.rsplit("|", 1)[1] for w in warns] == exp.warns, got.lines
    for line in got.lines:
        assert not any(s in line for s in sid.values()), f"no sid in output: {line}"


@pytest.mark.parametrize("case", list(CASES))
def test_restore_matrix_in_process(memnet_temp, tmp_path, monkeypatch, capsys, case):
    box = Box(tmp_path, monkeypatch, max_rows=4 if case == "oversize" else 20000)
    exp = CASES[case](box)
    got = restart_inproc(box, capsys, monkeypatch)
    _check(box, exp, got, "inproc")
    assert len(box.aside("failed")) == exp.failed_dirs
    assert len(box.aside("stale")) == exp.stale_dirs
    report = json.loads((box.state / RESTORE_NAME).read_text())
    assert report["live"]["authoritative"] is (exp.source == "live")


@pytest.mark.parametrize("case", list(CASES))
def test_restore_matrix_real_serve(memnet_temp, tmp_path, monkeypatch, case):
    box = Box(tmp_path, monkeypatch, max_rows=4 if case == "oversize" else 20000)
    exp = CASES[case](box)
    _cold()
    got = restart_serve(box)
    print(f"--- {case}: serve restore lines")
    print("\n".join(got.lines))
    _check(box, exp, got, "serve")
    assert len(box.aside("failed")) == exp.failed_dirs
    # A session restored from its own live base is adopted as current: no rewrite.
    assert got.flushes == len(exp.from_set), got.log


# --- off and absent: today's behaviour ----------------------------------------------


def _listing(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): _sha(p.read_bytes()) if p.is_file() else "dir"
        for p in sorted(root.rglob("*"))
    }


def test_off_ignores_the_live_dir(memnet_temp, tmp_path, monkeypatch, capsys):
    box = Box(tmp_path, monkeypatch)
    _authoritative(box)
    _bad_sha(box.dir("B"))
    before = _listing(box.live)
    off = restart_inproc(box, capsys, monkeypatch, mode="off")
    assert _listing(box.live) == before, "off never touches the live dir"
    report_off = (box.state / RESTORE_NAME).read_text()
    shutil.move(box.live, tmp_path / "live.moved")
    absent = restart_inproc(box, capsys, monkeypatch, mode="full")
    assert off.lines == absent.lines, "full with no live dir is today's output"
    assert (box.state / RESTORE_NAME).read_text().replace(
        json.loads(report_off)["timestamp"], "T"
    ) == report_off.replace(json.loads(report_off)["timestamp"], "T")
    assert '"live"' not in report_off
    assert off.lines[0].startswith("@STAT: restore_source|checkpoint|")
    assert not any("restore_live" in ln for ln in off.lines)
    assert set(off.shas) == {box.sid[n] for n in "ABC"}
    assert off.shas[box.sid["A"]] == box.ckpt_sha("A"), "off restores the checkpoint row"


def test_invalid_persist_config_restores_as_off(memnet_temp, tmp_path, monkeypatch, capsys):
    box = Box(tmp_path, monkeypatch)
    _authoritative(box)
    _bad_sha(box.dir("B"))
    before = _listing(box.live)
    got = restart_inproc(box, capsys, monkeypatch, mode="delta")
    assert _listing(box.live) == before
    assert not any("restore_live" in ln for ln in got.lines)


# --- what a live restore keeps --------------------------------------------------------


def test_restore_keeps_ids_acl_lim_clocks_product_and_is_byte_exact(
    memnet_temp, tmp_path, monkeypatch, capsys
):
    box = Box(tmp_path, monkeypatch)
    sid = box.open("A", rows=4, ttl_minutes=45, product="gateapp")
    box.checkpoint()
    box.add("A", 2)
    ss = SessionStore(sid, Caps())
    ss.enable_acl()
    ss.grant_caller("caller-demo", can_pin_map=True, can_mutate=False)
    set_session_limits(ss, max_rows=500)
    box.persist()
    meta = get_entry(sid).meta
    clocks = (meta.created_at, meta.modified_at, meta.expires_at, meta.ttl_minutes)
    acl = get_entry(sid).acl.enabled
    header = persist._header_fingerprint(get_entry(sid))  # ACL, LIM, IDHW, relations, map
    assert "max_rows" in str(header[1])
    gen = json.loads((box.dir("A") / MANIFEST_NAME).read_text())["gen"]
    base = (
        box.dir("A") / f"base.{json.loads((box.dir('A') / MANIFEST_NAME).read_text())['gen']}.snap"
    ).read_bytes()
    restart_inproc(box, capsys, monkeypatch)
    got = get_entry(sid)
    assert got is not None
    assert (
        got.meta.created_at,
        got.meta.modified_at,
        got.meta.expires_at,
        got.meta.ttl_minutes,
    ) == clocks
    assert got.acl.enabled is acl is True
    assert "caller-demo" in got.acl.callers
    assert persist._header_fingerprint(got) == header
    assert got.meta.product == "gateapp"
    assert got.store.row_count_non_law() == 6
    assert _save_bytes(sid, tmp_path) == base, "session save of the restored session == base"
    # The worker adopts it as current: the first pass writes nothing.
    w = PersistWorker(box.worker.config, clock=Clock())
    w.prepare()
    w.run_pass()
    assert w.stats.flush_count == 0
    assert json.loads((box.dir("A") / MANIFEST_NAME).read_text())["gen"] == gen


def test_pr3_manifest_without_product_takes_it_from_the_set_row(
    memnet_temp, tmp_path, monkeypatch, capsys
):
    box = Box(tmp_path, monkeypatch)
    sid = box.open("A", product="gateapp")
    box.persist()
    box.checkpoint()
    box.add("A", 1)
    box.persist()
    path = box.dir("A") / MANIFEST_NAME
    man = json.loads(path.read_text())
    man.pop("product")
    path.write_text(json.dumps(man))
    restart_inproc(box, capsys, monkeypatch)
    assert get_entry(sid).meta.product == "gateapp"


def test_restore_twice_is_idempotent(memnet_temp, tmp_path, monkeypatch, capsys):
    box = Box(tmp_path, monkeypatch)
    _authoritative(box)
    _bad_sha(box.dir("A"))
    first = restart_inproc(box, capsys, monkeypatch)
    listing = _listing(box.live)
    second = restart_inproc(box, capsys, monkeypatch)
    assert second.shas == first.shas
    assert _listing(box.live) == listing, "no second rename"
    # The crashed-before-the-worker case: the .failed dir from the first start still
    # sends that sid to its set row (it is not "absent from live").
    assert second.lines[0] == "@WARN: restore_fallback|live|persist_failed_dir"


def test_failed_dir_from_an_older_start_is_not_reused(memnet_temp, tmp_path, monkeypatch, capsys):
    box = Box(tmp_path, monkeypatch)
    _authoritative(box)
    _bad_sha(box.dir("A"))
    restart_inproc(box, capsys, monkeypatch)
    # The worker started after that restore and wrote a newer heartbeat; then A closed.
    time.sleep(1.1)
    w = PersistWorker(box.worker.config, clock=Clock())
    w.prepare()
    w.run_pass()
    close_session(box.sid["A"])
    w.clock.t += 10
    w.run_pass()
    got = restart_inproc(box, capsys, monkeypatch)
    assert box.sid["A"] not in got.shas, "a closed session is not brought back by an old .failed"


def test_set_aside_never_overwrites(tmp_path):
    d = tmp_path / "mn_fakeaside"
    names = []
    for _ in range(3):
        d.mkdir()
        (d / MANIFEST_NAME).write_text("{}")
        names.append(persist.set_aside(d, "stale").name)
    assert len(set(names)) == 3 and all(".stale." in n for n in names)
    assert all((tmp_path / n / MANIFEST_NAME).is_file() for n in names)


# --- crash during restore (os._exit in a child), then a normal start ------------------


@pytest.mark.parametrize("point", ["after_failed_rename", "mid_load"])
def test_crash_during_restore_converges(memnet_temp, tmp_path, monkeypatch, point):
    box = Box(tmp_path, monkeypatch)
    _authoritative(box)
    _bad_sha(box.dir("B"))
    clean = tmp_path / "clean"
    shutil.copytree(box.state, clean)

    def child(state: Path, arm: str) -> tuple[int, dict]:
        out = state.parent / f"{state.name}-{arm}.json"
        env = {k: v for k, v in os.environ.items() if not k.startswith("MEMNET_")}
        env.update(MEMNET_STATE_DIR=str(state), MEMNET_PERSIST="full", HOME=str(tmp_path))
        proc = subprocess.run(
            [sys.executable, str(TESTS / "restore_live_crash_child.py"), str(state), arm, str(out)],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        return proc.returncode, (json.loads(out.read_text()) if out.is_file() else {})

    rc, _ = child(box.state, point)
    assert rc == 17, "the child died at the crash point"
    rc, crashed = child(box.state, "none")
    assert rc == 0
    rc, want = child(clean, "none")
    assert rc == 0
    assert crashed["shas"] == want["shas"], "same sessions, same bytes"
    assert crashed["registered"] == want["registered"]
    assert len([n for n in crashed["live"] if ".failed." in n]) == 1, "one rename, not two"
    assert len([n for n in want["live"] if ".failed." in n]) == 1


# --- end to end: kill -9 a real serve, restart -------------------------------------------


def _snap_fields(data: bytes) -> list[str]:
    """@SNAP: 2|sid|created|expires|ttl|has_writes|modified."""
    return data.decode().splitlines()[1].split("|")


def test_kill9_restart_restores_the_last_persisted_base(tmp_path):
    state = tmp_path / "state"
    port = _free_port()
    # Every-tick cadence: the default save gap (99 x the last save) can outlast the
    # waits below on a slow disk when a tick saves before the L write (as in Box).
    env = serve_env(
        tmp_path, state, port, MEMNET_PERSIST_INTERVAL_MS="200", MEMNET_PERSIST_SAVE_GAP_FACTOR="0"
    )
    proc = start_serve(env, tmp_path / "a.log")
    man_path = state / "live"
    try:
        got = cmd(port, ["session", "open", "--map", MAP[0], "--ttl", "90"])
        sid = got["stdout"].split("|", 1)[0].replace("@SESSION: ", "").strip()
        man_path = state / "live" / sid / MANIFEST_NAME
        got = cmd(port, ["mutate", "--session", sid, "--stdin"], "\n".join(_nodes("K", 40)))
        assert got["exit_code"] == 0, got
        assert cmd(port, ["admin", "checkpoint"], admin=True)["exit_code"] == 0
        got = cmd(port, ["mutate", "--session", sid, "--stdin"], "\n".join(_nodes("L", 7)))
        assert got["exit_code"] == 0, got
        before = serve_probe(port, tmp_path)[sid]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:  # wait one tick
            if man_path.is_file() and json.loads(man_path.read_text())["base"]["sha256"] == before:
                break
            time.sleep(0.05)
        else:
            pytest.fail("no persist tick saved the last write within 10 s")
        ckpt = json.loads((state / CKPT).read_text())["timestamp"]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:  # heartbeat (at most every 5 s) after the checkpoint
            hb = json.loads((state / "live" / STATE_NAME).read_text())["heartbeat"]
            if hb > ckpt:
                break
            time.sleep(0.2)
        else:
            pytest.fail("the heartbeat did not pass the checkpoint within 10 s")
        saved = serve_save(port, sid, tmp_path)  # slides expires_at: a meta-only change
    finally:
        proc.send_signal(signal.SIGKILL)
        proc.wait(10)
    man = json.loads(man_path.read_text())
    assert man["base"]["sha256"] == before, "one tick persisted the last write"
    base = (man_path.parent / man["base"]["file"]).read_bytes()
    proc = start_serve(env, tmp_path / "b.log")
    try:
        log = (tmp_path / "b.log").read_text()
        assert "@STAT: restore_source|live|" in log, log
        assert "@STAT: restore_live|ok|1|fallback|0|stale|0" in log, log
        assert serve_sids(port) == {sid}
        assert serve_probe(port, tmp_path)[sid] == before, "state == the last persisted base"
        # Clocks: created, modified, ttl as before the kill; expires_at is the base's (the
        # slide by the last session save was meta-only, persisted at most every META_S).
        f_saved, f_base = _snap_fields(saved), _snap_fields(base)
        assert [f_saved[i] for i in (1, 2, 4, 5, 6)] == [f_base[i] for i in (1, 2, 4, 5, 6)]
        assert f_base[3] <= f_saved[3]
        assert saved.splitlines()[2:] == base.splitlines()[2:], "same rows and header"
        got = cmd(port, ["mutate", "--session", sid, "--stdin"], "\n".join(_nodes("M", 3)))
        assert got["exit_code"] == 0, got
        again = serve_probe(port, tmp_path)[sid]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            man2 = json.loads(man_path.read_text())
            if man2["base"]["sha256"] == again:
                break
            time.sleep(0.05)
        assert man2["base"]["sha256"] == again and man2["gen"] > man["gen"], "writes persist again"
    finally:
        proc.send_signal(signal.SIGKILL)
        proc.wait(10)


def test_checkpoint_during_a_pass_is_not_overruled_by_its_heartbeat(
    memnet_temp, tmp_path, monkeypatch, capsys
):
    """A write and a checkpoint land after A was captured but before the pass ends.

    The heartbeat names the pass start, so it is older than that checkpoint: live is
    not authoritative, A's live base (captured earlier) is stale, and A comes from the
    checkpoint row that holds the write.
    """
    box = Box(tmp_path, monkeypatch)
    box.open("A")
    fired = {}

    class MidPass(persist.PersistIO):
        def step(self, name: str) -> None:
            if name == "manifest_write" and not fired:
                fired["x"] = True
                box.add("A", 2)
                box.checkpoint()

    w = PersistWorker(box.worker.config, io=MidPass(), clock=Clock())
    w.prepare()
    w.clock.t += 10
    w.run_pass()
    assert fired
    got = restart_inproc(box, capsys, monkeypatch)
    assert got.shas[box.sid["A"]] == box.ckpt_sha("A"), "the checkpoint holds the later write"
    assert any(ln.startswith("@STAT: restore_source|checkpoint|") for ln in got.lines)


class _SlowBase(persist.PersistIO):
    """A base write of at least 100 ms: at k=99 the save gap is about 10 s or more."""

    def write_file(self, path: Path, data: bytes, kind: str) -> None:
        if kind == "base":
            time.sleep(0.1)
        super().write_file(path, data, kind)


def _gap_worker(box: Box) -> PersistWorker:
    cfg = PersistConfig("full", box.live, 1000, 60, 20000, 99)
    w = PersistWorker(cfg, io=_SlowBase(), clock=Clock())
    w.prepare()
    return w


def test_session_waiting_for_its_gap_keeps_a_later_checkpoint(
    memnet_temp, tmp_path, monkeypatch, capsys
):
    """A write and a checkpoint land while A waits for its save gap; later passes skip A.

    The heartbeat must not pass the start of the pass that last captured A, or live would
    look authoritative and restart would bring back A's older base instead of the checkpoint.
    """
    box = Box(tmp_path, monkeypatch)
    box.open("A")
    w = _gap_worker(box)
    w.run_pass()
    old = box.live_sha("A")
    box.add("A", 2)
    box.checkpoint()
    w.clock.t += 6  # past the 5 s heartbeat spacing, inside A's >= 9.9 s gap
    w.run_pass()
    assert box.live_sha("A") == old, "A waits for its gap"
    got = restart_inproc(box, capsys, monkeypatch)
    assert got.shas[box.sid["A"]] == box.ckpt_sha("A") != old, "the checkpoint holds the write"
    assert any(ln.startswith("@STAT: restore_source|checkpoint|") for ln in got.lines)


def test_live_is_authoritative_again_once_the_waiting_session_saves(
    memnet_temp, tmp_path, monkeypatch, capsys
):
    box = Box(tmp_path, monkeypatch)
    box.open("A")
    w = _gap_worker(box)
    w.run_pass()
    box.add("A", 2)
    box.checkpoint()
    w.clock.t += 6
    w.run_pass()
    w.clock.t += 3600  # past any gap
    w.run_pass()
    got = restart_inproc(box, capsys, monkeypatch)
    assert got.shas[box.sid["A"]] == box.live_sha("A") == box.ckpt_sha("A")
    assert any(ln.startswith("@STAT: restore_source|live|") for ln in got.lines)
