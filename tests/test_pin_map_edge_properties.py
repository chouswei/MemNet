"""pin_map shows an edge's stored properties as one note (MN-REQ-08.10, MN-VER-08-S01, #475)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from memnet.in_process_engine import run_argv
from memnet.mutate_gate import MutateGate
from memnet.session import open_session
from memnet.snapshot import load_snapshot, write_snapshot

MAP = [
    "SCHEMA PART ; fields=id part_id name",
]
EDGE_RE = re.compile(r"-\[:equivalent( \{[^\n]*?\})?\]->")
FORBIDDEN_PORTS = {18770, 18766, 18795, 18765, *range(28766, 28773)}


def _apply(ss, *stmts):
    # MutateGate raises MemNetError on refusal; also fail loudly on any non-ok result
    res = MutateGate(ss).apply(list(stmts), mode="mutate", allow_new_relation=True)
    for attr in ("refused", "error", "errors"):
        assert not getattr(res, attr, None), (attr, res)
    return res


@pytest.fixture
def ss(memnet_temp):
    s = open_session(map_lines=list(MAP))
    _apply(
        s,
        "CREATE (:PART {id: 'A', part_id: 'LM555', name: 'timer'})",
        "CREATE (:PROXY {id: 'P1', target_session: 'sess_t', target: 'x'})",
        "CREATE (:PART {id: 'B', part_id: 'NE555', name: 'timer2'})",
    )
    return s


def _pm(ss, cue: str) -> str:
    r = run_argv(["query", "pin-map", "--cue", cue, "--session", ss.session_id])
    assert r["exit_code"] == 0, r
    return r["stdout"]


def _edge_line(text: str, rel: str = "equivalent") -> str:
    (line,) = [ln for ln in text.splitlines() if f"-[:{rel}" in ln]
    return line


def _create(ss, props: str, a="A", b="P1", rel="equivalent") -> None:
    p = f" {{{props}}}" if props else ""
    n = len(list(ss.store.list_records("EDG")))
    _apply(ss, f"MATCH (a {{id: '{a}'}}), (b {{id: '{b}'}}) CREATE (a)-[:{rel}{p}]->(b)")
    assert len(list(ss.store.list_records("EDG"))) == n + 1, "edge was not created"


def _attrs(ss) -> str:
    (e,) = list(ss.store.list_records("EDG"))
    return e.fields.get("attrs", "")


def test_separate_properties_show_as_note_on_node_and_proxy(ss):
    _create(ss, "citation: 'sha256:9f2c', state: 'checked'")
    want = "-[:equivalent {note: 'citation=sha256:9f2c;state=checked'}]->"
    assert want in _edge_line(_pm(ss, "A"))
    assert want in _edge_line(_pm(ss, "P1"))  # proxy end shows the same line


def test_note_property_shows_the_same(ss):
    _create(ss, "note: 'citation=sha256:9f2c;state=checked'")
    assert (
        "-[:equivalent {note: 'citation=sha256:9f2c;state=checked'}]->"
        in _edge_line(_pm(ss, "A"))
    )


def test_bare_note(ss):
    _create(ss, "note: 'looks fine'")
    assert "{note: 'looks fine'}" in _edge_line(_pm(ss, "A"))


def test_empty_attrs_line_unchanged(ss):
    _create(ss, "")
    line = _edge_line(_pm(ss, "A"))
    assert "-[:equivalent]->" in line and "note" not in line


def test_no_edge_id_shown(ss):
    _create(ss, "state: 'checked'")
    (e,) = list(ss.store.list_records("EDG"))
    line = _edge_line(_pm(ss, "A"))
    inner = line.split("-[", 1)[1].split("]->", 1)[0]
    assert inner == ":equivalent {note: 'state=checked'}"
    for handle in (e.fields.get("id"), getattr(e, "id", None)):
        if handle:
            assert str(handle) not in inner


def test_ports_and_carries_beside_note(ss):
    _create(
        ss,
        "fromPort: 'OUT', toPort: 'IN', carries: 'clk', state: 'checked'",
        "A",
        "B",
        rel="bind",
    )
    text = _pm(ss, "A")
    inner = _edge_line(text, "bind").split("-[:bind ")[1].split("]->")[0]
    assert "fromPort: 'OUT'" in inner and "toPort: 'IN'" in inner and "carries: 'clk'" in inner
    assert inner.endswith("note: 'state=checked'}")
    assert _attrs(ss) == "state=checked"


def test_set_reflected_on_next_pin_map(ss):
    _create(ss, "citation: 'sha256:9f2c', state: 'checked'")
    _apply(
        ss,
        "MATCH ()-[r:equivalent]->() WHERE r.state = 'checked' SET r.state = 'disputed'",
    )
    assert "state=disputed" in _edge_line(_pm(ss, "A"))
    assert "state=checked" not in _edge_line(_pm(ss, "A"))


@pytest.mark.parametrize(
    "props, stored",
    [
        ("citation: 'sha256:9f2c', state: 'checked'", "citation=sha256:9f2c;state=checked"),
        ("note: 'plain words'", "plain words"),
        ("note: 'it\\'s a \\\\ back\\nslash'", "it's a \\ back\nslash"),
        ("note: '42'", "42"),
    ],
)
def test_shown_line_round_trips_through_mutate(ss, props, stored):
    _create(ss, props)
    assert _attrs(ss) == stored
    line = _edge_line(_pm(ss, "A"))
    # new session: feed the shown line back as a CREATE between the same ends
    s2 = open_session(map_lines=list(MAP))
    _apply(
        s2,
        "CREATE (:PART {id: 'A', part_id: 'LM555', name: 'timer'})",
        "CREATE (:PROXY {id: 'P1', target_session: 'sess_t', target: 'x'})",
    )
    rel = EDGE_RE.search(line).group(0)
    _apply(s2, f"MATCH (a {{id: 'A'}}), (b {{id: 'P1'}}) CREATE (a){rel}(b)")
    assert _attrs(s2) == stored
    assert _edge_line(_pm(s2, "A")) == line


def test_survives_session_save_and_load(ss, tmp_path):
    _create(ss, "citation: 'sha256:9f2c', state: 'checked'")
    before = _edge_line(_pm(ss, "A"))
    path = tmp_path / "s.snap"
    write_snapshot(ss, str(path))
    loaded = load_snapshot(str(path))
    assert _edge_line(_pm(loaded, "A")) == before
    assert "note: 'citation=sha256:9f2c;state=checked'" in before


def _safe_port(avoid: frozenset = frozenset()) -> int:
    from test_product_gateway import _free_port

    for _ in range(50):
        port = _free_port()
        if port and port not in FORBIDDEN_PORTS and port not in avoid:
            return port
    raise AssertionError("no safe free port")


def test_same_line_through_product_gateway(tmp_path):
    import json

    from memnet_mcp.product_gateway import ProductGateway
    from test_product_gateway import ENDLEAF, _config, _post, _sid, _start_serve, _stop

    serve_port = _safe_port()
    gw_port = _safe_port(frozenset({serve_port}))
    serve = None
    gw = None
    try:
        serve = _start_serve(serve_port, tmp_path / "serve.log")
        cfg = tmp_path / "gw.json"
        _config(cfg, tmp_path / "owners.json", serve_port, serve_port)
        data = json.loads(cfg.read_text(encoding="utf-8"))
        data["port"] = gw_port  # port 0 falls back to the forbidden default 18770
        cfg.write_text(json.dumps(data), encoding="utf-8")
        gw = ProductGateway.load(str(cfg))
        gw.start()
        assert gw.bound_port == gw_port
        assert gw.bound_port not in FORBIDDEN_PORTS
        url = f"http://127.0.0.1:{gw.bound_port}/gateway"
        mapf = Path(tmp_path / "map.txt")
        mapf.write_text("\n".join(MAP) + "\n", encoding="utf-8")
        _s, opened = _post(
            url,
            ENDLEAF,
            {
                "args": ["session", "open", "--map-file", str(mapf)],
                "house": "syson",
                "namespace": "endleaf",
            },
        )
        sid = _sid(opened)

        def call(args, stdin=None):
            payload = {"args": args, "session": sid, "namespace": "endleaf"}
            if stdin:
                payload["stdin"] = stdin
            return _post(url, ENDLEAF, payload)[1]

        for stmt in (
            "CREATE (:PART {id: 'A', part_id: 'LM555', name: 'timer'})",
            "CREATE (:PROXY {id: 'P1', target_session: 'sess_t', target: 'x'})",
            "MATCH (a {id: 'A'}), (b {id: 'P1'}) CREATE (a)-[:equivalent "
            "{citation: 'sha256:9f2c', state: 'checked'}]->(b)",
        ):
            r = call(
                ["mutate", "--stdin", "--allow-new-relation", "--session", sid],
                stdin=stmt + "\n",
            )
            assert r["exit_code"] == 0, r
        r = call(["query", "pin-map", "--cue", "A", "--session", sid])
        assert r["exit_code"] == 0, r
        assert (
            "-[:equivalent {note: 'citation=sha256:9f2c;state=checked'}]->"
            in _edge_line(r["stdout"])
        )
    finally:
        if gw is not None:
            gw.stop()
        _stop(serve)
