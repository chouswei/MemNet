"""Honesty-c: MN-REQ-06.20 stage 1: worker (PR 3) and restart restore from live (PR 4) traced."""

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


def test_requirement_is_stage_one_worker_implemented():
    req = _text("requirements.sysml")
    body = _block(req, "requirement def MN_REQ_06_20_IncrementalLivePersist")
    assert 'attribute requirementId : String = "MN-REQ-06.20"' in body
    assert "stage 1 worker implemented (PR 3, memnet/persist.py" in body
    assert "is implemented\n          (PR 4, upgrade.py)" in body, "restore from live is built"
    assert "not\n          yet implemented" not in body
    assert "planned" in body and "not approved" in body
    for choice in ("|unsafe|<n>", "|schema_drop|<n>", "<sid>.stale.<UTC stamp>", "128 + signal"):
        assert choice in body, choice
    for env in (
        "MEMNET_PERSIST ",
        "MEMNET_PERSIST_DIR",
        "MEMNET_PERSIST_INTERVAL_MS = 1000",
        "MEMNET_PERSIST_META_S = 60",
        "MEMNET_PERSIST_FULL_MAX_ROWS = 20000",
        "MEMNET_PERSIST_SAVE_GAP_FACTOR = 99",
    ):
        assert env in body, env
    for stat in ("@STAT: persist|mode|", "@STAT: persist_flush|count|", "@STAT: persist_health|"):
        assert stat in body, stat
    # 06.18 and 06.19 belong to other requirements; this one must not reuse them.
    assert req.count('requirementId : String = "MN-REQ-06.20"') == 1
    mcp_extra = _block(req, "requirement def MN_REQ_06_18_McpExtraFailFast")
    assert 'requirementId : String = "MN-REQ-06.18"' in mcp_extra


def test_amendments_mark_live_restore_implemented():
    req = _text("requirements.sysml")
    restore = _block(req, "requirement def MN_REQ_06_17_RestartRestoreNewestSet")
    assert "(13) Live candidate (implemented, PR 4" in restore
    assert "(14) Implementation choices (PR 4)" in restore
    assert "MN-VER-06-S22 (planned)" not in restore
    for code in ("persist_checksum", "persist_manifest", "persist_failed_dir", "persist_oversize"):
        assert code in restore, code
    assert "@STAT: restore_live|ok|n|fallback|m|stale|k" in restore
    assert "<sid>.stale.<stamp>" in restore and "<sid>.failed.<UTC stamp>" in restore
    acl = _block(req, "requirement def MN_REQ_06_16_SnapshotAcl")
    assert "snapshotFormatVersion stays" in acl
    checkpoint = _block(req, "requirement def MN_REQ_06_15_ServeCheckpoint")
    assert "checkpoint is" in checkpoint and "unchanged" in checkpoint


def test_worker_part_defaults_off_and_built():
    deploy = _text("deploy.sysml")
    worker = _block(deploy, "part def PersistWorker")
    for attr in (
        "implemented : Boolean = true",
        'modeEnv : String = "MEMNET_PERSIST"',
        "statLinesOnlyWhenFull : Boolean = true",
        'statUnsafeField : String = "persist.unsafe"',
        "holdsTwoSessionLocks : Boolean = false",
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
        'saveGapFactorEnv : String = "MEMNET_PERSIST_SAVE_GAP_FACTOR"',
        "saveGapFactorMin : Integer = 0",
        "saveGapIgnoredOnDrain : Boolean = true",
        "saveGapUsedForFailureBackoff : Boolean = false",
    ):
        assert f"attribute {attr};" in worker, attr
    assert "satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::" in worker
    assert "MN_REQ_06_20_IncrementalLivePersist;" in worker
    assert "part persistWorker : PersistWorker;" in deploy
    upgrade = _block(deploy, "part def SafeServeUpgrade")
    assert "liveCandidateImplemented : Boolean = true" in upgrade
    assert "liveCandidatePlanned : Boolean = false" in upgrade
    assert "restoredLiveSessionRewritten : Boolean = false" in upgrade


def test_module_is_allocated_and_matches_the_code():
    impl = _text("implementation.sysml")
    mod = _block(impl, "part def PersistMod")
    assert 'attribute path : String = "parts/common/memnet/memnet/persist.py"' in mod
    assert 'pyName : String = "memnet.persist"' in mod
    assert "satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::" in mod
    assert "plannedFile" not in impl and "targetTrace_PersistMod_06_20" not in impl
    assert "part persistMod : PersistMod;" in impl
    alloc = _block(impl, "allocation persistWorkerToMod : SoftwareAllocate")
    assert "memNetSystem.core.transport.tcp.persistWorker" in alloc and "persistMod" in alloc
    assert "| persistWorkerToMod |" in MAP.read_text(encoding="utf-8")
    assert (ROOT / "parts/common/memnet/memnet/persist.py").is_file()
    # Model defaults equal the code's.
    from memnet import persist

    worker = _block(_text("deploy.sysml"), "part def PersistWorker")
    for attr, value in (
        ("intervalMsDefault : Integer", persist.DEFAULT_INTERVAL_MS),
        ("metaSecondsDefault : Integer", persist.DEFAULT_META_S),
        ("fullMaxRowsDefault : Integer", persist.DEFAULT_FULL_MAX_ROWS),
        ("saveGapFactorDefault : Integer", persist.DEFAULT_SAVE_GAP_FACTOR),
        ("captureTryMisses : Integer", persist.CAPTURE_TRY_MISSES),
    ):
        assert f"attribute {attr} = {value};" in worker, attr
    assert f'threadName : String = "{persist.THREAD_NAME}"' in worker
    assert f"backoffMaxS : Real = {persist.BACKOFF_MAX_S}" in worker
    assert f"captureBlockingTimeoutS : Real = {persist.CAPTURE_BLOCK_TIMEOUT_S}" in worker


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
        ("S24", "PersistSaveSpacing"),
        ("S25", "DurableAck"),
    ):
        body = _block(ver, f"verification def MN_VER_06_{vid}_{name}")
        assert f'verificationId : String = "MN-VER-06-{vid}"' in body
        assert "PLANNED" not in body, vid
        files = re.findall(r"tests/(test_\w+\.py)", body)
        assert files, vid
        for test in files:
            assert (ROOT / "tests" / test).is_file(), test
        for name_ in re.findall(r"::(test_\w+)", body):
            assert any(
                f"def {name_}(" in (ROOT / "tests" / t).read_text(encoding="utf-8")
                for t in (
                    "test_persist.py",
                    "test_persist_drain.py",
                    "test_restore_live.py",
                    "test_durable_writes.py",
                    "test_expire_snapshot_crash.py",
                )
            ), name_
        assert "MN_REQ_06_20_IncrementalLivePersist" in body
        assert f": MN_VER_06_{vid}_{name};" in ver


def test_frozen_view_seam_is_built_and_named():
    """PR 1: the seam S18 names exists and the PR 3 worker uses it."""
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
    assert "snapshot.capture_view" in req and "nothing calls yet" not in req
