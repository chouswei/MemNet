"""MN-REQ-06.24 capacity-aware placement (MN-VER-06-S28), with scripted backends.

The serves are stood in by a fake ``send_command`` so each backend's load report is
set by the test; the gateway is driven through its HTTP contract (``handle``).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from memnet import __version__
from memnet_mcp import product_gateway
from memnet_mcp.product_gateway import ProductGateway

TOKEN = "placement-secret"
PORTS = {"a": 7001, "b": 7002, "c": 7003}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class FakeCluster:
    """Per-backend scripted serve: slots free, or a failure mode for load-report."""

    def __init__(self) -> None:
        self.slots: dict[str, int] = {"a": 10, "b": 10, "c": 10}
        self.report_mode: dict[str, str] = {}  # id -> "missing" | "broken" | "down"
        self.opened_on: list[str] = []
        self.calls: list[tuple[str, tuple[str, ...]]] = []
        self._n = 0

    def send(self, args, *, host=None, port=None, **_kw):
        bid = next(k for k, v in PORTS.items() if v == port)
        self.calls.append((bid, tuple(args)))
        if args == ["version"]:
            return {"exit_code": 0, "stdout": f"@VER: memnet|{__version__}\n", "stderr": ""}
        if args[:2] == ["session", "load-report"]:
            mode = self.report_mode.get(bid)
            if mode == "missing":
                return {"exit_code": 2, "stdout": "", "stderr": "No such command 'load-report'\n"}
            if mode == "broken":
                return {"exit_code": 0, "stdout": "not json\n", "stderr": ""}
            if mode == "down":
                raise OSError("refused")
            body = {"ok": True, "headroom": {"sessions": self.slots[bid]}}
            return {"exit_code": 0, "stdout": json.dumps(body) + "\n", "stderr": ""}
        if args[:2] == ["session", "open"]:
            self._n += 1
            sid = f"mn_{bid}{self._n}"
            self.opened_on.append(bid)
            return {"exit_code": 0, "stdout": f"@SESSION: {sid}|open\n", "stderr": ""}
        return {"exit_code": 0, "stdout": f"served-by {bid}\n", "stderr": ""}


@pytest.fixture
def cluster(monkeypatch: pytest.MonkeyPatch) -> FakeCluster:
    fake = FakeCluster()
    monkeypatch.setattr(product_gateway, "send_command", fake.send)
    return fake


@pytest.fixture
def gw(tmp_path: Path, cluster: FakeCluster) -> ProductGateway:
    cfg = {
        "state_path": str(tmp_path / "owners.json"),
        "version_cache_s": 0,
        "backends": {k: {"host": "127.0.0.1", "port": v} for k, v in PORTS.items()},
        "products": {
            "p": {
                "backends": ["a", "b", "c"],
                "houses": {},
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
    return ProductGateway.from_dict(cfg)


def _call(gw: ProductGateway, args: list[str], **extra):
    body = json.dumps({"args": args, **extra}).encode()
    return gw.handle(method="POST", path="/gateway", authorization=f"Bearer {TOKEN}", body=body)


def _open(gw: ProductGateway) -> str:
    res = _call(gw, ["session", "open", "--map-file", "x"])
    assert res.exit_code == 0, res.stderr
    return res.stdout.split("@SESSION:")[1].split("|")[0].strip()


def test_new_session_goes_to_most_headroom(gw, cluster) -> None:
    cluster.slots = {"a": 3, "b": 40, "c": 12}
    _open(gw)
    assert cluster.opened_on == ["b"]
    cluster.slots = {"a": 3, "b": 1, "c": 12}
    _open(gw)
    assert cluster.opened_on == ["b", "c"]


def test_tie_keeps_list_order(gw, cluster) -> None:
    cluster.slots = {"a": 7, "b": 7, "c": 7}
    _open(gw)
    assert cluster.opened_on == ["a"]


@pytest.mark.parametrize("mode", ["missing", "broken", "down"])
def test_fallback_to_list_order_when_verb_missing(gw, cluster, mode) -> None:
    cluster.slots = {"a": 1, "b": 99, "c": 50}
    cluster.report_mode = {"b": mode}
    res = _call(gw, ["session", "open", "--map-file", "x"])
    assert res.exit_code == 0, res.stderr
    assert cluster.opened_on == ["a"]


def test_fallback_when_report_fails_on_every_backend(gw, cluster) -> None:
    cluster.report_mode = {k: "down" for k in PORTS}
    _open(gw)
    assert cluster.opened_on == ["a"]


def _cached(gw: ProductGateway) -> ProductGateway:
    gw.version_cache_s = 60
    return gw


def test_burst_in_one_cache_window_spreads_by_room(gw, cluster) -> None:
    _cached(gw)
    cluster.slots = {"a": 2, "b": 3, "c": 1}
    for _ in range(6):
        _open(gw)
    assert sorted(cluster.opened_on) == ["a", "a", "b", "b", "b", "c"]
    assert cluster.opened_on[0] == "b"
    reports = [c for c in cluster.calls if c[1][:2] == ("session", "load-report")]
    assert len(reports) == 3


def test_failed_report_is_not_cached(gw, cluster) -> None:
    _cached(gw)
    cluster.slots = {"a": 1, "b": 99, "c": 5}
    cluster.report_mode = {"b": "down"}
    _open(gw)
    assert cluster.opened_on == ["a"]
    cluster.report_mode = {}
    _open(gw)
    assert cluster.opened_on == ["a", "b"]


def test_known_session_stays_with_owner(gw, cluster) -> None:
    cluster.slots = {"a": 50, "b": 1, "c": 1}
    sid = _open(gw)
    assert cluster.opened_on == ["a"]
    cluster.slots = {"a": 0, "b": 90, "c": 5}
    cluster.calls.clear()
    res = _call(gw, ["query", "pin-map", "--session", sid])
    assert res.exit_code == 0
    assert res.stdout == "served-by a\n"
    assert not any(args[:2] == ("session", "load-report") for _, args in cluster.calls)


def test_down_backend_is_not_chosen_even_with_room(gw, cluster, monkeypatch) -> None:
    cluster.slots = {"a": 1, "b": 99, "c": 5}
    real = cluster.send

    def send(args, *, port=None, **kw):
        if port == PORTS["b"]:
            raise OSError("down")
        return real(args, port=port, **kw)

    monkeypatch.setattr(product_gateway, "send_command", send)
    _open(gw)
    assert cluster.opened_on == ["c"]


def test_load_report_allowed_session_less(gw, cluster) -> None:
    cluster.slots = {"a": 1, "b": 2, "c": 3}
    res = _call(gw, ["session", "load-report"])
    assert res.exit_code == 0, res.stderr
    assert json.loads(res.stdout)["headroom"]["sessions"] == 3
