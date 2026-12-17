"""Per-request serve log: fields, no id/payload leak, queue wait, rotation, sink failure."""

from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path

import pytest

from memnet import request_log
from memnet.serve import _Handler, _Server, send_command

SECRET_SID = "mn_SECRETSESSIONID1234567890"
SECRET_TEXT = "payload-text-that-must-not-leak"
FIELDS = {
    "received_ms",
    "finished_ms",
    "queue_wait_ms",
    "server_ms",
    "op",
    "session",
    "bytes_in",
    "bytes_out",
    "lines_in",
    "lines_out",
    "nodes_touched",
    "outcome",
    "conn_id",
    "seq",
    "recv_ms",
    "send_ms",
    "client",
}


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def served(memnet_temp, monkeypatch, tmp_path):
    log = tmp_path / "req.jsonl"
    monkeypatch.setenv("MEMNET_REQUEST_LOG", str(log))
    port = _free_port()
    server = _Server(("127.0.0.1", port), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield port, log
    finally:
        server.shutdown()
        server.server_close()


def _lines(log: Path) -> list[dict]:
    return [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x]


def test_line_has_all_fields_and_no_leak(served):
    port, log = served
    send_command(
        ["query", "pin-map", "--session", SECRET_SID, "--cue", SECRET_TEXT],
        stdin=f"{SECRET_TEXT}\nsecond\n",
        port=port,
    )
    time.sleep(0.2)
    rec = _lines(log)[-1]
    assert set(rec) == FIELDS
    assert rec["op"] == "query pin-map"
    assert rec["session"].startswith("s_") and len(rec["session"]) == 10
    assert rec["lines_in"] == 2
    assert rec["bytes_in"] > 0 and rec["bytes_out"] > 0
    assert rec["nodes_touched"] is None
    assert rec["finished_ms"] >= rec["received_ms"]
    assert rec["conn_id"] >= 1 and rec["seq"] == 1
    raw = log.read_text(encoding="utf-8")
    assert SECRET_SID not in raw and SECRET_TEXT not in raw and "mn_" not in raw


def test_error_outcome_and_probe_not_logged(served):
    port, log = served
    socket.create_connection(("127.0.0.1", port), timeout=1).close()  # bare probe
    send_command(["no-such-command"], port=port)
    time.sleep(0.2)
    recs = _lines(log)
    assert len(recs) == 1
    assert recs[0]["outcome"] != "ok"


def test_queue_wait_measured_under_two_concurrent_requests(served, monkeypatch):
    port, log = served
    from memnet.upgrade import drain_gate

    gate = threading.Lock()
    real_begin = drain_gate.begin

    def slow_begin(argv):
        with gate:  # stands in for any serialisation point before the work starts
            time.sleep(0.3)
            return real_begin(argv)

    monkeypatch.setattr(drain_gate, "begin", slow_begin)
    threads = [
        threading.Thread(target=send_command, args=(["version"],), kwargs={"port": port})
        for _ in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    time.sleep(0.2)
    recs = _lines(log)
    assert len(recs) == 2
    waits = sorted(r["queue_wait_ms"] for r in recs)
    assert waits[0] >= 250
    assert waits[1] >= 500
    assert recs[0]["conn_id"] != recs[1]["conn_id"]


def test_rotation(memnet_temp, monkeypatch, tmp_path):
    log = tmp_path / "r.jsonl"
    monkeypatch.setenv("MEMNET_REQUEST_LOG", str(log))
    monkeypatch.setenv("MEMNET_REQUEST_LOG_MAX_BYTES", "400")
    monkeypatch.setenv("MEMNET_REQUEST_LOG_BACKUPS", "2")
    for i in range(30):
        trace = request_log.begin(i + 1)
        trace.op = "version"
        request_log.finish(trace)
    assert (tmp_path / "r.jsonl.1").exists()
    assert not (tmp_path / "r.jsonl.3").exists()
    assert log.stat().st_size <= 800


def test_zero_backups_still_rotates(memnet_temp, monkeypatch, tmp_path):
    log = tmp_path / "z.jsonl"
    monkeypatch.setenv("MEMNET_REQUEST_LOG", str(log))
    monkeypatch.setenv("MEMNET_REQUEST_LOG_MAX_BYTES", "400")
    monkeypatch.setenv("MEMNET_REQUEST_LOG_BACKUPS", "0")
    for i in range(30):
        request_log.finish(request_log.begin(i + 1))
    assert log.stat().st_size <= 800


def test_session_lock_wait_counts_as_queue_wait():
    trace = request_log.begin(1)
    request_log.mark_work_start()
    time.sleep(0.05)
    request_log.mark_lock_acquired()
    time.sleep(0.01)
    trace.t_done = time.perf_counter()
    rec = json.loads(request_log.to_line(trace))
    assert rec["queue_wait_ms"] >= 50
    request_log._current.set(None)


def test_sink_failure_is_harmless(memnet_temp, monkeypatch, tmp_path, caplog):
    bad = tmp_path / "no" / "such" / "dir" / "x.jsonl"
    monkeypatch.setenv("MEMNET_REQUEST_LOG", str(bad))
    for i in range(3):
        trace = request_log.begin(i + 1)
        request_log.finish(trace)  # must not raise
    warnings = [r for r in caplog.records if "request log" in r.getMessage()]
    assert len(warnings) <= 1


def test_off_by_default(memnet_temp, monkeypatch, tmp_path):
    monkeypatch.delenv("MEMNET_REQUEST_LOG", raising=False)
    trace = request_log.begin(1)
    request_log.finish(trace)
    assert list(tmp_path.iterdir()) == []


def test_version_flag_ok_and_logged_as_op(served):
    port, log = served
    flag = send_command(["--version"], port=port)
    cmd = send_command(["version"], port=port)
    assert flag["exit_code"] == 0 and flag["stdout"] == cmd["stdout"]
    assert flag["stdout"].startswith("@VER: memnet|")
    time.sleep(0.2)
    recs = _lines(log)
    assert recs[0]["op"] == "--version" and recs[0]["outcome"] == "ok"
    assert recs[1]["op"] == "version" and recs[1]["outcome"] == "ok"


@pytest.mark.parametrize("args", [["--no-such-flag"], ["no-such-command"], ["version", "--bogus"]])
def test_usage_errors_are_usage_not_internal(served, args):
    port, log = served
    out = send_command(args, port=port)
    assert out["exit_code"] == 2
    assert out["stderr"].startswith("@ERR: usage|")
    assert "internal" not in out["stderr"]
    time.sleep(0.2)
    assert _lines(log)[-1]["outcome"] == "usage"


def test_nodes_touched_counts_write_and_read(served):
    """MN-REQ-06.21: store writes and replied records fill nodes_touched; unmeasured is null."""
    port, log = served
    opened = send_command(
        ["session", "open", "--map", "SCHEMA CST ; fields=id name role"], port=port
    )
    sid = next(
        ln.split("|", 1)[0].replace("@SESSION:", "").strip()
        for ln in opened["stdout"].splitlines()
        if ln.startswith("@SESSION:")
    )
    line = f"CREATE (:CST {{id: 'CST_A', name: '{SECRET_TEXT}', role: 'person'}})"
    assert send_command(["mutate", line, "--session", sid], port=port)["exit_code"] == 0
    listed = ["read", "list", "--tag", "CST", "--session", sid]
    assert send_command(listed, port=port)["exit_code"] == 0
    pin = ["query", "pin-map", "--cue", "CST_A", "--session", sid]
    assert send_command(pin, port=port)["exit_code"] == 0
    send_command(["version"], port=port)
    time.sleep(0.2)
    by_op = {r["op"]: r for r in _lines(log)}
    for op in ("mutate", "read list", "query pin-map"):
        assert isinstance(by_op[op]["nodes_touched"], int), op
        assert by_op[op]["nodes_touched"] >= 1, op
    assert by_op["read list"]["nodes_touched"] == 1  # one record in the reply, not bytes
    assert by_op["version"]["nodes_touched"] is None  # no row hook: unmeasured, not 0
    raw = log.read_text(encoding="utf-8")
    assert sid not in raw and SECRET_TEXT not in raw and "mn_" not in raw


def _frame(payload: dict) -> bytes:
    body = json.dumps(payload).encode("utf-8")
    return len(body).to_bytes(4, "big") + body


def _read_reply(sock: socket.socket) -> dict:
    def exact(n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            part = sock.recv(n - len(buf))
            assert part, "serve closed early"
            buf += part
        return buf

    return json.loads(exact(int.from_bytes(exact(4), "big")))


def test_recv_ms_covers_a_slow_upload_and_server_ms_does_not(served):
    """recv_ms: header read start to body end; the upload stays out of queue and work."""
    port, log = served
    data = _frame({"args": ["version"]})
    half = 4 + (len(data) - 4) // 2
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(data[:4])
        time.sleep(0.2)
        sock.sendall(data[4:half])
        time.sleep(0.15)
        sock.sendall(data[half:])
        assert _read_reply(sock)["exit_code"] == 0
    time.sleep(0.2)
    rec = _lines(log)[-1]
    assert rec["op"] == "version"
    assert rec["recv_ms"] >= 330
    assert rec["server_ms"] < 200 and rec["queue_wait_ms"] < 200
    assert rec["finished_ms"] - rec["received_ms"] < 300  # received_ms still post-body
    assert isinstance(rec["send_ms"], float) and rec["send_ms"] >= 0
    assert list(rec)[-3:] == ["recv_ms", "send_ms", "client"]  # appended after the old keys


def test_keep_alive_frame_measured_from_its_own_header(served):
    """Idle time between kept-alive frames is not upload time."""
    port, log = served
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(_frame({"args": ["version"], "keep_alive": True}))
        assert _read_reply(sock)["keep_alive"] is True
        time.sleep(0.4)  # client think time on the kept socket
        data = _frame({"args": ["version"]})
        sock.sendall(data[:4])
        time.sleep(0.2)
        sock.sendall(data[4:])
        assert _read_reply(sock)["exit_code"] == 0
    time.sleep(0.2)
    first, second = _lines(log)[-2:]
    assert (first["seq"], second["seq"]) == (1, 2)
    assert first["conn_id"] == second["conn_id"]
    assert first["recv_ms"] < 150
    assert 180 <= second["recv_ms"] < 380  # the 0.2 s split, not the 0.4 s idle
    assert second["send_ms"] >= 0


def test_send_ms_counts_a_blocked_reply_send(served):
    """send_ms is the sendall time: a reader that holds off a large reply makes it grow."""
    port, log = served
    opened = send_command(["session", "open", "--map", "SCHEMA CST ; fields=id name"], port=port)
    sid = next(
        ln.split("|", 1)[0].replace("@SESSION:", "").strip()
        for ln in opened["stdout"].splitlines()
        if ln.startswith("@SESSION:")
    )
    lines = "\n".join(f"CREATE (:CST {{id: 'CST_{i}', name: '{'x' * 200}'}})" for i in range(300))
    added = send_command(["add", "--stdin", "--session", sid], stdin=lines, port=port)
    assert added["exit_code"] == 0, added
    # a socketpair with small buffers blocks sendall.
    server_end, client = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    server_end.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    worker = threading.Thread(target=_Handler, args=(server_end, "ipc", None), daemon=True)
    worker.start()
    seeds = [
        "query",
        "pin-map",
        "--kind",
        "CST",
        "--depth",
        "0",
        "--max-rows",
        "300",
        "--session",
        sid,
    ]
    with client:
        client.sendall(_frame({"args": seeds}))
        time.sleep(0.4)  # hold off reading while the reply is ready
        reply = _read_reply(client)
    worker.join(5)
    server_end.close()
    assert reply["exit_code"] == 0
    rec = _lines(log)[-1]
    assert rec["op"] == "query pin-map"
    assert rec["bytes_out"] > 32 * 1024
    assert rec["send_ms"] >= 200
    assert rec["queue_wait_ms"] < 200


def test_wire_keys_on_protocol_errors(served, monkeypatch):
    """A read body has recv_ms even when it is refused; a refused header has none."""
    port, log = served
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall((5).to_bytes(4, "big") + b"{oops")
        assert _read_reply(sock)["exit_code"] != 0
    monkeypatch.setenv("MEMNET_SERVE_MAX_FRAME_BYTES", "64")
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall((1000).to_bytes(4, "big"))
        assert _read_reply(sock)["exit_code"] != 0
    time.sleep(0.2)
    bad, big = _lines(log)[-2:]
    assert bad["bytes_in"] == 5 and isinstance(bad["recv_ms"], float)
    assert big["recv_ms"] is None  # body never read
    assert bad["send_ms"] >= 0 and big["send_ms"] >= 0


def test_tcp_row_carries_peer_address(served):
    port, log = served
    send_command(["--version"], port=port)
    time.sleep(0.2)
    host, _, peer_port = _lines(log)[-1]["client"].rpartition(":")
    assert host == "127.0.0.1"
    assert 0 < int(peer_port) < 65536


def test_non_tcp_peer_gets_fixed_marker():
    assert request_log.client_label(socket.socket(socket.AF_UNIX), "") == "unix"
    assert request_log.client_label(object(), None) == "pipe"
