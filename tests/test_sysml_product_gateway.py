"""Honesty-c: product gateway on memnet-mcp (MN-REQ-06.12; parent stays inventOnly)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
DEPLOY = MODELS / "deploy.sysml"
REQUIREMENTS = MODELS / "requirements.sysml"
VERIFY = MODELS / "verify.sysml"
IMPL = MODELS / "implementation.sysml"
NEST = ROOT / "docs" / "case-studies" / "product-nest-one-page.md"
CONTRACT = ROOT / "docs" / "operations" / "product-gateway-contract.md"
CODE = ROOT / "parts" / "memnet-mcp" / "software" / "memnet_mcp" / "product_gateway.py"
PROJECT = ROOT / "project.toml"


def test_gateway_part_and_parent_still_invent():
    text = DEPLOY.read_text(encoding="utf-8")
    assert "part def MemNetProductGateway" in text
    assert "part productGateway : MemNetProductGateway" in text
    assert "attribute implemented : Boolean = true" in text
    assert "attribute reusesTipBearer : Boolean = false" in text
    assert "attribute inventOnly : Boolean = true" in text
    assert "attribute implemented : Boolean = false" in text
    assert "attribute codeApproved : Boolean = false" in text
    assert "attribute singleBackendUnchanged : Boolean = true" in text
    assert "attribute publicBindDefault : Boolean = false" in text
    assert "MN_REQ_06_12_ProductGateway" in text


def test_requirement_verify_and_allocate():
    req = REQUIREMENTS.read_text(encoding="utf-8")
    assert "MN-REQ-06.12" in req
    assert "requirement def MN_REQ_06_12_ProductGateway" in req
    assert "productGatewayReq" in req
    ver = VERIFY.read_text(encoding="utf-8")
    assert "verification def MN_VER_06_S10_ProductGateway" in ver
    assert 'attribute verificationId : String = "MN-VER-06-S10"' in ver
    assert "verify productGatewayReq" in ver
    assert "gateway.implemented == true" in ver
    assert "gateway.reusesTipBearer == false" in ver
    assert "gateway.singleBackendUnchanged == true" in ver
    impl = IMPL.read_text(encoding="utf-8")
    assert "part def ProductGatewayMod" in impl
    assert "product_gateway.py" in impl
    assert "memnet_mcp.product_gateway" in impl
    assert "allocation productGatewayToMod" in impl
    assert CODE.is_file()


def test_contract_is_not_draft_and_no_semver_bump():
    contract = CONTRACT.read_text(encoding="utf-8")
    assert "MN-REQ-06.12" in contract
    assert "implemented and deployed" in contract
    lowered = contract.lower()
    assert "draft" not in lowered
    assert "100.118.79.40" in contract
    assert "18795" in contract
    nest = NEST.read_text(encoding="utf-8")
    assert "inventOnly" in nest
    assert "MemNetLanMcpFront" in nest
    assert "worthBuildingVisible=true" in nest
    assert "MemNetProductGateway" in nest
    project = PROJECT.read_text(encoding="utf-8")
    assert 'version = "0.23.1"' in project
    assert "0.19.28" not in project


LAN_FRONT = ROOT / "docs" / "operations" / "memnet-lan-mcp-front.md"


def _part_block(text: str, name: str) -> str:
    start = text.index(f"part def {name} {{")
    end = text.index("\n  }\n", start)
    return text[start:end]


def test_serve_status_through_desk_on_gateway_part():
    """#390 changed the code path: the gateway part says serve_status goes through the desk."""
    block = _part_block(DEPLOY.read_text(encoding="utf-8"), "MemNetProductGateway")
    assert "attribute serveStatusBypassesGateway : Boolean = false;" in block
    assert "bypasses the gateway via MEMNET_SERVE_HOST" not in block
    verify = VERIFY.read_text(encoding="utf-8").replace("verification def", "part def")
    s26 = _part_block(verify, "MN_VER_06_S26_OneFrontDesk")
    assert "desk.serveStatusBypassesGateway == false" in s26


def test_ops_docs_agree_gateway_is_deployed_beside_lan_front():
    front = LAN_FRONT.read_text(encoding="utf-8")
    assert "Shipped in the package, not deployed" not in front
    assert "has been deployed since as the front desk" in front
    contract = CONTRACT.read_text(encoding="utf-8")
    assert "nested on `MemNetLanMcpFront`" not in contract
    assert "not nested under it" in contract


def test_model_leaves_383_open_until_the_drop_in_is_changed():
    """#395: #390 changed the code path; #383 stays open for the live drop-in."""
    deploy = DEPLOY.read_text(encoding="utf-8")
    assert "#383 fixed" not in deploy and "#383, fixed" not in deploy
    assert "#383 stays open" in deploy


def test_s26_doc_matches_its_constraint():
    """#396: the S26 doc and constraints agree that plain MCP through the gateway is retired."""
    verify = VERIFY.read_text(encoding="utf-8").replace("verification def", "part def")
    s26 = _part_block(verify, "MN_VER_06_S26_OneFrontDesk")
    assert "NOT YET IMPLEMENTED" not in s26
    doc = " ".join(s26.split("*/", 1)[0].split())
    assert "plain MCP through the gateway is retired (2026-12-30)" in doc
    assert (
        "plainMcpIsProduct and plainMcpRoutedThroughDesk are false (specified, not implemented)"
    ) in doc
    assert "(5) plain-mcp HTTP auth is retired (2026-12-30)" in doc
    assert "desk.plainMcpRoutedThroughDesk == false" in s26
    assert "desk.plainMcpRoutedThroughDesk == true" not in s26
    assert "desk.plainMcpIsProduct == false" in s26
    assert (
        "Plain MCP and MEMNET_MCP_HTTP_TOKEN retired 2026-12-30; specified, not implemented." in s26
    )
    assert "desk.plainMcpHttpAuthIsProduct == false" in s26
    assert "desk.gatewayClientTransportImplemented == true" in s26
    assert "Plain MCP through the desk is NOT YET IMPLEMENTED" not in VERIFY.read_text(
        encoding="utf-8"
    )


def test_one_front_desk_records_the_hop_rules():
    """#397: the #394 hop behaviour is in MN-REQ-06.22 and cited by S26."""
    req = (DEPLOY.parent / "requirements.sysml").read_text(encoding="utf-8")
    start = req.index("requirement def MN_REQ_06_22_OneFrontDesk")
    block = req[start : req.index('attribute requirementId : String = "MN-REQ-06.22";', start)]
    for phrase in ("TCP_NODELAY", "one HTTP connection", "sent again only if its send failed"):
        assert phrase in block
    verify = VERIFY.read_text(encoding="utf-8").replace("verification def", "part def")
    s26 = _part_block(verify, "MN_VER_06_S26_OneFrontDesk")
    assert "tests/test_gateway_hop_latency.py::" in s26


def test_ops_docs_never_suggest_a_gateway_per_product_host():
    """#399: every product calls the one shared front desk (MN-REQ-06.22)."""
    desk = (CONTRACT.parent / "one-front-desk.md").read_text(encoding="utf-8")
    contract = CONTRACT.read_text(encoding="utf-8")
    for text in (desk, contract):
        for phrase in ("host of the products that call it", "same host as the products"):
            assert phrase not in text
        assert "do not run a gateway on each product's host" in text
    assert "round trip" in desk and "round trip" in contract


def test_one_front_desk_records_the_proxy_follow_ups():
    """#407: unusable proxy fails closed, ALL_PROXY unread, old proxy connection closed."""
    req = (DEPLOY.parent / "requirements.sysml").read_text(encoding="utf-8")
    start = req.index("requirement def MN_REQ_06_22_OneFrontDesk")
    block = req[start : req.index('attribute requirementId : String = "MN-REQ-06.22";', start)]
    for phrase in (
        "SHALL NOT fall back to a",
        "ALL_PROXY is not read",
        "closes the one kept under",
    ):
        assert phrase in block
    gw = _part_block(DEPLOY.read_text(encoding="utf-8"), "MemNetProductGateway")
    for attr in (
        "gatewayClientUnusableProxyFailsClosed : Boolean = true;",
        "gatewayClientReadsAllProxy : Boolean = false;",
        "gatewayClientClosesOldProxyConn : Boolean = true;",
    ):
        assert f"attribute {attr}" in gw
    verify = VERIFY.read_text(encoding="utf-8").replace("verification def", "part def")
    s26 = _part_block(verify, "MN_VER_06_S26_OneFrontDesk")
    assert "desk.gatewayClientUnusableProxyFailsClosed == true" in s26
    assert "::test_unsupported_proxy_scheme_fails_closed" in s26


def test_one_front_desk_records_every_backend_status():
    """#391: serve_status on the gateway lists each backend; no longer LATER."""
    req = (DEPLOY.parent / "requirements.sysml").read_text(encoding="utf-8")
    start = req.index("requirement def MN_REQ_06_22_OneFrontDesk")
    block = req[start : req.index('attribute requirementId : String = "MN-REQ-06.22";', start)]
    assert "per-backend status is" not in block
    assert "SHALL ask every backend of the product" in block
    assert "never" in block and "left out" in block
    gw = _part_block(DEPLOY.read_text(encoding="utf-8"), "MemNetProductGateway")
    assert "attribute probeEachBackend : Boolean = true;" in gw
    assert "attribute serveStatusListsEachBackend : Boolean = true;" in gw
    verify = VERIFY.read_text(encoding="utf-8").replace("verification def", "part def")
    s26 = _part_block(verify, "MN_VER_06_S26_OneFrontDesk")
    assert "desk.serveStatusListsEachBackend == true" in s26
    assert "tests/test_gateway_each_backend.py::" in s26
