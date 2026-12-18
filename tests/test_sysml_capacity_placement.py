"""#388: the optional per-backend memory budget is in the model and the contract."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
CONTRACT = ROOT / "docs" / "operations" / "product-gateway-contract.md"


def _block(text: str, head: str, end: str = "\n  }\n") -> str:
    start = text.index(head)
    return text[start : text.index(end, start)]


def test_placement_records_the_memory_budget():
    req = (MODELS / "requirements.sysml").read_text(encoding="utf-8")
    r24 = _block(
        req,
        "requirement def MN_REQ_06_24_CapacityAwarePlacement",
        'attribute requirementId : String = "MN-REQ-06.24";',
    )
    for phrase in ("memory_budget_bytes", "max(0, 1 - rss_bytes / budget)", "SHALL NOT refuse"):
        assert phrase in r24
    r23 = _block(
        req,
        "requirement def MN_REQ_06_23_ServeLoadReport",
        'attribute requirementId : String = "MN-REQ-06.23";',
    )
    assert "weighted headroom is LATER" not in r23
    assert "stays a whole-serve count" in r23

    deploy = (MODELS / "deploy.sysml").read_text(encoding="utf-8")
    part = _block(deploy, "part def CapacityPlacement {")
    assert "attribute weighsMemoryBudget : Boolean = true;" in part
    assert "attribute memoryBudgetRefusesPlacement : Boolean = false;" in part

    verify = (MODELS / "verify.sysml").read_text(encoding="utf-8")
    s28 = _block(verify, "verification def MN_VER_06_S28_CapacityPlacement {")
    assert "::test_memory_budget_scales_free_slots" in s28
    assert "placement.weighsMemoryBudget == true" in s28

    contract = CONTRACT.read_text(encoding="utf-8")
    assert "memory_budget_bytes" in contract
