"""Honesty-c: MN-REQ-06.20 incremental live persist (stage 1) is modelled as planned, not built."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "sysml-models" / "models"
MAP = ROOT / "sysml-models" / "outputs" / "ssot-to-code-allocate-map.md"


def _text(name: str) -> str:
    return (MODELS / name).read_text(encoding="utf-8")


def _block(text: str, head: str) -> str:
    start = text.index(head)
    depth = 0
    for i in range(text.index("{", start), len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise AssertionError(f"unbalanced braces after {head}")


def test_requirement_is_stage_one_and_not_implemented():
    req = _text("requirements.sysml")
    body = _block(req, "requirement def MN_REQ_06_20_IncrementalLivePersist")
    assert 'attribute requirementId : String = "MN-REQ-06.20"' in body
    assert "not yet implemented" in body
    assert "planned" in body and "not approved" in body
    for env in (
        "MEMNET_PERSIST ",
        "MEMNET_PERSIST_DIR",
        "MEMNET_PERSIST_INTERVAL_MS = 1000",
        "MEMNET_PERSIST_META_S = 60",
        "MEMNET_PERSIST_FULL_MAX_ROWS = 20000",
    ):
        assert env in body, env
    for stat in ("@STAT: persist|mode|", "@STAT: persist_flush|count|", "@STAT: persist_health|"):
        assert stat in body, stat
    # 06.18 and 06.19 belong to other requirements; this one must not reuse them.
    assert req.count('requirementId : String = "MN-REQ-06.20"') == 1
    mcp_extra = _block(req, "requirement def MN_REQ_06_18_McpExtraFailFast")
    assert 'requirementId : String = "MN-REQ-06.18"' in mcp_extra


def test_amendments_mark_live_restore_planned():
    req = _text("requirements.sysml")
    restore = _block(req, "requirement def MN_REQ_06_17_RestartRestoreNewestSet")
    assert "(13) Live candidate (planned, PR 4" in restore
    assert "@STAT: restore_live|ok|n|fallback|m|stale|k" in restore
    assert "<sid>.stale.<stamp>" in restore and "<sid>.failed.<UTC stamp>" in restore
    acl = _block(req, "requirement def MN_REQ_06_16_SnapshotAcl")
    assert "snapshotFormatVersion stays" in acl
    checkpoint = _block(req, "requirement def MN_REQ_06_15_ServeCheckpoint")
    assert "checkpoint is" in checkpoint and "unchanged" in checkpoint


def test_worker_part_defaults_off_and_unbuilt():
    deploy = _text("deploy.sysml")
    worker = _block(deploy, "part def PersistWorker")
    for attr in (
        "implemented : Boolean = false",
        'modeEnv : String = "MEMNET_PERSIST"',
        'defaultMode : String = "off"',
        'allowedModes : String = "off|full"',
        "intervalMsDefault : Integer = 1000",
        "metaSecondsDefault : Integer = 60",
        "fullMaxRowsDefault : Integer = 20000",
        "inProcessThread : Boolean = true",
        "sessionLockOnlyForCapture : Boolean = true",
        "ackBeforePersist : Boolean = true",
        "drainFlushOnSigterm : Boolean = true",
        "offIsZeroChange : Boolean = true",
        'fileMode : String = "0600"',
        'dirMode : String = "0700"',
        "atomicWrite : Boolean = true",
        "deletesLiveDirOnSessionRemoval : Boolean = true",
        "keepAcceptingOnPersistFailure : Boolean = true",
        "deltaLogApproved : Boolean = false",
    ):
        assert f"attribute {attr};" in worker, attr
    assert "satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::" in worker
    assert "MN_REQ_06_20_IncrementalLivePersist;" in worker
    assert "part persistWorker : PersistWorker;" in deploy
    upgrade = _block(deploy, "part def SafeServeUpgrade")
    assert "liveCandidateImplemented : Boolean = false" in upgrade


def test_planned_module_is_not_tracked_as_built():
    impl = _text("implementation.sysml")
    mod = _block(impl, "part def PersistMod")
    assert 'plannedFile : String = "parts/common/memnet/memnet/persist.py"' in mod
    assert 'pyName : String = "memnet.persist"' in mod
    assert "implemented : Boolean = false" in mod
    assert "satisfy" not in mod.replace("No satisfy", "")
    assert not re.search(r"attribute \w*[pP]ath :", mod)
    assert "dependency targetTrace_PersistMod_06_20" in impl
    assert "persistMod" not in MAP.read_text(encoding="utf-8")
    # Flip this test (and the model) when PR 3 adds the module.
    assert not (ROOT / "parts/common/memnet/memnet/persist.py").exists()


def test_behaviour_items_and_verifications():
    beh = _text("behaviour.sysml")
    state = _block(beh, "state def SessionPersistState")
    for name in ("clean", "dirty", "capturing", "saving", "failed", "oversize", "removed"):
        assert f"state {name} {{" in state, name
    choice = _block(beh, "action def RestartRestoreChoice")
    assert "action liveCandidate {" in choice
    assert "first fallback then liveCandidate;" in choice
    con = _text("connections.sysml")
    assert "item def LivePersistManifest" in con and "item def LivePersistState" in con
    ver = _text("verify.sysml")
    for vid, name in (
        ("S18", "FrozenViewByteExact"),
        ("S19", "PersistCrashRecovery"),
        ("S20", "PersistDrainOnStop"),
        ("S21", "PersistFailureKeepsRam"),
        ("S22", "RestoreFromLive"),
    ):
        body = _block(ver, f"verification def MN_VER_06_{vid}_{name}")
        assert f'verificationId : String = "MN-VER-06-{vid}"' in body
        assert "PLANNED" in body
        assert "MN_REQ_06_20_IncrementalLivePersist" in body
        assert f": MN_VER_06_{vid}_{name};" in ver


def test_frozen_view_seam_is_built_and_named():
    """PR 1: the seam S18 names exists; the worker it constrains (PR 3) does not yet."""
    from memnet import snapshot

    assert callable(snapshot.capture_view) and callable(snapshot.snapshot_text_from_view)
    body = _block(_text("verify.sysml"), "verification def MN_VER_06_S18_FrozenViewByteExact")
    for name in (
        "snapshot.capture_view",
        "tests/test_frozen_view.py",
        "tests/test_order_invariant.py",
    ):
        assert name in body, name
        if name.startswith("tests/"):
            assert (ROOT / name).is_file(), name
    req = _block(_text("requirements.sysml"), "requirement def MN_REQ_06_20_IncrementalLivePersist")
    assert "snapshot.capture_view" in req and "nothing calls yet" in req
