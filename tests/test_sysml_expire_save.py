"""Honesty-c: SysML TTL expire-save + leftover/dashboard nest review."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
NEST = ROOT / "docs" / "case-studies" / "product-nest-one-page.md"
DEPLOY = MODELS / "deploy.sysml"
REQ = MODELS / "requirements.sysml"
VERIFY = MODELS / "verify.sysml"
BEHAVIOUR = MODELS / "behaviour.sysml"
ROOT_SYSML = MODELS / "root.sysml"
ENGINE_CONFIG = ROOT / "parts" / "common" / "memnet" / "memnet" / "config.py"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_mn_req_01_3_ttl_file_honesty():
    text = _read(REQ)
    assert "SHALL NOT auto-flush Neo4j" in text
    assert "MEMNET_SAVE_ON_EXPIRE" in text
    assert "session_load restores RAM" in text


def test_snapshot_store_and_caps_default_off():
    text = _read(DEPLOY)
    assert "attribute saveOnExpireDefault : Boolean = true;" in text
    assert re.findall(r"attribute saveOnExpireDefault : Boolean = (\w+);", text) == ["true"] * 3
    flat = " ".join(text.split())
    assert (
        "Expire session_save: Caps.save_on_expire from MEMNET_SAVE_ON_EXPIRE "
        "(default on; specified, not implemented: the current code defaults to off)."
    ) in flat
    assert (
        "Expire-time save is on by default and configurable (MEMNET_SAVE_ON_EXPIRE; "
        "specified, not implemented: the current code defaults to off)."
    ) in flat
    req = _read(REQ)
    assert (
        "Expire session_save SHALL be on by default (owner decision 2026-12-30). "
        "It remains configurable (MEMNET_SAVE_ON_EXPIRE): it is on unless explicitly turned off."
    ) in " ".join(req.split())
    assert (
        "The default change is specified, not implemented: the current code still defaults to off."
    ) in " ".join(req.split())
    assert "attribute saveOnExpireConfigurable : Boolean = true;" in text
    assert 'attribute envSaveOnExpire : String = "MEMNET_SAVE_ON_EXPIRE";' in text
    assert 'attribute envExpireSnapshotDir : String = "MEMNET_EXPIRE_SNAPSHOT_DIR";' in text
    assert "attribute ramDropsOnTtl : Boolean = true;" in text
    assert "attribute fileUntilUserDrop : Boolean = true;" in text
    assert "attribute loadRestoresRam : Boolean = true;" in text
    assert "attribute notNeo4j : Boolean = true;" in text
    assert "attribute ramDropsAfterExpireSave : Boolean = true;" in text
    assert "attribute expireSaveFailureKeepsRam : Boolean = true;" in text
    assert "attribute ttlResetsOnLoad : Boolean = true;" in text
    assert "attribute loadByKnownSid : Boolean = true;" in text
    assert "attribute expireSnapKeepId : Boolean = true;" in text
    assert "attribute mustNotEchoSid : Boolean = true;" in text
    assert "attribute expireMissHonest : Boolean = true;" in text
    assert "attribute saveOnExpireFlag : Boolean = true;" in text
    assert "attribute expireSnapshotDirSetFlag : Boolean = true;" in text


def test_verify_mn_ver_01_s03_and_nest_review():
    text = _read(VERIFY)
    assert "verification def MN_VER_01_S03_ExpireSaveConfigurable" in text
    assert 'attribute verificationId : String = "MN-VER-01-S03";' in text
    assert "expireSaveConfigurableVerify" in text
    assert ".saveOnExpireDefault == true" in text
    start = text.index("verification def MN_VER_01_S03_ExpireSaveConfigurable")
    case = text[start : text.index("verification def ", start + 1)]
    assert re.findall(r"\.saveOnExpireDefault\s*==\s*(\w+)", case) == ["true"] * 4
    assert (
        "Expire session_save is on by default and configurable (specified, not "
        "implemented: the current code defaults to off)."
    ) in " ".join(case.split())
    assert ".notNeo4j == true" in text
    assert "system.leftoverFogNested == false" in text
    assert "system.leftoverArchiveOffLoad == true" in text
    assert "dashboard.httpImplemented == false" in text
    assert "dashboard.tipIsFace == false" in text
    assert "dashboard.agentWire == false" in text


def test_behaviour_expire_ttl_fork():
    text = _read(BEHAVIOUR)
    assert "attribute def EvExpireTtl" in text
    assert "state expireSaving" in text
    assert "then expireSaving;" in text
    assert "Not Neo4j" in text


def test_leftover_archive_still_off_load():
    # config.yaml is not part of the desk export; the off-load fact lives in root.sysml.
    root = _read(ROOT_SYSML)
    assert "private import MemNetArchive" not in root
    assert "MUST NOT import MemNetArchive" in root
    deploy = _read(DEPLOY)
    assert "leftoverFogNested : Boolean = false" in deploy
    assert "leftoverArchiveOffLoad : Boolean = true" in deploy


def test_dashboard_still_look_only():
    text = _read(DEPLOY)
    assert "attribute httpImplemented : Boolean = false;" in text
    assert "attribute tipIsFace : Boolean = false;" in text
    assert "attribute agentWire : Boolean = false;" in text
    nest = _read(NEST)
    assert "MEMNET_SAVE_ON_EXPIRE" in nest
    assert "leftoverFogNested=false" in nest
    assert "httpImplemented=false" in nest
    assert "MN-VER-01-S03" in nest


def test_engine_caps_still_default_off():
    text = _read(ENGINE_CONFIG)
    assert "MEMNET_SAVE_ON_EXPIRE" in text
    assert "def save_on_expire()" in text
