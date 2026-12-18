"""MN-REQ-06.24 capacity-aware placement (MN-VER-06-S28), with scripted backends.

The serves are stood in by a fake ``send_command`` so each backend's load report is
set by the test; the gateway is driven through its HTTP contract (``handle``).
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from memnet import __version__
from memnet_mcp import product_gateway
from memnet_mcp.product_gateway import GatewayConfigError, ProductGateway

TOKEN = "placement-secret"
PORTS = {"a": 7001, "b": 7002, "c": 7003}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class FakeCluster:
    """Per-backend scripted serve: slots free, or a failure mode for load-report."""

    def __init__(self) -> None:
        self.slots: dict[str, int] = {"a": 10, "b": 10, "c": 10}
        self.rss: dict[str, int] = {}  # reported rss_bytes; absent means not reported
        # id -> "missing" | "broken" | "down" | "slow" (waits out the probe timeout)
        self.report_mode: dict[str, str] = {}
        self.opened_on: list[str] = []
        self.calls: list[tuple[str, tuple[str, ...]]] = []
        self.timeouts: list[tuple[str, tuple[str, ...], float | None]] = []
        self._n = 0

    def send(self, args, *, host=None, port=None, **kw):
        bid = next(k for k, v in PORTS.items() if v == port)
        self.calls.append((bid, tuple(args)))
        self.timeouts.append((bid, tuple(args), kw.get("timeout")))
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
            if mode == "slow":
                time.sleep(kw.get("timeout") or 0.0)
                return {
                    "exit_code": 2,
                    "stdout": "",
                    "stderr": "@ERR: serve_timeout|wait exceeded\n",
                }
            body = {"ok": True, "headroom": {"sessions": self.slots[bid]}}
            if bid in self.rss:
                body["rss_bytes"] = self.rss[bid]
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


def _cfg(tmp_path: Path, **extra) -> dict:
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
    cfg.update(extra)
    return cfg


@pytest.fixture
def gw(tmp_path: Path, cluster: FakeCluster) -> ProductGateway:
    return ProductGateway.from_dict(_cfg(tmp_path))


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
def test_unknown_report_ranks_after_reported_room(gw, cluster, mode) -> None:
    # One unknown report no longer drops every backend to list order.
    cluster.slots = {"a": 1, "b": 99, "c": 50}
    cluster.report_mode = {"b": mode}
    res = _call(gw, ["session", "open", "--map-file", "x"])
    assert res.exit_code == 0, res.stderr
    assert cluster.opened_on == ["c"]


@pytest.mark.parametrize("mode", ["missing", "broken", "down"])
def test_unknown_ranks_before_reported_zero(gw, cluster, mode) -> None:
    # Reported zero room means placing there evicts (MN-REQ-05.5); unknown may not.
    cluster.slots = {"a": 0, "b": 99, "c": 0}
    cluster.report_mode = {"b": mode}
    _open(gw)
    assert cluster.opened_on == ["b"]
    cluster.report_mode = {}
    cluster.slots = {"a": 0, "b": 0, "c": 0}
    _open(gw)
    assert cluster.opened_on == ["b", "a"]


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


def test_burst_spreads_with_an_unknown_backend(gw, cluster) -> None:
    _cached(gw)
    cluster.slots = {"a": 2, "b": 99, "c": 1}
    cluster.report_mode = {"b": "missing"}
    for _ in range(5):
        _open(gw)
    # Reported room is spent first (a, a, then c), then the unknown backend.
    assert cluster.opened_on == ["a", "a", "c", "b", "b"]


def _clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [1000.0]
    monkeypatch.setattr(product_gateway, "time", SimpleNamespace(monotonic=lambda: now[0]))
    return now


def _reports(cluster: FakeCluster, bid: str) -> int:
    return sum(
        1 for b, args in cluster.calls if b == bid and args[:2] == ("session", "load-report")
    )


def test_failed_report_is_probed_once_per_negative_window(gw, cluster, monkeypatch) -> None:
    now = _clock(monkeypatch)
    _cached(gw)
    assert gw.load_fail_cache_s == 5.0
    cluster.slots = {"a": 0, "b": 99, "c": 0}
    cluster.report_mode = {"b": "missing"}
    for _ in range(4):
        _open(gw)
        now[0] += 1.0
    assert cluster.opened_on == ["b"] * 4
    assert _reports(cluster, "b") == 1
    assert _reports(cluster, "a") == 1
    # Past the negative window (good reports still cached): b is asked again.
    now[0] += 2.0
    cluster.report_mode = {}
    cluster.slots = {"a": 0, "b": 7, "c": 0}
    _open(gw)
    assert _reports(cluster, "b") == 2
    assert _reports(cluster, "a") == 1
    assert cluster.opened_on[-1] == "b"


def test_negative_window_never_outlives_version_cache(gw, cluster, monkeypatch) -> None:
    now = _clock(monkeypatch)
    gw.version_cache_s = 2
    gw.load_fail_cache_s = 30
    cluster.report_mode = {"b": "missing"}
    _open(gw)
    now[0] += 3.0
    _open(gw)
    assert _reports(cluster, "b") == 2


def test_negative_cache_off_probes_every_time(tmp_path, cluster, monkeypatch) -> None:
    _clock(monkeypatch)
    gw = ProductGateway.from_dict(_cfg(tmp_path, version_cache_s=60, load_fail_cache_s=0))
    cluster.report_mode = {"b": "missing"}
    for _ in range(3):
        _open(gw)
    assert _reports(cluster, "b") == 3
    assert _reports(cluster, "a") == 1


def test_cold_cache_probes_in_parallel(tmp_path, cluster) -> None:
    probe = 0.4
    gw = ProductGateway.from_dict(_cfg(tmp_path, load_probe_timeout_s=probe))
    cluster.report_mode = {k: "slow" for k in PORTS}
    started = time.monotonic()
    _open(gw)
    elapsed = time.monotonic() - started
    # Serial probes would take len(PORTS) * probe (1.2 s); parallel take about one.
    assert elapsed < probe * 2, elapsed
    assert _reports(cluster, "a") == _reports(cluster, "b") == _reports(cluster, "c") == 1
    assert cluster.opened_on == ["a"]


def test_load_probe_uses_its_own_timeout(tmp_path, cluster) -> None:
    gw = ProductGateway.from_dict(_cfg(tmp_path, backend_timeout_s=30))
    _open(gw)
    by_verb = {args[:2]: t for _, args, t in cluster.timeouts}
    assert by_verb[("session", "load-report")] == 1.0
    assert by_verb[("version",)] == 30.0
    assert by_verb[("session", "open")] == 30.0


def test_load_probe_config_defaults(tmp_path) -> None:
    gw = ProductGateway.from_dict(_cfg(tmp_path))
    assert gw.load_probe_timeout_s == 1.0
    assert gw.load_fail_cache_s == 5.0
    gw = ProductGateway.from_dict(_cfg(tmp_path, backend_timeout_s=0.25))
    assert gw.load_probe_timeout_s == 0.25
    gw = ProductGateway.from_dict(_cfg(tmp_path, load_probe_timeout_s=2.5, load_fail_cache_s=0))
    assert gw.load_probe_timeout_s == 2.5
    assert gw.load_fail_cache_s == 0.0


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("load_probe_timeout_s", 0),
        ("load_probe_timeout_s", -1),
        ("load_probe_timeout_s", "soon"),
        ("load_probe_timeout_s", True),
        ("load_probe_timeout_s", float("nan")),
        ("load_fail_cache_s", -0.5),
        ("load_fail_cache_s", "x"),
        ("load_fail_cache_s", [5]),
    ],
)
def test_load_probe_config_validation(tmp_path, key, value) -> None:
    with pytest.raises(GatewayConfigError, match=key):
        ProductGateway.from_dict(_cfg(tmp_path, **{key: value}))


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


def test_single_live_backend_skips_the_load_probe(gw, cluster, monkeypatch) -> None:
    real = cluster.send

    def send(args, *, port=None, **kw):
        if port != PORTS["c"] and args == ["version"]:
            raise OSError("down")
        return real(args, port=port, **kw)

    monkeypatch.setattr(product_gateway, "send_command", send)
    _open(gw)
    assert cluster.opened_on == ["c"]
    assert not any(args[:2] == ("session", "load-report") for _, args in cluster.calls)


def _budgets(tmp_path: Path, **budgets: int) -> ProductGateway:
    cfg = _cfg(tmp_path)
    for bid, budget in budgets.items():
        cfg["backends"][bid]["memory_budget_bytes"] = budget
    return ProductGateway.from_dict(cfg)


def test_memory_budget_scales_free_slots(tmp_path, cluster):
    """#388: a roomy-looking backend near its memory budget loses to one with less slots."""
    cluster.slots = {"a": 10, "b": 4, "c": 0}
    cluster.rss = {"a": 900, "b": 900}
    # Control: no budget, so rss is ignored and the most free slots win.
    out = _call(ProductGateway.from_dict(_cfg(tmp_path)), ["session", "open"])
    assert out.exit_code == 0 and cluster.opened_on == ["a"]
    # a keeps 10% of its budget (10 slots count as 1); b has no budget (4 slots).
    gw = _budgets(tmp_path, a=1000)
    assert _call(gw, ["session", "open"]).exit_code == 0
    assert cluster.opened_on == ["a", "b"]


def test_over_memory_budget_ranks_with_full_backends(tmp_path, cluster):
    """#388: at or over its budget a backend has no room, so an unknown one goes first."""
    cluster.slots = {"a": 50, "b": 0, "c": 10}
    cluster.rss = {"a": 2048}
    cluster.report_mode["c"] = "missing"
    gw = _budgets(tmp_path, a=1024)
    assert _call(gw, ["session", "open"]).exit_code == 0
    assert cluster.opened_on == ["c"]


def test_memory_budget_without_rss_counts_slots_alone(tmp_path, cluster):
    """#388: a serve that does not report rss is ranked by free slots, as before."""
    cluster.slots = {"a": 10, "b": 4, "c": 0}
    gw = _budgets(tmp_path, a=1000)  # no rss in a's report
    assert _call(gw, ["session", "open"]).exit_code == 0
    assert cluster.opened_on == ["a"]


def test_burst_with_a_memory_budget_still_spreads(tmp_path, cluster):
    """#388: each placement spends one cached slot; the memory share stays applied."""
    cfg = _cfg(tmp_path, version_cache_s=60)
    cfg["backends"]["a"]["memory_budget_bytes"] = 1000
    gw = ProductGateway.from_dict(cfg)
    cluster.slots = {"a": 10, "b": 3, "c": 0}
    cluster.rss = {"a": 500}  # a: 10 slots x 0.5 = 5 room
    for _ in range(6):
        assert _call(gw, ["session", "open"]).exit_code == 0
    # a's room goes 5, 4.5, 4, 3.5, 3 (ties go to a), then 2.5 drops below b's 3.
    assert cluster.opened_on == ["a"] * 5 + ["b"]


@pytest.mark.parametrize("bad", [0, -5, 1.5, "1024", True])
def test_memory_budget_config_validation(tmp_path, bad):
    cfg = _cfg(tmp_path)
    cfg["backends"]["a"]["memory_budget_bytes"] = bad
    with pytest.raises(GatewayConfigError, match="memory_budget_bytes"):
        ProductGateway.from_dict(cfg)
    cfg["backends"]["a"]["memory_budget_bytes"] = None
    assert ProductGateway.from_dict(cfg).backends["a"].memory_budget_bytes is None
