"""SysML pins: MN-REQ-06.21 per-verb usage counters (VerbUsageTally, MN-VER-06-S23)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
REQUIREMENTS = MODELS / "requirements.sysml"
DEPLOY = MODELS / "deploy.sysml"
VERIFY = MODELS / "verify.sysml"
CONNECTIONS = MODELS / "connections.sysml"
IMPLEMENTATION = MODELS / "implementation.sysml"
TEACH = ROOT / "docs" / "operations" / "admin-usage-report.md"
REQ_LOG = ROOT / "docs" / "operations" / "request-log.md"
BUCKETS = "le_1|le_5|le_10|le_25|le_50|le_100|le_250|le_500|le_1000|le_2500|le_5000|gt_5000"


def _block(text: str, head: str) -> str:
    """The def's text up to its requirementId / satisfy / closing line, whitespace folded."""
    rest = text.split(head, 1)[1]
    indent = text.split(head, 1)[0].rsplit("\n", 1)[1]
    return " ".join(rest.split(f"\n{indent}}}\n", 1)[0].split())


def test_requirement_06_21_and_06_11_amend():
    req = REQUIREMENTS.read_text(encoding="utf-8")
    body = _block(req, "requirement def MN_REQ_06_21_PerVerbUsageCounters {")
    assert 'attribute requirementId : String = "MN-REQ-06.21"' in body
    for phrase in (
        "in-process MCP",
        "request_log.finish",
        "run_argv",
        "MEMNET_MCP_TRANSPORT=tcp",
        "SHALL NOT count as zero",
        "gt_5000",
        "session verb-usage",
        "max(writes, reads)",
        "mn_ ids",
        "No per-session breakdown",
        "MN-VER-06-S23",
    ):
        assert phrase in body, phrase
    amend = _block(req, "requirement def MN_REQ_06_11_AdminServeUsageReport {")
    assert "Verbs block (MN-REQ-06.21)" in amend
    assert "counts only" in amend


def test_verb_usage_tally_part():
    text = DEPLOY.read_text(encoding="utf-8")
    body = _block(text, "part def VerbUsageTally {")
    for attr in (
        "attribute implemented : Boolean = true",
        "attribute processLifetime : Boolean = true",
        "attribute alwaysOn : Boolean = true",
        "attribute noSessionIds : Boolean = true",
        "attribute perSessionBreakdown : Boolean = false",
        "attribute inProcessMcpCounted : Boolean = true",
        "attribute tcpCountedOnServe : Boolean = true",
        "attribute tcpCountedOnMcpClient : Boolean = false",
        "attribute serveStatusExposesAggregates : Boolean = true",
        "attribute adminReportExposesAggregates : Boolean = true",
        "attribute serveStatusNeedsAdminToken : Boolean = false",
        f'attribute histogramBuckets : String = "{BUCKETS}"',
        "attribute histogramRawSamples : Boolean = false",
    ):
        assert attr in body, attr
    assert "satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_21_" in body
    assert "part verbUsage : VerbUsageTally;" in _block(text, "part def TcpServeBridge {")
    assert "part verbUsage : VerbUsageTally;" in _block(text, "part def InProcessEngine {")


def test_verify_connections_and_module():
    ver = VERIFY.read_text(encoding="utf-8")
    body = _block(ver, "verification def MN_VER_06_S23_PerVerbUsageCounters {")
    assert 'attribute verificationId : String = "MN-VER-06-S23"' in body
    assert "tests/test_verb_usage.py::test_in_process_verbs_counted" in body
    assert "::test_tcp_serve_counts_once_on_serve" in body
    assert "::test_in_process_mcp_counts_same_tally" in body
    assert "tests/test_request_log.py::test_nodes_touched_counts_write_and_read" in body
    assert "MN_REQ_06_21_PerVerbUsageCounters" in body
    assert "verification perVerbUsageCountersVerify" in ver
    conn = CONNECTIONS.read_text(encoding="utf-8")
    assert "item def VerbUsageSnapshot" in conn
    impl = IMPLEMENTATION.read_text(encoding="utf-8")
    mod = _block(impl, "part def VerbUsageMod {")
    assert 'attribute pyName : String = "memnet.verb_usage"' in mod
    assert "attribute implemented : Boolean = true" in mod
    assert "allocation verbUsageToMod" in impl
    assert "part verbUsageMod : VerbUsageMod;" in impl


def test_docs():
    teach = TEACH.read_text(encoding="utf-8")
    assert "MN-REQ-06.21" in teach and "verbs" in teach and "gt_5000" in teach
    log = REQ_LOG.read_text(encoding="utf-8")
    assert "Currently always `null`" not in log
    assert "MN-REQ-06.21" in log
