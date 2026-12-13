"""Honesty: the model and outputs say NeighbourhoodReserve (RSV) is shipped (#67).

MN-REQ-12.13 shipped in 0.4.4 (``memnet.neighbourhood_reserve``; ``reserve`` /
``extend`` / ``release``). Agents read the nest, so no model text may still tell
them that reserve is not shipped.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
OUTPUTS = ROOT / "sysml-models" / "outputs"

DENIALS = (
    r"no neighbourhood reserve",
    r"neighbourhood reserve remains not shipped",
    r"reserve is not shipped",
    r"reserve design; WAIT",
    r"Keep ACL/reserve in a future",
)


def _model_texts():
    for path in sorted(MODELS.glob("*.sysml")) + sorted(OUTPUTS.glob("*.md")):
        yield path, " ".join(path.read_text(encoding="utf-8").split())


def test_no_model_text_denies_reserve():
    hits = []
    for path, text in _model_texts():
        for pattern in DENIALS:
            if re.search(pattern, text, re.IGNORECASE):
                hits.append(f"{path.relative_to(ROOT)}: {pattern}")
    assert not hits, hits


def _block(text: str, head: str) -> str:
    return " ".join(text.split(head, 1)[1].split("*/", 1)[0].split())


def test_behaviour_and_verify_say_reserve_is_shipped():
    behaviour = (MODELS / "behaviour.sysml").read_text(encoding="utf-8")
    verify = (MODELS / "verify.sysml").read_text(encoding="utf-8")
    deploy = (MODELS / "deploy.sysml").read_text(encoding="utf-8")
    parent = _block(behaviour, "state def ParentTaskLifecycle")
    overlap = _block(behaviour, "attribute def EvOverlapScopeForbidden")
    worker = _block(behaviour, "state workerApplyingScopedMutate")
    s13 = _block(verify, "verification def MN_VER_12_S13_AsyncParallelDisjoint")
    assert "NeighbourhoodReserve is shipped" in parent
    assert "shipped NeighbourhoodReserve" in overlap
    assert "shipped NeighbourhoodReserve" in worker
    assert "shipped NeighbourhoodReserve" in s13
    pool = _block(deploy, "part def WorkerPool")
    assert "NeighbourhoodReserve (RSV, MN-REQ-12.13) and Path-B" in pool
    assert "are shipped" in pool


def test_reserve_engine_is_present():
    from memnet import neighbourhood_reserve

    assert callable(neighbourhood_reserve.reserve)
    assert callable(neighbourhood_reserve.extend)
    assert callable(neighbourhood_reserve.release)
