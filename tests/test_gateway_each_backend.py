"""Every backend for probe verbs and serve_status on the gateway (#391, MN-REQ-06.22 (2)).

The serves are stood in by a fake ``send_command``; the gateway is driven through its
HTTP contract (``handle``), and serve_status through a ``_gateway_call`` that calls it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from memnet import __version__
from memnet_mcp import product_gateway, server
from memnet_mcp.product_gateway import ProductGateway

TOKEN = "each-backend-secret"
PORTS = {"a": 7101, "b": 7102, "c": 7103}


def _stat(save: bool | None, dir_set: bool | None, failed: int | None) -> str:
    lines = []
    if save is not None:
        lines.append(f"@STAT: save_on_expire|{int(save)}")
    if dir_set is not None:
        lines.append(f"@STAT: expire_snapshot_dir_set|{int(dir_set)}")
    if failed is not None:
        lines.append(f"@STAT: expire_snapshot_failed|{failed}")
    return "\n".join(lines) + "\n"


class FakeCluster:
    def __init__(self) -> None:
        self.down: set[str] = set()
        self.version: dict[str, str] = {}
        self.stat: dict[str, str] = {k: _stat(True, True, 0) for k in PORTS}
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def send(self, args, *, host=None, port=None, **kw):
        bid = next(k for k, v in PORTS.items() if v == port)
        self.calls.append((bid, tuple(args)))
        if bid in self.down:
            raise OSError("refused")
        if args == ["version"]:
            ver = self.version.get(bid, __version__)
            return {"exit_code": 0, "stdout": f"@VER: memnet|{ver}\n", "stderr": ""}
        if args[:2] == ["session", "expire-status"]:
            return {"exit_code": 0, "stdout": self.stat[bid], "stderr": ""}
        return {"exit_code": 0, "stdout": f"served-by {bid}\n", "stderr": ""}


@pytest.fixture
def cluster(monkeypatch: pytest.MonkeyPatch) -> FakeCluster:
    fake = FakeCluster()
    monkeypatch.setattr(product_gateway, "send_command", fake.send)
    return fake


@pytest.fixture
def gw(tmp_path: Path, cluster: FakeCluster) -> ProductGateway:
    return ProductGateway.from_dict(
        {
            "state_path": str(tmp_path / "owners.json"),
            "version_cache_s": 0,
            "backends": {k: {"host": "127.0.0.1", "port": v} for k, v in PORTS.items()},
            "products": {
                "p": {
                    "backends": ["b", "a", "c"],
                    "houses": {"home": "a"},
                    "pinned_version": __version__,
                    "credentials": [
                        {
                            "id": "c1",
                            "sha256": hashlib.sha256(TOKEN.encode()).hexdigest(),
                            "revoked": False,
                        }
                    ],
                }
            },
        }
    )


def _call(gw: ProductGateway, args: list[str], **extra) -> dict:
    body = json.dumps({"args": args, **extra}).encode()
    result = gw.handle(method="POST", path="/gateway", authorization=f"Bearer {TOKEN}", body=body)
    return result.envelope()


@pytest.fixture
def status(gw: ProductGateway, monkeypatch: pytest.MonkeyPatch):
    """serve_status on the gateway transport, with its desk call answered by ``gw``."""
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")

    def fake_call(argv, stdin, extra=None):
        return _call(gw, argv, stdin=stdin, **(extra or {}))

    monkeypatch.setattr(server, "_gateway_call", fake_call)
    return lambda: json.loads(asyncio.run(server.serve_status()))


def test_each_backend_asks_every_backend_in_order(gw, cluster):
    reply = _call(gw, ["session", "expire-status"], each_backend=True)
    assert reply["exit_code"] == 0 and reply["stdout"] == "" and reply["stderr"] == ""
    assert [e["backend"] for e in reply["backends"]] == ["b", "a", "c"]
    for entry in reply["backends"]:
        assert entry["exit_code"] == 0 and "save_on_expire|1" in entry["stdout"]
    asked = {bid for bid, args in cluster.calls if args[:2] == ("session", "expire-status")}
    assert asked == {"a", "b", "c"}
    # Without each_backend the reply is one envelope, as before.
    assert "backends" not in _call(gw, ["session", "expire-status"])


def test_each_backend_lists_a_down_backend_with_its_error(gw, cluster):
    cluster.down.add("a")
    reply = _call(gw, ["session", "expire-status"], each_backend=True)
    assert reply["exit_code"] == 0
    by_id = {e["backend"]: e for e in reply["backends"]}
    assert set(by_id) == {"a", "b", "c"}
    assert by_id["a"]["exit_code"] == 2
    assert by_id["a"]["stderr"].startswith("@ERR: gateway_backend_unreachable|a")
    assert by_id["b"]["exit_code"] == 0


def test_each_backend_lists_a_version_mismatch(gw, cluster):
    cluster.version["c"] = "0.0.1"
    reply = _call(gw, ["version"], each_backend=True)
    by_id = {e["backend"]: e for e in reply["backends"]}
    assert "gateway_backend_version_mismatch|c|got 0.0.1" in by_id["c"]["stderr"]
    assert f"@VER: memnet|{__version__}" in by_id["b"]["stdout"]


def test_each_backend_all_down_is_unreachable(gw, cluster):
    cluster.down.update(PORTS)
    reply = _call(gw, ["session", "expire-status"], each_backend=True)
    assert reply["exit_code"] == 2
    assert reply["stderr"].startswith("@ERR: gateway_backend_unreachable|none")
    assert len(reply["backends"]) == 3


def test_each_backend_refused_with_a_pin_or_on_other_verbs(gw, cluster):
    for extra in ({"house": "home"}, {"backend": "a"}):
        reply = _call(gw, ["session", "expire-status"], each_backend=True, **extra)
        assert "gateway_bad_request|each_backend takes no house or backend" in reply["stderr"]
    reply = _call(gw, ["session", "list"], each_backend=True)
    assert "gateway_bad_request|each_backend is for probe verbs only" in reply["stderr"]
    reply = _call(gw, ["session", "expire-status"], each_backend="yes")
    assert "gateway_bad_request|each_backend must be true or false" in reply["stderr"]
    assert cluster.calls == []


def test_serve_status_lists_each_backend(status, cluster):
    cluster.stat["a"] = _stat(True, True, 2) + "@STAT: persist|mode|full\n"
    cluster.down.add("c")
    out = status()
    assert out["transport"] == "gateway" and out["running"] is True
    assert [b["backend"] for b in out["backends"]] == ["b", "a", "c"]
    by_id = {b["backend"]: b for b in out["backends"]}
    assert by_id["a"]["expire_snapshot_failed"] == 2
    assert by_id["a"]["persist"] == {"persist": {"mode": "full"}}
    assert by_id["c"]["running"] is False
    assert by_id["c"]["error"].startswith("@ERR: gateway_backend_unreachable|c")
    assert "save_on_expire" not in by_id["c"]
    # The top level sums the backends that answered.
    assert out["save_on_expire"] is True and out["expire_snapshot_failed"] == 2


def test_serve_status_sums_flags_across_backends(status, cluster):
    cluster.stat["a"] = _stat(False, True, 1)
    cluster.stat["b"] = _stat(True, None, 3)
    out = status()
    assert out["save_on_expire"] is False  # one backend not armed
    assert out["expire_snapshot_dir_set"] is None  # one backend did not say
    assert out["expire_snapshot_failed"] == 4
    cluster.stat["c"] = _stat(True, True, None)
    assert status()["expire_snapshot_failed"] is None
    cluster.down.update(PORTS)
    out = status()
    assert out["running"] is False and len(out["backends"]) == 3
    assert out["error"].startswith("@ERR: gateway_backend_unreachable|none")


PERSIST_A = (
    "@STAT: persist|mode|full|sessions|3|dirty|1|lag_ms_max|40\n"
    "@STAT: persist_flush|count|10|last_ms|5|fail|0|last_fail|-\n"
    "@STAT: persist_health|failed_sessions|0|complete|1\n"
)


def test_serve_status_keeps_top_level_persist_with_one_backend(status, cluster):
    """docs/operations/live-persist.md: serve_status key `persist` stays at the top."""
    cluster.stat["a"] = _stat(True, True, 0) + PERSIST_A
    cluster.down.update({"b", "c"})
    out = status()
    assert out["persist"] == {
        "persist": {"mode": "full", "sessions": "3", "dirty": "1", "lag_ms_max": "40"},
        "persist_flush": {"count": "10", "last_ms": "5", "fail": "0", "last_fail": "-"},
        "persist_health": {"failed_sessions": "0", "complete": "1"},
    }
    assert out["persist"] == out["backends"][1]["persist"]
    # Persist off on the only answering backend: the key is absent, as before.
    cluster.stat["a"] = _stat(True, True, 0)
    assert "persist" not in status()


def test_serve_status_merges_top_level_persist_across_backends(status, cluster):
    cluster.stat["a"] = _stat(True, True, 0) + PERSIST_A
    cluster.stat["b"] = (
        _stat(True, True, 0)
        + "@STAT: persist|mode|full|sessions|4|dirty|2|lag_ms_max|90\n"
        + "@STAT: persist_health|failed_sessions|1|complete|0\n"
    )
    out = status()  # c has persist off and adds nothing
    assert out["persist"]["persist"] == {
        "mode": "full",
        "sessions": "7",
        "dirty": "3",
        "lag_ms_max": "90",
    }
    assert out["persist"]["persist_health"] == {"failed_sessions": "1", "complete": "0"}
    assert out["persist"]["persist_flush"]["count"] == "10"
    assert [b["backend"] for b in out["backends"]] == ["b", "a", "c"]


def test_serve_status_old_desk_reports_one_serve(monkeypatch):
    """A desk without each_backend answers one envelope; that serve is reported."""
    monkeypatch.setenv("MEMNET_MCP_TRANSPORT", "gateway")
    seen: list[dict | None] = []

    def old_desk(argv, stdin, extra=None):
        seen.append(extra)
        return {"exit_code": 0, "stdout": _stat(True, False, 5), "stderr": ""}

    monkeypatch.setattr(server, "_gateway_call", old_desk)
    out = json.loads(asyncio.run(server.serve_status()))
    assert seen == [{"each_backend": True}]
    assert out["backends"] is None and out["running"] is True
    assert out["save_on_expire"] is True and out["expire_snapshot_dir_set"] is False
    assert out["expire_snapshot_failed"] == 5
