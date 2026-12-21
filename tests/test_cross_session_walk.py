"""Cross-session walk (#442, MN-REQ-15.1): pin_map --cross-hops follows PROXY and locators."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path

import pytest

from memnet import __version__, cross_session
from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.registry import get_entry
from memnet.session import open_session

_MAP = [
    "SCHEMA PART ; fields=id name",
    "SCHEMA CAT ; fields=id name session qname requirementId",
]


def _apply(ss, *stmts):
    return MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)


def _link(ss, a: str, rel: str, b: str) -> None:
    _apply(ss, f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:{rel}]->(b)")


def _proxy(ss, pid: str, target_ss, target: str) -> None:
    sid = target_ss if isinstance(target_ss, str) else target_ss.session_id
    _apply(ss, f"CREATE (:PROXY {{id: '{pid}', target_session: '{sid}', target: '{target}'}})")


def _pin(ss, *args: str) -> dict:
    return run_argv(["query", "pin-map", *args, "--session", ss.session_id])


def _ok(r: dict) -> dict:
    assert r["exit_code"] == 0, r
    return r


def _code(r: dict) -> str:
    assert r["exit_code"] != 0, r
    m = re.search(r"@ERR: (\w+)\|", r["stderr"])
    assert m, r
    return m.group(1)


def _frontier(stdout: str) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    for line in stdout.splitlines():
        got = cross_session.parse_frontier(line)
        if got is not None:
            link, reason = got
            out[(link.kind, link.target)] = reason
    return out


def _stat(stdout: str) -> dict[str, int]:
    last = stdout.splitlines()[-1]
    got = cross_session.parse_stat(last)
    assert got is not None, stdout
    return got


@pytest.fixture
def three(memnet_temp):
    """A: a1 -> PROXY(B/b1), a1 -> locator (C, qname Pkg::C1), a1 -> bare session C.

    B: b1 -> PROXY(C/c2). C: c1 (qname Pkg::C1), c2.
    """
    a = open_session(map_lines=list(_MAP))
    b = open_session(map_lines=list(_MAP))
    c = open_session(map_lines=list(_MAP))
    _apply(c, "CREATE (:CAT {id: 'c1', name: 'in c by qname', qname: 'Pkg::C1'})")
    _apply(c, "CREATE (:PART {id: 'c2', name: 'in c by proxy'})")
    _apply(b, "CREATE (:PART {id: 'b1', name: 'in b'})")
    _proxy(b, "P2", c, "c2")
    _link(b, "b1", "dependsOn", "P2")
    _apply(a, "CREATE (:PART {id: 'a1', name: 'home'})")
    _proxy(a, "P1", b, "b1")
    _link(a, "a1", "dependsOn", "P1")
    _apply(
        a,
        f"CREATE (:CAT {{id: 'L1', name: 'loc', session: '{c.session_id}', qname: 'Pkg::C1'}})",
    )
    _apply(a, f"CREATE (:CAT {{id: 'L2', name: 'whole', session: '{c.session_id}'}})")
    _link(a, "a1", "satisfies", "L1")
    _link(a, "a1", "inPackage", "L2")
    return a, b, c


def test_without_the_flag_the_reply_is_unchanged(three):
    a, _b, _c = three
    plain = _ok(_pin(a, "--cue", "a1"))["stdout"]
    assert "CrossSession" not in plain and "@FRONTIER" not in plain
    crossed = _ok(_pin(a, "--cue", "a1", "--cross-hops", "1"))["stdout"]
    assert crossed.startswith(plain)


def test_one_hop_follows_proxy_and_qname_locator(three):
    a, b, c = three
    out = _ok(_pin(a, "--cue", "a1", "--cross-hops", "1"))["stdout"]
    assert f"## CrossSession hop=1 kind=proxy session={b.session_id} target=b1" in out
    assert f"## CrossSession hop=1 kind=qname session={c.session_id} target=Pkg::C1" in out
    assert "name: 'in b'" in out and "name: 'in c by qname'" in out
    assert "in c by proxy" not in out
    front = _frontier(out)
    assert front[("session", "")] == "no_target"
    assert front[("proxy", "c2")] == "hop_bound"
    stat = _stat(out)
    assert stat["followed"] == 2 and stat["hops"] == 1 and stat["frontier"] == 2


def test_two_hops_and_zero_hops(three):
    a, _b, c = three
    out = _ok(_pin(a, "--cue", "a1", "--cross-hops", "2"))["stdout"]
    assert f"## CrossSession hop=2 kind=proxy session={c.session_id} target=c2" in out
    assert "in c by proxy" in out
    assert _stat(out)["followed"] == 3
    zero = _ok(_pin(a, "--cue", "a1", "--cross-hops", "0"))["stdout"]
    assert "## CrossSession" not in zero
    front = _frontier(zero)
    assert front[("proxy", "b1")] == "hop_bound"
    assert front[("qname", "Pkg::C1")] == "hop_bound"
    assert _stat(zero)["followed"] == 0


def test_unreachable_dangling_and_conflict(three):
    a, b, c = three
    _proxy(a, "P_GONE", b, "nobody")
    _proxy(a, "P_FAR", "mn_not_here", "x1")
    _apply(c, "CREATE (:CAT {id: 'c3', name: 'twin', qname: 'Pkg::Twin'})")
    _apply(c, "CREATE (:CAT {id: 'c4', name: 'twin', qname: 'Pkg::Twin'})")
    _apply(
        a,
        f"CREATE (:CAT {{id: 'L3', name: 'twin', session: '{c.session_id}', qname: 'Pkg::Twin'}})",
    )
    for pid in ("P_GONE", "P_FAR", "L3"):
        _link(a, "a1", "dependsOn", pid)
    front = _frontier(_ok(_pin(a, "--cue", "a1", "--cross-hops", "1"))["stdout"])
    assert front[("proxy", "nobody")] == "dangling"
    assert front[("proxy", "x1")] == "not_reachable"
    assert front[("qname", "Pkg::Twin")] == "cue_conflict"


def test_acl_protected_target_is_not_reachable_and_not_touched(three):
    a, b, _c = three
    a.grant_caller("alice")
    b.grant_caller("bob")
    entry = get_entry(b.session_id)
    expires, touch = entry.meta.expires_at, entry.touch_seq
    out = _ok(_pin(a, "--cue", "a1", "--cross-hops", "1", "--caller", "alice"))["stdout"]
    assert _frontier(out)[("proxy", "b1")] == "not_reachable"
    assert "in b" not in out
    entry = get_entry(b.session_id)
    assert entry.meta.expires_at == expires and entry.touch_seq == touch


def test_the_whole_reply_stays_within_max_rows(three):
    a, _b, _c = three
    out = _ok(_pin(a, "--cue", "a1", "--cross-hops", "2", "--max-rows", "7"))["stdout"]
    stat = _stat(out)
    assert stat["rows"] <= 7
    assert "rows" in _frontier(out).values()


def test_follow_cap(three, monkeypatch):
    a, _b, _c = three
    monkeypatch.setattr(cross_session, "CROSS_FOLLOW_MAX", 1)
    out = _ok(_pin(a, "--cue", "a1", "--cross-hops", "2"))["stdout"]
    assert _stat(out)["followed"] == 1
    assert "fanout" in _frontier(out).values()


def test_refusals(three):
    a, _b, _c = three
    assert _code(_pin(a, "--cue", "a1", "--cross-hops", "4")) == "limit_out_of_range"
    assert _code(_pin(a, "--cue", "a1", "--cross-hops", "1", "--paged")) == "bad_cursor"
    assert _code(_pin(a, "--cue", "a1", "--cross-hops", "1", "--to", "L1")) == "cross_session_mode"
    assert _code(_pin(a, "--cue", "a1", "--cross-seed", "proxy=b1")) == "cross_session_mode"
    assert _code(_pin(a, "--cross-seed", "name=x")) == "bad_locator"


def test_cross_seed_hop_read(three):
    a, b, c = three
    got = _ok(_pin(c, "--cross-seed", "qname=Pkg::C1", "--cross-hops", "0"))["stdout"]
    assert got.splitlines()[0] == "@STAT: cross_seed|ok"
    assert "in c by qname" in got and got.splitlines()[-1].startswith("@STAT: cross_session|")
    miss = _ok(_pin(c, "--cross-seed", "qname=Pkg::None"))["stdout"]
    assert miss.strip() == "@STAT: cross_seed|dangling"
    hop = _ok(_pin(b, "--cross-seed", "proxy=b1", "--cross-hops", "0"))["stdout"]
    assert _frontier(hop)[("proxy", "c2")] == "hop_bound"
    del a


def test_mcp_cross_hops(three):
    from memnet_mcp.server import pin_map

    a, b, _c = three
    got = json.loads(asyncio.run(pin_map(session=a.session_id, cue="a1", cross_hops=1)))
    assert f"kind=proxy session={b.session_id}" in got["stdout"]


_ENDLEAF = "endleaf-secret"


def _gateway_config(state: Path) -> dict:
    def product(backends: list[str], secret: str) -> dict:
        digest = hashlib.sha256(secret.encode()).hexdigest()
        return {
            "backends": backends,
            "houses": {},
            "pinned_version": __version__,
            "credentials": [{"id": f"{secret}-1", "sha256": digest, "revoked": False}],
        }

    return {
        "bind": "127.0.0.1",
        "port": 0,
        "path": "/gateway",
        "state_path": str(state),
        "version_cache_s": 0,
        "backends": {
            "a": {"host": "127.0.0.1", "port": 1},
            "b": {"host": "127.0.0.1", "port": 2},
        },
        "products": {
            "endleaf": product(["a", "b"], _ENDLEAF),
            "atelier": product(["b"], "atelier-secret"),
        },
    }


def test_gateway_walks_by_owners_map_only(three, monkeypatch, tmp_path: Path):
    """The source serve is asked with --cross-hops 0; the gateway hops, own product only."""
    from memnet_mcp.product_gateway import ProductGateway

    a, b, c = three
    other = open_session(map_lines=list(_MAP))
    _apply(other, "CREATE (:PART {id: 'o1', name: 'atelier secret'})")
    _proxy(a, "P_O", other, "o1")
    _link(a, "a1", "dependsOn", "P_O")
    calls: list[tuple[int, list[str]]] = []

    def fake_send(args, stdin=None, host=None, port=None, timeout=None, retry_s=None, **_kw):
        calls.append((port, list(args)))
        if args == ["version"]:
            return {"exit_code": 0, "stdout": f"@VER: memnet|{__version__}\n", "stderr": ""}
        return run_argv(list(args), stdin=stdin)

    monkeypatch.setattr("memnet_mcp.product_gateway.send_command", fake_send)
    cfg = tmp_path / "gw.json"
    cfg.write_text(json.dumps(_gateway_config(tmp_path / "owners.json")), encoding="utf-8")
    gw = ProductGateway.load(str(cfg))
    gw._remember(a.session_id, "endleaf", "a")
    gw._remember(b.session_id, "endleaf", "b")
    gw._remember(c.session_id, "endleaf", "a")
    gw._remember(other.session_id, "atelier", "b")
    args = ["query", "pin-map", "--cue", "a1", "--cross-hops", "2", "--session", a.session_id]
    result = gw.handle(
        method="POST",
        path="/gateway",
        authorization=f"Bearer {_ENDLEAF}",
        body=json.dumps({"args": args}).encode(),
    )
    assert result.exit_code == 0, result
    out = result.stdout
    sent = [(port, argv) for port, argv in calls if argv != ["version"]]
    first_port, first = sent[0]
    assert first_port == 1 and first[first.index("--cross-hops") + 1] == "0"
    assert all(argv[argv.index("--cross-hops") + 1] == "0" for _p, argv in sent)
    hops = {(port, argv[argv.index("--session") + 1]) for port, argv in sent[1:]}
    assert (2, b.session_id) in hops and (1, c.session_id) in hops
    assert all(sid != other.session_id for _port, sid in hops), "another product is never read"
    assert f"## CrossSession hop=1 kind=proxy session={b.session_id} target=b1" in out
    assert f"## CrossSession hop=2 kind=proxy session={c.session_id} target=c2" in out
    assert "atelier secret" not in out
    assert _frontier(out)[("proxy", "o1")] == "not_reachable"
    assert _stat(out)["followed"] == 3
