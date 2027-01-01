"""Shared fixture for the record-history tests (MN-REQ-21).

Calls go through ``ProductGateway.handle``. The gateway's backend send is replaced
by an in-process ``run_argv`` that reports ``BACKEND_VERSION``, so no serve is
started and no socket is opened. The persist worker has no thread (see
``test_oplog``).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import socket
from pathlib import Path

import pytest

from memnet import oplog, persist
from memnet.in_process_engine import run_argv
from memnet.persist import PersistConfig, PersistWorker
from memnet.upgrade import state_dir
from memnet_mcp.product_gateway import HandleResult, ProductGateway
from test_oplog import FailingIO, _forget, _reload, _snapshot

BACKEND_VERSION = "0.25.0"
MAP = "SCHEMA PRT ; fields=id name role"
DESK_TOKEN = "desk-secret"
PLAIN_TOKEN = "plain-secret"
_FORBIDDEN_PORTS = {18766, 18770, *range(28766, 28773)}


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _free_ports(count: int) -> list[int]:
    """Explicit free loopback ports, each chosen by number."""
    found: list[int] = []
    for port in range(23100, 27900):
        if port in _FORBIDDEN_PORTS:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
        found.append(port)
        if len(found) == count:
            return found
    raise AssertionError("no free port")


def node(key: str, name: str = "n") -> str:
    return f"CREATE (:PRT {{id: '{key}', name: '{name}', role: 'r'}})"


def rename(key: str, name: str) -> str:
    return f"MATCH (n {{id: '{key}'}}) SET n.name = '{name}'"


def delete(key: str) -> str:
    return f"MATCH (n {{id: '{key}'}}) DETACH DELETE n"


def link(a: str, b: str, edge: str) -> str:
    return f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:links {{id: '{edge}'}}]->(b)"


def dangling_edge(src: str, edge: str) -> str:
    """leftover pipe edge to a missing end (only ``add`` takes it)."""
    return f"@EDG: {edge}|{src}|links|_el_missing|||"


class Desk:
    """One gateway with two products: ``desk`` (accounts) and ``plain`` (no accounts)."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp_path = tmp_path
        self.monkeypatch = monkeypatch
        self.state = tmp_path / "state"
        monkeypatch.setenv("MEMNET_STATE_DIR", str(self.state))
        monkeypatch.delenv("MEMNET_MCP_TRANSPORT", raising=False)
        monkeypatch.delenv("MEMNET_AGENT", raising=False)
        monkeypatch.setattr("memnet_mcp.product_gateway.send_command", self._send)
        self.io = FailingIO()
        self.forwarded: list[list[str]] = []
        self.config = tmp_path / "gateway.json"
        self._write_config()
        self.gateway = ProductGateway.load(str(self.config))
        self.start_persist()

    def _write_config(self) -> None:
        gateway_port, backend_port = _free_ports(2)

        def product(token: str, cred: str, **extra: object) -> dict:
            return {
                "backends": ["a"],
                "houses": {},
                "pinned_version": BACKEND_VERSION,
                "credentials": [{"id": cred, "sha256": sha256(token), "revoked": False}],
                **extra,
            }

        data = {
            "bind": "127.0.0.1",
            "port": gateway_port,
            "path": "/gateway",
            "state_path": str(self.tmp_path / "owners.json"),
            "version_cache_s": 0,
            "backends": {"a": {"host": "127.0.0.1", "port": backend_port}},
            "products": {
                "desk": product(DESK_TOKEN, "desk-cred-1", accounts=True),
                "plain": product(PLAIN_TOKEN, "plain-cred-1"),
            },
        }
        self.config.write_text(json.dumps(data), encoding="utf-8")

    def _send(self, args, stdin=None, **_kwargs) -> dict:
        if list(args) == ["version"]:
            return {"exit_code": 0, "stdout": f"@VER: memnet|{BACKEND_VERSION}\n", "stderr": ""}
        self.forwarded.append(list(args))
        return run_argv(list(args), stdin=stdin)

    # --- persist, restart, restore --------------------------------------------------

    def start_persist(self) -> None:
        cfg = PersistConfig("full", self.state / "live", 60000, 60, 20000)
        self.worker = PersistWorker(cfg, io=self.io)
        self.worker.prepare()
        self.monkeypatch.setattr(persist, "_worker", self.worker)

    def stop_persist(self) -> None:
        persist.reset_for_test()

    def _come_back(self, sid: str, text: str) -> None:
        _reload(text)
        self.start_persist()
        oplog.recover(sid, self.worker.io)
        self.gateway = ProductGateway.load(str(self.config))

    def restart(self, sid: str) -> None:
        text = _snapshot(sid, self.tmp_path)
        _forget(sid)
        self.stop_persist()
        self._come_back(sid, text)

    def restore(self, sid: str) -> None:
        """Back up the state dir, lose it, copy it back and start again."""
        text = _snapshot(sid, self.tmp_path)
        _forget(sid)
        self.stop_persist()
        backup = self.tmp_path / "backup"
        shutil.copytree(state_dir(), backup)
        shutil.rmtree(state_dir())
        shutil.copytree(backup, state_dir())
        shutil.rmtree(backup)
        self._come_back(sid, text)

    # --- gateway calls --------------------------------------------------------------

    def call(
        self,
        args: list[str],
        *,
        stdin: str | None = None,
        token: str = DESK_TOKEN,
        account: str | None = None,
    ) -> HandleResult:
        body: dict = {"args": args}
        if stdin is not None:
            body["stdin"] = stdin
        if account is not None:
            body["account"] = account
        return self.gateway.handle(
            method="POST",
            path="/gateway",
            authorization=f"Bearer {token}",
            body=json.dumps(body).encode(),
        )

    def ok(self, args: list[str], **kwargs) -> HandleResult:
        result = self.call(args, **kwargs)
        assert result.exit_code == 0, (args, result.stdout, result.stderr)
        return result

    def refused(self, args: list[str], code: str, **kwargs) -> HandleResult:
        result = self.call(args, **kwargs)
        assert result.exit_code != 0, (args, result.stdout, result.stderr)
        assert code in result.stderr, (args, result.stderr)
        return result

    def open(self, **kwargs) -> str:
        out = self.ok(["session", "open", "--map", MAP], **kwargs).stdout
        return out.split("@SESSION:", 1)[1].strip().split("|")[0]

    def commit(self, sid: str, lines, *flags: str, verb: str = "mutate", **kwargs) -> HandleResult:
        argv = [verb, "--session", sid, "--stdin", "--allow-new-relation", *flags]
        return self.call(argv, stdin="\n".join(lines), **kwargs)

    def write(self, sid: str, *lines: str, **kwargs) -> HandleResult:
        result = self.commit(sid, lines, **kwargs)
        assert result.exit_code == 0, (result.stdout, result.stderr)
        return result

    # --- what is on disk and in the session -----------------------------------------

    def log_dir(self, sid: str) -> Path:
        path = oplog.session_log_dir(sid)
        assert path is not None
        return path

    def log_bytes(self, sid: str) -> bytes:
        return (self.log_dir(sid) / "ops.jsonl").read_bytes()

    def entries(self, sid: str) -> list[dict]:
        return [json.loads(line) for line in self.log_bytes(sid).decode().splitlines()]

    def state_lines(self, sid: str) -> list[str]:
        """The session's rows and ACL, without the clock header."""
        text = _snapshot(sid, self.tmp_path)
        return [line for line in text.split("\n") if not line.startswith(("@SNAP:", "#@"))]


def parse_history(text: str) -> tuple[dict[str, str], list[dict]]:
    """``@STAT: history|from|N|to|M|head|H|more|0/1`` and the ``@OP:`` entries."""
    lines = text.splitlines()
    stat = next(line for line in lines if line.startswith("@STAT: history|"))
    parts = stat.split("|")[1:]
    ops = [json.loads(line[len("@OP: ") :]) for line in lines if line.startswith("@OP: ")]
    return dict(zip(parts[::2], parts[1::2], strict=True)), ops


def parse_changes(text: str) -> tuple[dict[str, str], list[dict]]:
    """``@STAT: changes|from|A|to|B|added|x|…`` and the ``@CHANGE:`` items."""
    lines = text.splitlines()
    stat = next(line for line in lines if line.startswith("@STAT: changes|"))
    parts = stat.split("|")[1:]
    items = [json.loads(line[len("@CHANGE: ") :]) for line in lines if line.startswith("@CHANGE: ")]
    return dict(zip(parts[::2], parts[1::2], strict=True)), items
