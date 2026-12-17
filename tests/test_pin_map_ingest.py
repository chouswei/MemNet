"""Path-B PinMapIngest engine: SysML (MN-REQ-11.16 / #31)."""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pytest

from memnet.cli import ingest_sysml_cmd, snap_model_cmd
from memnet.config import DEFAULT_INGEST_MAX_EDGES, DEFAULT_INGEST_MAX_NODES
from memnet.exceptions import MemNetError
from memnet.pin_map_composer import PinMapComposer
from memnet.pin_map_ingest import (
    IMPLEMENTED_SYSML,
    PinMapIngest_Sysml,
    get_engine,
    ingest_sysml,
    reject_client_new,
)
from memnet.session import open_session
from memnet_mcp.server import ingest_sysml as mcp_ingest_sysml
from memnet_mcp.server import snap_model as mcp_snap_model

_FIXTURE = """\
package DemoPkg {
  requirement def ReqAlpha {
    doc /* alpha */
    attribute requirementId : String = "MN-REQ-DEMO.1";
  }
  part def PowerRail {
    satisfy ReqAlpha;
  }
}
"""

_CON_FIXTURE = """\
package DemoConn {
  port def PwrOut;
  port def PwrIn;
  part def Src {
    port astOut : PwrOut;
  }
  part def Sink {
    port astIn : PwrIn;
  }
  connection def PwrFlow {
    end port source : PwrOut;
    end port sink : PwrIn;
  }
  part def Box {
    part parseFront : Src;
    part productGate : Sink;
    connection parseThenGate : PwrFlow {
      end port source ::> parseFront.astOut;
      end port sink ::> productGate.astIn;
    }
    connect parseFront.astOut to productGate.astIn;
  }
}
"""


@pytest.fixture
def sysml_schema(tmp_path: Path) -> Path:
    src = Path(__file__).resolve().parents[1] / (
        "parts/common/memnet/memnet/examples/schema.sysml.example.txt"
    )
    dest = tmp_path / "schema.sysml.example.txt"
    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dest


@pytest.fixture
def sysml_file(tmp_path: Path) -> Path:
    p = tmp_path / "demo.sysml"
    p.write_text(_FIXTURE, encoding="utf-8")
    return p


@pytest.fixture
def sysml_con_file(tmp_path: Path) -> Path:
    p = tmp_path / "demo_conn.sysml"
    p.write_text(_CON_FIXTURE, encoding="utf-8")
    return p


def test_engine_flags():
    assert IMPLEMENTED_SYSML is True
    assert PinMapIngest_Sysml().implemented is True


def test_reject_client_new():
    with pytest.raises(MemNetError) as ei:
        reject_client_new(["MERGE (:PRT {id: 'NEW'})"])
    assert ei.value.code == "new_illegal"


def test_get_engine_domains():
    assert isinstance(get_engine("sysml"), PinMapIngest_Sysml)
    for removed in ("codebase", "pcba", "skills"):  # removed in 1.0 (#375)
        with pytest.raises(MemNetError) as ei:
            get_engine(removed)
        assert ei.value.code == "bad_domain"


def test_project_sysml_deterministic_locators(sysml_file: Path):
    result = PinMapIngest_Sysml().project(sysml_file, max_nodes=50)
    assert result.node_count >= 3
    gql = "\n".join(result.gql_lines)
    assert "CREATE (:PKG" in gql or ":PKG" in gql
    assert "CREATE (:REQ" in gql or ":REQ" in gql
    assert "qname:" in gql or "qname: '" in gql
    assert "path:" in gql
    assert "NEW" not in gql
    assert "MERGE (n:" not in gql
    again = PinMapIngest_Sysml().project(sysml_file, max_nodes=50)
    assert again.node_ids == result.node_ids


def test_ingest_sysml_commit_and_pin_map(memnet_temp, sysml_schema: Path, sysml_file: Path):
    ss = open_session(map_file=str(sysml_schema))
    result = ingest_sysml(ss, sysml_file, max_nodes=50)
    assert result.committed is True
    reqs = [
        r for r in ss.store.list_records("REQ") if r.fields.get("requirementId") == "MN-REQ-DEMO.1"
    ]
    assert reqs
    req = reqs[0]
    assert req.fields.get("path") == "demo.sysml"
    assert "qname" in req.fields

    # contains edge package → req
    contains = [
        r
        for r in ss.store._by_hid.values()
        if r.tag == "EDG" and r.fields.get("relation") == "contains"
    ]
    assert contains

    # satisfies PowerRail → ReqAlpha
    sats = [
        r
        for r in ss.store._by_hid.values()
        if r.tag == "EDG" and r.fields.get("relation") == "satisfies"
    ]
    assert sats

    text = PinMapComposer(ss).compose(
        anchor=None,
        kind="REQ",
        locators=[("requirementId", "MN-REQ-DEMO.1")],
        depth=2,
    )[1]
    assert "REQ" in text or "requirementId" in text


def test_ingest_sysml_reingest_does_not_merge_by_id(
    memnet_temp, sysml_schema: Path, sysml_file: Path
):
    ss = open_session(map_file=str(sysml_schema))
    ingest_sysml(ss, sysml_file)
    n1 = len(ss.store._by_hid)
    ingest_sysml(ss, sysml_file)
    n2 = len(ss.store._by_hid)
    assert n2 > n1


def test_ingest_sysml_budget(memnet_temp, sysml_schema: Path, sysml_file: Path):
    ss = open_session(map_file=str(sysml_schema))
    with pytest.raises(MemNetError) as ei:
        ingest_sysml(ss, sysml_file, max_nodes=1)
    assert ei.value.code == "ingest_budget"
    assert "max_nodes=" in str(ei.value)


def test_ingest_sysml_edge_budget(memnet_temp, sysml_schema: Path, sysml_file: Path):
    ss = open_session(map_file=str(sysml_schema))
    with pytest.raises(MemNetError) as ei:
        ingest_sysml(ss, sysml_file, max_edges=1)
    assert ei.value.code == "ingest_budget"
    assert "max_edges=" in str(ei.value)


def _house_sysml(*, parts: int, extra_satisfies: int = 0) -> str:
    lines = ["package House {"]
    for i in range(parts):
        if extra_satisfies and parts > 1 and i >= parts - extra_satisfies:
            lines.append(f"  part def P{i:04d} {{ satisfy P0000; }}")
        else:
            lines.append(f"  part def P{i:04d};")
    lines.append("}")
    return "\n".join(lines)


def test_ingest_defaults_are_one_node_cap_and_one_edge_cap():
    """Pin budget is the node cap. CLI, MCP, and library share both defaults."""
    assert DEFAULT_INGEST_MAX_NODES == 2000
    assert DEFAULT_INGEST_MAX_EDGES == 2000
    for fn in (
        ingest_sysml,
        PinMapIngest_Sysml.project,
        ingest_sysml_cmd,
        snap_model_cmd,
        mcp_ingest_sysml,
        mcp_snap_model,
    ):
        params = inspect.signature(fn).parameters
        assert params["max_nodes"].default == DEFAULT_INGEST_MAX_NODES
        assert params["max_edges"].default == DEFAULT_INGEST_MAX_EDGES


def test_house_sized_projection_fits_default_node_and_edge_caps(tmp_path: Path):
    """InkMirage house scale: 340 nodes and 332 edges must fit the omitted caps."""
    path = tmp_path / "house.sysml"
    path.write_text(_house_sysml(parts=339), encoding="utf-8")
    result = ingest_sysml(None, path, dry_run=True)
    assert result.node_count == 340
    assert result.edge_count >= 332
    assert result.node_count <= DEFAULT_INGEST_MAX_NODES
    assert result.edge_count <= DEFAULT_INGEST_MAX_EDGES


def test_several_times_house_fits_default_caps(tmp_path: Path):
    """Omitted caps must accept several times the 340 / 332 house walk."""
    path = tmp_path / "several_houses.sysml"
    path.write_text(_house_sysml(parts=5 * 340 - 1), encoding="utf-8")
    result = ingest_sysml(None, path, dry_run=True)
    assert result.node_count == 5 * 340
    assert result.edge_count >= 5 * 332
    assert result.node_count <= DEFAULT_INGEST_MAX_NODES
    assert result.edge_count <= DEFAULT_INGEST_MAX_EDGES


def test_default_node_budget_hard_refuses_over_cap(tmp_path: Path):
    path = tmp_path / "over_nodes.sysml"
    path.write_text(_house_sysml(parts=DEFAULT_INGEST_MAX_NODES), encoding="utf-8")
    with pytest.raises(MemNetError) as ei:
        ingest_sysml(None, path, dry_run=True)
    assert ei.value.code == "ingest_budget"
    assert "max_nodes=" in str(ei.value)


def test_default_edge_budget_hard_refuses_over_cap(tmp_path: Path):
    path = tmp_path / "over_edges.sysml"
    path.write_text(
        _house_sysml(parts=DEFAULT_INGEST_MAX_NODES - 1, extra_satisfies=2),
        encoding="utf-8",
    )
    with pytest.raises(MemNetError) as ei:
        ingest_sysml(None, path, dry_run=True)
    assert ei.value.code == "ingest_budget"
    assert "max_edges=" in str(ei.value)


def test_ingest_real_requirements_leaf(memnet_temp, sysml_schema: Path):
    """Bounded slice of in-repo requirements.sysml (MN-REQ-11.16 ground ids)."""
    req_path = Path(__file__).resolve().parents[1] / "sysml-models/models/requirements.sysml"
    if not req_path.is_file():
        pytest.skip("sysml-models not present")
    ss = open_session(map_file=str(sysml_schema))
    result = ingest_sysml(ss, req_path, max_nodes=400, max_files=1)
    assert result.committed
    rows = [
        r for r in ss.store.list_records("REQ") if r.fields.get("requirementId") == "MN-REQ-11.16"
    ]
    assert rows
    row = rows[0]
    assert "requirements.sysml" in row.fields.get("path", "")


def test_project_sysml_connection_def_is_con(sysml_con_file: Path):
    result = PinMapIngest_Sysml().project(sysml_con_file, max_nodes=50)
    gql = "\n".join(result.gql_lines)
    assert "CREATE (:CON" in gql
    assert "kind: 'connectionDef'" in gql
    assert "kind: 'connectionUsage'" in gql
    con_creates = [ln for ln in result.gql_lines if ln.lstrip().startswith("CREATE (:CON")]
    prt_pwr = [ln for ln in result.gql_lines if "PwrFlow" in ln and "CREATE (:PRT" in ln]
    assert con_creates
    assert not prt_pwr
    assert any("parseThenGate" in ln for ln in con_creates)
    again = PinMapIngest_Sysml().project(sysml_con_file, max_nodes=50)
    assert again.node_ids == result.node_ids


def test_ingest_sysml_connection_rels(memnet_temp, sysml_schema: Path, sysml_con_file: Path):
    ss = open_session(map_file=str(sysml_schema))
    result = ingest_sysml(ss, sysml_con_file, max_nodes=50)
    assert result.committed
    cons = [r for r in ss.store.list_records("CON")]
    assert any(r.fields.get("name") == "PwrFlow" for r in cons)
    assert any(r.fields.get("kind") == "connectionDef" for r in cons)
    assert any(r.fields.get("kind") == "connectionUsage" for r in cons)
    rails = [r for r in ss.store.list_records("PRT") if r.fields.get("name") == "PowerRail"]
    assert not rails
    typed = [
        r
        for r in ss.store._by_hid.values()
        if r.tag == "EDG" and r.fields.get("relation") == "typedBy"
    ]
    has_port = [
        r
        for r in ss.store._by_hid.values()
        if r.tag == "EDG" and r.fields.get("relation") == "hasPort"
    ]
    connects = [
        r
        for r in ss.store._by_hid.values()
        if r.tag == "EDG" and r.fields.get("relation") == "connects"
    ]
    contains = [
        r
        for r in ss.store._by_hid.values()
        if r.tag == "EDG" and r.fields.get("relation") == "contains"
    ]
    assert typed
    assert has_port
    assert connects
    assert contains


def test_ingest_connections_sysml_con_count(memnet_temp, sysml_schema: Path):
    """Foam connections.sysml: connection defs are CON, not PRT."""
    path = Path(__file__).resolve().parents[1] / "sysml-models/models/connections.sysml"
    if not path.is_file():
        pytest.skip("sysml-models not present")
    ss = open_session(map_file=str(sysml_schema))
    result = ingest_sysml(ss, path, max_nodes=400, max_files=1)
    assert result.committed
    cons = [r for r in ss.store.list_records("CON") if r.fields.get("kind") == "connectionDef"]
    assert len(cons) >= 27
    prt_as_flow = [
        r for r in ss.store.list_records("PRT") if r.fields.get("sysml_kind") == "connection_def"
    ]
    assert not prt_as_flow


_SYSML_PART = re.compile(
    r"part def PinMapIngest_Sysml \{(?P<body>.*?)\n  \}",
    re.DOTALL,
)
_SYSML_ATTR = re.compile(
    r'attribute (?P<name>nodeKinds|edgeRelations) : String = "(?P<value>[^"]*)";'
)
_CREATE_LABEL = re.compile(r"CREATE \(:([A-Z]+)\b")
_EDGE_REL = re.compile(r"-\[:([A-Za-z]+)\]->")

# Covers every label and relation the keyword/brace walk can emit.
# requirements.sysml alone is PKG/REQ/contains.
_KINDS_FIXTURE = """\
package DemoKinds {
  port def PwrOut;
  port def PwrIn;
  part def Src {
    port astOut : PwrOut;
  }
  part def Sink {
    port astIn : PwrIn;
  }
  requirement def NeedPower {
    attribute requirementId : String = "MN-REQ-DEMO.KINDS";
    satisfy Src;
  }
  connection def PwrFlow {
    end port source : PwrOut;
    end port sink : PwrIn;
  }
  part def Box {
    part parseFront : Src;
    part productGate : Sink;
    connection parseThenGate : PwrFlow {
      end port source ::> parseFront.astOut;
      end port sink ::> productGate.astIn;
    }
    connect parseFront.astOut to productGate.astIn;
  }
}
"""


def _csv_set(value: str) -> set[str]:
    parts = [p.strip() for p in value.split(",")]
    assert parts and all(parts)
    return set(parts)


def _emitted_labels_rels(gql_lines: list[str]) -> tuple[set[str], set[str]]:
    labels: set[str] = set()
    rels: set[str] = set()
    for line in gql_lines:
        labels.update(_CREATE_LABEL.findall(line))
        rels.update(_EDGE_REL.findall(line))
    return labels, rels


def test_sysml_model_kinds_match_ingest_emit(tmp_path: Path):
    """PinMapIngest_Sysml nodeKinds/edgeRelations match what ingest emits."""
    root = Path(__file__).resolve().parents[1]
    deploy = (root / "sysml-models/models/deploy.sysml").read_text(encoding="utf-8")
    part = _SYSML_PART.search(deploy)
    assert part is not None
    attrs = {m.group("name"): m.group("value") for m in _SYSML_ATTR.finditer(part.group("body"))}
    assert "nodeKinds" in attrs
    assert "edgeRelations" in attrs
    body = part.group("body")
    assert "defaultMaxNodes : Integer = 2000" in body
    assert "defaultMaxEdges : Integer = 2000" in body

    fixture = tmp_path / "kinds.sysml"
    fixture.write_text(_KINDS_FIXTURE, encoding="utf-8")
    projected = ingest_sysml(None, fixture, max_nodes=80, dry_run=True)
    labels, rels = _emitted_labels_rels(projected.gql_lines)

    req_path = root / "sysml-models/models/requirements.sysml"
    req = ingest_sysml(None, req_path, max_nodes=2000, max_files=1, dry_run=True)
    req_labels, req_rels = _emitted_labels_rels(req.gql_lines)
    assert req.node_count >= 200

    assert _csv_set(attrs["nodeKinds"]) == labels | req_labels
    assert _csv_set(attrs["edgeRelations"]) == rels | req_rels
