/*
  MemNet verification cases — MN-REQ-12 Multitask Mode + session import +
  async parallel; MN-REQ-04.6 bounded MATCH find honesty (the pin-map
  cue list since #376); MN-REQ-13
  Recall/Commit two-operator cut. Aligned to
  outputs/multitask-case-study.md, outputs/session-import-case-study.md,
  outputs/async-parallel-conflict-case-study.md.
  Group parent MN-REQ-12: MN-VER-12-G00; leaves: S01–S14.
  Inspection / scenario verification against behaviour states and deploy
  doctrine parts; verifies the shipped CapsPolicy ACL cut while retaining
  no-assume checks for full ACL modes. Path-B import (import-slice,
  ImportGuardHook, CheapLlmImportGuard) is removed in 1.0 (#375); S11, S12
  and S14 now check that it is marked not implemented. No Path-B ingest
  domain ships (#375, #377); RSV is removed in 1.0 (#375).
  BoundedMatchFind shipped seed-only (MN-VER-04-S01 / #73).
  RelativeSeed codebook tokens then ShapeWalk (MN-VER-04-S02).
  Empty-q session outline is Recall census of S (MN-VER-04-S03).
  Peak_L last-resort residual cue (MN-VER-04-S04); never default goldfish.
  pin_map order from Shape observables, not hid (MN-VER-04-S05).
  GraphGlot parse front + product gate (MN-VER-09-S01).
  Bare $name refused parameter_unsupported (MN-VER-09-S02).
  RecallCommit modelled (MN-VER-13-S01); leftover goldfish claimed in 0.5.
  SameThingAbsorb is a Commit rule (MN-VER-13-S02); Recall SHALL NOT absorb.
  Durable cabinet honesty (MN-VER-06-S01): no cabinet ships
  (durableCabinetShipped=false); Neo4j cabinet archived (#187);
  MEMNET_NEO4J_* ignored. The HostSearchBridge nest was removed in 1.0
  (#375).
  Human usage look (MN-VER-06-S02): MemNetUsageDashboard look-only
  outside MemNetSystem; HTTP/UI parked; no manage/mutate ports.
  Device fleet (MN-VER-06-S03): MemNetOpsFleet outside MemNetSystem;
  device MemNetCoreLibrary services; one MemNet MCP (tip/ops) at the
  droplet (tip≠face); product invent face is sysmledge;
  nServerFederation=false (#47).
  SSOT-to-code allocate (MN-VER-06-S04): SoftwareAllocate maps
  logical parts to live modules; one Hatch wheel many hosts;
  sysmlEdgeInWheel=false; CousinSysMLEdge not in this repo.
  Tip access portal, RETIRED 2026-12-30 (MN-VER-06-S05): former check: TipMemNetAccessPortal outside
  MemNetSystem; admin invite (Szu-Wei); Google login; Bearer for
  keyed tip MCP; unauthenticated WWW MemNet refused; tip≠face;
  not a sysmledge product; portal sidecar (portalWebImplemented=true;
  sellsInvent2Green=false).
  LAN MCP front (MN-VER-06-S07): MemNetLanMcpFront outside
  MemNetSystem; inventOnly #191; ClusterRoute (where the session
  lives); registry owner; one owner per session; pin_map
  SHALL NOT span backends; distinct from SliceHandCarry; no SemVer;
  tip≠face.
  ClusterRoute vs SliceHandCarry (MN-VER-06-S08): MemNetTwoMoves
  outside MemNetSystem; two named moves; slice is explicit copy
  not a live hop; import_slice removed (#375); inventOnly.
  Admin serve usage report (MN-VER-06-S09): AdminUsageReport on
  TcpServeBridge; admin credential; opaque alias; not agent MCP.
  Product gateway (MN-VER-06-S10): MemNetProductGateway on
  memnet-mcp; per-product sha256 credential; one owning serve;
  no mn_tip_ reuse; pass-through; implemented. It is the front
  desk (S26); the #191 catalogue stays inventOnly.
  Safe serve upgrade (MN-VER-06-S12): SafeServeUpgrade on
  TcpServeBridge; admin drain; manifest; startup restore;
  retire after a clean restore (audit mark; a later restart
  still restores); client pause is S17; no silent session loss;
  no SemVer bump.
  Restart restore (MN-VER-06-S15): SafeUpgradeMod; newest valid
  set of checkpoint and upgrade-prepare, tie to upgrade; retired
  stays a candidate; pre-flight; @WARN: restore_fallback; none
  valid exits 3; @STAT: restore_source. Runtime:
  tests/test_restart_restore.py.
  memnet-mcp extra (MN-VER-06-S16): McpServerMod; console
  memnet_mcp.entry:main; one line mcp_extra_missing, exit 2, every
  transport and --help. Runtime: tests/test_mcp_extra_missing.py.
  Restart-safe transport (MN-VER-06-S17): ServeRetryMod and
  McpServerMod; stateless memnet-mcp-http; bounded pause through
  refuse, reset before send and serve_draining; READ only after
  send; write never replayed. Runtime:
  tests/test_serve_restart_retry.py, tests/test_mcp_http.py.
  Incremental live persist (MN-VER-06-S18..S22): MN-REQ-06.20 stage 1
  PersistWorker; S18 frozen view byte-exact (PR 1 seam, PR 3 worker:
  tests/test_frozen_view.py, tests/test_order_invariant.py,
  tests/test_persist.py); S19 crash recovery, S20 drain on stop
  (tests/test_persist_drain.py), S21 failure keeps RAM (PR 3,
  implemented); S22 restore from live (PR 4, MN-REQ-06.17 (13), implemented:
  tests/test_restore_live.py); S24 save spacing (k x last save,
  drain ignores it: tests/test_persist.py); S25 durable ack (mutate
  --durable, #314: tests/test_durable_writes.py). Stage 2
  delta log planned, not approved.
  One front desk (MN-VER-06-S26): MemNetProductGateway is the single
  gateway for SysMLEdge, Endleaf, Atelier and Datumleaf (plain MCP retired
  2026-12-30)
  (MN-REQ-06.22); sibling of the inventOnly MemNetLanMcpFront. Plain
  MCP through the desk is RETIRED 2026-12-30; formerly opt-in with MEMNET_MCP_TRANSPORT=
  gateway (runtime: tests/test_mcp_gateway_transport.py).
  Atelier-board asks (MN-VER-14-S01..S15; S01, S03, S04, S09 to S12 and S13 to S15 implemented with
  runtime tests, the rest PROPOSAL, target only, model-level, never
  counted as verified):
    MN-REQ-14.1 WHERE range, never on id, implemented (S01)
    14.2 paged reads, PARKED (S02)
    14.3 typed directed walks (query typed-walk), removed in 1.0, #376 (S03)
    14.4 nickname id index + linear load, implemented (S04)
    14.5 raisable record cap, depends on 14.4 (S05)
    14.6 id design (S06)
    14.7 MCP surface handles only (S07)
    14.8 developer surface real ids (S08)
    14.9 value cap 32,768 bytes + line cap 135,168 (S09)
    14.10 per-session total-bytes cap (S10)
    14.11 bypass-path caps: import; housekeep prune line cap only (S11)
    14.12 incremental byte-budget check, total equal to a full recount (S12)
    14.13 opaque paging cursor for pin-map cue lists, opt-in (S13)
    14.14 bounded GQL read (query gql-read), removed in 1.0, #376, restored, #440 (S14)
    14.15 WHERE size bound: depth 32, 256 AND/OR/NOT/XOR, where_too_complex (S15)
  Defect records:
    MN-VER-14-D01 two-step walk up to about 42% slower, ee36a95 to bb4a4dc
    MN-VER-14-D02 WHERE on a relationship with SET refused with a DELETE message (FIXED)
  Session cap LRU evict (MN-VER-05-S03..S09, released in 0.19.26):
  MN-REQ-05.5 — oldest-touch pick; save first then drop; skip
  unsaveable; none evictable refuses limit_exceeded (all sessions are in
  use); self, write-locked and open-bind exempt; name not mn_ id on admin
  serve_status only; later load restores: same ACL (@SNAP v2). Runtime: tests/test_session_evict.py (no xfail).
  Serve checkpoint (MN-VER-06-S13): ServeCheckpoint on
  TcpServeBridge; admin credential; per-session lock; lossless
  atomic snaps; skip unsaveable; no drain; no live load; no
  SemVer bump.
  Snapshot ACL (MN-VER-06-S14): SnapshotStore / SnapshotAcl; #@ACL:
  line after @SNAP version 2; version 2 without the line fails
  bad_snapshot; version 1 loads ACL off with @ACL: absent|off;
  malformed fails closed; bind stores a SHA-256 digest only; bind lease
  not printed; snapshot and manifest files mode 0600; first v2 write
  over v1 keeps <file>.v1.bak once (0600), no dual write; no SemVer bump.
  Optional id nickname TARGET (MN-VER-02-S01): GraphElement identity;
  CREATE () legal; HiddenStoreHandle off-wire; 0.9 leftover_by_id store.
  TARGET command list cue/pattern only (MN-VER-07-S01): no required-id
  tools on McpFacade / CliFacade; leftover id commands stay leftover_*.
  Cousin pointing contrast (MN-VER-02-S02): TARGET vs eight cousins
  (including SysMLEdge as a distinct pin_map / desk, not MemNet strata;
  overlay family SysMLEdgePrj-*; git sysml-models/ is SSOT);
  operatorCount stays 2; cousin nest cousinNestOwnsLiveNeo4jClaim stays false.
  Catalog model Snap (MN-VER-11-S17): removed in 1.0 (#377); the case
  checks snap model / snap_model and ingest sysml are not nested.
  Expire session_save (MN-VER-01-S03): configurable; default on; RAM
  drops; file until user drop; load restores; not Neo4j.
  Snapshot lossless round-trip (MN-VER-01-S04): emit escapes LF/CR;
  fail-closed save; 0.19.18 snapshots still load; mutate field cap.
  Session save/load/close ACL who (MN-VER-01-S05) when session ACL on.
  Session copy (MN-VER-01-S06): exact copy, new id, source untouched.
  Honour WHERE or refuse (MN-VER-03-S01).
  Consistent decoded value_bytes cap (MN-VER-05-S01).
  Consistent effective-field cap (MN-VER-05-S02): default 64;
  mutate refuses over-cap; save uses the same helper.
*/
package MemNetVerification {
  private import ScalarValues::*;
  private import MemNetRequirements::*;
  private import MemNet::*;
  private import MemNetBehaviour::*;
  private import MemNetConnections::*;
  private import MemNetCousinContrast::*;
  private import MemNetImplementation::*;

  // --- MN-REQ-12 verification (group G00 + case-study steps S01–S09) ---

  verification def MN_VER_12_G00_MultitaskModeGroup {
    doc /*
      Organisational parent MN-REQ-12 — Multitask Mode group.
      Composite inspection: MultitaskOperatingModel (coordinator,
      workerPool, sharedStore) carries doctrineAsIs; deploy satisfy covers
      leaves 12.1–12.12; behaviour hosts ParentTaskLifecycle,
      WorkerScopedTurn, MultitaskMissionCycle, AsyncTaskDispatch.
      Step-level leaf coverage: MN-VER-12-S01…S14.
      CapsPolicy ACL is shipped when session ACL is enabled; Path-B
      SysML ingest is removed in 1.0 (#377; see S09); RSV removed in 1.0
      (#375). Full
      private/shared/open + session_token modes deferred. ImportGuardHook
      (S12), CheapLlmImportGuard (S14 / #63) and ImportAbsorb (S11) were
      removed with import-slice in 1.0 (#375); those cases check
      implemented=false.
    */
    attribute verificationId : String = "MN-VER-12-G00";

    subject multitask : MultitaskOperatingModel;

    objective groupMultitaskMode {
      verify multitaskModeReq;
      require constraint {
        multitask.coordinator.doctrineAsIs == true
          and multitask.workerPool.doctrineAsIs == true
          and multitask.sharedStore.doctrineAsIs == true
          and multitask.sharedStore.prefersTcpOrHttp == true
      }
    }
  }

  verification def MN_VER_12_S01_RelevanceGate {
    doc /*
      Case-study step 1 — Relevance (MN-REQ-12.8).
      Parent judges work multi-step and delegated; Multitask applies.
      MultitaskMissionCycle: missionIdle → parentPreparing via EvOpenSession
      or EvLoadSnapshot; SHALL NOT rely on EvTrivialSingleAgent (contrast
      GoldfishLoop for trivial one-shots).
    */
    attribute verificationId : String = "MN-VER-12-S01";

    subject multitask : MultitaskOperatingModel;

    objective step01Relevance {
      verify appliesToRelevantTasksReq;
      require constraint {
        true
      }
    }
  }

  verification def MN_VER_12_S02_SharedStoreTransport {
    doc /*
      Case-study step 2 — Shared store (MN-REQ-12.2).
      Parent and worker bind MCP via TcpServeBridge / ServeBridge
      (MEMNET_MCP_TRANSPORT=tcp) or streamable-http — not isolated
      in-process. MultitaskMissionCycle.parentPreparing; subject
      MultitaskSharedStoreBinding.prefersTcpOrHttp.
    */
    attribute verificationId : String = "MN-VER-12-S02";

    subject sharedStore : MultitaskSharedStoreBinding;

    objective step02SharedStore {
      verify sharedStoreTransportReq;
      require constraint {
        sharedStore.prefersTcpOrHttp == true
      }
    }
  }

  verification def MN_VER_12_S03_SharedSessionPinMap {
    doc /*
      Case-study step 3 — Shared session + pin_map (MN-REQ-12.1, MN-REQ-04.1).
      session_open / load one mission session; parent EvPinMapRead in
      parentPreparing. Chat is not mission SSOT (extends MN-REQ-10.1).
      Nickname id as pin_map anchor remains optional (MN-REQ-02.8 / 04.1).
    */
    attribute verificationId : String = "MN-VER-12-S03";

    subject coordinator : MultitaskCoordinator;

    objective step03SessionPinMap {
      verify sharedSessionMissionSsotReq;
      verify anchoredPinMapReq;
      require constraint {
        coordinator.doctrineAsIs == true
      }
    }
  }

  verification def MN_VER_12_S04_MintParentTask {
    doc /*
      Case-study step 4 — Mint parent task (MN-REQ-12.3).
      Parent EvMintParentTask → ParentTaskLifecycle.taskMinted;
      MissionTaskPin (TSK_*) status=active in shared session.
    */
    attribute verificationId : String = "MN-VER-12-S04";

    subject coordinator : MultitaskCoordinator;
    item taskPin : MissionTaskPin;

    objective step04MintTask {
      verify parentOwnsTaskLifecycleReq;
      require constraint {
        true
      }
    }
  }

  verification def MN_VER_12_S05_ScopeDelegateEndTurn {
    doc /*
      Case-study step 5 — Assign scope, delegate, end turn
      (MN-REQ-12.4, MN-REQ-12.5, MN-REQ-12.6, MN-REQ-12.12).
      EvAssignWorkerScope → taskScoped; EvDelegateWorker → taskDelegated /
      workersDelegated; EvEndCoordinatorTurn (AsyncTaskDispatch); parent
      ends turn (no same-turn poll). Prefer one worker; parallel only with
      disjoint WorkerWriteScope or separate sessions.
    */
    attribute verificationId : String = "MN-VER-12-S05";

    subject multitask : MultitaskOperatingModel;
    item writeScope : WorkerWriteScope;

    objective step05ScopeDelegate {
      verify workerPinMapAndScopedWriteReq;
      verify preferOneWorkerOrDisjointReq;
      verify parentEndTurnNoPollReq;
      require constraint {
        true
      }
    }
  }

  verification def MN_VER_12_S06_WorkerScopedTurn {
    doc /*
      Case-study step 6 — Worker turn (MN-REQ-12.4).
      WorkerScopedTurn: workerAwaitingPinMap → workerPresentingPinMap →
      workerApplyingScopedMutate → workerTurnDone; same session id;
      pin_map first; mutate under WorkerWriteScope; no parent TSK settle.
    */
    attribute verificationId : String = "MN-VER-12-S06";

    subject worker : MultitaskWorker;
    item writeScope : WorkerWriteScope;

    objective step06WorkerTurn {
      verify workerPinMapAndScopedWriteReq;
      require constraint {
        worker.doctrineAsIs == true
      }
    }
  }

  verification def MN_VER_12_S07_ParentReconcile {
    doc /*
      Case-study step 7 — Parent reconcile (MN-REQ-12.1, MN-REQ-12.6).
      workersDelegated → parentReconciling via EvPinMapRead / EvWorkerReturn;
      ParentTaskLifecycle.taskReconciling; act from shared-session slice;
      no redo of worker investigation from chat.
    */
    attribute verificationId : String = "MN-VER-12-S07";

    subject coordinator : MultitaskCoordinator;

    objective step07ParentReconcile {
      verify sharedSessionMissionSsotReq;
      verify parentEndTurnNoPollReq;
      require constraint {
        true
      }
    }
  }

  verification def MN_VER_12_S08_SettleMissionTask {
    doc /*
      Case-study step 8 — Settle (MN-REQ-12.3).
      Parent EvSettleMissionTask → taskSettled / missionComplete from
      shared-session pin-map facts; worker MUST NOT settle parent TSK_*
      unless explicitly delegated.
    */
    attribute verificationId : String = "MN-VER-12-S08";

    subject coordinator : MultitaskCoordinator;
    item taskPin : MissionTaskPin;

    objective step08Settle {
      verify parentOwnsTaskLifecycleReq;
      require constraint {
        true
      }
    }
  }

  verification def MN_VER_12_S09_NoAssumeReserveIngest {
    doc /*
      MN-REQ-12.7 gate — CapsPolicy ACL is shipped; no Path-B ingest domain
      ships (codebase, PCBA and skills were removed in 1.0, #375; SysML in
      1.0, #377); NeighbourhoodReserve (RSV) is removed in 1.0 (#375). Agents
      must not assume full private/shared/open session_token modes or a reserve
      engine, nor treat ingest as export/round-trip (#66). Inspection:
      PinMapRoadmap carries no ingest domain (leftover domains false). Counter-example: treating
      full ACL modes or export as available violates MN-REQ-12.7.
    */
    attribute verificationId : String = "MN-VER-12-S09";

    subject multitask : MultitaskOperatingModel;

    objective step09NoAssumeShipped {
      verify noAssumeAclReserveIngestReq;
      require constraint {
        multitask.coordinator.doctrineAsIs == true
          and multitask.workerPool.doctrineAsIs == true
          and multitask.coordinator.dispatch.doctrineAsIs == true
          and multitask.coordinator.handoffEmit.caps.engineAclShipped == true
          and multitask.coordinator.handoffEmit.caps.doctrineAsIs == false
      }
    }
  }

  verification def MN_VER_12_S10_SharedSessionReceive {
    doc /*
      Path A (MN-REQ-12.9): shared mission sessionId → lead pin_map only
      (EvSharedSessionRepin / pathASharedRepin). No WorkingMemorySlice, no
      ImportGuard, no ImportAbsorb.
    */
    attribute verificationId : String = "MN-VER-12-S10";

    subject coordinator : MultitaskCoordinator;

    objective step10SharedReceive {
      verify leadOwnsSessionImportReq;
      verify sharedSessionMissionSsotReq;
      require constraint {
        coordinator.doctrineAsIs == true
      }
    }
  }

  verification def MN_VER_12_S11_SeparateSessionImport {
    doc /*
      Removed in 1.0 (#375): import-slice, memnet.import_absorb and
      memnet.cheap_llm_import_guard are gone (unused in the 2026-12-16
      usage audit; MemNet is a data service engine with no product or
      memory-policy logic). This case now checks the parts are marked
      not implemented; runtime: tests/test_import_slice_gone.py
      ::test_import_slice_verb_is_gone, ::test_import_engine_modules_are_gone.
      Was: Path B — separate sessions → ImportAbsorb (MN-REQ-12.9 / 12.10).
      Lead SessionImportRequest; WorkingMemorySliceExport; optional
      ImportGuard; ImportAbsorb IdPolicyApply keep|reject|remint; settle
      TSK_*. Forbidden EvImportFromChat / whole-store dump. Nested hard
      leaves: DistinctSessionGate, AclConsultAbsorb, SchemaValidateImport,
      LawVocabExclude, NodesThenEdgesCommit.
    */
    attribute verificationId : String = "MN-VER-12-S11";

    subject multitask : MultitaskOperatingModel;
    item importReq : SessionImportRequest;
    item slice : WorkingMemorySlice;

    objective step11SeparateImport {
      verify leadOwnsSessionImportReq;
      verify noChatOrWholeStoreImportReq;
      require constraint {
        multitask.coordinator.doctrineAsIs == true
          and multitask.coordinator.importReceive.absorb.gateKind == "hard"
          and multitask.coordinator.importReceive.absorb.'actor' == "engine"
          and multitask.coordinator.importReceive.absorb.implemented == false
          and multitask.coordinator.importReceive.absorb.idPolicy.keep.idPolicy
            == "keep"
          and multitask.coordinator.importReceive.absorb.idPolicy.reject.idPolicy
            == "reject"
          and multitask.coordinator.importReceive.absorb.idPolicy.remint.idPolicy
            == "remint"
      }
    }
  }

  verification def MN_VER_12_S12_ImportGuardHook {
    doc /*
      Removed in 1.0 (#375): import-slice, memnet.import_absorb and
      memnet.cheap_llm_import_guard are gone (unused in the 2026-12-16
      usage audit; MemNet is a data service engine with no product or
      memory-policy logic). This case now checks the parts are marked
      not implemented; runtime: tests/test_import_slice_gone.py
      ::test_import_slice_verb_is_gone, ::test_import_engine_modules_are_gone.
      Was: ImportGuardHook under SessionImportReceive /
      ImportGuard — host plug-in (#49): set_import_guard / --no-guard / enable_guard;
      GuardPassthrough when skipped (skipping is valid); soft nest before
      ImportAbsorb hard. Soft vocabulary leaves present (subtractive trim).
      MUST NOT replace hard gates. This case PASSES the hook only.
      CheapLlmImportGuard / MN-REQ-12.11 adapter is verified separately
      by MN-VER-12-S14 (#63). Subject:
      MultitaskOperatingModel.coordinator.importReceive.guard.
    */
    attribute verificationId : String = "MN-VER-12-S12";

    subject multitask : MultitaskOperatingModel;
    item decision : ImportGuardDecision;

    objective step12ImportGuardHook {
      verify noChatOrWholeStoreImportReq;
      require constraint {
        multitask.coordinator.importReceive.guard.costTier == "cheap"
          and multitask.coordinator.importReceive.guard.gateKind == "soft"
          and multitask.coordinator.importReceive.guard.hook.implemented
            == false
          and multitask.coordinator.importReceive.guard.hook.passthrough
            .skipped == true
          and multitask.coordinator.importReceive.guard.junkTrim.trimMode
            == "subtractive"
          and multitask.coordinator.importReceive.absorb.gateKind == "hard"
          and multitask.coordinator.importReceive.absorb.implemented == false
      }
    }
  }

  verification def MN_VER_12_S14_CheapLlmImportGuard {
    doc /*
      Removed in 1.0 (#375): import-slice, memnet.import_absorb and
      memnet.cheap_llm_import_guard are gone (unused in the 2026-12-16
      usage audit; MemNet is a data service engine with no product or
      memory-policy logic). This case now checks the parts are marked
      not implemented; runtime: tests/test_import_slice_gone.py
      ::test_import_slice_verb_is_gone, ::test_import_engine_modules_are_gone.
      Was: MN-REQ-12.11 — CheapLlmImportGuard optional default
      adapter inside memnet-llm (GitHub issue #63). Honesty gate:
      cheapLlm.implemented == false since its removal. OPTIONAL / host MAY skip (--no-guard /
      GuardPassthrough / no API key); does not vendor a model; returns
      ImportGuardDecision only; engine MUST still hard-gate. Hook shipped
      (#49 / S12) is separate from this adapter. Cite #63.
    */
    attribute verificationId : String = "MN-VER-12-S14";

    subject multitask : MultitaskOperatingModel;
    item decision : ImportGuardDecision;

    objective step14CheapLlmImportGuard {
      verify cheapLlmImportGuardSoftReq;
      require constraint {
        multitask.coordinator.importReceive.guard.cheapLlm.implemented
          == false
          and multitask.coordinator.importReceive.guard.cheapLlm
            .optionalSoftPolicy == true
          and multitask.coordinator.importReceive.guard.cheapLlm
            .offUnlessEnvSet == true
          and multitask.coordinator.importReceive.guard.cheapLlm
            .vendorsModel == false
          and multitask.coordinator.importReceive.guard.cheapLlm.costTier
            == "cheap"
          and multitask.coordinator.importReceive.guard.hook.implemented
            == false
          and multitask.coordinator.importReceive.absorb.gateKind == "hard"
      }
    }
  }

  verification def MN_VER_12_S13_AsyncParallelDisjoint {
    doc /*
      Async-parallel case study — happy path + anti (MN-REQ-12.5 / 12.6 /
      12.12). Happy: two WorkerPool members with disjoint WorkerWriteScope
      (or separate sessions); EvDelegateWorker x2; EvEndCoordinatorTurn;
      both EvWorkerReturn (host-driven); lead EvPinMapRead. Anti: overlapping anchors on one session —
      EvOverlapScopeForbidden / MUST NOT dual-write. The shipped CapsPolicy
      ACL hard-rejects an individual out-of-scope mutate when session ACL is
      enabled. NeighbourhoodReserve (RSV, MN-REQ-12.13) is removed in 1.0
      (#375): overlapping writers coordinate through the host (serial /
      single writer or separate sessions).
      Subjects: AsyncTaskDispatch, WorkerPool. See
      outputs/async-parallel-conflict-case-study.md.
    */
    attribute verificationId : String = "MN-VER-12-S13";

    subject multitask : MultitaskOperatingModel;
    item writeScope : WorkerWriteScope;

    objective step13AsyncParallel {
      verify preferOneWorkerOrDisjointReq;
      verify parentEndTurnNoPollReq;
      verify hostDrivenAsyncParallelReq;
      require constraint {
        multitask.coordinator.dispatch.allowsParallelWhenDisjointOrSeparate
          == true
          and multitask.coordinator.dispatch.doctrineAsIs == true
          and multitask.workerPool.doctrineAsIs == true
      }
    }
  }

  verification def MN_VER_09_S01_GraphGlotParseThenGate {
    doc /*
      MN-REQ-09.5 — GraphGlot is the official-grammar parse front (implemented
      only because Python calls graphglot). ProductGqlGate is a separate part
      after parse (WITH / UNWIND / CALL / unbounded RETURN / Layer). No TCK
      claim. Product gate still after parse. Neo4j cabinet stays
      archived (#187); this cut does not restore it. Recall/Commit still
      two operators. Peak_L stays
      last-resort under RelativeSeed only. Hid / elementId /
      _memnet_hid stay off CLI/MCP/GQL emit.
    */
    attribute verificationId : String = "MN-VER-09-S01";

    subject system : MemNetSystem;

    objective parseFrontThenGate {
      verify graphglotParseThenProductGateReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.gqlWire.parseFront
          .implemented == true
          and system.core.transport.inProcess.memory.sessions.gqlWire
            .productGate.implemented == true
          and system.core.transport.inProcess.memory.sessions.gqlWire
            .productGate.rejectFreeWith == true
          and system.core.transport.inProcess.memory.sessions.gqlWire
            .productGate.rejectUnwind == true
          and system.core.transport.inProcess.memory.sessions.gqlWire
            .productGate.rejectCall == true
          and system.core.transport.inProcess.memory.sessions.gqlWire
            .productGate.rejectUnboundedReturn == true
          and system.core.transport.inProcess.memory.sessions.gqlWire
            .productGate.rejectLayer == true
          and system.retiredNeo4jEnvIgnored == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .operatorCount == 2
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.lastResort == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.defaultGoldfish == false
      }
    }
  }

  verification def MN_VER_09_S02_ParameterUnsupported {
    doc /*
      MN-REQ-09.2 (implemented) — a bare $name in a property map, SET, or
      honoured WHERE value is refused parameter_unsupported and writes
      nothing (tests/test_gql_codec.py::test_parameters_are_refused);
      the same code on a mutate MATCH ... WHERE (the WHERE case of that
      test; the typed-walk WHERE read path was removed in 1.0, #376).
      A quoted '$name' stays a string. Existing rows that hold the
      literal text $name still load, match when quoted, patch, and
      round-trip. A range RHS $param stays unsupported_predicate
      (MN-REQ-14.1 rule 2). Behaviour: ProductGqlGate.
    */
    attribute verificationId : String = "MN-VER-09-S02";

    subject system : MemNetSystem;

    objective rejectBareParameter {
      doc /* Implemented: tests/test_gql_codec.py asserts parameter_unsupported. */
      verify rejectInvalidWireReq;
    }
  }

  // --- MN-REQ-04.6 bounded MATCH find honesty (#73) ---

  verification def MN_VER_04_S01_BoundedMatchFindNotShipped {
    doc /*
      MN-REQ-04.6 — BoundedMatchFind is the pin-map cue list since 1.0
      (#376; query find / MCP find removed): a kind / locator / keyword
      cue lists Q under CueConflict (hard LIMIT = max_rows; shaped nodes,
      no RETURN), pages it opt-in (--paged / cursor, MN-VER-14-S13), and
      --depth 0 gives the seed node(s) only
      (tests/test_bounded_match_find.py::test_depth_zero_is_the_seed_only,
      ::test_find_verbs_are_gone). pinMap remains default goldfish after a
      cue/pattern seed; nickname id as --anchor is leftover 0.9
      (MN-REQ-02.8). MUST NOT treat the cue list as a k-hop walk.
      Pin-map Multitask verify MN-VER-12-S03 is unchanged. Limit refusals
      (#350): a limit value outside its range refuses limit_out_of_range
      on the cue list, Peak_L and session set-limits, a missing limit
      refuses no_limit, and no verb raises bad_limit:
      tests/test_limit_error_codes.py::test_cue_list_limit_below_one_refuses_limit_out_of_range,
      tests/test_limit_error_codes.py::test_set_limits_without_a_limit_refuses_no_limit,
      tests/test_limit_error_codes.py::test_peak_l_limit_below_one_refuses_limit_out_of_range,
      tests/test_limit_error_codes.py::test_set_limits_out_of_range_refuses_limit_out_of_range,
      tests/test_limit_error_codes.py::test_no_verb_still_raises_bad_limit.
    */
    attribute verificationId : String = "MN-VER-04-S01";

    subject system : MemNetSystem;

    objective findNotShipped {
      verify boundedMatchFindReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.recallCommit
          .recall.shapedRead.find.implemented == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.find.limitRequired == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.find.allowTabularReturn == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.find.variableLengthPathDefault == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.implemented == true
          and system.core.cli.pinMap.pagesCueList == true
          and system.core.cli.pinMap.depthZeroIsSeedOnly == true
          and system.mcp.tools.pinMap.pagesCueList == true
          and system.mcp.tools.leftoverFindNested == false
          and system.core.cli.leftoverFindNested == false
      }
    }
  }

  verification def MN_VER_04_S02_RelativeSeedWalksFromQ {
    doc /*
      MN-REQ-04.7 — RelativeSeed MATCH_L yields walk-root graph elements
      Q; ShapeWalk walks from Q under one M. requireStoreKeyAnchor=false;
      inventOnEmpty=false. Empty q is SessionOutline (emptyCueIsOutline);
      leftover_empty_seed_skip is leftover, not TARGET.       leftover copy-id /
      require_anchor is leftover. operatorCount stays 2. Neo4j cabinet
      stays archived (#187; not this RelativeSeed cut).
    */
    attribute verificationId : String = "MN-VER-04-S02";

    subject system : MemNetSystem;

    objective relativeSeedThenShapeWalk {
      verify relativeSeedThenShapeWalkReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.recallCommit
          .recall.seed.seedsAreWalkRoots == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.requireStoreKeyAnchor == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.inventOnEmpty == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.emptySeedSkip == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.emptyCueIsOutline == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.leftoverEmptySkipProductCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.cueByLabelsAndProps == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.cueByKeyword == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.hardLimit == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.notStoreKey == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.notEmbedding == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.queryIsTokens == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.tokenKind == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.tokenProps == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.tokenKeyword == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.tokenNicknameOptional == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peakLDefault == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.defaultGoldfish == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.implemented == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.defaultGoldfish == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.notAThirdOperator == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.seed.seedsAreWalkRoots == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.seed.requireStoreKeyAnchor == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.requireStoreKeyAnchor == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.unionUnderOneM == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.goldfishBudgetTimesAnchors == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.find.seed.seedsAreWalkRoots == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.walk.requireStoreKeyAnchor == false
          and system.core.cli.pinMap.seed.requireStoreKeyAnchor == false
          and system.core.cli.pinMap.walk.requireStoreKeyAnchor == false
          and system.mcp.tools.pinMap.seed.requireStoreKeyAnchor == false
          and system.mcp.tools.pinMap.walk.requireStoreKeyAnchor == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .operatorCount == 2
          and system.retiredNeo4jEnvIgnored == true
      }
    }
  }

  verification def MN_VER_04_S03_SessionOutlineEmptyCue {
    doc /*
      MN-REQ-04.9 — empty q is Recall census of S (teach name outline).
      Join session id; ask the session, not a node. kinds + LIMIT
      exemplars; Browser-shaped. leftover skip is leftover
      (productCommand=false). MUST NOT: MATCH seed node; dump edges;
      absorb; view=shell as outline; MATCH-all; RAG search;
      getAllPages; Pattern C/D; required property id; elementId on
      wire; third operator; SameThingAbsorb this cut; Layer.
      Outline SHALL NOT own the live Neo4j claim (0.14 product flag
      is separate). Engine not claimed (implemented=false).
    */
    attribute verificationId : String = "MN-VER-04-S03";

    subject system : MemNetSystem;

    objective emptyCueIsOutlineCensus {
      verify sessionOutlineEmptyCueReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.recallCommit
          .operatorCount == 2
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.emptyCueIsOutline == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.emptySeedSkip == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.implemented == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.notAThirdOperator == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.asksSessionNotNode == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.noMatchSeedNode == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.kindsCatalog == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.realExemplars == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.actualLabelsAndProps == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.oneHardLimit == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.dumpEdges == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.dumpS == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.absorbOnOutline == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.viewShellIsOutline == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.matchAll == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.ragSearch == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.getAllPages == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.patternCPrecomputedTour == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.patternDSeededRag == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.requiredPropertyId == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.elementIdOnWire == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.cueConflictIfExemplarNameCollides == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.twoRootsStayTwo == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.afterOutlinePickCueThenPinMap == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.leftoverEmptySkipProductCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.leftoverEmptySkipTargetImplemented == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.emptyCueIsOutline == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.viewShellIsOutline == false
          and system.core.cli.pinMap.emptyCueIsOutline == true
          and system.core.cli.pinMap.viewShellIsOutline == false
          and system.core.cli.emptyCueIsOutline == true
          and system.core.cli.leftoverEmptySeedSkipCommandNested == false
          and system.mcp.tools.emptyCueIsOutline == true
          and system.mcp.tools.leftoverEmptySeedSkipCommandNested == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.implemented == false
          and system.retiredNeo4jEnvIgnored == true
      }
    }
  }

  verification def MN_VER_04_S04_PeakLLastResort {
    doc /*
      MN-REQ-04.10 — Peak_L last-resort residual cue under RelativeSeed
      only (not a sibling under Recall / AgentShapedRead /
      PinMapShapedRead). implemented=true (engine path).
      defaultGoldfish=false. Codebook miss only; empty q stays outline.
      ρ* not raw contains degree. Two peaks CueConflict. Not a third
      operator. operatorCount stays 2. Neo4j cabinet stays archived
      (#187; not this Peak cut). Peak_L is this verification's subject.
    */
    attribute verificationId : String = "MN-VER-04-S04";

    subject system : MemNetSystem;

    objective peakLIsLastResortCue {
      verify peakLLastResortReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.recallCommit
          .operatorCount == 2
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.implemented == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.notAThirdOperator == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.lastResort == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.codebookMissOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.emptyQIsOutline == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.defaultGoldfish == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.residualRhoStar == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.notRawContainsDegree == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.notNestFix == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.notDensityPeakCluster == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.notLeidenFromPeaks == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.notGlobalTopKDegree == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.cueConflictOnTwoPeaks == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.absorbs == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.silentMergeByName == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peak.elementIdOnWire == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.peakLDefault == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.defaultGoldfish == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.emptyCueIsOutline == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.defaultGoldfish == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.codebookMissOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.defaultGoldfish == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.codebookMissOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.defaultGoldfish == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.codebookMissOnly == true
          and system.retiredNeo4jEnvIgnored == true
      }
    }
  }

  verification def MN_VER_04_S05_PinMapOrderFromObservables {
    doc /*
      MN-REQ-04.11 — pin_map sequence is a function of Shape observables
      (kind + payload). HiddenStoreHandle is not a ranking key and stays
      off the wire. Nickname id is not a ranking key. CREATE order is not
      a ranking key. Still two operators; do not raise M; no rag_query.
      Pytest: isomorphic sessions (shuffled CREATE / shuffled nicknames)
      cue by kind + locator slug; canonicalised pin_map sequences match.
    */
    attribute verificationId : String = "MN-VER-04-S05";

    subject system : MemNetSystem;

    objective pinMapOrderFromObservables {
      verify pinMapOrderFromObservablesReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.store
          .hiddenHandleIsRankingKey == false
          and system.core.transport.inProcess.memory.sessions.store
            .nicknameIdIsRankingKey == false
          and system.core.transport.inProcess.memory.sessions.store
            .createOrderIsRankingKey == false
          and system.core.transport.inProcess.memory.sessions.store
            .hiddenHandleOnWire == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.rankingIndependentOfHid == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.rankingIndependentOfNicknameId == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.rankingIndependentOfCreateOrder == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.hiddenHandleIsRankingKey == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.nicknameIdIsRankingKey == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.rankingIndependentOfHid == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .operatorCount == 2
      }
    }
  }

  verification def MN_VER_02_S01_IdNotRequiredOnWire {
    doc /*
      MN-REQ-02.8 — GraphElement is identity. CREATE () is legal;
      properties() MAY be empty. MATCH/MERGE = labels + properties;
      edge = type + end elements. NicknameIdProperty optional.
      HiddenStoreHandle is not a property, not on the wire, not a
      business key. SHALL NOT invent a replacement application store key.
      TARGET flags: graphElementIsIdentity; emptyCreateLegal;
      propertiesMayBeEmpty; hiddenHandleIsProperty=false;
      hiddenHandleOnWire=false; hiddenHandleIsBusinessKey=false;
      noReplacementStoreKey; mergeIsPerWriteLookup; requiredIdProperty=false;
      requireAnchorId=false; createRequiresId=false; idFirstRequired=false;
      IdAllocator.implemented=false. Honesty leftover: leftoverByIdIndex
      (leftover_by_id), leftoverRequireAnchor, leftoverIdFirst,
      leftoverNewMint, leftover_ingestIsIdRule. Neo4j cabinet stays
      archived (#187). No IdentityHandle nest —
      leftover named parts beside flags. Recall/Commit nest not
      thickened. Hid stays off the wire.

      Scope: check the optional-id rules above in non-desk sessions that do not
      declare stable ids. In every desk session, check that the caller supplies
      each element's stable id and that the engine assigns none (MN-REQ-21.12,
      MN-VER-21-S12).
    */
    attribute verificationId : String = "MN-VER-02-S01";

    subject system : MemNetSystem;

    objective idNotRequired {
      verify idNotRequiredOnWireReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.store
          .requiredIdProperty == false
          and system.core.transport.inProcess.memory.sessions.store
            .graphElementIsIdentity == true
          and system.core.transport.inProcess.memory.sessions.store
            .emptyCreateLegal == true
          and system.core.transport.inProcess.memory.sessions.store
            .propertiesMayBeEmpty == true
          and system.core.transport.inProcess.memory.sessions.store
            .hiddenHandleIsProperty == false
          and system.core.transport.inProcess.memory.sessions.store
            .hiddenHandleOnWire == false
          and system.core.transport.inProcess.memory.sessions.store
            .hiddenHandleIsBusinessKey == false
          and system.core.transport.inProcess.memory.sessions.store
            .noReplacementStoreKey == true
          and system.core.transport.inProcess.memory.sessions.store
            .mergeIsPerWriteLookup == true
          and system.core.transport.inProcess.memory.sessions.store
            .leftoverByIdIndex == true
          and system.core.transport.inProcess.memory.sessions.schema
            .idFirstRequired == false
          and system.core.transport.inProcess.memory.sessions.schema
            .leftoverIdFirst == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.requireAnchorId == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.leftoverRequireAnchor == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.createRequiresId == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mergeByLabelsAndProps == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.leftoverNewMint == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.ingestIsIdRule == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.leftoverIngestIdRule == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.implemented == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.leftoverAsIsEngine == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.teachHiddenStorageHandle == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mergeIsPerWriteLookup == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.noReplacementStoreKey == true
          and system.retiredNeo4jEnvIgnored == true
          and system.pinMaps.'interface'.leftoverLocatorMint == true
          and system.multitask.coordinator.importReceive.absorb.idPolicy
            .remint.leftoverInventedMint == true
      }
    }
  }

  verification def MN_VER_02_S02_CousinPointingContrast {
    doc /*
      MN-REQ-02.9 / MN-REQ-04.8 — cousin pointing contrast nest.
      Chosen TARGET: cue → RelativeSeed → ShapeWalk → pin_map emit.
      MUST NOT copy minted block id, vid-on-wire, unique page-name law,
          unique-name MERGE as identity, silent LLM merge of same-name
          nodes into the store, content-hash ids, typed path-ids,
      vector indexes as identity, or GraphLite as product. MAY copy
      cue-without-store-key and neighbourhood emit. Cue |Q|>1 stays
      RelativeSeed bounded + honest; no third operator. operatorCount
      stays 2. Cousin nest cousinNestOwnsLiveNeo4jClaim stays false
      (product Neo4j claim is archived, #187; this nest does not own it).
      Catalog Snap (removed in 1.0, #377) SHALL NOT ANN-rank sessions,
      Absorb a whole S, or mint one session per REQ.
      Contrast MUST NOT nest under MemNetSystem.
    */
    attribute verificationId : String = "MN-VER-02-S02";

    subject contrast : CousinPointingContrast;

    objective cousinPointingConfirmsTarget {
      verify noCopyCousinStoreKeyReq;
      verify cueMultiRootHonestReq;
      require constraint {
        contrast.mustNotNestUnderMemNetSystem == true
          and contrast.productSwitchForbidden == true
          and contrast.copyCueWithoutStoreKey == true
          and contrast.copyNeighbourhoodEmit == true
          and contrast.mustNotCopyMintedBlockId == true
          and contrast.mustNotCopyVidOnWire == true
          and contrast.mustNotCopyUniquePageNameLaw == true
          and contrast.mustNotCopyEmbeddingsAsRecall == true
          and contrast.mustNotCopyGraphLiteAsProduct == true
          and contrast.mustNotCopyGqlEngine == true
          and contrast.mustNotCopyContentHashIdentity == true
          and contrast.mustNotCopyUniqueNameMergeAsIdentity == true
          and contrast.mustNotCopySilentLlmSameNameMerge == true
          and contrast.mustNotCopyTypedPathIdsAsAgentLanguage == true
          and contrast.mustNotCopyVectorIndexAsIdentity == true
          and contrast.operatorCountUnchanged == 2
          and contrast.cousinNestOwnsLiveNeo4jClaim == false
          and contrast.inventThirdOperatorOnAmbiguity == false
          and contrast.chosen.storeKeyOnWire == false
          and contrast.chosen.requiredUniqueName == false
          and contrast.chosen.cueThenRelativeSeedThenShapeWalk == true
          and contrast.chosen.cueMayHitSeveralRoots == true
          and contrast.chosen.relativeSeedHardLimitHolds == true
          and contrast.chosen.unionWalkUnderOneM == true
          and contrast.chosen.inventThirdOperatorOnAmbiguity == false
          and contrast.chosen.nameRequired == false
          and contrast.chosen.emptyCueIsSessionOutline == true
          and contrast.chosen.viewShellIsNotOutline == true
          and contrast.chosen.mustNotDumpSOnEmptyCue == true
          and contrast.chosen.mustNotSkipEmptyCueAsTarget == true
          and contrast.chosen.catalogAnnRank == false
          and contrast.chosen.catalogAbsorbWholeS == false
          and contrast.chosen.oneSessionPerReq == false
          and contrast.mustNotCopyGetAllPages == true
          and contrast.mustNotCopyPatternCTour == true
          and contrast.mustNotCopyPatternDSeededRag == true
          and contrast.mustNotCopyViewShellAsOutline == true
          and contrast.nl2gql.storeKeyOnWire == true
          and contrast.nl2gql.productJob == "nl2gql_translator"
          and contrast.graphlite.storeKeyOnWire == false
          and contrast.graphlite.patternCueByLabelAndProps == true
          and contrast.graphlite.grammarHasMerge == false
          and contrast.graphlite.contentHashNodeId == true
          and contrast.graphlite.docsPointWithIdFunction == false
          and contrast.graphlite.productJob == "embedded_graph_store"
          and contrast.graphlite.productSwapForbidden == true
          and contrast.graphlite.sessionVsVault == "durable_cabinet"
          and contrast.textToSqlGraphRag.storeKeyOnWire == false
          and contrast.textToSqlGraphRag.requiredUniqueName == true
          and contrast.textToSqlGraphRag.mergeByUniqueName == true
          and contrast.textToSqlGraphRag.retrieverReturnsName == true
          and contrast.textToSqlGraphRag.elementIdWritebackOnly == true
          and contrast.textToSqlGraphRag.mustNotCopy == true
          and contrast.graphify.storeKeyOnWire == false
          and contrast.graphify.humanCueByLabel == true
          and contrast.graphify.neighbourhoodEmitLikePinMap == true
          and contrast.graphify.gqlOnAgentPath == false
          and contrast.understandAnything.storeKeyOnWire == false
          and contrast.understandAnything.cueIsNameText == true
          and contrast.understandAnything.typedCompositeStoreId == true
          and contrast.understandAnything.ingestThenGraphThenQuery == true
          and contrast.understandAnything.goldfishPinMapEmit == false
          and contrast.logseq.requiredUniqueName == true
          and contrast.logseq.closestHumanNameCousin == true
          and contrast.siyuan.mintedBlockIdOnWire == true
          and contrast.siyuan.leftoverZeroNineAnchorPath == true
          and contrast.mustNotSubstituteSysmledgePinMap == true
          and contrast.mustNotCopySysmledgeAsMemNetStrata == true
          and contrast.sysmledge.distinctPinMapFromMemNet == true
          and contrast.sysmledge.graphIsNotSsot == true
          and contrast.sysmledge.mustNotSubstituteMemNetPinMap == true
          and contrast.sysmledge.thisRepoHasProductFace == false
          and contrast.sysmledge.downstreamRepoPrefix == "SysMLEdgePrj-"
          and contrast.sysmledge.downstreamRepoFamily == "SysMLEdgePrj-*"
          and contrast.sysmledge.gitModelPathIsSsot == true
          and contrast.sysmledge.memnetIsMissionWorkingMemory == true
          and contrast.sysmledge.modelbasedPrjRepoBased == true
          and contrast.sysmledge.modelbasedPrjSysmlEdgeIsModelSsot == false
          and contrast.sysmledge.operatorReadmeStatesHost == true
          and contrast.sysmledge.downstreamBoundDeskIsWorkingModelSsot == true
          and contrast.sysmledge.mustNotInventUploadBind == true
      }
    }
  }

  verification def MN_VER_07_S01_TargetCommandListNoRequiredId {
    doc /*
      MN-REQ-07.5 / 07.1 — TARGET CLI/MCP command list is cue/pattern
      only. Session handle is not a store key. pin_map / mutate SHALL
      NOT require a store-key id. Path-B import
      (import-slice) is removed in 1.0 (#375): leftoverImportSliceNested =
      false on both lists and the ImportAbsorb nest is not implemented.
      mutate renames ids (SET n.id; n.merge = true folds onto a taken id).
      leftover_read_get, leftover update (#369), NEW, AssignedIdMap,
      by_id, MERGE-by-id,
      require_anchor, allocate_from_locator, and id_policy keyed on
      store-key MUST NOT nest as product commands (leftover_* engine
      honesty; TARGET implemented=false). Neo4j cabinet stays archived
      (#187; not this command-list cut). No Layer revival.
      Runtime (#369): tests/test_add_mutate.py::test_update_verb_is_gone,
      ::test_mutate_renames_id, ::test_mutate_rename_merge_onto_taken_id;
      tests/test_mutate_gate.py::test_gate_has_no_update_mode,
      ::test_mutate_settling_a_task_warns_mission_settled.
      Removed in 1.0 (#376): query find / MCP find, query typed-walk /
      MCP typed_walk and query gql-read / MCP gql_read (leftoverFindNested,
      leftoverGqlReadNested and leftoverTypedWalkNested are false on both
      lists). gql-read is back as a product lookup since #440 (MN-REQ-14.14),
      not as a leftover verb. Runtime:
      tests/test_bounded_match_find.py::test_find_verbs_are_gone.
      Removed in 1.0 (#375; unused in the 2026-12-16 usage audit): ingest
      codebase / pcba / skills (CLI and MCP), query path / context /
      neighbors, delete (mutate MATCH ... DETACH DELETE covers it) and
      session resume MUST NOT nest. query walk and query follow stay.
      Removed in 1.0 (#377): ingest sysml and snap model (CLI) and the
      ingest_sysml and snap_model MCP tools; MemNet keeps no SysML reader
      (leftoverIngestSysmlNested and leftoverSnapModelNested are false on
      both lists). Runtime (#375, #377):
      tests/test_cut_unused_verbs.py::test_ingest_verbs_are_gone,
      ::test_ingest_and_snap_mcp_tools_are_gone, ::test_snap_model_verb_is_gone,
      ::test_sysml_reader_modules_are_gone,
      ::test_query_debug_verbs_are_gone, ::test_query_walk_and_follow_stay,
      ::test_delete_verb_is_gone, ::test_mutate_detach_delete_covers_delete,
      ::test_session_resume_verb_is_gone.
      Runtime (#375): tests/test_import_slice_gone.py
      ::test_import_slice_verb_is_gone, ::test_import_engine_modules_are_gone,
      ::test_snapshot_with_import_decision_rows_still_loads.
      Neighbourhood reserves removed in 1.0 (#375): no reserve / extend /
      release verb or tool, no mutate llm_id / rid
      (tests/test_reserve_removed.py::test_reserve_verbs_are_gone,
      ::test_reserve_tools_are_gone, ::test_mutate_takes_no_llm_id_or_rid).
      housekeep stale, orphans and recyclable and prune stale, orphans and
      recyclable (memory policy) are removed in 1.0 (#375); housekeep
      stats, dangling and prune dangling stay. Runtime (#375):
      tests/test_housekeep.py::test_housekeep_policy_verbs_are_gone,
      ::test_housekeep_policy_verbs_are_not_mcp_tools,
      ::test_kept_housekeep_verbs_still_run.
    */
    attribute verificationId : String = "MN-VER-07-S01";

    subject system : MemNetSystem;

    objective targetCommandsCuePatternOnly {
      verify noStoreKeyToolSurfaceReq;
      require constraint {
        system.mcp.tools.noRequiredIdTools == true
          and system.core.cli.noRequiredIdTools == true
          and system.mcp.tools.sessionOpen.requiresStoreKeyId == false
          and system.mcp.tools.sessionCurrent.requiresStoreKeyId == false
          and system.mcp.tools.sessionSave.requiresStoreKeyId == false
          and system.mcp.tools.sessionLoad.requiresStoreKeyId == false
          and system.mcp.tools.pinMap.requiresStoreKeyId == false
          and system.mcp.tools.pinMap.requireAnchorId == false
          and system.mcp.tools.mutate.requiresStoreKeyId == false
          and system.mcp.tools.mutate.createRequiresId == false
          and system.mcp.tools.mutate.noNewVerb == true
          and system.mcp.tools.mutate.noAssignedIdMapRequired == true
          and system.mcp.tools.sessionList.requiresStoreKeyId == false
          and system.core.cli.sessionList.requiresStoreKeyId == false
          and system.mcp.tools.sessionList.annRankSessions == false
          and system.core.cli.sessionList.annRankSessions == false
          and system.mcp.tools.leftoverReadGetNested == false
          and system.mcp.tools.leftoverUpdateNested == false
          and system.mcp.tools.leftoverFindNested == false
          and system.mcp.tools.leftoverGqlReadNested == false
          and system.mcp.tools.leftoverTypedWalkNested == false
          and system.mcp.tools.leftoverIngestCodebaseNested == false
          and system.mcp.tools.leftoverIngestPcbaNested == false
          and system.mcp.tools.leftoverIngestSkillsNested == false
          and system.mcp.tools.leftoverIngestSysmlNested == false
          and system.mcp.tools.leftoverSnapModelNested == false
          and system.mcp.tools.leftoverQueryPathNested == false
          and system.mcp.tools.leftoverQueryContextNested == false
          and system.mcp.tools.leftoverQueryNeighborsNested == false
          and system.mcp.tools.leftoverDeleteNested == false
          and system.mcp.tools.leftoverSessionResumeNested == false
          and system.mcp.tools.leftoverImportSliceNested == false
          and system.mcp.tools.leftoverReserveNested == false
          and system.mcp.tools.leftoverHousekeepPolicyNested == false
          and system.mcp.tools.mutate.renamesId == true
          and system.mcp.tools.leftoverNewNested == false
          and system.mcp.tools.leftoverAssignedIdMapNested == false
          and system.mcp.tools.leftoverByIdNested == false
          and system.mcp.tools.leftoverMergeByIdNested == false
          and system.mcp.tools.leftoverRequireAnchorNested == false
          and system.mcp.tools.leftoverAllocateFromLocatorNested == false
          and system.mcp.tools.leftoverIdPolicyCommandNested == false
          and system.mcp.tools.leftoverNameConflictCommandNested == false
          and system.mcp.tools.leftoverMergeCommandNested == false
          and system.mcp.tools.leftoverAbsorbCommandNested == false
          and system.mcp.tools.leftoverElementIdOnWire == false
          and system.mcp.tools.leftoverEmptySeedSkipCommandNested == false
          and system.core.cli.leftoverReadGetNested == false
          and system.core.cli.leftoverUpdateNested == false
          and system.core.cli.leftoverFindNested == false
          and system.core.cli.leftoverGqlReadNested == false
          and system.core.cli.leftoverTypedWalkNested == false
          and system.core.cli.leftoverIngestCodebaseNested == false
          and system.core.cli.leftoverIngestPcbaNested == false
          and system.core.cli.leftoverIngestSkillsNested == false
          and system.core.cli.leftoverIngestSysmlNested == false
          and system.core.cli.leftoverSnapModelNested == false
          and system.core.cli.leftoverQueryPathNested == false
          and system.core.cli.leftoverQueryContextNested == false
          and system.core.cli.leftoverQueryNeighborsNested == false
          and system.core.cli.leftoverDeleteNested == false
          and system.core.cli.leftoverSessionResumeNested == false
          and system.core.cli.leftoverImportSliceNested == false
          and system.core.cli.leftoverReserveNested == false
          and system.core.cli.leftoverHousekeepPolicyNested == false
          and system.core.cli.mutate.renamesId == true
          and system.core.cli.leftoverNewNested == false
          and system.core.cli.leftoverAssignedIdMapNested == false
          and system.core.cli.leftoverByIdNested == false
          and system.core.cli.leftoverMergeByIdNested == false
          and system.core.cli.leftoverRequireAnchorNested == false
          and system.core.cli.leftoverAllocateFromLocatorNested == false
          and system.core.cli.leftoverIdPolicyCommandNested == false
          and system.core.cli.leftoverNameConflictCommandNested == false
          and system.core.cli.leftoverMergeCommandNested == false
          and system.core.cli.leftoverAbsorbCommandNested == false
          and system.core.cli.leftoverElementIdOnWire == false
          and system.core.cli.leftoverEmptySeedSkipCommandNested == false
          and system.core.cli.pinMap.requiresStoreKeyId == false
          and system.core.cli.pinMap.requireAnchorId == false
          and system.core.cli.mutate.createRequiresId == false
          and system.core.transport.inProcess.memory.sessions.store
            .leftoverReadGetProductCommand == false
          and system.core.transport.inProcess.memory.sessions.store
            .leftoverReadGetTargetImplemented == false
          and system.core.transport.inProcess.memory.sessions.store
            .leftoverByIdProductCommand == false
          and system.core.transport.inProcess.memory.sessions.store
            .leftoverMergeByIdProductCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.implemented == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.productCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.targetImplemented == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.leftoverNewMintProductCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.allocator.leftoverAssignedIdMapProductCommand
            == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.leftoverRequireAnchorProductCommand
            == false
          and system.pinMaps.'interface'.matchByLabelsAndProps == true
          and system.pinMaps.'interface'.leftoverAllocateIsProductCommand
            == false
          and system.pinMaps.'interface'.leftoverAllocateFromLocatorProductCommand
            == false
          and system.multitask.coordinator.importReceive.absorb
            .leftoverIdPolicyIsProductCommand == false
          and system.multitask.coordinator.importReceive.absorb
            .matchByLabelsAndProps == true
          and system.multitask.coordinator.importReceive.absorb.idPolicy
            .leftoverIdPolicyIsProductCommand == false
          and system.multitask.coordinator.importReceive.absorb.idPolicy
            .remint.productCommand == false
          and system.multitask.coordinator.importReceive.absorb.implemented
            == false
          and system.retiredNeo4jEnvIgnored == true
      }
    }
  }

  verification def MN_VER_06_S01_DurableCabinetHonesty {
    doc /*
      MN-REQ-06.4 — durable cabinet honesty. No cabinet client ships
      (memnet.durable removed; durableCabinetShipped=false), so nothing
      binds a sync owner at startup and no store sits beside the session.
      Neo4jAdapter / Neo4jLibraryPort / liveNeo4jClaimed are on
      MemNetArchive (#187). MEMNET_NEO4J_* is ignored
      (retiredNeo4jEnvIgnored). The HostSearchBridge nest and its library
      locator port were removed in 1.0 (#375).
    */
    attribute verificationId : String = "MN-VER-06-S01";

    subject system : MemNetSystem;

    objective cabinetHonesty {
      verify durableStoreBehindMemNetReq;
      require constraint {
        system.durableCabinetShipped == false
          and system.retiredNeo4jEnvIgnored == true
      }
    }
  }

  verification def MN_VER_06_S02_HumanUsageLookOnly {
    doc /*
      MN-REQ-06.5 — MemNetUsageDashboard is a human look, not manage.
      Outside MemNetSystem (usageDashboardInsideSystem=false;
      insideMemNetSystem=false). lookOnly; httpImplemented=false (HTTP/UI
      parked). agentWire=false; foamProductMcp=false; tipIsFace=false.
      No session_close / mutate / import_slice (removed, #375) / key-entry /
      reproject ports. Does not own SessionLifecycle. Manage owners remain
      Memnetor+Devicor; lookActor=human. Nested looks are display-only.
    */
    attribute verificationId : String = "MN-VER-06-S02";

    subject system : MemNetSystem;
    ref dashboard : MemNetUsageDashboard;

    objective usageLookOnly {
      verify humanUsageLookReq;
      require constraint {
        system.usageDashboardInsideSystem == false
          and dashboard.insideMemNetSystem == false
          and dashboard.lookOnly == true
          and dashboard.httpImplemented == false
          and dashboard.agentWire == false
          and dashboard.foamProductMcp == false
          and dashboard.tipIsFace == false
          and dashboard.localBindDefault == true
          and dashboard.manageViaPage == false
          and dashboard.sessionClosePort == false
          and dashboard.mutatePort == false
          and dashboard.importSlicePort == false
          and dashboard.keyEntryPort == false
          and dashboard.reprojectPort == false
          and dashboard.ownsSessionLifecycle == false
          and dashboard.manageOwners == "Memnetor+Devicor"
          and dashboard.lookActor == "human"
          and dashboard.serveStatus.lookOnly == true
          and dashboard.sessionCensus.lookOnly == true
          and dashboard.sessionCensus.sessionClose == false
          and dashboard.housekeep.lookOnly == true
          and dashboard.housekeep.pruneFromPage == false
          and dashboard.importGuardArmed.lookOnly == true
          and dashboard.importGuardArmed.keyOnPage == false
          and dashboard.importGuardArmed.writable == false
      }
    }
  }

  verification def MN_VER_06_S03_DeviceFleetOneDropletMcp {
    doc /*
      MN-REQ-06.6 — ops fleet: device MemNet services; one MemNet MCP
      (tip/ops) at droplet; product invent face is sysmledge (tip≠face).
      Outside MemNetSystem (opsFleetInsideSystem=false;
      insideMemNetSystem=false). mcpCount=1; fleetMcpHost=droplet.
      Device hosts mcpNested=false / productMcpNested=false (no product
      MCP nested; tipMcpLegal=true). nServerFederation=false (#47).
      MemNetMcpServer.fleetSingleton=true; tipIsFace=false.
      productInventFace=sysmledge; mustNotInventUploadBind.
      CoreLibrary.deviceHostLegal.
    */
    attribute verificationId : String = "MN-VER-06-S03";

    subject system : MemNetSystem;
    ref fleet : MemNetOpsFleet;
    ref mcp : MemNetMcpServer;
    ref core : MemNetCoreLibrary;

    objective deviceFleetOneDropletMcp {
      verify deviceServicesOneDropletMcpReq;
      require constraint {
        system.opsFleetInsideSystem == false
          and fleet.insideMemNetSystem == false
          and fleet.mcpCount == 1
          and fleet.nServerFederation == false
          and fleet.fleetMcpHost == "droplet"
          and fleet.productInventFace == "sysmledge"
          and fleet.mustNotInventUploadBind == true
          and fleet.droplet.hostKind == "droplet"
          and fleet.droplet.mcpCount == 1
          and fleet.devices.hostKind == "device"
          and fleet.devices.mcpNested == false
          and fleet.devices.productMcpNested == false
          and fleet.devices.tipMcpLegal == true
          and fleet.devices.nServerPeer == false
          and mcp.fleetSingleton == true
          and mcp.defaultHostKind == "droplet"
          and mcp.tipIsFace == false
          and core.deviceHostLegal == true
      }
    }
  }

  verification def MN_VER_06_S04_SsotToCodeAllocate {
    doc /*
      MN-REQ-06.7 — SSOT parts allocate to live code in this checkout.
      One Hatch wheel (memnet-llm) for many hosts. MemNet MCP module
      is tip/ops (tipIsFace=false). Cousin sysmledge is not in the
      wheel and not in this repo (mustNotInventUploadBind).
      nServerFederation stays false (#47). ImplementationTracker
      watches allocate rows (trackAllocateRows; missingPathFailsCi);
      sysmlEdgeTracked=false. Engine/MCP behaviour unchanged;
      honesty c only.
    */
    attribute verificationId : String = "MN-VER-06-S04";

    subject wheel : MemNetLlmWheel;
    ref mcpMod : McpServerMod;
    ref absent : CousinSysMLEdgeNotInRepo;
    ref fleet : MemNetOpsFleet;
    ref tracker : ImplementationTracker;

    objective ssotToCodeAllocate {
      verify ssotToCodeAllocateReq;
      require constraint {
        wheel.oneWheelManyHosts == true
          and wheel.sysmlEdgeInWheel == false
          and wheel.track == true
          and wheel.hatchPackage == "memnet-llm"
          and wheel.hatchCorePackage == "parts/common/memnet/memnet"
          and wheel.hatchMcpPackage == "parts/memnet-mcp/software/memnet_mcp"
          and wheel.consoleMemnet == "memnet.serve_client:main"
          and wheel.consoleMemnetMcp == "memnet_mcp.entry:main"
          and mcpMod.tipIsFace == false
          and mcpMod.track == true
          and mcpMod.implemented == true
          and absent.inThisRepo == false
          and absent.implemented == false
          and absent.track == false
          and absent.mustNotInventUploadBind == true
          and fleet.nServerFederation == false
          and fleet.mustNotInventUploadBind == true
          and tracker.trackAllocateRows == true
          and tracker.sysmlEdgeTracked == false
          and tracker.missingPathFailsCi == true
      }
    }
  }

  verification def MN_VER_06_S05_TipMemNetAccessPortal {
    doc /*
      MN-REQ-06.8 — RETIRED (owner decision 2026-12-30): the online MemNet has no fences between accounts; users reach it only through a SysteMirage product. The ops-portal tip Bearer key is retired.
      Specified, not implemented. Replaces the former check that the
      portal issues and accepts tip keys.
      Pass: on a test online deployment, the ops portal issues no tip
      key, and a former tip key opens no online MemNet session.
      Fail: a tip key is issued or opens a session.
    */
    attribute verificationId : String = "MN-VER-06-S05";

    subject system : MemNetSystem;

    objective tipMemNetAccessPortal {
      verify onlineAccessThroughGatewayReq;
    }
  }

  verification def MN_VER_06_S07_LanMcpFrontSeveralServes {
    doc /*
      MN-REQ-06.9 — LAN MCP front over several serves (#191).
      Outside MemNetSystem (lanMcpFrontInsideSystem=false;
      insideMemNetSystem=false). tipIsFace=false;
      isSysmlEdgeProduct=false; inventOnly=true;
      implemented=false; codeApproved=false; noSemVerBump.
      Registry is owner (registryPreferred; silentHashRouting=
      false; explicitPinAllowed; oneOwnerPerSession). pin_map
      SHALL NOT span backends. Truncation flags survive.
      Incomplete if any backend clipped or unreachable. Owner
      down is loud. Snapshot dir per backend. No silent migrate.
      No import_slice(from_url). Cousin of #47
      (nServerPeerHandoff=false; cousinIssue47). Shared graph DB
      false. Rate cap per-session. Unauthenticated public MCP
      refused. One serve already hosts many sessions
      (worthBuildingVisible).
    */
    attribute verificationId : String = "MN-VER-06-S07";

    subject system : MemNetSystem;
    ref front : MemNetLanMcpFront;

    objective lanMcpFrontSeveralServes {
      verify lanMcpFrontSeveralServesReq;
      require constraint {
        system.lanMcpFrontInsideSystem == false
          and front.insideMemNetSystem == false
          and front.tipIsFace == false
          and front.isSysmlEdgeProduct == false
          and front.inventOnly == true
          and front.implemented == false
          and front.codeApproved == false
          and front.noSemVerBump == true
          and front.nServerPeerHandoff == false
          and front.sharedGraphDb == false
          and front.pinMapSpansBackends == false
          and front.findSpansBackends == false
          and front.truncationFlagsSurviveRouting == true
          and front.incompleteIfAnyClippedOrUnreachable == true
          and front.loudFailOwnerDown == true
          and front.silentMigrate == false
          and front.snapshotDirPerBackend == true
          and front.sessionAclFollowsSession == true
          and front.rateCapPerSession == true
          and front.rateCapPerBackendOptional == true
          and front.importSliceFromUrl == false
          and front.cousinIssue47 == true
          and front.singleServeHostsManySessions == true
          and front.worthBuildingVisible == true
          and front.unauthenticatedPublicMcp == false
          and front.registry.registryPreferred == true
          and front.registry.silentHashRouting == false
          and front.registry.explicitPinAllowed == true
          and front.registry.oneOwnerPerSession == true
          and front.auth.lanAuthRequired == true
          and front.auth.openPort == false
          and front.auth.unauthenticatedPublicMcp == false
          and front.clusterRoute.isWhereSessionLives == true
          and front.clusterRoute.isExplicitCopy == false
          and front.clusterRoute.pinMapSpansBackends == false
          and front.clusterRoute.openRoute.writesRegistry == true
          and front.clusterRoute.openRoute.explicitPinFirst == true
          and front.clusterRoute.openRoute.silentHashSolePolicy == false
          and front.clusterRoute.listUnion.ownerTagged == true
          and front.clusterRoute.listUnion.incompleteIfAnyClippedOrUnreachable == true
          and front.clusterRoute.currentBind.oneCurrentSid == true
          and front.clusterRoute.currentBind.oneOwner == true
          and front.clusterRoute.currentBind.loudFailOwnerDown == true
          and front.handCarry.silentMigrate == false
          and front.handCarry.saveThenLoad == true
          and front.handCarry.importSliceFromUrl == false
          and front.handCarry.isClusterRelocate == true
          and front.handCarry.isSliceCopy == false
          and front.backends.hostKind == "lan-serve"
          and front.backends.snapshotDirPerBackend == true
          and front.backends.sharedNfsRequired == false
          and front.backends.commitGateLocal == true
      }
    }
  }

  verification def MN_VER_06_S08_ClusterRouteVsSliceHandCarry {
    doc /*
      MN-REQ-06.9 + MN-REQ-06.10 — two named moves in one nest.
      ClusterRoute is where the session lives (not an explicit
      copy). SliceHandCarry is an explicit copy into another
      session (not a live hop; import_slice removed in 1.0, #375, so
      importSliceSameServeOnly is false).
      Outside MemNetSystem. inventOnly; implemented=false.
      Caps / truncation survive both. No import_slice(from_url).
      No shared graph DB. Commit stays on the owning serve.
      Implemented (#431, MN-REQ-06.27.2): a recall from the
      shared expired-session store makes the loading node the one
      owner and writes the registry.
    */
    attribute verificationId : String = "MN-VER-06-S08";

    subject system : MemNetSystem;
    ref twoMoves : MemNetTwoMoves;
    ref slice : SliceHandCarry;
    ref cluster : ClusterRoute;

    objective clusterRouteVsSliceHandCarry {
      verify lanMcpFrontSeveralServesReq;
      verify sliceHandCarryAcrossServesReq;
      require constraint {
        system.twoMovesInsideSystem == false
          and system.lanMcpFrontInsideSystem == false
          and twoMoves.insideMemNetSystem == false
          and twoMoves.tipIsFace == false
          and twoMoves.isSysmlEdgeProduct == false
          and twoMoves.inventOnly == true
          and twoMoves.implemented == false
          and twoMoves.codeApproved == false
          and twoMoves.noSemVerBump == true
          and twoMoves.clusterIsWhereSessionLives == true
          and twoMoves.sliceIsExplicitCopy == true
          and twoMoves.liveHop == false
          and twoMoves.importSliceAcrossHosts == false
          and twoMoves.importSliceFromUrl == false
          and twoMoves.sharedGraphDb == false
          and twoMoves.truncationFlagsSurviveBothMoves == true
          and twoMoves.clippedMustNotLookComplete == true
          and twoMoves.commitGateOnOwningServe == true
          and cluster.isWhereSessionLives == true
          and cluster.isExplicitCopy == false
          and cluster.isLiveHop == false
          and cluster.pinMapSpansBackends == false
          and cluster.findSpansBackends == false
          and cluster.realisedByLanFront == true
          and slice.insideMemNetSystem == false
          and slice.isWhereSessionLives == false
          and slice.isExplicitCopy == true
          and slice.isLiveHop == false
          and slice.isClusterRoute == false
          and slice.importSliceSameServeOnly == false
          and slice.importSliceAcrossHosts == false
          and slice.importSliceFromUrl == false
          and slice.destIsDifferentSession == true
          and slice.sourceSessionStays == true
          and slice.truncationFlagsSurvive == true
          and slice.clippedMustNotLookComplete == true
          and slice.sharedGraphDb == false
          and slice.commitGateOnOwningServe == true
          and slice.inventOnly == true
          and slice.implemented == false
          and slice.lanCopy.isLiveHop == false
          and slice.lanCopy.importSliceFromUrl == false
          and slice.lanCopy.isClusterRoute == false
          and slice.destAbsorb.importSliceSameServeOnly == false
          and slice.destAbsorb.importSliceAcrossHosts == false
          and slice.exportCarry.clippedMustNotLookComplete == true
      }
    }
  }

  verification def MN_VER_06_S09_AdminServeUsageReport {
    doc /*
      MN-REQ-06.11 — AdminUsageReport on TcpServeBridge (memnet-serve).
      Admin credential MEMNET_ADMIN_TOKEN; unset refuses
      admin_unconfigured with no report body. Peek only; no mn_*
      ids; no graph content; not on agent MCP. CLI optional
      --product; MCP session_open MUST NOT grow that arg
      (mcpProductLabelOpen remains an open question).
    */
    attribute verificationId : String = "MN-VER-06-S09";

    subject system : MemNetSystem;
    ref tcp : TcpServeBridge;
    ref report : AdminUsageReport;
    ref mcp : McpFacade;
    ref cli : CliFacade;
    ref openCmd : CmdSessionOpen;

    objective adminServeUsageReport {
      verify adminServeUsageReportReq;
      require constraint {
        system.adminUsageOnAgentMcp == false
          and tcp.adminUsage.lookOnly == true
          and tcp.adminUsage.onAgentMcp == false
          and tcp.adminUsage.emitsRealSessionId == false
          and tcp.adminUsage.emitsGraphContent == false
          and tcp.adminUsage.emitsLocators == false
          and tcp.adminUsage.peekOnly == true
          and tcp.adminUsage.slidesTtl == false
          and tcp.adminUsage.purgesOnLook == false
          and tcp.adminUsage.jsonStdout == true
          and tcp.adminUsage.mcpProductLabelOpen == true
          and tcp.adminUsage.productLabelOnMcpSessionOpen == false
          and tcp.adminUsage.productLabelOnCliSessionOpen == true
          and tcp.adminUsage.implemented == true
          and tcp.adminUsage.noSemVerBump == true
          and report.cred.envName == "MEMNET_ADMIN_TOKEN"
          and report.cred.isAgentAcl == false
          and report.cred.refuseUnconfigured == true
          and report.cred.errUnconfigured == "admin_unconfigured"
          and report.cred.errDenied == "admin_denied"
          and report.tally.sinceServeStart == true
          and report.tally.leftoverSilentClipCountsAsTruncation == false
          and mcp.adminUsageToolNested == false
          and mcp.productLabelOnSessionOpen == false
          and cli.adminUsageOnAgentMcp == false
          and openCmd.productLabelOnMcp == false
          and openCmd.optionalProductLabel == true
      }
    }
  }

  verification def MN_VER_06_S10_ProductGateway {
    doc /*
      MN-REQ-06.12 — MemNetProductGateway on memnet-mcp.
      Outside MemNetSystem. tip≠face. Hashed per-product
      credentials, not mn_tip_. One owner. No silent move.
      Pass-through of GQL and stdin. No caps below the
      backend. Body ceiling declared. Version pin. Filtered
      list. Loopback or tailnet by default. Admin counts omit
      content and session ids. Single-backend memnet-mcp
      unchanged when no registry is configured. No SemVer bump.
    */
    attribute verificationId : String = "MN-VER-06-S10";

    subject gateway : MemNetProductGateway;

    objective productGateway {
      verify productGatewayReq;
      require constraint {
        gateway.insideMemNetSystem == false
          and gateway.tipIsFace == false
          and gateway.isSysmlEdgeProduct == false
          and gateway.inventOnly == false
          and gateway.implemented == true
          and gateway.codeApproved == true
          and gateway.noSemVerBump == true
          and gateway.reusesTipBearer == false
          and gateway.hashedCredentials == true
          and gateway.credentialScopedToProductBackends == true
          and gateway.rotateAndRevoke == true
          and gateway.oneOwnerPerSession == true
          and gateway.silentCrossBackendMove == false
          and gateway.failoverOnlyForNewSession == true
          and gateway.passThroughGql == true
          and gateway.passThroughStdin == true
          and gateway.verbatimEngineControlLines == true
          and gateway.gatewayCapsBelowBackend == false
          and gateway.bodyCeilingDeclared == true
          and gateway.versionPinPerProduct == true
          and gateway.listFilteredByProduct == true
          and gateway.foreignSessionGatewayErr == true
          and gateway.publicBindDefault == false
          and gateway.loopbackOrTailnetOnly == true
          and gateway.adminCountsOmitContent == true
          and gateway.adminCountsOmitSessionId == true
          and gateway.singleBackendUnchanged == true
          and gateway.hardcodedHost == false
      }
    }
  }

  verification def MN_VER_06_S12_SafeServeUpgrade {
    doc /*
      MN-REQ-06.14 — drain, manifest, and startup restore
      inside memnet serve. Admin credential. Quiesce refuses
      new commands with serve_draining. Unsaveable sessions
      block ready_to_stop unless allow-unsaved. Restore checks
      counts and checksums. Corrupt snapshots stay on disk.
      A clean restore retires the manifest in that startup.
      Retire is an audit mark ("retired", "retired_at"): it no
      longer stops a later restore, and a later start restores
      again (MN-REQ-06.17, MN-VER-06-S15).
      Same session id, ACL, TTL clock, and house. Not an
      agent MCP tool. Client pause: MN-REQ-06.19. No SemVer bump.
      Tests: tests/test_safe_upgrade.py::test_clean_restore_retires_and_a_later_start_still_restores
      (renamed from ..._so_a_later_start_does_not_replay; the second
      start restores again and the manifest stays retired);
      ::test_tcp_restart_restores_same_sessions (the third start
      finds the kept fact).
    */
    attribute verificationId : String = "MN-VER-06-S12";

    subject tcp : TcpServeBridge;
    ref cli : CliFacade;
    ref upgradeMod : SafeUpgradeMod;

    objective safeServeUpgrade {
      verify safeServeUpgradeReq;
      require constraint {
        tcp.safeUpgrade.implemented == true
          and tcp.safeUpgrade.noSemVerBump == true
          and tcp.safeUpgrade.onAgentMcp == false
          and tcp.safeUpgrade.adminCredEnv == "MEMNET_ADMIN_TOKEN"
          and tcp.safeUpgrade.refusesNewSessionOpen == true
          and tcp.safeUpgrade.errDraining == "serve_draining"
          and tcp.safeUpgrade.finishesInFlight == true
          and tcp.safeUpgrade.usesLosslessSnapshot == true
          and tcp.safeUpgrade.manifestBeforeStop == true
          and tcp.safeUpgrade.blocksOnUnsaveable == true
          and tcp.safeUpgrade.allowUnsavedOverride == true
          and tcp.safeUpgrade.silentSessionLoss == false
          and tcp.safeUpgrade.restoreVerifiesChecksum == true
          and tcp.safeUpgrade.restoreVerifiesCounts == true
          and tcp.safeUpgrade.keepsFilesUntilVerified == true
          and tcp.safeUpgrade.olderPatchSnapshotLoads == true
          and tcp.safeUpgrade.corruptFailsLoud == true
          and tcp.safeUpgrade.corruptDeletesSnapshots == false
          and tcp.safeUpgrade.preservesSessionId == true
          and tcp.safeUpgrade.preservesAcl == true
          and tcp.safeUpgrade.preservesTtlClock == true
          and tcp.safeUpgrade.preservesHouse == true
          and tcp.safeUpgrade.retiresAfterCleanRestore == true
          and upgradeMod.retiredStaysCandidate == true
          and upgradeMod.laterRestartRestores == true
          and tcp.safeUpgrade.statUpgradeRestore == "upgrade_restore"
          and cli.upgradePrepareOnAgentMcp == false
          and cli.upgradePrepare.onAgentMcp == false
      }
    }
  }

  verification def MN_VER_06_S13_ServeCheckpoint {
    doc /*
      MN-REQ-06.15 — checkpoint every loaded session without
      draining or refusing traffic. Per-session lock only.
      Lossless atomic snapshot. Unsaveable sessions are named
      and skipped. Exit is non-zero when any were skipped.
      TTL, id, ACL, and live state stay put. A checkpoint does
      not retire or load. checkpoint-verify checks a restored
      directory. Not an agent MCP tool. No SemVer bump.
    */
    attribute verificationId : String = "MN-VER-06-S13";

    subject tcp : TcpServeBridge;
    ref cli : CliFacade;

    objective serveCheckpoint {
      verify serveCheckpointReq;
      require constraint {
        tcp.serveCheckpoint.implemented == true
          and tcp.serveCheckpoint.noSemVerBump == true
          and tcp.serveCheckpoint.onAgentMcp == false
          and tcp.serveCheckpoint.adminCredEnv == "MEMNET_ADMIN_TOKEN"
          and tcp.serveCheckpoint.refusesNewSessionOpen == false
          and tcp.serveCheckpoint.drainsServe == false
          and tcp.serveCheckpoint.sessionLockOnly == true
          and tcp.serveCheckpoint.usesLosslessSnapshot == true
          and tcp.serveCheckpoint.atomicWrite == true
          and tcp.serveCheckpoint.skipsUnsaveable == true
          and tcp.serveCheckpoint.unsaveableFatal == false
          and tcp.serveCheckpoint.exitNonZeroWhenSkipped == true
          and tcp.serveCheckpoint.removesStale == true
          and tcp.serveCheckpoint.preservesSessionId == true
          and tcp.serveCheckpoint.preservesAcl == true
          and tcp.serveCheckpoint.preservesTtlClock == true
          and tcp.serveCheckpoint.retiresOrLoads == false
          and tcp.serveCheckpoint.statCheckpoint == "checkpoint"
          and tcp.serveCheckpoint.statCheckpointVerify == "checkpoint_verify"
          and cli.checkpointOnAgentMcp == false
          and cli.checkpoint.onAgentMcp == false
          and cli.checkpointVerify.onAgentMcp == false
      }
    }
  }

  verification def MN_VER_06_S15_RestartRestoreNewestSet {
    doc /*
      MN-REQ-06.17 — every serve start restores the newest valid
      snapshot set, checkpoint or upgrade-prepare.
      Field case and mtime: tests/test_restart_restore.py::test_field_case_retired_legacy_prepare_and_newer_checkpoint_restores_checkpoint
      (retired legacy prepare manifest with no timestamp, older mtime,
      plus a newer checkpoint: the checkpoint is restored with ids, ACL,
      product and expires_at kept);
      ::test_legacy_prepare_alone_restores_by_mtime_and_again_when_retired.
      Tie: ::test_tie_goes_to_upgrade.
      Fallback: ::test_corrupt_newest_checkpoint_falls_back_to_upgrade_loudly
      (@WARN: restore_fallback|checkpoint|upgrade_checksum|... on stdout
      and stderr, report "rejected").
      None valid: ::test_no_valid_set_exits_3_with_the_newest_code.
      No files: ::test_no_candidate_files_is_skipped.
      Real process (SIGKILL and SIGTERM; same session id set and
      per-session rows, edges and node ids; second restart again):
      ::test_real_restart_restores_checkpoint_and_again_on_the_next_restart;
      precedence: ::test_real_restart_newer_checkpoint_beats_older_prepare,
      ::test_real_restart_newer_prepare_beats_older_checkpoint.
      Retire no longer stops a later restore:
      tests/test_safe_upgrade.py::test_clean_restore_retires_and_a_later_start_still_restores.
      Behaviour: RestartRestoreChoice. Part: SafeUpgradeMod.
    */
    attribute verificationId : String = "MN-VER-06-S15";

    subject upgradeMod : SafeUpgradeMod;
    ref tcp : TcpServeBridge;

    objective restartRestoreNewestSet {
      doc /* Implemented: tests/test_restart_restore.py asserts the restore choice in process and in a real serve. */
      verify requirement restartRestoreNewestSetReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_17_RestartRestoreNewestSet;
      require constraint {
        upgradeMod.implemented == true
          and upgradeMod.restoresCheckpointSet == true
          and upgradeMod.restoresUpgradeSet == true
          and upgradeMod.tieGoesToUpgrade == true
          and upgradeMod.retiredStaysCandidate == true
          and upgradeMod.laterRestartRestores == true
          and upgradeMod.preflightBeforeLoad == true
          and upgradeMod.fallbackIsLoud == true
          and upgradeMod.printsRestoreSource == true
          and upgradeMod.noneValidExit == 3
          and upgradeMod.noCandidateSkipped == true
          and upgradeMod.loadFailureFallsBack == false
          and upgradeMod.emptyNewestSetWins == true
          and upgradeMod.retireOnlyUpgradeSource == true
          and upgradeMod.writesCheckpointManifest == false
          and tcp.safeUpgrade.retiresAfterCleanRestore == true
          and tcp.serveCheckpoint.retiresOrLoads == false
      }
    }
  }

  verification def MN_VER_06_S16_McpExtraFailFast {
    doc /*
      MN-REQ-06.18 — memnet-mcp without the [mcp] extra writes one
      stderr line, @ERR: mcp_extra_missing|memnet-mcp needs the mcp
      extra (missing module: <mcp|uvicorn>); install with: pip install
      'memnet-llm[mcp]', nothing on stdout, no traceback, exit 2, for
      --transport stdio, streamable-http, gateway and --help, with mcp
      or uvicorn missing:
      tests/test_mcp_extra_missing.py::test_missing_extra_one_line_exit_2;
      entry interface (MCP_EXTRA_HINT, require_mcp_extra, main):
      ::test_entry_module_interface; console script
      memnet_mcp.entry:main: ::test_console_script_points_at_entry;
      with the extra, --help still works:
      ::test_with_extra_help_still_works.
    */
    attribute verificationId : String = "MN-VER-06-S16";

    subject mcpMod : McpServerMod;
    ref wheel : MemNetLlmWheel;

    objective mcpExtraFailFast {
      doc /* Implemented: tests/test_mcp_extra_missing.py runs memnet_mcp with the extra blocked. */
      verify requirement mcpExtraFailFastReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_18_McpExtraFailFast;
      require constraint {
        mcpMod.implemented == true
          and mcpMod.mcpExtraMissingExit == 2
          and mcpMod.extraCheckBeforeArgs == true
          and mcpMod.everyTransportNeedsExtra == true
          and wheel.track == true
      }
    }
  }

  verification def MN_VER_06_S29_McpWarningsList {
    doc /*
      MN-REQ-06.26 — every memnet-mcp reply lists the @WRN lines of
      stderr in warnings, in order, and stderr keeps them:
      tests/test_mcp_warnings.py::test_extract_warnings_keeps_order_and_skips_other_lines;
      the envelope always has the key: ::test_reply_json_has_warnings_list;
      a chained reply lists both calls' warnings: ::test_merge_keeps_both_warnings;
      a live near_cap warning through the MCP tool lands in warnings:
      ::test_near_cap_lands_in_mcp_warnings; the hint names mutate,
      not a removed verb: ::test_near_cap_hint_names_mutate.
    */
    attribute verificationId : String = "MN-VER-06-S29";

    subject mcpMod : McpServerMod;

    objective mcpWarningsList {
      doc /* Implemented: tests/test_mcp_warnings.py. */
      verify requirement mcpWarningsListReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_26_McpWarningsList;
      require constraint {
        mcpMod.implemented == true
          and mcpMod.replyListsErrors == true
          and mcpMod.replyListsWarnings == true
      }
    }
  }

  verification def MN_VER_06_S17_RestartSafeTransport {
    doc /*
      MN-REQ-06.19 — a restart or drain pauses callers and drops no
      session; a write is never replayed.
      Refused then accepted, read and write:
      tests/test_serve_restart_retry.py::test_connect_refused_then_accept_succeeds_for_read_and_write;
      serve_draining retry_after honoured, read and write:
      ::test_draining_envelope_honours_retry_after_then_succeeds;
      reset after send on a write is delivered once, not retried:
      ::test_reset_after_send_on_write_is_not_retried;
      reset after send on a read is retried:
      ::test_reset_after_send_on_read_is_retried_and_succeeds;
      bounded budget: ::test_budget_is_bounded_then_the_connect_error_surfaces,
      ::test_draining_past_the_budget_returns_the_refusal,
      ::test_retry_off_by_env; an over-cap reply is not retried:
      ::test_oversized_reply_on_read_is_not_retried; verb classes: ::test_read_verbs,
      ::test_write_verbs_and_unknown_fail_closed,
      ::test_request_kind_admin_flags; gateway through a backend
      restart: ::test_gateway_pauses_through_backend_restart.
      Stateless MCP: tests/test_mcp_http.py::test_memnet_mcp_is_stateless_json,
      ::test_tools_call_works_after_restart_without_session_header.
    */
    attribute verificationId : String = "MN-VER-06-S17";

    subject retryMod : ServeRetryMod;
    ref mcpMod : McpServerMod;

    objective restartSafeTransport {
      doc /* Implemented: fake serve on loopback with a fake clock; two memnet-mcp processes on one port. */
      verify requirement restartSafeTransportReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_19_RestartSafeTransport;
      require constraint {
        retryMod.implemented == true
          and retryMod.retriesNotDelivered == true
          and retryMod.honoursRetryAfter == true
          and retryMod.retriesReadAfterSend == true
          and retryMod.replaysWriteAfterSend == false
          and retryMod.unknownVerbIsWrite == true
          and retryMod.gatewayProbeGate == false
          and retryMod.nestedRetryLoops == 1
          and mcpMod.statelessHttp == true
          and mcpMod.jsonResponse == true
      }
    }
  }

  // ----- MN-REQ-06.20 incremental live persist, stage 1 -----
  // S18 to S22 are implemented (PR 1 seam, PR 3 worker, PR 4 restore)
  // and name their runtime tests. T-ids
  // are the design plan's (docs/design/incremental-persist.md).

  verification def MN_VER_06_S18_FrozenViewByteExact {
    doc /*
      MN-REQ-06.20 (implemented, PR 1 seam and PR 3 worker) — the copy-on-write FrozenSessionView
      taken under the session lock emits bytes identical to
      write_snapshot of the live session at capture time, and later
      in-place edits of the live store (rename_id, endpoint retarget,
      set-limits, ACL grant) do not change the frozen emit. Proof: T1
      differential byte-exact (random operation scripts; also the
      synthetic s1k, s10k, s100k corpora: load then save body sha256
      unchanged), plus the I1 order test (capture order equals
      write_order). MN-REQ-01.9 contract unchanged.
      PR 1 seam built (no behaviour change): snapshot.capture_view and
      snapshot_text_from_view share _emit_checked with write_snapshot.
      Runtime tests: tests/test_frozen_view.py (view text equals
      write_snapshot at every step of random scripts, isolation from
      later in-place writes, refusal parity) and
      tests/test_order_invariant.py (verify_indexes reports
      "write_order differs from table order"; I1 holds on mutate,
      refused-batch rollback, bypass rollback, rename, merge, delete,
      re-create). Worker (PR 3): tests/test_persist.py
      ::test_base_is_byte_identical_to_session_save (live base equals
      write_snapshot after random scripts),
      ::test_lock_is_free_during_emit_and_io (the session lock is free to
      another thread during emit and every file step, held during
      capture) and ::test_write_during_save_is_not_blocked.
    */
    attribute verificationId : String = "MN-VER-06-S18";

    subject worker : PersistWorker;

    objective frozenViewByteExact {
      doc /* Implemented (PR 3): runtime tests named in the def doc. */
      verify requirement incrementalLivePersistReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
      require constraint {
        worker.baseByteIdenticalToSave == true
          and worker.sessionLockOnlyForCapture == true
          and worker.lockHeldDuringEmitOrIo == false
      }
    }
  }

  verification def MN_VER_06_S19_PersistCrashRecovery {
    doc /*
      MN-REQ-06.20 (implemented, PR 3) — a crash at every step of a save
      (after base tmp write, after base rename, after MANIFEST tmp, after
      MANIFEST rename, before cleanup) recovers to the previous or the
      new generation, never a torn one; files not named by MANIFEST are
      deleted; a second recovery is a no-op. Base files are 0600 in 0700
      dirs. Proof: T4 crash injection through a PersistIO seam, T2
      idempotency, T6 corruption (sha mismatch, garbage MANIFEST fails
      closed for that sid), T10 old-version compatibility (the 0.20.8
      wheel loads base.<G>.snap as a normal v2 save).
      Runtime: tests/test_persist.py ::test_crash_at_every_step_recovers
      (the child script persist_crash_child.py exits at each of base
      write, fsync, rename, dir fsync, MANIFEST write, fsync, rename, dir
      fsync and twice in cleanup; recovery is trusted, the base is the
      previous or the new captured state, a second recovery is a no-op),
      ::test_torn_base_is_never_trusted_and_is_overwritten,
      ::test_garbage_manifest_is_not_trusted, ::test_sha_mismatch_is_not_trusted,
      ::test_startup_sets_aside_unregistered_dirs_and_is_idempotent,
      ::test_layout_modes_manifest_and_state (0600 / 0700),
      ::test_off_is_zero_change. T10 (0.20.8 wheel) is a release proof,
      not a CI test (docs/design/incremental-persist.md).
    */
    attribute verificationId : String = "MN-VER-06-S19";

    subject worker : PersistWorker;

    objective persistCrashRecovery {
      doc /* Implemented (PR 3): runtime tests named in the def doc. */
      verify requirement incrementalLivePersistReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
      require constraint {
        worker.atomicWrite == true
          and worker.fileMode == "0600"
          and worker.dirMode == "0700"
          and worker.offIsZeroChange == true
      }
    }
  }

  verification def MN_VER_06_S20_PersistDrainOnStop {
    doc /*
      MN-REQ-06.20 (implemented, PR 3) — with MEMNET_PERSIST=full, SIGTERM
      during client load: new requests get serve_draining|retry_after_s,
      in-flight requests finish within MEMNET_UPGRADE_DRAIN_WAIT_S,
      flush_all writes every dirty session, exit 0, and no acked write
      is lost on the next start. A second signal exits at once. With off
      no handler is installed (behaviour unchanged). Proof: T9 drain.
      Runtime (real memnet serve subprocess): tests/test_persist_drain.py
      ::test_sigterm_drains_flushes_and_exits_zero,
      ::test_final_flush_equals_session_save_before_stop,
      ::test_second_signal_exits_at_once, ::test_off_keeps_default_sigterm;
      tests/test_persist.py ::test_flush_all_writes_the_last_state.
      The next-start restore half is S22 (PR 4, implemented).
    */
    attribute verificationId : String = "MN-VER-06-S20";

    subject worker : PersistWorker;

    objective persistDrainOnStop {
      doc /* Implemented (PR 3): runtime tests named in the def doc. */
      verify requirement incrementalLivePersistReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
      require constraint {
        worker.drainFlushOnSigterm == true
          and worker.ackBeforePersist == true
          and worker.offIsZeroChange == true
      }
    }
  }

  verification def MN_VER_06_S21_PersistFailureKeepsRam {
    doc /*
      MN-REQ-06.20 (implemented, PR 3) — ENOSPC or EIO on a live write, or
      snapshot_unsaveable from the verify guard, keeps the previous
      files, removes tmp, reports persist_failed in @STAT:
      persist_health, backs off 1 s to 60 s, and every write keeps being
      accepted with RAM authoritative; recovery after space frees.
      Oversize sessions get MANIFEST "skipped":"oversize". Close, expire
      drop and evict delete <live>/<sid> and are never blocked by the
      worker. Proof: T7 disk full (small tmpfs), T8 concurrency (no
      deadlock; the worker never holds two session locks).
      Runtime: tests/test_persist.py
      ::test_io_error_keeps_previous_files_and_ram (ENOSPC and EIO at every
      write step), ::test_backoff_caps_at_sixty_seconds,
      ::test_unsaveable_session_is_failed_not_fatal,
      ::test_real_small_file_limit_efbig (real IO under RLIMIT_FSIZE:
      EFBIG; no tmpfs without root), ::test_oversize_writes_skipped_manifest_once,
      ::test_close_expire_and_evict_remove_the_live_dir,
      ::test_evict_removes_the_live_dir, ::test_reload_same_sid_is_persisted_again,
      ::test_close_during_save_removes_the_dir,
      ::test_busy_lock_backs_off_then_blocks_once,
      ::test_thread_and_watchdog_restart. T8 (3 min soak) is a box proof.
    */
    attribute verificationId : String = "MN-VER-06-S21";

    subject worker : PersistWorker;

    objective persistFailureKeepsRam {
      doc /* Implemented (PR 3): runtime tests named in the def doc. */
      verify requirement incrementalLivePersistReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
      require constraint {
        worker.keepAcceptingOnPersistFailure == true
          and worker.deletesLiveDirOnSessionRemoval == true
          and worker.blocksSessionRemoval == false
          and worker.fullMaxRowsDefault == 20000
      }
    }
  }

  verification def MN_VER_06_S22_RestoreFromLive {
    doc /*
      MN-REQ-06.17 (13) and MN-REQ-06.20 (implemented, PR 4) — with
      MEMNET_PERSIST=full and a complete live dir newer than the newest
      set, restart restores every valid live sid and no sid absent from
      live (a session closed after the last checkpoint stays closed);
      oversize sids come from their set row; an invalid sid dir is
      renamed .failed.<stamp> and falls back with @WARN:
      restore_fallback|live|<code>; a live dir older than the chosen set
      is renamed .stale.<stamp>; @STAT: restore_live|ok|n|fallback|m|stale|k.
      With off, restore is exactly MN-VER-06-S15. Proof: T6 corruption
      fallback, T4 recovery at start, real-process restart test.
      Runtime: tests/test_restore_live.py
      ::test_restore_matrix_in_process and ::test_restore_matrix_real_serve
      (authoritative; corrupt sha, garbage MANIFEST, missing base,
      unloadable base; corrupt with no set row; closed after the last
      checkpoint; oversize; live not complete with override and .stale;
      heartbeat older than the checkpoint; no set),
      ::test_off_ignores_the_live_dir, ::test_invalid_persist_config_restores_as_off,
      ::test_restore_keeps_ids_acl_lim_clocks_product_and_is_byte_exact,
      ::test_pr3_manifest_without_product_takes_it_from_the_set_row,
      ::test_restore_twice_is_idempotent,
      ::test_failed_dir_from_an_older_start_is_not_reused,
      ::test_set_aside_never_overwrites,
      ::test_crash_during_restore_converges,
      ::test_kill9_restart_restores_the_last_persisted_base,
      ::test_checkpoint_during_a_pass_is_not_overruled_by_its_heartbeat.
    */
    attribute verificationId : String = "MN-VER-06-S22";

    subject upgrade : SafeServeUpgrade;
    ref worker : PersistWorker;

    objective restoreFromLive {
      doc /* Implemented (PR 4): runtime tests named in the def doc. */
      verify requirement restartRestoreNewestSetReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_17_RestartRestoreNewestSet;
      verify requirement incrementalLivePersistReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
      require constraint {
        upgrade.liveCandidateImplemented == true
          and upgrade.liveIgnoredWhenOff == true
          and upgrade.restoredLiveSessionRewritten == false
          and upgrade.setAsideOverwrites == false
          and upgrade.closedSessionsReturnFromLive == false
          and upgrade.invalidLiveDirDeleted == false
      }
    }
  }

  // ----- MN-REQ-06.21 per-verb usage counters -----
  verification def MN_VER_06_S24_PersistSaveSpacing {
    doc /*
      MN-REQ-06.20 (16) — after a successful save a dirty session is not
      saved again until MEMNET_PERSIST_SAVE_GAP_FACTOR (default 99) x
      that save has passed, and is saved once it has; the first save is
      not delayed; a waiting session stays dirty in @STAT: persist.
      flush_all (the SIGTERM drain) and run_pass(force=True) save inside
      the gap. k = 0 saves on the next pass. A negative or non-integer
      value is config_conflict and serve start exits 2. A checkpoint taken
      while a session waits for its gap keeps the write on restart (the
      heartbeat is held), and live is authoritative again once it saves.
      Runtime: tests/test_restore_live.py
      ::test_session_waiting_for_its_gap_keeps_a_later_checkpoint,
      ::test_live_is_authoritative_again_once_the_waiting_session_saves;
      tests/test_persist.py
      ::test_dirty_session_waits_k_times_its_last_save,
      ::test_drain_and_force_ignore_the_gap,
      ::test_gap_factor_zero_is_interval_only,
      ::test_bad_gap_factor_fails_start.
      Bench (box, not CI): scripts/bench_persist/.
    */
    attribute verificationId : String = "MN-VER-06-S24";

    subject worker : PersistWorker;

    objective persistSaveSpacing {
      doc /* Implemented: runtime tests named in the def doc. */
      verify requirement incrementalLivePersistReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
      require constraint {
        worker.saveGapFactorDefault == 99
          and worker.saveGapFactorMin == 0
          and worker.saveGapUsesFloatSaveTime == true
          and worker.saveGapIgnoredOnDrain == true
          and worker.saveGapUsedForFailureBackoff == false
          and worker.drainFlushOnSigterm == true
      }
    }
  }

  verification def MN_VER_06_S25_DurableAck {
    doc /*
      MN-REQ-06.20 (17), #314 — mutate --durable replies only after a
      committed base holds the batch: after kill -9 straight after the
      last of N durable acks (N = 3 and 50) a restart has all N rows.
      Waiting durable writes share one save; the save gap does not delay
      one; oversize and a disk error are durable_failed (applied in RAM,
      not confirmed); persist off is durable_unavailable, nothing written.
      Runtime: tests/test_durable_writes.py
      ::test_kill_9_after_durable_acks_loses_nothing,
      ::test_sync_session_commits_the_write_before_returning,
      ::test_sync_session_group_commit_shares_one_save,
      ::test_sync_session_concurrent_writers_all_confirmed,
      ::test_sync_session_oversize_is_not_confirmed,
      ::test_sync_session_disk_failure_is_not_confirmed,
      ::test_durable_refused_with_persist_off_writes_nothing,
      ::test_durable_mutate_failure_says_applied_but_not_confirmed.
      #340: a kill at each step of the expire snapshot write (empty temp
      file, half written, not fsynced, not renamed, renamed before the
      directory fsync), with and without an older snapshot, leaves the
      older snapshot or the complete new one, never a torn one; a restart
      restores the last durable base with every row; the next expire-save
      removes the orphan temp file. Runtime:
      tests/test_expire_snapshot_crash.py
      ::test_kill_during_expire_snapshot_write_restarts_from_the_durable_base
      (child script expire_snap_crash_child.py, seam
      atomic_file._crash_point).
    */
    attribute verificationId : String = "MN-VER-06-S25";

    subject worker : PersistWorker;

    objective durableAck {
      doc /* Implemented: runtime tests named in the def doc. */
      verify requirement incrementalLivePersistReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
      require constraint {
        worker.durableAckOptIn == true
          and worker.durableAckGroupCommit == true
          and worker.durableAckIgnoresSaveGap == true
          and worker.ackBeforePersist == true
      }
    }
  }

  verification def MN_VER_06_S26_OneFrontDesk {
    doc /*
      MN-REQ-06.22 — MemNetProductGateway is the one front desk for all desks;
      plain MCP through the gateway is retired (2026-12-30); a serve cluster sits behind it. Model
      checks: the part is a sibling of lanMcpFront, shipped
      (implemented=true) while lanMcpFront stays inventOnly; no desk
      has its own gateway; the desk list names sysmledge, endleaf,
      atelier and datumleaf. Runtime for the shipped desk path:
      tests/test_product_gateway.py. The gateway client transport remains for
      SysteMirage products, so gatewayClientTransportImplemented is true;
      plainMcpIsProduct and plainMcpRoutedThroughDesk are false (specified, not
      implemented). Former runtime tests to adapt:
      tests/test_mcp_gateway_transport.py::test_list_read_write_through_gateway,
      ::test_foreign_session_is_rejected,
      ::test_missing_config_and_unreachable_gateway_fail_clearly.
      (5) plain-mcp HTTP auth is retired (2026-12-30). Former tests, to be
      replaced by checks that plain-MCP tokens and the legacy token are refused:
      tests/test_mcp_http.py::test_http_auth_no_bearer_401,
      ::test_http_auth_wrong_token_401,
      ::test_http_auth_plain_mcp_token_accepted,
      ::test_http_auth_other_product_token_refused,
      ::test_http_auth_legacy_env_token_warns,
      ::test_http_auth_gateway_config_without_plain_mcp_refuses_start.
      (6) serve_status on the gateway transport (#383):
      tests/test_mcp_gateway_transport.py::test_serve_status_goes_through_gateway,
      ::test_serve_status_gateway_down_reports_not_running,
      ::test_serve_status_gateway_never_contacts_serve_directly.
      Every backend (#391):
      tests/test_gateway_each_backend.py::test_each_backend_asks_every_backend_in_order,
      ::test_each_backend_lists_a_down_backend_with_its_error,
      ::test_each_backend_lists_a_version_mismatch,
      ::test_each_backend_all_down_is_unreachable,
      ::test_each_backend_refused_with_a_pin_or_on_other_verbs,
      ::test_serve_status_lists_each_backend,
      ::test_serve_status_sums_flags_across_backends,
      ::test_serve_status_keeps_top_level_persist_with_one_backend,
      ::test_serve_status_merges_top_level_persist_across_backends,
      ::test_serve_status_old_desk_reports_one_serve.
      (7) the gateway client honours HTTP_PROXY, HTTPS_PROXY and
      NO_PROXY (#398, MN-REQ-06.22 (2)):
      tests/test_gateway_proxy.py::test_http_gateway_goes_through_http_proxy_with_absolute_url,
      ::test_https_gateway_is_tunnelled_through_https_proxy,
      ::test_https_gateway_call_completes_through_a_tunnel,
      ::test_no_proxy_host_is_reached_directly,
      ::test_changed_proxy_opens_a_new_connection,
      ::test_changed_proxy_closes_the_old_connection,
      ::test_unsupported_proxy_scheme_fails_closed,
      ::test_unparsable_proxy_url_fails_closed,
      ::test_all_proxy_is_not_read,
      ::test_proxy_that_refuses_connections_fails_closed.
      (8) hop latency (#394, MN-REQ-06.22 (6)):
      tests/test_gateway_hop_latency.py::test_gateway_handler_turns_nagle_off,
      ::test_kept_alive_calls_do_not_wait_for_delayed_ack,
      ::test_stop_closes_kept_alive_connections,
      ::test_client_reuses_one_connection,
      ::test_client_reconnects_after_gateway_hung_up,
      ::test_client_never_sends_a_write_twice,
      ::test_client_retries_a_read_once_on_a_new_connection.
      (9) A missing expire stat line is null, never local (#392):
      tests/test_serve_status_missing_stat.py::test_gateway_reply_without_stat_lines_reports_null,
      ::test_tcp_running_serve_without_stat_lines_reports_null,
      ::test_helper_reports_absent_lines_as_unknown.
    */
    attribute verificationId : String = "MN-VER-06-S26";

    subject desk : MemNetProductGateway;

    objective oneFrontDesk {
      doc /* Front desk implemented; plain MCP retired 2026-12-30. */
      verify requirement oneFrontDeskReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk;
      require constraint {
        desk.isFrontDesk == true
          and desk.oneFrontDeskForAllDesks == true
          and desk.deskHasOwnGateway == false
          and desk.serveClusterBehind == true
          and desk.plainMcpIsProduct == false
          and desk.implemented == true
          and desk.inventOnly == false
          and desk.plainMcpRoutedThroughDesk == false
          and desk.gatewayClientTransportImplemented == true
          and desk.serveStatusBypassesGateway == false
      }
      doc /* #391: probe verbs can ask every backend; serve_status lists each by id. */
      verify requirement oneFrontDeskEachBackendReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk;
      require constraint {
        desk.probeEachBackend == true
          and desk.serveStatusListsEachBackend == true
      }
      doc /* Plain MCP and MEMNET_MCP_HTTP_TOKEN retired 2026-12-30; specified, not implemented. */
      verify requirement oneFrontDeskReq2 : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk;
      require constraint {
        desk.plainMcpHttpAuthIsProduct == false
          and desk.legacyHttpTokenDeprecated == true
      }
      doc /* #407: an unusable proxy fails closed, ALL_PROXY is not read, a changed proxy closes the old connection. */
      verify requirement oneFrontDeskReq3 : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk;
      require constraint {
        desk.gatewayClientUnusableProxyFailsClosed == true
          and desk.gatewayClientReadsAllProxy == false
          and desk.gatewayClientClosesOldProxyConn == true
      }
    }
  }

  verification def MN_VER_06_S27_ServeLoadReport {
    doc /*
      MN-REQ-06.23 — session load-report: counts, caps, headroom, no
      session id or content, never slides a TTL; takes no session lock
      and runs no ledger sync or recount (#387).
      tests/test_load_report.py::test_report_counts_sessions_rows_bytes,
      ::test_report_headroom_derived_from_caps,
      ::test_report_has_no_session_ids_or_content,
      ::test_report_is_a_peek_and_needs_no_session,
      ::test_report_over_serve_tcp, ::test_mcp_tool_returns_report,
      ::test_report_does_not_wait_on_a_held_session_lock,
      ::test_report_counts_follow_creates_deletes_refusals_close,
      ::test_report_runs_no_lock_sync_or_recount.
      Measured cost at 1024 sessions: scripts/bench_load_report.py.
    */
    attribute verificationId : String = "MN-VER-06-S27";

    subject report : ServeLoadReport;

    objective loadReportCountsOnly {
      doc /* Counts and caps only; engine holds no policy. */
      verify requirement loadReportReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_23_ServeLoadReport;
      require constraint {
        report.carriesSessionIds == false
          and report.carriesContent == false
          and report.readOnly == true
          and report.sessionLess == true
      }
      doc /* Sums published per-session counts: no session lock, sync or recount. */
      verify requirement loadReportLockFreeReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_23_ServeLoadReport;
      require constraint {
        report.takesSessionLock == false
          and report.runsLedgerSync == false
          and report.readsPublishedCounts == true
      }
    }
  }

  verification def MN_VER_06_S28_CapacityPlacement {
    doc /*
      MN-REQ-06.24 — most headroom wins; reported room ranks before
      unknown, unknown before zero room; short parallel load probes;
      short negative cache; burst spread; owner stickiness; optional
      per-backend memory budget (#388).
      tests/test_gateway_placement.py::test_new_session_goes_to_most_headroom,
      ::test_unknown_report_ranks_after_reported_room,
      ::test_fallback_when_report_fails_on_every_backend,
      ::test_unknown_ranks_before_reported_zero,
      ::test_down_backend_is_not_chosen_even_with_room, ::test_tie_keeps_list_order,
      ::test_known_session_stays_with_owner,
      ::test_load_report_allowed_session_less,
      ::test_burst_in_one_cache_window_spreads_by_room,
      ::test_burst_spreads_with_an_unknown_backend,
      ::test_failed_report_is_probed_once_per_negative_window,
      ::test_negative_window_never_outlives_version_cache,
      ::test_negative_cache_off_probes_every_time,
      ::test_cold_cache_probes_in_parallel,
      ::test_load_probe_uses_its_own_timeout,
      ::test_load_probe_config_defaults,
      ::test_load_probe_config_validation,
      ::test_single_live_backend_skips_the_load_probe,
      ::test_memory_budget_scales_free_slots,
      ::test_over_memory_budget_ranks_with_full_backends,
      ::test_memory_budget_without_rss_counts_slots_alone,
      ::test_burst_with_a_memory_budget_still_spreads,
      ::test_memory_budget_config_validation.
    */
    attribute verificationId : String = "MN-VER-06-S28";

    subject placement : CapacityPlacement;

    objective mostHeadroomWins {
      doc /* Policy lives in the gateway only. */
      verify requirement placementReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_24_CapacityAwarePlacement;
      require constraint {
        placement.placementPolicy == "most_headroom"
          and placement.rankReportedBeforeUnknown == true
          and placement.rankUnknownBeforeFull == true
          and placement.parallelLoadProbes == true
          and placement.serialVersionProbes == true
          and placement.cachesFailedReport == true
          and placement.weighsMemoryBudget == true
          and placement.memoryBudgetDefaultSet == false
          and placement.memoryBudgetRefusesPlacement == false
          and placement.loadFailCacheS <= placement.loadCacheS
          and placement.loadProbeTimeoutS <= 1.0
          and placement.movesExistingSessions == false
      }
    }
  }

  verification def MN_VER_06_S23_PerVerbUsageCounters {
    doc /*
      MN-REQ-06.21 — per-verb counters, counted once per command.
      In-process ops counted with errors and rows:
      tests/test_verb_usage.py::test_in_process_verbs_counted,
      ::test_error_outcome_counts_errors, ::test_unknown_op_counts_as_other;
      histogram keys and buckets: ::test_histogram_buckets;
      reset: ::test_reset_empties_counts;
      no double count under a serve trace:
      ::test_run_argv_inside_a_serve_trace_counts_once;
      in-process MCP feeds the tally serve_status reads, no leak:
      ::test_in_process_mcp_counts_same_tally,
      ::test_serve_status_verbs_in_process_no_leak;
      TCP serve counts once, on the serve:
      ::test_tcp_serve_counts_once_on_serve,
      ::test_serve_status_reads_serve_totals_when_up;
      admin report verbs block and refusals:
      ::test_admin_report_has_verbs_and_still_refuses.
      Request log nodes_touched:
      tests/test_request_log.py::test_nodes_touched_counts_write_and_read.
    */
    attribute verificationId : String = "MN-VER-06-S23";

    subject tally : VerbUsageTally;
    ref verbUsageMod : VerbUsageMod;

    objective perVerbUsageCounters {
      doc /* Implemented: in-process, in-process MCP and a loopback serve. */
      verify requirement perVerbUsageCountersReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_21_PerVerbUsageCounters;
      require constraint {
        tally.implemented == true
          and verbUsageMod.implemented == true
          and tally.noSessionIds == true
          and tally.inProcessMcpCounted == true
          and tally.tcpCountedOnServe == true
          and tally.tcpCountedOnMcpClient == false
          and tally.doubleCounts == false
          and tally.unmeasuredRowsAreNull == true
          and tally.histogramRawSamples == false
          and tally.serveStatusExposesAggregates == true
          and tally.adminReportExposesAggregates == true
      }
    }
  }

  verification def MN_VER_06_S14_SnapshotAcl {
    doc /*
      MN-REQ-06.16 — the session ACL persists in the snapshot as one
      comment line (#@ACL:) after @SNAP, and session_load restores it
      (including keep_id). @SNAP is version 2. A version 2 snapshot with
      no ACL line fails bad_snapshot. A version 1 snapshot loads ACL off
      and says so (@ACL: absent|off). A malformed ACL line fails the load.
      The bind stores a SHA-256 digest of the lease only, and the lease
      is never printed. Snapshot and manifest files are mode 0600 and are
      written atomically. A v1 file is backed up once to <file>.v1.bak
      (0600) before the first v2 write; the backup is never overwritten;
      v2 over v2 and first writes make no backup. No dual write. Rollback
      to 0.19.23 restores the .v1.bak files: writes after the upgrade are
      lost. A malformed bind (no lease digest, non-dict, no mission_id)
      fails bad_snapshot. No SemVer bump.
      Tests: tests/test_acl_snapshot.py::test_round_trip_keeps_enable_flag_grants_and_bind;
      ::test_format_1_snapshot_loads_with_acl_off;
      ::test_format_2_missing_acl_line_fails_bad_snapshot;
      ::test_snapshot_files_are_mode_0600_and_replace_loose_modes;
      ::test_bind_stores_only_a_digest_of_the_lease;
      ::test_reader_only_caller_is_refused_after_reload;
      ::test_keep_id_reload_restores_acl_and_fresh_id_does_too;
      ::test_malformed_acl_line_fails_closed;
      ::test_v1_file_is_backed_up_once_before_first_v2_write;
      ::test_v2_over_v2_and_first_write_create_no_backup;
      ::test_malformed_bind_in_file_fails_closed_bad_snapshot;
      tests/test_safe_upgrade.py::test_round_trip_keeps_id_acl_ttl_and_near_cap (manifest mode, no raw lease).
      tests/test_safe_upgrade.py::test_rollback_restore_rewrites_original_bytes_atomically (restore writes 0600, original bytes).
      Model: tests/test_sysml_acl_snapshot.py.
    */
    attribute verificationId : String = "MN-VER-06-S14";

    subject snap : SnapshotStore;

    objective snapshotAcl {
      verify snapshotAclReq;
      require constraint {
        snap.snapshotAcl.aclLinePersisted == true
          and snap.snapshotAcl.aclLineCommentPrefix == "#@ACL:"
          and snap.snapshotAcl.snapshotFormatVersion == 2
          and snap.snapshotAcl.snapshotFormatV1Loads == true
          and snap.snapshotAcl.aclRestoredOnLoad == true
          and snap.snapshotAcl.aclRestoredOnKeepIdLoad == true
          and snap.snapshotAcl.aclAbsentLoadsOff == true
          and snap.snapshotAcl.aclAbsentStat == "@ACL: absent|off"
          and snap.snapshotAcl.v2MissingAclFailsBadSnapshot == true
          and snap.snapshotAcl.aclMalformedFailsClosed == true
          and snap.snapshotAcl.aclLeaseNotPrinted == true
          and snap.snapshotAcl.bindStoresLeaseDigestOnly == true
          and snap.snapshotAcl.leaseDigestAlgorithm == "sha256"
          and snap.snapshotAcl.snapshotFileMode == "0600"
          and snap.snapshotAcl.atomicPrivateWrite == true
          and snap.snapshotAcl.v1BackupBeforeFirstV2Write == true
          and snap.snapshotAcl.v1BackupOnlyWhenFormat1 == true
          and snap.snapshotAcl.v1BackupName == ".v1.bak"
          and snap.snapshotAcl.v1BackupMode == "0600"
          and snap.snapshotAcl.v1BackupNeverOverwritten == true
          and snap.snapshotAcl.dualWriteV1 == false
          and snap.snapshotAcl.rollbackRestoresV1Backup == true
          and snap.snapshotAcl.rollbackLosesPostUpgradeWrites == true
          and snap.snapshotAcl.v2RefusedByOldBuild == true
          and snap.snapshotAcl.noSemVerBump == true
      }
    }
  }

  verification def MN_VER_04_S06_HousekeepEndpointIdentity {
    doc /*
      MN-REQ-04.12 — housekeep resolves edge endpoints by hid and
      nickname. prune dangling --apply (prune_rows) recomputes and
      refuses a referenced node. Nothing runs prune --apply by itself.
      prune orphans / prune stale were removed in 1.0 (#375). Runtime:
      tests/test_housekeep_endpoints.py.
    */
    attribute verificationId : String = "MN-VER-04-S06";

    subject housekeep : HousekeepSettle;

    objective housekeepEndpointIdentity {
      verify housekeepEndpointIdentityReq;
      require constraint {
        housekeep.endpointIdentityResolvesHid == true
          and housekeep.pruneApplyRefusesReferenced == true
          and housekeep.autoPruneApply == false
      }
    }
  }

  verification def MN_VER_04_S07_PinMapRelationAndDirectionFilters {
    doc /*
      MN-REQ-04.13 (#436, #437) — pin_map walk filters. relations keeps
      only edges of those types and the nodes reached through them; dir =
      out | in | both keeps only that direction; both apply during the
      walk, before max_rows, so a page fills with matching rows; unknown
      types and directions are refused by name; without them the reply is
      unchanged; the cue-list cursor ignores them; MCP and the gateway pass
      them through. Runtime:
      tests/test_pin_map_filters.py::test_relation_filter_keeps_only_that_type,
      ::test_direction_out_and_in,
      ::test_without_filters_reply_is_unchanged,
      ::test_filter_applies_before_max_rows,
      ::test_refusals,
      ::test_known_relation_with_no_edges_gives_the_seed,
      ::test_filters_leave_the_cue_list_cursor_alone,
      ::test_mcp_pin_map_takes_relations_and_dir;
      tests/test_mcp_gateway_transport.py::test_pin_map_filters_through_gateway.
    */
    attribute verificationId : String = "MN-VER-04-S07";

    subject pinMap : PinMapShapedRead;

    objective pinMapRelationDirectionFilters {
      verify pinMapRelationDirectionFiltersReq;
      require constraint {
        pinMap.relationFilter == true
          and pinMap.directionFilter == true
          and pinMap.filtersBeforeCaps == true
          and pinMap.filtersInCursorFingerprint == false
          and pinMap.unfilteredReplyUnchanged == true
          and pinMap.unknownRelationRefused == true
      }
    }
  }

  verification def MN_VER_04_S08_PinMapShortestPath {
    doc /*
      MN-REQ-04.14 (#439) — pin_map path mode. Given a cue and an end node,
      pin_map returns one shortest path within depth ("## Path hops=N",
      nodes then edges in path order) or "## Path none within=D"; the walk
      filters (relations, dir) apply; depth is clipped to max_depth with
      Truncation reason=depth; ends that name no node or several are
      refused not_found / cue_conflict, depth 0 limit_out_of_range, a bad
      direction invalid_direction, a cursor bad_cursor (a path is not
      paged); a search that runs out of budget says searched=partial with
      reason=path_budget instead of claiming none; MCP takes to. Runtime:
      tests/test_pin_map_path.py::test_shortest_path_any_edge,
      ::test_path_with_relation_filter_and_depth,
      ::test_direction_is_honoured,
      ::test_end_by_locator_and_depth_clip,
      ::test_refusals,
      ::test_budget_is_signalled,
      ::test_mcp_path.
    */
    attribute verificationId : String = "MN-VER-04-S08";

    subject pinMap : PinMapShapedRead;

    objective pinMapShortestPath {
      verify pinMapShortestPathReq;
      require constraint {
        pinMap.shortestPathMode == true
          and pinMap.pathSearchBudget == 200000
          and pinMap.allSimplePaths == false
      }
    }
  }

  verification def MN_VER_04_S09_DeclaredLocatorIndex {
    doc /*
      MN-REQ-04.15 (#444, #450) — declared locator index. A map line may
      declare up to 4 fields to index ("SCHEMA PART ; fields=id part_id name ;
      index=part_id"): never id, which is always indexed, and each key a field
      of the kind. A pin_map cue with that kind and a locator on a declared
      key reads the matching rows from the index, O(hits), instead of scanning
      every row of the kind; an undeclared key scans as before. The cue gives
      the same answer with or without the declaration. The declaration is
      written on the SCHEMA line of a saved session and is back after load,
      with the index rebuilt. An invalid declaration (id, a key that is not a
      field, more than 4 keys) refuses invalid_schema. Runtime:
      tests/test_declared_locator_index.py::test_declaration_parsed,
      ::test_cue_on_declared_key_is_lookup_not_scan,
      ::test_cue_on_undeclared_key_still_scans,
      ::test_cue_same_answer_without_declaration,
      ::test_declaration_survives_session_save_load,
      ::test_invalid_declaration_refuses_invalid_schema,
      ::test_invalid_declaration_refuses_on_cli_open.
    */
    attribute verificationId : String = "MN-VER-04-S09";

    subject cueMatch : BoundedMatchFind;

    objective declaredLocatorIndex {
      verify declaredLocatorIndexReq;
      require constraint {
        cueMatch.declaredLocatorIndex == true
      }
    }
  }

  verification def MN_VER_05_S11_FanoutClampBothDirections {
    doc /*
      MN-REQ-05.2 (#441) — max_fanout clamps incoming edges as well as
      outgoing ones, each direction on its own, with fanout_clamped and
      Truncation reason=fanout; a walk through a high in-degree hub stays
      bounded. Runtime:
      tests/test_pin_map_filters.py::test_inbound_hub_is_clamped_and_marked,
      ::test_walk_through_an_inbound_hub_is_bounded,
      ::test_outgoing_clamp_is_unchanged.
    */
    attribute verificationId : String = "MN-VER-05-S11";

    subject walk : ShapeWalk;

    objective fanoutClampBothDirections {
      verify queryFanoutCapsReq;
      require constraint {
        walk.fanoutClampsOutgoing == true
          and walk.fanoutClampsIncoming == true
      }
    }
  }

  verification def MN_VER_06_S11_ServeRequestIsolation {
    doc /*
      MN-REQ-06.13 — each memnet serve command keeps its own
      stdout, stderr, and exit_code. TCP and the product gateway
      (which forwards to that serve) share this rule. Capture is
      per request. Different sessions MAY run together
      (serialisesRequests=false).
    */
    attribute verificationId : String = "MN-VER-06-S11";

    subject tcp : TcpServeBridge;

    objective serveRequestIsolation {
      verify serveRequestIsolationReq;
      require constraint {
        tcp.requestOutputIsolated == true
          and tcp.serialisesRequests == false
      }
    }
  }

  verification def MN_VER_13_S01_RecallCommitTwoOperators {
    doc /*
      Runtime: tests/test_same_thing_absorb.py::test_parse_same_thing_set_is_commit_not_verb.
      MN-REQ-13.1 — two-operator cut (math skeleton; leftover goldfish).
      Honesty: operatorCount == 2;
      Commit.oneGate == true; RSV removed in 1.0 (#375);
      PinMapShapedRead true / BoundedMatchFind true (#73; the pin-map cue
      list since #376);
      Layer leftover retire-from-wheel (leftoverLayerDeleteThisPr == false;
      leftoverFogNested == false; leftoverArchiveOffLoad; ProductGqlGate
      rejectLayer). leftover_* parts live on MemNetArchive, off this load.
      All examination/test is paradox (pytest, MN-VER). Math: docs/grammar/math-skeleton.md.
    */
    attribute verificationId : String = "MN-VER-13-S01";

    subject system : MemNetSystem;

    objective twoOperators {
      verify twoOperatorsReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.recallCommit
          .operatorCount == 2
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.oneGate == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.absorbPathBOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.implemented == true
          // Note: shapedRead.find is the internal BoundedMatchFind engine part,
          // distinct from the removed find CLI/MCP verb (tests/test_bounded_match_find.py::test_find_verbs_are_gone).
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.find.implemented == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.emptySeedSkip == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.emptyCueIsOutline == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.outline.notAThirdOperator == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.cosineMetric == false
          and system.core.transport.inProcess.memory.sessions.gqlWire
            .productGate.rejectLayer == true
          and system.leftoverLayerDeleteThisPr == false
          and system.leftoverLayerMustNotNestOnProductPath == true
          and system.leftoverFogNested == false
          and system.leftoverArchiveOffLoad == true
      }
    }
  }

  verification def MN_VER_13_S02_RecallDoesNotAbsorb {
    doc /*
      Runtime: tests/test_hotspot_equivalence.py::test_absorb_then_recall_matches_cold.
      MN-REQ-13.2 / MN-REQ-04.8 — Recall SHALL NOT absorb. RelativeSeed /
      the pin-map cue list emit Q honestly; CueConflict on shaped emit when |Q|>1 (Q listed,
      cardinality visible; not a product command). Same name is a candidate
      only. SameThingAbsorb MAY collapse under Commit after that mark,
      distinct from ImportAbsorb. operatorCount stays 2. Neo4j cabinet
      stays archived (#187; not this absorb cut).
    */
    attribute verificationId : String = "MN-VER-13-S02";

    subject system : MemNetSystem;

    objective recallDoesNotAbsorbCommitMay {
      verify sameThingAbsorbReq;
      verify twoOperatorsReq;
      verify cueMultiRootHonestReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.recallCommit
          .operatorCount == 2
          and system.retiredNeo4jEnvIgnored == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.absorbs == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.silentMergeByName == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.llmCollapseInsideRecall == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.sameNameIsCandidateOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.absorbs == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.silentMergeByName == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.llmCollapseInsideRecall == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.sameNameIsCandidateOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.emitQHonestWhenMulti == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.seed.silentPickOneRoot == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.cueConflictOnMultiRoot == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.cueConflict.productCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.cueConflict.qListed == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.cueConflict.cardinalityVisible == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.cueConflict.silentPickOneRoot == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.walk.cueConflict.differentWorldThingsStayTwoRoots
            == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.find.cueConflict.productCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .recall.shapedRead.pinMap.cueConflict.productCommand == false
          and system.mcp.tools.leftoverNameConflictCommandNested == false
          and system.mcp.tools.leftoverMergeCommandNested == false
          and system.mcp.tools.leftoverAbsorbCommandNested == false
          and system.core.cli.leftoverNameConflictCommandNested == false
          and system.core.cli.pinMap.cueConflict.productCommand == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.afterCueConflictVisible == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.notAProductCommand == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThingAbsorbIsCommitRule == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.absorbPathBOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.notRecall == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.distinctFromImportAbsorb == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.matchByLabelsAndProps == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.leftoverMergeByIdForbidden == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.sameNameIsCandidateOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.differentWorldThingsRemainTwo == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.mintSecondNodeOnRename == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.akaOnSameNode == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.goldfishWritebackNaming == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.sameThing.implemented == false
      }
    }
  }

  verification def MN_VER_11_S17_CatalogModelSnap {
    doc /*
      Removed in 1.0 (#377): snap model (CLI) and snap_model (MCP) are gone
      with memnet.catalog_snap; MemNet keeps no SysML reader. A SysML tool
      maps its model to nodes and edges itself and writes them with mutate.
      This case now checks the catalog Snap is not nested; runtime:
      tests/test_cut_unused_verbs.py::test_snap_model_verb_is_gone,
      ::test_ingest_and_snap_mcp_tools_are_gone,
      ::test_sysml_reader_modules_are_gone.
      Was: MN-REQ-11.17 Snap(one model) → catalog + package interiors;
      look = pin_map; package grain; budget pre-check; caller gone rolls
      back; repeat same root replaces (11.17.1 to 11.17.5).
    */
    attribute verificationId : String = "MN-VER-11-S17";

    subject system : MemNetSystem;

    objective catalogSnapPackageGrain {
      verify catalogModelSnapReq;
      require constraint {
        system.pinMaps.leftoverCatalogSnap == false
          and system.pinMaps.leftoverSysmlDomain == false
          and system.core.cli.leftoverSnapModelNested == false
          and system.mcp.tools.leftoverSnapModelNested == false
          and system.core.cli.leftoverIngestSysmlNested == false
          and system.mcp.tools.leftoverIngestSysmlNested == false
          and system.core.cli.sessionList.requiresStoreKeyId == false
          and system.mcp.tools.sessionList.requiresStoreKeyId == false
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .operatorCount == 2
          and system.retiredNeo4jEnvIgnored == true
      }
    }
  }

  verification def MN_VER_01_S03_ExpireSaveConfigurable {
    doc /*
      MN-REQ-01.3 / 01.4 / 01.5 — TTL drops RAM. Expire session_save is on by default and configurable (specified, not
      implemented: the current code defaults to off). Verify MN-VER-17-S04 and
      MN-VER-17-S05 for the runtime defaults. Explicit save and expire-save are one
      blob. File until user drop; session_load restores RAM, including
      loadByKnownSid; not Neo4j. Leftover fog stays off ProjectMemNet load.
      Dashboard remains look-only.
      As of 0.22.8, single-node expire files live in
      MEMNET_EXPIRE_SNAPSHOT_DIR (runtime: tests/test_expire_save_keep.py); the implemented one store for all
      nodes is MN-VER-06-S30 (MN-REQ-06.27, implemented #431).
    */
    attribute verificationId : String = "MN-VER-01-S03";

    subject system : MemNetSystem;
    ref dashboard : MemNetUsageDashboard;

    objective expireSaveConfigurable {
      verify sessionTtlAndCapsReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.slidingTtl == true
          and system.core.transport.inProcess.memory.sessions.ramDropsOnTtl
            == true
          and system.core.transport.inProcess.memory.sessions.snap
            .saveOnExpireDefault == true
          and system.core.transport.inProcess.memory.sessions.snap
            .saveOnExpireConfigurable == true
          and system.core.transport.inProcess.memory.sessions.snap
            .fileUntilUserDrop == true
          and system.core.transport.inProcess.memory.sessions.snap
            .loadRestoresRam == true
          and system.core.transport.inProcess.memory.sessions.snap
            .notNeo4j == true
          and system.core.transport.inProcess.memory.sessions.snap
            .loadByKnownSid == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireMissHonest == true
          and system.core.transport.inProcess.memory.sessions.snap
            .explicitSaveAndExpireSaveOneBlob == true
          and system.core.cli.sessionLoad.loadByKnownSid == true
          and system.mcp.tools.sessionLoad.loadByKnownSid == true
          and system.core.transport.inProcess.memory.sessions.caps
            .saveOnExpireDefault == true
          and system.core.transport.inProcess.memory.sessions.caps
            .saveOnExpireConfigurable == true
          and system.core.cli.sessionSave.saveOnExpireDefault == true
          and system.core.cli.sessionSave.saveOnExpireConfigurable == true
          and system.core.cli.sessionSave.ramDropsAfterExpireSave == true
          and system.mcp.tools.sessionSave.saveOnExpireDefault == true
          and system.core.cli.sessionLoad.newIdDefault == true
          and system.core.cli.sessionLoad.keepIdOptional == true
          and system.core.cli.sessionLoad.ttlResetsOnLoad == true
          and system.leftoverFogNested == false
          and system.leftoverArchiveOffLoad == true
          and dashboard.httpImplemented == false
          and dashboard.tipIsFace == false
          and dashboard.agentWire == false
      }
    }
  }

  verification def MN_VER_01_S04_SnapshotLosslessRoundTrip {
    doc /*
      MN-REQ-01.9 / MN-REQ-05.3 / MN-REQ-05.4 — snapshot emit escapes
      splitlines separators (LF/CR/VT/FF/FS/GS/RS/NEL/LS/PS) plus
      pipe/backslash losslessly; undeclared RAM properties persist by
      snapshot SCHEMA widen; line_bytes is the escaped emitted line at
      save and load; mutate refuses a tag whose effective fields
      exceed max_fields (limit_exceeded|fields n/max) so save is never
      stricter than write; save fails closed; expire-save writes no
      unloadable file and keeps RAM on any save failure until explicit
      save or close; 0.19.18 snapshots still load; value_bytes is
      decoded raw UTF-8. Every session mutate accepts emits a snapshot
      that parses back to the same values
      (tests/test_snapshot_codec_property.py
      ::test_emitted_snapshot_parses_back_to_the_accepted_values); save
      does not re-parse by default and keeps the header, line-cap,
      value-cap and budget backstops; MEMNET_DEBUG_SNAPSHOT_VERIFY=1
      re-parses (tests/test_snapshot_reload_debug.py
      ::test_save_persist_checkpoint_and_copy_reparse_only_under_debug,
      ::test_value_over_the_value_cap_is_refused,
      ::test_line_over_the_line_cap_is_refused,
      ::test_schema_key_that_does_not_reload_is_refused,
      ::test_debug_refuses_a_session_that_would_not_reload,
      ::test_copy_of_a_session_that_would_not_reload_registers_nothing).
    */
    attribute verificationId : String = "MN-VER-01-S04";

    subject system : MemNetSystem;

    objective snapshotLosslessRoundTrip {
      verify snapshotLosslessRoundTripReq;
      verify consistentValueByteCapReq;
      verify consistentFieldCapReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.snap
            .losslessPropertyRoundTrip == true
          and system.core.transport.inProcess.memory.sessions.snap
            .failClosedUnsaveable == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireSaveUnsaveableNoFile == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireSaveFailureKeepsRam == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireSaveFailureCountsCap == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireSaveFailureWarnRetry == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireSaveFailureOverdueAccess == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireSaveFailureClearedBySaveOrClose == true
          and system.core.transport.inProcess.memory.sessions.snap
            .expireSaveOffDropsRam == true
          and system.core.cli.sessionSave.expireSaveFailureKeepsRam
            == true
          and system.core.transport.inProcess.memory.sessions.snap
            .legacy01918Load == true
          and system.core.transport.inProcess.memory.sessions.snap
            .escapeLfCrPipeBackslash == true
          and system.core.transport.inProcess.memory.sessions.snap
            .splitlinesSeparatorsEscaped == true
          and system.core.transport.inProcess.memory.sessions.snap
            .recordSplitLfOnly == true
          and system.core.transport.inProcess.memory.sessions.snap
            .persistUndeclaredProperties == true
          and system.core.transport.inProcess.memory.sessions.snap
            .idColumnWidenedWhenAbsent == true
          and system.core.transport.inProcess.memory.sessions.snap
            .lineBytesOnEmittedLine == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.statementSplitLfOnly == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.labelMatchCaseFold == true
          and system.core.cli.sessionSave.failClosedUnsaveable == true
          and system.core.cli.sessionLoad.legacy01918Load == true
          and system.core.transport.inProcess.memory.sessions.caps
            .valueBytesOnDecodedRaw == true
          and system.core.transport.inProcess.memory.sessions.caps
            .gqlMutateEnforcesValueBytes == true
          and system.core.transport.inProcess.memory.sessions.caps
            .gqlMutateEnforcesMaxFields == true
          and system.core.transport.inProcess.memory.sessions.caps
            .saveUsesSameFieldCountAsMutate == true
          and system.core.transport.inProcess.memory.sessions.snap
            .saveNeverStricterThanMutate == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.gqlFieldsHardCap == true
      }
    }
  }

  verification def MN_VER_01_S05_SessionLifecycleAclWho {
    doc /*
      Runtime: tests/test_acl.py.
      MN-REQ-01.10 — session save / load-into-ACL / close who-check when
      session ACL is enabled. --caller / MEMNET_CALLER. Same codes.
    */
    attribute verificationId : String = "MN-VER-01-S05";

    subject system : MemNetSystem;

    objective sessionLifecycleAclWho {
      verify sessionLifecycleAclWhoReq;
      require constraint {
        system.core.cli.sessionSave.acceptsCaller == true
          and system.core.cli.sessionSave.aclWhoWhenEnabled == true
          and system.core.cli.sessionLoad.acceptsCaller == true
          and system.core.cli.sessionLoad.aclWhoWhenEnabled == true
          and system.core.cli.sessionClose.acceptsCaller == true
          and system.core.cli.sessionClose.aclWhoWhenEnabled == true
          and system.core.transport.inProcess.memory.sessions.caps
            .sessionSaveLoadCloseAclWho == true
      }
    }
  }

  verification def MN_VER_01_S06_SessionCopy {
    doc /*
      MN-REQ-01.11 — session copy --from <sid>. Runtime:
      tests/test_session_copy.py
      ::test_copy_reads_equal_the_source_where_save_then_load_reorders,
      ::test_copy_equals_source_after_random_writes,
      ::test_copy_mints_the_next_id_the_source_would_mint,
      ::test_reply_shape_and_no_source_id,
      ::test_copy_is_a_write_for_serve_retry,
      ::test_source_clocks_and_marks_are_untouched_and_copy_gets_fresh_clocks,
      ::test_expired_source_is_refused_and_left_in_place,
      ::test_missing_source_is_not_found_without_echo,
      ::test_failed_consistency_check_registers_nothing_and_releases_the_slot,
      ::test_cap_refuses_when_the_only_victim_is_the_source,
      ::test_cap_evicts_another_session_not_the_source,
      ::test_cap_without_evict_dir_refuses,
      ::test_acl_who_check_and_acl_copied,
      ::test_concurrent_writes_do_not_tear_the_copy,
      ::test_copy_and_source_are_independent,
      ::test_cap_overrides_and_product_are_copied,
      ::test_copy_is_dirty_from_birth_under_persist_full,
      ::test_mcp_session_copy_tool,
      ::test_gateway_checks_ownership_of_the_copy_source;
      tests/test_session_copy_one_instant.py (copies taken while writers
      run hold the source at one write boundary, write state included).
    */
    attribute verificationId : String = "MN-VER-01-S06";

    subject system : MemNetSystem;

    objective sessionCopy {
      verify sessionCopyReq;
      require constraint {
        system.core.cli.sessionCopy.implemented == true
          and system.core.cli.sessionCopy.writesFile == false
          and system.core.cli.sessionCopy.buildsThroughSnapshotText == false
          and system.core.cli.sessionCopy.readsEqualSource == true
          and system.core.cli.sessionCopy.touchesSource == false
          and system.core.cli.sessionCopy.dropsOverdueSource == false
          and system.core.cli.sessionCopy.evictsSource == false
          and system.core.cli.sessionCopy.registersOnlyAfterCheck == true
          and system.core.cli.sessionCopy.copiesAcl == true
          and system.core.cli.sessionCopy.independentOfSource == true
          and system.core.cli.sessionCopy.mustNotEchoSid == true
          and system.core.cli.sessionCopy.aclWhoWhenEnabled == true
          and system.core.cli.sessionCopy.gatewayOwnsSourceFrom == true
      }
    }
  }

  verification def MN_VER_03_S01_HonourWherePredicate {
    doc /*
      MN-REQ-03.4 — MATCH WHERE SET/DELETE honours the predicate or
      refuses unsupported_predicate with nothing applied.
    */
    attribute verificationId : String = "MN-VER-03-S01";

    subject system : MemNetSystem;

    objective honourWherePredicate {
      verify honourWherePredicateReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.honourWhereOrRefuse == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.whereTrueEdgeDeleteKept == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.matchMapEqualityKept == true
      }
    }
  }

  verification def MN_VER_05_S01_ConsistentValueByteCap {
    doc /*
      MN-REQ-05.3 — one decoded value_bytes cap; knob MEMNET_MAX_VALUE_BYTES;
      default 32768 (#238); GQL mutate refuses over-cap.
    */
    attribute verificationId : String = "MN-VER-05-S01";

    subject system : MemNetSystem;

    objective consistentValueByteCap {
      verify consistentValueByteCapReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .envMaxValueBytes == "MEMNET_MAX_VALUE_BYTES"
          and system.core.transport.inProcess.memory.sessions.caps
            .maxValueBytesDefault == 32768
          and system.core.transport.inProcess.memory.sessions.caps
            .valueBytesOnDecodedRaw == true
          and system.core.transport.inProcess.memory.sessions.caps
            .gqlMutateEnforcesValueBytes == true
          and system.core.transport.inProcess.memory.sessions.caps
            .lineBytesOnEmittedLine == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.gqlValueBytesHardCap == true
      }
    }
  }

  verification def MN_VER_05_S02_ConsistentFieldCap {
    doc /*
      MN-REQ-05.4 / MN-REQ-01.9 — one effective-field cap; default 64;
      knob MEMNET_MAX_FIELDS; mutate refuses over-cap with
      limit_exceeded|fields n/max and writes nothing; save uses the
      same helper (save never stricter than write); snapshot load of
      a SCHEMA over the cap refuses loudly; snapshot_unsaveable stays
      the save backstop. Tests: tests/test_field_cap.py.
    */
    attribute verificationId : String = "MN-VER-05-S02";

    subject system : MemNetSystem;

    objective consistentFieldCap {
      verify consistentFieldCapReq;
      verify snapshotLosslessRoundTripReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .envMaxFields == "MEMNET_MAX_FIELDS"
          and system.core.transport.inProcess.memory.sessions.caps
            .maxFieldsDefault == 64
          and system.core.transport.inProcess.memory.sessions.caps
            .gqlMutateEnforcesMaxFields == true
          and system.core.transport.inProcess.memory.sessions.caps
            .saveUsesSameFieldCountAsMutate == true
          and system.core.transport.inProcess.memory.sessions.snap
            .saveNeverStricterThanMutate == true
          and system.core.transport.inProcess.memory.sessions.snap
            .sharedEffectiveFieldCount == true
          and system.core.transport.inProcess.memory.sessions.recallCommit
            .commit.mutate.gqlFieldsHardCap == true
      }
    }
  }

  verification def MN_VER_05_S03_SessionCapEvictOldestTouch {
    doc /*
      MN-REQ-05.5 R1 (released in 0.19.26) — at MEMNET_MAX_SESSIONS on open
      or load, after purge_expired, evict the live session with the oldest
      last touch, ordered by (modified_at, touch_seq). Any caller read in
      READ-SURFACES and any write is a touch; reads in NON-TOUCH-READS and
      saves in MAINTENANCE-SAVES are not. Open is the first touch.
      Runtime checks:
      tests/test_session_evict.py::test_evicts_oldest_touched_first,
      ::test_reads_and_writes_are_touches,
      ::test_non_touch_reads_do_not_touch (parametrized over NON_TOUCH_READS),
      ::test_maintenance_save_is_not_a_touch (parametrized over the saves
      reachable from tests),
      ::test_never_read_earliest_open_is_victim,
      ::test_caller_read_is_a_touch_and_moves_lru_pick (parametrized over
      READ_SURFACES),
      ::test_tie_touch_order_a_then_b_evicts_a,
      ::test_tie_touch_order_b_then_a_evicts_b,
      ::test_open_assigns_touch_seq,
      ::test_victim_order_compares_modified_at_as_instant.
      Open as first touch (read-touch regression):
      tests/test_read_touch_regression.py::test_open_stamps_first_touch.
      Presence and surface-list sync: the sysml session-evict sync module
      in tests/ (not an xfail runtime file).
    */
    attribute verificationId : String = "MN-VER-05-S03";

    subject system : MemNetSystem;

    objective sessionCapEvictOldestTouch {
      doc /*
        Runtime: tests/test_session_evict.py (oldest-touch order, touch
        semantics, admin reads not touches). Status guard only below.
      */
      verify sessionCapEvictLruReq;
      verify sessionTtlAndCapsReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .evictShipped == true
      }
    }
  }

  verification def MN_VER_05_S04_SessionCapEvictSaveFirst {
    doc /*
      MN-REQ-05.5 R2 (shipped) — the victim is saved to its snapshot first
      (temp file, fsync, rename, fsync dir; 0600; @SNAP v2 with the ACL),
      then dropped from RAM. The victim lock is held from pick through
      save, drop and registry removal. A crash after fsync and before drop
      leaves a complete snapshot. A failed save never drops RAM. Runtime checks
      : tests/test_session_evict.py::
      test_victim_saved_before_drop_atomic_fsync,
      ::test_victim_lock_held_from_pick_through_drop,
      ::test_crash_after_fsync_before_drop_is_restorable,
      ::test_failed_save_never_drops_ram,
      ::test_failed_evict_save_is_not_a_touch,
      ::test_mutate_waiting_on_dropped_victim_is_refused_not_lost,
      ::test_dir_fsync_io_failure_keeps_victim_live,
      ::test_eio_on_evict_save_keeps_victim_live_via_real_write,
      ::test_unsupported_dir_fsync_errno_save_succeeds,
      ::test_real_dir_fsync_io_error_raises,
      ::test_session_save_eio_is_clean_err_not_internal.
    */
    attribute verificationId : String = "MN-VER-05-S04";

    subject system : MemNetSystem;

    objective sessionCapEvictSaveFirst {
      doc /*
        Runtime: tests/test_session_evict.py (save before drop, victim lock,
        crash safety, failed save keeps RAM). Status guard only below.
      */
      verify sessionCapEvictLruReq;
      verify saveSessionSnapshotReq;
      verify snapshotLosslessRoundTripReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .evictShipped == true
      }
    }
  }

  verification def MN_VER_05_S05_SessionCapEvictSkipUnsaveable {
    doc /*
      MN-REQ-05.5 R3 (shipped) — an unsaveable candidate (snapshot_unsaveable,
      over cap, write error) stays live and the next-oldest is tried. No
      auto-drop; the count is reported as sessions_unsaveable_held on
      serve_status and surfaced to admin. Runtime checks:
      tests/test_session_evict.py::test_unsaveable_victim_skipped_next_oldest_tried,
      ::test_unsaveable_held_counted_on_serve_status,
      ::test_unsaveable_held_count_returns_to_zero_after_save,
      ::test_unsaveable_held_count_returns_to_zero_after_close.
    */
    attribute verificationId : String = "MN-VER-05-S05";

    subject system : MemNetSystem;

    objective sessionCapEvictSkipUnsaveable {
      doc /*
        Runtime: tests/test_session_evict.py (skip and count). Status guard
        only below.
      */
      verify sessionCapEvictLruReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .evictShipped == true
      }
    }
  }

  verification def MN_VER_05_S06_SessionCapEvictNoneEvictable {
    doc /*
      MN-REQ-05.5 R4 (shipped) — cap full and no evictable candidate: refuse
      with code limit_exceeded and the message "all sessions are in use";
      nothing is dropped. No snapshot dir means refuse, no eviction; with the
      dir set the same full cap evicts (positive control). The snapshot dir
      and its alias must agree or start refuses (config_conflict). Concurrent
      opens at cap=2: the two opens that pick a victim each succeed, late
      opens are refused while the victims are mid-save, count <= cap throughout.
      Runtime checks : tests/test_session_evict.py::
      test_all_in_use_refusal_drops_nothing,
      ::test_cap_full_with_snapshot_dir_evicts_oldest,
      ::test_no_snapshot_dir_refuses_without_eviction,
      ::test_snapshot_dir_alias_conflict_refuses,
      ::test_cap_two_concurrent_opens_one_victim_per_slot,
      ::test_claim_released_when_open_fails_after_claim,
      ::test_claim_released_when_load_fails_after_claim,
      ::test_serve_status_reports_config_conflict_by_code_only.
    */
    attribute verificationId : String = "MN-VER-05-S06";

    subject system : MemNetSystem;

    objective sessionCapEvictNoneEvictable {
      doc /*
        Runtime: tests/test_session_evict.py (refusal, no snapshot dir,
        concurrent opens). Status guard only below.
      */
      verify sessionCapEvictLruReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .evictShipped == true
      }
    }
  }

  verification def MN_VER_05_S07_SessionCapEvictExemptSelfAndLocked {
    doc /*
      MN-REQ-05.5 R5 (shipped) — exempt from eviction: the session being
      opened or loaded; a session with an open bind; a session with live
      writes (session lock held by an in-flight mutate or commit). No touch
      window (LATER, not modelled). Runtime checks : tests/test_session_evict.py::
      test_session_being_loaded_is_not_evicted,
      ::test_write_locked_session_exempt, ::test_open_bind_exempt.
    */
    attribute verificationId : String = "MN-VER-05-S07";

    subject system : MemNetSystem;

    objective sessionCapEvictExemptSelfAndLocked {
      doc /*
        Runtime: tests/test_session_evict.py (exemption set). Status guard
        only below.
      */
      verify sessionCapEvictLruReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .evictShipped == true
      }
    }
  }

  verification def MN_VER_05_S08_SessionCapEvictReportNameNotId {
    doc /*
      MN-REQ-05.5 R6 (shipped) — the caller result carries no cap and no
      eviction field. Admin serve_status reports the evicted session by name
      or tag only, never a real mn_ id, plus the sessions_evicted counter
      (ServeStatusLook on MemNetUsageDashboard, outside MemNetSystem; the
      counter is checked by its deploy attribute, not here). Runtime checks
      : tests/test_session_evict.py::
      test_caller_result_has_no_eviction_field,
      ::test_open_and_load_results_carry_no_cap_fields,
      ::test_admin_report_names_victim_never_mn_id.
    */
    attribute verificationId : String = "MN-VER-05-S08";

    subject system : MemNetSystem;

    objective sessionCapEvictReportNameNotId {
      doc /*
        Runtime: tests/test_session_evict.py (caller silence, admin naming).
        Status guard only below.
      */
      verify sessionCapEvictLruReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .evictShipped == true
      }
    }
  }

  verification def MN_VER_05_S09_SessionCapEvictLoadRestores {
    doc /*
      MN-REQ-05.5 R7 (shipped) — a later session_load restores the evicted
      session from its snapshot: same ACL. The load is a touch with a fresh
      TTL; the reopened session returns restored=true and emits no alerts.
      Rows and edges survive. The lost-lease refusal (mutate rid=,
      lease_lost) is removed in 1.0 with neighbourhood reserves (#375).
      Runtime checks: tests/test_session_evict.py::
      test_restore_keeps_rows_edges_and_acl,
      ::test_reopen_restored_true_no_alerts,
      ::test_load_is_touch_with_fresh_ttl,
      ::test_touch_seq_not_in_snapshot_fresh_on_load.
    */
    attribute verificationId : String = "MN-VER-05-S09";

    subject system : MemNetSystem;

    objective sessionCapEvictLoadRestores {
      doc /*
        Runtime: tests/test_session_evict.py (restore fidelity, ACL,
        restored flag, fresh TTL). Status guard only below.
      */
      verify sessionCapEvictLruReq;
      verify loadSessionSnapshotReq;
      verify snapshotAclReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .evictShipped == true
      }
    }
  }

  verification def MN_VER_05_S10_LiveSessionLimits {
    doc /*
      MN-REQ-05.6 — change a live session's TTL and caps. Runtime:
      tests/test_session_live_limits.py
      ::test_lower_ttl_restarts_clock_and_slides_by_new_ttl,
      ::test_lowered_ttl_never_makes_the_session_overdue_at_the_call,
      ::test_raise_ttl_survives_sliding_renew_and_save_load,
      ::test_row_cap_raise_lower_and_enforce,
      ::test_row_cap_below_usage_refuses_and_drops_nothing,
      ::test_byte_cap_lower_enforce_and_below_usage,
      ::test_bad_values_refuse_and_change_nothing,
      ::test_default_clears_the_lim_line_and_file_is_byte_identical,
      ::test_real_0_20_8_reader_loads_a_file_with_lim,
      ::test_malformed_lim_line_is_bad_snapshot,
      ::test_expire_snapshot_carries_limits_and_reloads,
      ::test_evict_snapshot_carries_limits_and_reloads,
      ::test_checkpoint_restart_restores_ttl_and_caps,
      ::test_upgrade_prepare_restore_keeps_clocks_ttl_and_caps,
      ::test_acl_mutate_grant_needed_to_set_pin_map_to_read,
      ::test_sliding_renew_racing_set_limits_never_keeps_an_old_ttl_expiry,
      ::test_gateway_set_limits_on_a_foreign_session_is_forbidden.
    */
    attribute verificationId : String = "MN-VER-05-S10";

    subject system : MemNetSystem;

    objective liveSessionLimits {
      verify liveSessionLimitsReq;
      verify snapshotLosslessRoundTripReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsShipped == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsEffectiveIsMinOfOverrideAndProcess == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsAboveProcessCapAllowed == false
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsBelowUsageRefuses == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsDropsRows == false
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsAllOrNothing == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsTtlRestartsAtCall == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsSlideAtomic == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsLineOnlyWhenSet == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsMalformedFailsClosed == true
          and system.core.transport.inProcess.memory.sessions.caps
            .liveLimitsOldReaderLoadsProcessCaps == true
      }
    }
  }

  verification def MN_VER_06_S06_StorageRoles {
    doc /*
      storageRole only where bytes outlive the call: working_memory,
      file_snapshot. Explicit save and expire-save are one blob. No
      durable cabinet ships (durableCabinetShipped=false), so there is no
      cabinet_ego role. Neo4j cabinet is archived. MEMNET_NEO4J_* is ignored.
      Archive stays off load.
    */
    attribute verificationId : String = "MN-VER-06-S06";

    subject system : MemNetSystem;

    objective storageRolesPinned {
      verify inProcessPrimaryReq;
      verify durableStoreBehindMemNetReq;
      verify saveSessionSnapshotReq;
      verify sessionTtlAndCapsReq;
      require constraint {
        system.core.transport.inProcess.memory.sessions.store
            .storageRole == "working_memory"
          and system.core.transport.inProcess.memory.sessions.snap
            .storageRole == "file_snapshot"
          and system.core.transport.inProcess.memory.sessions.snap
            .explicitSaveAndExpireSaveOneBlob == true
          and system.durableCabinetShipped == false
          and system.retiredNeo4jEnvIgnored == true
          and system.leftoverArchiveOffLoad == true
      }
    }
  }

  // --- Verification usages (traceability anchors) ---

  verification multitaskModeGroupVerify : MN_VER_12_G00_MultitaskModeGroup;
  verification relevanceGateVerify : MN_VER_12_S01_RelevanceGate;
  verification sharedStoreTransportVerify : MN_VER_12_S02_SharedStoreTransport;
  verification sharedSessionPinMapVerify : MN_VER_12_S03_SharedSessionPinMap;
  verification mintParentTaskVerify : MN_VER_12_S04_MintParentTask;
  verification scopeDelegateEndTurnVerify : MN_VER_12_S05_ScopeDelegateEndTurn;
  verification workerScopedTurnVerify : MN_VER_12_S06_WorkerScopedTurn;
  verification parentReconcileVerify : MN_VER_12_S07_ParentReconcile;
  verification settleMissionTaskVerify : MN_VER_12_S08_SettleMissionTask;
  verification noAssumeReserveVerify : MN_VER_12_S09_NoAssumeReserveIngest;
  verification sharedSessionReceiveVerify : MN_VER_12_S10_SharedSessionReceive;
  verification separateSessionImportVerify : MN_VER_12_S11_SeparateSessionImport;
  verification importGuardHookVerify : MN_VER_12_S12_ImportGuardHook;
  verification asyncParallelDisjointVerify : MN_VER_12_S13_AsyncParallelDisjoint;
  verification cheapLlmImportGuardVerify
    : MN_VER_12_S14_CheapLlmImportGuard;
  verification graphglotParseThenGateVerify
    : MN_VER_09_S01_GraphGlotParseThenGate;
  verification parameterUnsupportedVerify
    : MN_VER_09_S02_ParameterUnsupported;
  verification boundedMatchFindNotShippedVerify
    : MN_VER_04_S01_BoundedMatchFindNotShipped;
  verification relativeSeedWalksFromQVerify
    : MN_VER_04_S02_RelativeSeedWalksFromQ;
  verification sessionOutlineEmptyCueVerify
    : MN_VER_04_S03_SessionOutlineEmptyCue;
  verification peakLLastResortVerify
    : MN_VER_04_S04_PeakLLastResort;
  verification pinMapOrderFromObservablesVerify
    : MN_VER_04_S05_PinMapOrderFromObservables;
  verification idNotRequiredOnWireVerify
    : MN_VER_02_S01_IdNotRequiredOnWire;
  verification cousinPointingContrastVerify
    : MN_VER_02_S02_CousinPointingContrast;
  verification targetCommandListNoRequiredIdVerify
    : MN_VER_07_S01_TargetCommandListNoRequiredId;
  verification recallCommitTwoOperatorsVerify
    : MN_VER_13_S01_RecallCommitTwoOperators;
  verification def MN_VER_14_S01_WhereRangeComparison {
    doc /*
      MN-REQ-14.1 (implemented) — < > <= >= in a node WHERE (bare or
      inline) and in a relationship WHERE, with SET and with DELETE, touch
      exactly the matching records and no others
      (tests/test_range_where.py::test_node_range_set_one_match,
      ::test_node_range_delete_one_match,
      ::test_relationship_range_set_updates_every_match,
      ::test_relationship_range_delete_one_match); a node WHERE that
      matches none is refused not_found, more than one cue_conflict
      (::test_node_range_zero_hits_not_found,
      ::test_node_range_many_hits_cue_conflict); a relationship WHERE ...
      DELETE that matches none is refused not_found, more than one
      cue_conflict (::test_relationship_range_delete_cardinality); a right
      operand that is a property, a $param, a boolean, null or a bare word,
      a literal on the left, or a relationship DELETE WHERE on a.* / b.*
      is refused unsupported_predicate (::test_range_bad_operand_refused,
      ::test_range_literal_on_left_refused,
      ::test_relationship_range_refused_unsupported); a range on id (n.id,
      r.id), number or string operand, bare or under AND / OR / NOT, is
      refused unsupported_predicate with rows and session text unchanged
      apart from the #@IDHW: line, while equality on id and a range on
      another field still work
      (tests/test_id_opaque_range.py::test_node_id_range_refused_unchanged,
      ::test_relationship_id_range_refused_unchanged,
      ::test_id_equality_still_works,
      ::test_range_on_non_id_field_still_honoured); a field is numeric iff
      it fully reads as a number; numbers compare as numbers, strings by
      code point; a missing property, an empty value, or a number literal
      against an odd field (1e999, NaN, "-", " 5") does not match
      (tests/test_range_where.py::test_range_no_match_is_not_found);
      NOT over a no-match stays no match; nothing is written on a refusal.
      Type refusal (where_type_mismatch, exit 1, nothing written): a
      quoted number operand is refused at parse, also with no numeric
      data, nested, inline and on a relationship, while a range on id
      stays unsupported_predicate and '' / ' 5' stay strings
      (tests/test_range_type_refusal.py::test_quoted_number_operand_refused,
      ::test_quoted_number_refused_without_numeric_data,
      ::test_quoted_number_refused_nested,
      ::test_quoted_number_refused_inline_where,
      ::test_quoted_number_cli_exact_line,
      ::test_range_on_id_stays_unsupported_predicate,
      ::test_empty_and_space_operands_stay_strings,
      ::test_relationship_quoted_number_refused;
      tests/test_range_where.py::test_range_quoted_number_operand_refused);
      a quoted string against a stored number is refused when evaluated,
      whatever the sibling order, and one numeric row refuses the whole
      statement (tests/test_range_type_refusal.py::test_quoted_string_vs_stored_number_refused,
      ::test_one_numeric_row_refuses_whole_statement,
      ::test_mismatch_refused_whatever_sibling_order,
      ::test_mismatch_refused_inline_where, ::test_mismatch_cli_exact_line,
      ::test_relationship_mismatch_refused;
      tests/test_range_where.py::test_range_string_vs_numeric_field_refused);
      the kept no-match cases stay not_found, a number literal skips
      placeholders and equality stays exact text
      (tests/test_range_type_refusal.py::test_kept_unknown_is_not_found,
      ::test_number_literal_skips_placeholders,
      ::test_equality_is_exact_text) (typed-walk --where was a WHERE
      surface too until it was removed in 1.0, #376);
      agent MATCH ... RETURN stays product-gated
      (tests/test_range_where.py::test_range_return_refused_product_gate); the CLI mutate path
      honours a range (::test_run_argv_mutate_range_where). A stored rowRev
      such as '000124' is numeric, so it compares with a number literal
      (n.rowRev > 123); a quoted operand is refused where_type_mismatch
      (tests/test_range_type_refusal.py::test_row_rev_compares_with_a_number_literal,
      ::test_quoted_number_cli_exact_line). A non-finite
      field still matches through a true OR sibling and never under AND
      (tests/test_range_where_nonfinite_or.py::test_non_finite_hit_through_true_or_sibling,
      ::test_non_finite_under_and_with_true_sibling_no_match).
      Behaviour: BoardWakeRead, RangeWhereCompare.
      Before (bb4a4dc) the statement was refused unsupported_predicate.
      Runtime tests: tests/test_range_where.py, tests/test_id_opaque_range.py,
      tests/test_range_type_refusal.py.
    */
    attribute verificationId : String = "MN-VER-14-S01";

    subject system : MemNetSystem;

    objective atelierBoardS01 {
      doc /* Implemented: tests/test_range_where.py and tests/test_id_opaque_range.py assert the range WHERE rules. */
      verify whereRangeComparisonReq;
      verify honourWherePredicateReq;
    }
  }

  verification def MN_VER_14_S02_PagedReadsPastCap {
    doc /*
      MN-REQ-14.2 (PROPOSAL, PARKED for Elon's review) — on a session of
      more than 50 matching rows, repeated reads by cursor or since-filter
      return every row once, in order, each page at most the cap
      (config.py::DEFAULT_QUERY_MAX_ROWS), with agent RETURN still forbidden
      (gql_parse_front.py::_FORBIDDEN). Not accepted; shape only until reviewed.
      Elon's since-filter (keyset paging on 14.1, more-rows flag, unique
      increasing key) is a NOTE on the leaf, not yet this case.
      Behaviour: BoardWakeRead.
    */
    attribute verificationId : String = "MN-VER-14-S02";

    subject system : MemNetSystem;

    objective atelierBoardS02 {
      doc /* PROPOSAL: no runtime test yet; model-level trace only. */
      verify pagedReadsPastCapReq;
    }
  }

  verification def MN_VER_14_S03_TypedDirectedWalks {
    doc /*
      MN-REQ-14.3 (removed in 1.0, #376; built for owner issue #247 items
      1-3) — memnet query typed-walk and MCP typed_walk are gone: the CLI
      verb exits 2 and the MCP tool list has no typed_walk
      (tests/test_bounded_match_find.py::test_find_verbs_are_gone).
      pin-map is the one read; a caller that walked one edge type sends
      pin_map with a cue and depth instead. What stays and is still
      checked: the store's adjacency index, kept across every write,
      rollback, load and restore and never written to a snapshot.
      Adjacency index (kept): tests/test_walk_index.py::test_typed_edges_by_type_and_direction,
      ::test_adj_after_create_delete_and_relationship_set,
      ::test_adj_after_detach_delete, ::test_adj_after_rename_and_rename_merge,
      ::test_adj_after_same_thing_absorb,
      ::test_verify_flags_in_place_endpoint_edit_and_reindex_repairs,
      ::test_adj_after_snapshot_save_load, ::test_adj_after_checkpoint_restore,
      ::test_adj_after_bypass_guard_rollback,
      ::test_adj_survives_copy_deepcopy_pickle,
      ::test_index_is_never_written_to_a_snapshot,
      ::test_seeded_random_op_sequence_keeps_adjacency,
      ::test_legacy_raw_relation_spelling_is_indexed_standard,
      ::test_refused_batch_rollback_is_order_exact,
      ::test_refused_batch_rollback_keeps_hops_from_both_ends.
      Refused update batch undo by pre-batch snapshots, never rename_id
      (any id spelling, merge=true onto a free id, real refusal code,
      only #@IDHW: may differ):
      tests/test_order_invariant.py::test_refused_rename_of_dashed_id_rolls_back,
      ::test_refused_rename_and_merge_keep_i1,
      ::test_refused_merge_onto_free_id_rolls_back;
      tests/test_batch_rollback.py::test_refused_update_batch_restores_pre_batch_state
      (snapshot text, write_order, nicknames, verify_indexes, save and
      reload, later writes equal a twin where the batch never ran),
      ::test_numeric_suffix_target_burns_only_the_high_water,
      ::test_change_count_moves_forward_on_rollback,
      ::test_cli_update_refused_batch_rolls_back,
      ::test_undo_failure_is_loud_and_leaves_indexes_consistent,
      ::test_refused_update_batch_rollback_fuzz (25 fixed seeds).
      Node handles (h_ + MAC, still taken by query follow) moved to
      memnet.handles: tests/test_handles.py::test_handle_is_opaque_and_resolves_in_its_session,
      ::test_handle_from_other_session_is_stale,
      ::test_deleted_node_handle_is_stale,
      ::test_handle_stable_across_save_and_load.
      Runtime tests: tests/test_walk_index.py, tests/test_handles.py,
      tests/test_bounded_match_find.py.
    */
    attribute verificationId : String = "MN-VER-14-S03";

    subject system : MemNetSystem;

    objective atelierBoardS03 {
      doc /* Removed in 1.0 (#376): tests/test_bounded_match_find.py asserts the verb is gone; tests/test_walk_index.py and tests/test_handles.py assert what stays. */
      verify typedDirectedWalksReq;
    }
  }

  verification def MN_VER_14_S04_IdIndexAndLinearLoad {
    doc /*
      MN-REQ-14.4 (implemented) — MemStore keeps a nickname index
      (RecordTable, mem_store.py::RecordTable), kept on every write, rollback,
      rename, save / load and checkpoint restore, never stored, with
      verify_indexes() empty after each
      (tests/test_id_index.py::test_index_after_create through
      ::test_seeded_random_op_sequence_keeps_index); a lookup through it
      returns the same rows in the same order as a full scan, duplicate
      nicknames included, and a pin-map cue by an id locator gives the same result
      as the old walk (::test_find_by_id_locator_uses_index); the field
      cap is decided without a row walk
      (::test_single_line_mutate_does_not_walk_rows_for_field_cap,
      ::test_over_cap_write_still_refused_on_large_session); minted ids
      are only checked to be unique among live rows and never minted
      again after a delete, a refused batch, save / load or restore
      (::test_mint_does_not_reuse_deleted_edge_id,
      ::test_mint_never_reuses_across_snapshot_save_load,
      ::test_mint_never_reuses_across_checkpoint_restore,
      ::test_mint_after_refused_bypass_and_gate_batches,
      ::test_mint_skips_live_chosen_ids); no value or order of an id is
      asserted. Pass bars (tests/test_id_index_perf.py): resolve_one and
      match_nickname at most 0.02 ms per call at 5,000 rows
      (::test_resolve_one_is_constant_time,
      ::test_match_nickname_is_constant_time); snapshot load of 8,000
      rows at most 8 x the 2,000-row time, linear not quadratic
      (::test_snapshot_load_is_linear); every loaded edge end resolves
      (::test_loaded_snapshot_edges_resolve). Before (bb4a4dc): lookup
      scanned every row, 1.2-1.7 ms at 31k; 31k load 34.9 s, quadratic.
      Results, order and evict/restore fidelity (MN-VER-05-S09)
      unchanged. Runtime tests: tests/test_id_index.py,
      tests/test_id_index_perf.py.
      Behaviour: SessionLoadLinear.
    */
    attribute verificationId : String = "MN-VER-14-S04";

    subject system : MemNetSystem;

    objective atelierBoardS04 {
      doc /* Implemented: tests/test_id_index.py and tests/test_id_index_perf.py assert the index and linear load. */
      verify idIndexAndLinearLoadReq;
      verify loadSessionSnapshotReq;
    }
  }

  verification def MN_VER_14_S05_RaisableSessionRecordCap {
    doc /*
      MN-REQ-14.5 (amended, opt-in per session; runtime tests follow in the
      code commits, tests/test_raised_row_cap.py) — with
      MEMNET_MAX_ROWS_RAISED=50000 an opted-in session accepts more than
      5,000 rows while a normal session is still refused at 5,001; a batch
      crossing the raised cap is refused whole with the row count unchanged;
      an opt-in with the ceiling off refuses limit_out_of_range; an opted-in session
      above MEMNET_PERSIST_FULL_MAX_ROWS is written to the full snapshot and
      restores with 0 rows lost and the same cap; load at 50,000 rows stays
      linear against 10,000. 14.4 has landed (S04). Behaviour: SessionLoadLinear.
    */
    attribute verificationId : String = "MN-VER-14-S05";

    subject system : MemNetSystem;

    objective atelierBoardS05 {
      doc /* Runtime: tests/test_raised_row_cap.py (code commits of the same PR). */
      verify raisableSessionRecordCapReq;
      verify idIndexAndLinearLoadReq;
    }
  }

  verification def MN_VER_14_S06_IdDesign {
    doc /*
      MN-REQ-14.6 (PROPOSAL; traced to 14.4), model-level cases:
      (a) index-vs-scan parity: every id lookup through the index equals a
      full scan; (b) byte-identical save/reload round-trip, no id minted
      or rewritten; (c) concurrent writes plus crash and restore leave zero
      duplicate ids; (d) delete then lookup returns "deleted", never
      not_found and never another record; (e) a write that reuses an
      existing or tombstoned id is refused; (f) a tombstone is an id-only
      entry, does not count against the record cap and counts toward the
      total-bytes cap (14.10); a legacy snapshot loads with an empty
      tombstone set; (g) MemNet has no pin ingest (removed in 1.0, #377);
      a node a SysML tool writes with mutate gets a minted UUIDv7 like any
      write, and its locators stay properties, not identity
      (pinIngestDeterministicIdsReq, MN-REQ-11.16, kept as a record).
      Behaviour: IdMintAndRetire;
      state machine IdLifecycle (live, tombstoned, retired).

      Additional cases for MN-REQ-21.12: a desk session keeps the ids its caller
      supplied and mints none; an explicit, logged revival brings back the same
      deleted element under its own id; any other write that reuses a tombstoned
      id is refused.
    */
    attribute verificationId : String = "MN-VER-14-S06";

    subject system : MemNetSystem;

    objective atelierBoardS06 {
      doc /* PROPOSAL: no runtime test yet; model-level trace only. */
      verify idDesignReq;
      verify idIndexAndLinearLoadReq;
      verify idNotRequiredOnWireReq;
      verify noCopyCousinStoreKeyReq;
      verify pinIngestDeterministicIdsReq;
    }
  }

  verification def MN_VER_14_S07_AgentHandlesNotIds {
    doc /*
      MN-REQ-14.7 (PROPOSAL; traced to 14.6), MCP surface only,
      model-level cases:
      (a) no reply of any MCP tool (find, read, walk, error text, pin_map,
      export_pin_map, session_save, session_load)
      contains a real id; existing MCP reply cases (for example
      MN-VER-07-S01) are re-read as the migration check; (b) a valid handle resolves to its record; (c) a bad or
      stale handle, or one of a deleted record, is refused with a clear
      error, never a different record; (d) snapshots keep real ids and a
      save/reload round-trip is byte-identical; (e) a handle stays valid
      across evict, restore, save and load, and is never reused within the
      process; (f) a foreign handle: a handle minted in session A and
      presented to session B is refused (stale/foreign), even when session
      B holds a record under a handle of the same shape; it never resolves.
      Behaviour: HandleResolve.
    */
    attribute verificationId : String = "MN-VER-14-S07";

    subject system : MemNetSystem;

    objective atelierBoardS07 {
      doc /* PROPOSAL: no runtime test yet; model-level trace only. */
      verify agentHandlesNotIdsReq;
      verify idDesignReq;
    }
  }

  verification def MN_VER_14_S08_DeveloperSurfaceRealIds {
    doc /*
      MN-REQ-14.8 (PROPOSAL; traced to 14.6), developer surface only,
      model-level cases: (a) replies carry the real id; (b) the real id is
      stable across save/reload/restore and usable as an outside
      reference; (c) lookup of a deleted real id returns "deleted", never
      not_found and never another record; (d) the surface is separate:
      the same call through the MCP surface still returns handles only
      (MN-VER-14-S07); (e) the MCP credential is refused on this surface, and a caller without
      the developer credential is refused; the surface is a separate
      listener or transport. Behaviour: DeveloperIdLookup.
    */
    attribute verificationId : String = "MN-VER-14-S08";

    subject system : MemNetSystem;

    objective atelierBoardS08 {
      doc /* PROPOSAL: no runtime test yet; model-level trace only. */
      verify developerSurfaceRealIdsReq;
      verify idDesignReq;
    }
  }

  verification def MN_VER_14_S09_ValueCap32k {
    doc /*
      MN-REQ-14.9 (implemented; runtime tests tests/test_value_cap_32k.py,
      tests/test_line_cap_whole_line.py, tests/test_line_cap_edge_schema.py,
      tests/test_line_cap_widening.py),
      cases: (a) a value of 32768 bytes is accepted; (b) a value of 32769 bytes is
      refused with a clear error; (c) the cap counts bytes, not characters
      (multi-byte UTF-8); (d) a snapshot written with values of 4096 bytes
      or less still loads; (e) MEMNET_MAX_VALUE_BYTES still overrides the
      default; (f) a 32,768-byte value made only of pipes and backslashes
      (65,536 escaped bytes) is accepted, saves and reloads byte-identical
      under the raised line cap of 135,168 = 4 x 32,768 + 4,096
      (MEMNET_MAX_LINE_BYTES); (g) a snapshot whose values exceed the
      configured cap is refused on load with limit_exceeded value_bytes
      (loader refusal test kept); (h) a 32,768-byte value of \x1c (4x escape,
      131,072 escaped bytes) saves and reloads under the defaults; (i) with
      the line cap lowered below a value's escaped size, the mutate is
      refused limit_exceeded line_bytes|{n}/{max} and nothing is stored;
      (j) multi-field record: a record whose fields each fit the value cap
      but whose whole escaped line exceeds 135,168 bytes (for example two
      32,768-byte values of \x1c, 262,144 escaped bytes) is refused at
      mutate with limit_exceeded line_bytes|{n}/{max} and nothing stored
      (code PR fix/line-cap-whole-line); (k) tag widening: with the line
      cap at 200, a row at exactly 200 bytes is accepted, and a later write
      that adds an undeclared key to another row of its tag is refused at
      mutate with limit_exceeded line_bytes|201/200 PRT nick=P1, rolled
      back, and the session still saves (tests/test_line_cap_widening.py).
      The widening check reads the byte ledger's per-tag width index and
      emits only the rows holding undeclared keys; every reply equals the
      full re-measure's (tests/test_line_cap_widening_incremental.py);
      (l) a delete that narrows a tag's columns (the last undeclared column
      goes) can leave a row over the cap, as its trailing-space value now
      needs an escape: mutate refuses it with limit_exceeded line_bytes
      like (k), rolls the delete back, and the session still saves; a delete
      that leaves every row within the cap is accepted, and a batch that
      only deletes never meets the byte budget (tests/test_delete_line_cap.py).
      Behaviour: ValueLineCapEnforce.
    */
    attribute verificationId : String = "MN-VER-14-S09";

    subject system : MemNetSystem;

    objective atelierBoardS09 {
      doc /* Implemented: tests/test_value_cap_32k.py, tests/test_line_cap_whole_line.py, tests/test_line_cap_edge_schema.py, tests/test_line_cap_widening.py, tests/test_line_cap_widening_incremental.py, tests/test_delete_line_cap.py. */
      verify valueCap32kReq;
      verify consistentValueByteCapReq;
      verify storeResourceCapsReq;
    }
  }

  verification def MN_VER_14_S10_SessionTotalBytesCap {
    doc /*
      MN-REQ-14.10 (default 163,840,000 bytes, DEFAULT_MAX_SESSION_BYTES),
      cases, run by tests/test_session_bytes_budget.py and
      tests/test_bypass_paths_caps.py: (a) a write that would take the
      escaped snapshot line bytes over the cap is refused with
      limit_exceeded|session_bytes {n}/{max} and writes nothing (session
      byte-identical), through GQL and the pipe protocol; (b) a session
      under the cap is unaffected; (c) MEMNET_MAX_SESSION_BYTES sets the
      cap; (d) deletes skip the check (spy: the budget helper is not
      called); (e) load, save and ingest apply the same
      check (snapshot import went with import-slice, #375). The default is a deliberate cap, not a floor of what loads.
      Behaviour: ValueLineCapEnforce; state machine SessionByteBudgetStates.
    */
    attribute verificationId : String = "MN-VER-14-S10";

    subject system : MemNetSystem;

    objective atelierBoardS10 {
      doc /* Implemented: tests/test_session_bytes_budget.py, tests/test_bypass_paths_caps.py. */
      verify sessionTotalBytesCapReq;
    }
  }

  verification def MN_VER_14_S11_BypassPathCaps {
    doc /*
      MN-REQ-14.11, run by tests/test_bypass_paths_caps.py. Cases (a)
      value cap, (c) byte budget and (d) exactly-at-cap applied to snapshot
      import only and went with import-slice in 1.0 (#375). (b) A rewritten
      SCHEMA line over the line cap is refused line_bytes|{n}/{max} on
      housekeep prune, the session (lines, relations, write order) is
      unchanged and a batch is all-or-nothing (the CLI delete verb was
      removed in 1.0, #375); (e) removed with the durable cabinet (no
      hydrate path); (f) housekeep prune is never refused by the byte
      budget (spy), and a refused prune batch removes nothing; (g) snapshot load refuses
      an over-budget snapshot and registers nothing; save refuses an
      over-budget session and writes no file; (h) ingest commit over budget
      is refused and leaves the session unchanged. Behaviour:
      BypassPathCapEnforce.
    */
    attribute verificationId : String = "MN-VER-14-S11";

    subject system : MemNetSystem;

    objective atelierBoardS11 {
      doc /* Implemented: tests/test_bypass_paths_caps.py. */
      verify bypassPathCapsReq;
    }
  }

  verification def MN_VER_14_S12_IncrementalByteBudget {
    doc /*
      MN-REQ-14.12, run by tests/test_session_bytes_incremental.py and
      tests/test_join_payload_vectorised.py. Cases: (a) after every create,
      update, delete, import and load the incremental total
      equals full_recount_total (MEMNET_DEBUG_SESSION_BYTES=1 asserts it);
      (b) a write re-encodes only changed nodes plus the incident edges of
      changed nodes; a snapshot load builds the ledger once, equal field
      by field to a full rebuild (tests/test_seed_write_state.py), and one
      full rebuild happens only after a
      store swap (MemStore replaced), a SCHEMA change, a rollback, a
      row-count check mismatch (row count differs from rows seen) or a
      leftover-nick collision; (c) SCHEMA widening by an undeclared key, a
      node rename (edge lines carry endpoint nicks) and relation folding
      are accounted exactly; (d) a bypass_guard rollback, or a failure
      inside the sync, invalidates the ledger and the next check rebuilds
      it equal to a full recount; (e) the refusal text stays
      session_bytes|{total}/{budget} with {total} the partial sum in write
      order; (f) join_payload (str.translate) is byte-identical to the
      former per-character loop (no complexity bound is claimed for
      join_payload); (g) the ledger is dropped on expire and on
      save-on-expire and the next load builds a total equal to a full
      recount, run by
      tests/test_d02_followups.py::test_ledger_dropped_on_expire*;
      (h) payload-edge escapes are counted exactly, live and after a load,
      when an undeclared key ends a tag's line and when a reloaded SCHEMA
      repeats a column; the budget refuses one byte past the cap and a
      write does not re-emit every row, run by
      tests/test_session_bytes_edge_whitespace.py.
      Behaviour: SessionByteBudgetStates.
    */
    attribute verificationId : String = "MN-VER-14-S12";

    subject system : MemNetSystem;

    objective atelierBoardS12 {
      doc /* Implemented: tests/test_session_bytes_incremental.py, tests/test_join_payload_vectorised.py, tests/test_seed_write_state.py; (g) tests/test_d02_followups.py::test_ledger_dropped_on_expire*; (h) tests/test_session_bytes_edge_whitespace.py. */
      verify incrementalByteBudgetReq;
    }
  }

  verification def MN_VER_14_S13_PagingCursor {
    doc /*
      MN-REQ-14.13, run by tests/test_paging_cursor.py; since 1.0 (#376)
      it pages the pin-map cue list (find and typed walks, which it paged
      before, are removed). Cases: (a) pin-map --paged pages of a
      kind / locator / keyword cue, joined, list every seed once and in
      order, and the last page ends @STAT: pin_map_cursor|-|- (an exact
      fit too) (::test_pages_cover_all_hits_once_in_order,
      ::test_exact_fit_last_page_has_no_cursor); (b) the token is "c_"
      plus base32, its payload holds no nickname or hid, and a changed
      byte, a foreign session's token, another query kind's token or text
      that is not a token is bad_cursor (::test_cursor_is_opaque_and_carries_no_id,
      ::test_cursor_mac_bytes_matching_a_nick_are_not_an_id_leak,
      ::test_cursor_roundtrip_in_paging_module,
      ::test_malformed_cursor_is_bad_cursor, ::test_forged_cursor_is_bad_cursor,
      ::test_cursor_from_another_session_is_bad_cursor,
      ::test_cursor_of_another_query_kind_is_bad_cursor); (c) the
      fingerprint comes from the cue, not the page size: a changed kind,
      locator or keyword with a cursor is cursor_mismatch, while a changed
      --max-rows is accepted and --cursor alone implies paging
      (::test_changed_cue_with_cursor_is_cursor_mismatch,
      ::test_cursor_implies_paged_and_page_size_may_change); (d) any
      write since the page makes the cursor stale_cursor, while reads do
      not (::test_cursor_stale_after_change,
      ::test_reads_do_not_stale_a_cursor); (e) a one-node hit, an empty
      cue (outline) and a cue miss end with pin_map_cursor|-|-
      (::test_single_hit_has_dash_cursor,
      ::test_outline_nickname_and_miss_have_dash_cursor); since #438 a
      one-node hit or nickname cue whose neighbourhood is larger than the
      page pages it instead, and its pages join into one unpaged read; (f) MCP pin_map
      takes paged / cursor the same way (::test_mcp_pin_map_pages);
      (g) back-compat: pin-map without --paged or --cursor returns the
      bytes it returned before, with no stat line
      (::test_backcompat_bytes_unchanged_without_paging); (h) since #438
      a neighbourhood pages: pages join into the unpaged rows, a page cut
      is not a Truncation, filters page too, a changed depth, view or
      filter is cursor_mismatch, a write is stale_cursor, a foreign token
      is bad_cursor, and without paging the reply is unchanged
      (tests/test_pin_map_neighbourhood_paging.py::test_pages_join_into_the_unpaged_read,
      ::test_a_page_cut_is_not_a_truncation,
      ::test_filtered_neighbourhood_pages_too,
      ::test_changed_walk_shape_is_cursor_mismatch,
      ::test_write_since_the_page_is_stale_cursor,
      ::test_foreign_or_bad_token_is_bad_cursor,
      ::test_small_neighbourhood_ends_with_dash,
      ::test_without_paging_the_reply_is_unchanged).
      Behaviour: PagedRead. Part: PagingCursor.
    */
    attribute verificationId : String = "MN-VER-14-S13";

    subject system : MemNetSystem;

    objective atelierBoardS13 {
      doc /* Implemented: tests/test_paging_cursor.py. */
      verify pagingCursorReq;
    }
  }

  verification def MN_VER_14_S14_BoundedGqlRead {
    doc /*
      MN-REQ-14.14 (removed in 1.0, #376; restored, #440), run by
      tests/test_gql_read.py. Cases: (a) the Datumleaf
      lookup (spec records for a parameter under a condition, ordered by
      value) returns the expected rows in order, ASC and DESC, with
      missing values last ascending and first descending; (b) count(*), count(v), count(v.key) and
      count(DISTINCT v.key) group by the other items, and a count over no
      rows with no other item is one row of 0; DISTINCT drops repeats;
      (c) property-to-property WHERE (a.lo < a.hi, a.k = b.k) matches,
      a number against text is unknown, and the same WHERE stays refused
      on mutate; (d) an equality join of two
      unrelated sets reads far fewer candidates than the cross product;
      (e) relationship properties (attrs pairs and note) and the three
      directions; one edge is never matched twice; (f) every refusal is
      named (parse_error, unsupported_clause, no_limit, limit_out_of_range,
      unsupported_pattern, unsupported_return, unsupported_order,
      unsupported_predicate, unknown_variable, unknown_tag,
      unknown_relation, read_too_wide, parameter_unsupported, read_budget,
      bad_cursor),
      and quoted keywords are not clauses; (g) a plain lookup stops at its
      limit; the byte cap returns a cursor; pages join, and a changed
      statement or a write gives cursor_mismatch or stale_cursor; (h) the
      CLI reply lines and refusals, and the MCP gql_read envelope; mutate
      RETURN is still refused. Behaviour: BoundedGqlReadAction. Part:
      BoundedGqlRead.
    */
    attribute verificationId : String = "MN-VER-14-S14";

    subject system : MemNetSystem;

    objective atelierBoardS14 {
      doc /*
        Implemented: tests/test_gql_read.py. Cited tests: (a)
        tests/test_gql_read.py::test_specs_for_parameter_under_condition_ordered_by_value,
        tests/test_gql_read.py::test_order_by_desc_reverses_and_puts_missing_first;
        (b) tests/test_gql_read.py::test_count_forms,
        tests/test_gql_read.py::test_count_with_no_match_is_one_zero_row_and_grouped_is_none,
        tests/test_gql_read.py::test_distinct_rows;
        (c) tests/test_gql_read.py::test_where_property_to_property_on_one_node,
        tests/test_gql_read.py::test_number_against_text_property_is_unknown,
        tests/test_gql_read.py::test_property_on_the_right_stays_refused_on_other_surfaces;
        (d) tests/test_gql_read.py::test_join_uses_a_hash_index_not_the_cross_product;
        (e) tests/test_gql_read.py::test_relationship_properties_and_directions,
        tests/test_gql_read.py::test_one_edge_is_not_matched_twice_in_a_pattern;
        (f) tests/test_gql_read.py::test_refusals,
        tests/test_gql_read.py::test_quoted_keywords_and_properties_do_not_split_clauses,
        tests/test_gql_read.py::test_budget_refuses_rather_than_a_partial_count;
        (g) tests/test_gql_read.py::test_plain_lookup_stops_at_its_limit,
        tests/test_gql_read.py::test_reply_byte_cap_cuts_rows_and_keeps_a_cursor,
        tests/test_gql_read.py::test_pages_join_into_the_unpaged_rows,
        tests/test_gql_read.py::test_cursor_mismatch_and_stale;
        (h) tests/test_gql_read.py::test_cli_reply_lines_and_nothing_written,
        tests/test_gql_read.py::test_cli_refusal_and_paging,
        tests/test_gql_read.py::test_mutate_return_stays_product_gated,
        tests/test_gql_read.py::test_mcp_gql_read_envelope.
      */
      verify boundedGqlReadReq;
    }
  }

  verification def MN_VER_14_S15_WhereSizeBound {
    doc /*
      MN-REQ-14.15, run by tests/test_where_size_bound.py. Cases: (a) a
      WHERE at the bounds (32 nested parentheses; 256 terms as an OR
      chain, an AND chain and a NOT chain) is parsed and filters as
      before on mutate (query typed-walk --where was a WHERE surface too
      until it was removed in 1.0, #376; query gql-read, restored by #440,
      shares parse_where_clause but has no case here yet);
      (b) one past either bound, and the issue's 3000 levels and 3000
      terms, are refused where_too_complex, with
      nothing written and never internal; (c) an inline WHERE does not
      count its node pattern's parenthesis, a relationship WHERE is
      bounded too; (d) brackets and AND / OR inside quoted strings and
      property names such as n.or do not count; (e) GraphGlot gets each
      WHERE body as true, the product gate still refuses RETURN, WITH and
      UNWIND after a WHERE, and a malformed WHERE is still refused with
      nothing written. Part: WhereSizeBound.
    */
    attribute verificationId : String = "MN-VER-14-S15";

    subject system : MemNetSystem;

    objective atelierBoardS15 {
      doc /*
        Implemented: tests/test_where_size_bound.py. Cited tests: (a)
        tests/test_where_size_bound.py::test_at_bound_parses,
        tests/test_where_size_bound.py::test_mutate_at_bound_filters;
        (b) tests/test_where_size_bound.py::test_over_bound_refused_before_parse,
        tests/test_where_size_bound.py::test_mutate_over_bound_refused,
        tests/test_where_size_bound.py::test_mutate_cli_named_refusal_not_internal;
        (c) tests/test_where_size_bound.py::test_mutate_inline_where_bound,
        tests/test_where_size_bound.py::test_mutate_relationship_where_bound;
        (d) tests/test_where_size_bound.py::test_quotes_and_names_do_not_count;
        (e) tests/test_where_size_bound.py::test_graphglot_sees_where_as_true,
        tests/test_where_size_bound.py::test_product_gate_still_sees_clauses_after_where,
        tests/test_where_size_bound.py::test_bad_where_still_refused_without_graphglot.
      */
      verify whereSizeBoundReq;
    }
  }

  verification def MN_VER_15_S01_ProxyWriteShape {
    doc /*
      MN-REQ-15, run by tests/test_proxy_nodes.py. Cases: PROXY is a fixed
      tag (fields id, target_session, target, target_backend; not reserved;
      SCHEMA PROXY refused fixed_tag); a write with target_session or target
      missing, blank or not ID_PATTERN is refused proxy_shape and writes
      nothing, on mutate, SET (the row stays as it was), leftover pipe add
      and snapshot load; a write whose target does not exist is accepted;
      pin_map, find and walk show the PROXY with its target fields and never
      follow it; an empty target_backend is left out like any empty field.
      Behaviour: WriteProxy. Part: ProxyNode.
    */
    attribute verificationId : String = "MN-VER-15-S01";

    subject system : MemNetSystem;

    objective proxyS01 {
      doc /* Implemented: tests/test_proxy_nodes.py. */
      verify proxyNodesReq;
    }
  }

  verification def MN_VER_15_S02_FollowOneHop {
    doc /*
      MN-REQ-15, run by tests/test_proxy_nodes.py and tests/test_proxy_mcp.py.
      Cases: follow returns the target node in another live session and in
      the same session; a closed or unknown target session is not_reachable
      with the @FOLLOW pointer; a live session without the node is dangling
      reason=target_missing; a non-PROXY id is not_proxy, an unknown id
      not_found; a target that is itself a PROXY is returned and not
      followed; ACL pin_map is checked on both sessions and a denial on the
      target is acl_* with no target payload; follow_proxy is added alongside the 22 other shipped MCP tools
      (23 MCP tools total after 1.0 verb removals).
      Behaviour: FollowProxy. Part: FollowProxy.
    */
    attribute verificationId : String = "MN-VER-15-S02";

    subject system : MemNetSystem;

    objective proxyS02 {
      doc /* Implemented: tests/test_proxy_nodes.py, tests/test_proxy_mcp.py. */
      verify proxyNodesReq;
    }
  }

  verification def MN_VER_15_S03_GatewayHopAndHousekeep {
    doc /*
      MN-REQ-15, run by tests/test_product_gateway.py and
      tests/test_proxy_nodes.py. Cases: two real serves, PROXY in A on
      backend a to a node in B on backend b: follow through the gateway
      returns the B node by the owners map; an unknown target session and
      another product's session are not_reachable (no forbidden_session);
      target_backend is never a route; ACL denial on B is acl_*; B down is
      gateway_backend_unreachable. housekeep dangling lists the dangling
      PROXY rows with a reason line, housekeep stats counts
      dangling_proxies apart from dangling, prune dangling --apply deletes a
      dangling edge and keeps every PROXY, housekeep stats does not count an
      edgeless PROXY as an orphan (prune orphans and prune stale removed in
      1.0, #375), housekeep dangling and stats treat an ACL-protected
      target as not_reachable (never target_missing), follow ACL denial
      does not renew the target TTL, and housekeep does not touch the
      target session.
    */
    attribute verificationId : String = "MN-VER-15-S03";

    subject system : MemNetSystem;

    objective proxyS03 {
      doc /* Implemented: tests/test_product_gateway.py, tests/test_proxy_nodes.py. */
      verify proxyNodesReq;
    }
  }

  verification def MN_VER_15_S05_CrossSessionWalk {
    doc /*
      MN-REQ-15.1 (#442), run by tests/test_cross_session_walk.py. Cases:
      without --cross-hops the reply is unchanged (and with it, the first
      read is the same text); one hop follows a PROXY and a qname locator
      and lists a bare session= row as no_target and the next PROXY as
      hop_bound; two hops follow it, zero hops lists every link as
      hop_bound; a missing target is dangling, an unknown session
      not_reachable, a locator on two nodes cue_conflict; an ACL-protected
      target is not_reachable and its TTL is not renewed; the whole reply
      stays within max_rows (reason rows); the follow cap gives fanout;
      refusals limit_out_of_range, bad_cursor, cross_session_mode,
      bad_locator; the --cross-seed hop read; MCP cross_hops; through the
      gateway the source serve is asked with --cross-hops 0, hops go to
      the owning backend by the owners map, and another product's session
      is never read (not_reachable).
      Runtime: tests/test_cross_session_walk.py::test_without_the_flag_the_reply_is_unchanged,
      ::test_one_hop_follows_proxy_and_qname_locator,
      ::test_two_hops_and_zero_hops,
      ::test_unreachable_dangling_and_conflict,
      ::test_acl_protected_target_is_not_reachable_and_not_touched,
      ::test_the_whole_reply_stays_within_max_rows,
      ::test_follow_cap,
      ::test_refusals,
      ::test_cross_seed_hop_read,
      ::test_mcp_cross_hops,
      ::test_gateway_walks_by_owners_map_only.
      Behaviour: CrossSessionWalk. Part: CrossSessionWalk.
    */
    attribute verificationId : String = "MN-VER-15-S05";

    subject system : MemNetSystem;

    objective crossSessionWalkS05 {
      doc /* Implemented: tests/test_cross_session_walk.py. */
      verify crossSessionWalkReq;
    }
  }

  verification def MN_VER_15_S04_ProxyUpgradeSafety {
    doc /*
      MN-REQ-15, run by tests/test_proxy_nodes.py and
      tests/test_mixed_version_clients.py. Cases: a snapshot of a session
      with no PROXY row has no PROXY line; a session with PROXY rows survives
      session save / load and admin checkpoint / restore and follow still
      works; a 0.20.4 serve refuses a PROXY write and a PROXY snapshot
      unknown_tag and still loads a plain snapshot from this build; a
      0.20.8 user PROXY tag (2-field or 4-field) is refused user_proxy_tag
      on session load and upgrade restore with no remapped rows and no
      half-live session.
    */
    attribute verificationId : String = "MN-VER-15-S04";

    subject system : MemNetSystem;

    objective proxyS04 {
      doc /* Implemented: tests/test_proxy_nodes.py, tests/test_mixed_version_clients.py. */
      verify proxyNodesReq;
    }
  }

  verification def MN_VER_14_D01_TwoStepWalkRegression {
    doc /*
      DEFECT record (not a requirement; no fix claimed). The two-step walk
      (neighbors from the ask) is up to about 42% slower (235 -> 333 ms is
      +41.7%) from ee36a95 (235 ms) to
      bb4a4dc (333 ms) for the same 19,593 elements, in every run of
      bench/memnet-engine.py (platform-plan repo, not this one). Cause not investigated; #230 changed only the write
      side and match_nodes (mem_store.py::MemStore.match_nodes). Open until a run
      identifies the change.
    */
    attribute verificationId : String = "MN-VER-14-D01";

    subject system : MemNetSystem;

    objective atelierBoardD01 {
      doc /* PROPOSAL: no runtime test yet; model-level trace only. */
      verify anchoredWalkReq;
      verify queryFanoutCapsReq;
    }
  }

  verification def MN_VER_14_D02_WhereRelationSetRefusedAsDelete {
    doc /*
      DEFECT record, FIXED (not a requirement). A WHERE on a relationship
      pattern combined with SET was refused with a DELETE message (wrong
      refusal text, SET named as DELETE); MN-REQ-03.4 requires
      honour-or-refuse with an accurate code. Fixed: the SET applies to
      exactly the matching relationships, nothing is deleted, and an
      unsupported relationship WHERE shape is refused
      unsupported_predicate naming the clause used, with the session
      unchanged. Follow-ups (PR #246 review): (B1) a relationship
      WHERE+SET that matches nothing, or whose end id does not resolve,
      is refused not_found with no write; (B2) SET on a protected
      relationship field (id, merge, src, dist, relation) is refused
      invalid_field with no write; (B3) a relationship SET with no WHERE
      and no id pattern is refused unsupported_predicate naming SET /
      WHERE (never DELETE) with no write, while a SET whose relationship
      pattern carries an id ([r {id:…}]) needs no WHERE; an end-node id
      alone does not exempt it (refused unsupported_predicate); quoted
      literals in WHERE or SET are never scanned as SET targets. tests/test_d02_where_set_refusal.py
      and tests/test_d02_followups.py assert the fix; the end-node id case
      is tests/test_d02_followups.py::test_b3_set_with_only_end_node_id_is_refused
      and ::test_b3_refusal_names_relationship_id_pattern.
      Behaviour: WhereSetRefusalFix (implemented).
    */
    attribute verificationId : String = "MN-VER-14-D02";

    subject system : MemNetSystem;

    objective atelierBoardD02 {
      doc /* Implemented: tests/test_d02_where_set_refusal.py and tests/test_d02_followups.py assert the fix. */
      verify honourWherePredicateReq;
    }
  }

  verification def MN_VER_06_S30_SharedExpiredSessionStore {
    doc /*
      MN-REQ-06.27 (implemented #431, released in 0.22.7). Objectives:
      (1) a session expired or evicted on one serve node is recalled by
      session_load on the store node, and one expired on the store node
      is recalled on another serve node, with the same content and the
      same ACL;
      (2) after recall the loading node is the one owner in the
      ClusterRoute registry, and the store copy is gone;
      (3) with the store node or the store down, expire-save, evict-save
      and recall fail loudly, no per-node file appears, no dual write;
      (4) a snapshot with a missing or malformed @SNAP v2 ACL line is
      refused on recall; store files are mode 0600.
      Runtime: tests/test_shared_expire_store.py.
    */
    attribute verificationId : String = "MN-VER-06-S30";

    subject store : SharedExpiredSessionStore;

    objective sharedExpiredSessionStore {
      doc /* Implemented #431: tests/test_shared_expire_store.py. */
      verify requirement sharedStoreReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore;
      verify requirement reachViaStoreNodeServeReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::reachViaStoreNodeServe;
      verify requirement storeDownFailsLoudReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::storeDownFailsLoud;
      verify requirement recallMovesOwnershipReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::recallMovesOwnership;
      require constraint {
        store.implemented == true
          and store.oneStorePerDeployment == true
          and store.reachedViaStoreNodeServe == true
          and store.networkFilesystemMount == false
          and store.recallLoaderBecomesOwner == true
          and store.recallWritesOwnerRegistry == true
          and store.recallRemovesStoreCopy == true
          and store.storeDownFailsLoud == true
          and store.silentPerNodeFallback == false
          and store.dualWrite == false
          and store.snapV2AclFailClosed == true
          and store.fileMode0600 == true
          and store.losslessRoundTrip == true
          and store.loadRestoresSameAcl == true
      }
    }
  }

  verification def MN_VER_06_S31_DeploymentDeclaresExpiredStore {
    doc /*
      MN-REQ-06.27.4 / 06.27.5 (implemented #431, released in 0.22.7). Objectives:
      (1) a serve started with no expired-session store declared
      refuses to start and names the missing setting;
      (2) a single-node serve that declares its own local directory
      starts, and expire-save and recall work there as today;
      (3) a cluster node that declares the shared store starts, and
      one that declares a second, different store is refused;
      (4) the deploy docs and setup steps name the one store to
      declare. Runtime: tests/test_shared_expire_store.py.
    */
    attribute verificationId : String = "MN-VER-06-S31";

    subject store : SharedExpiredSessionStore;

    objective deploymentDeclaresExpiredStore {
      doc /* Implemented #431: tests/test_shared_expire_store.py. */
      verify requirement sharedStoreReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore;
      verify requirement deploymentDeclaresOneStoreReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::deploymentDeclaresOneStore;
      verify requirement undeclaredStoreRefusesStartReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::undeclaredStoreRefusesStart;
      verify requirement deployDocsSetupStepsReq : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::deployDocsSetupSteps;
      require constraint {
        store.implemented == true
          and store.oneStorePerDeployment == true
          and store.undeclaredStoreRefusesStart == true
          and store.singleNodeLocalDirIsStore == true
          and store.deployDocsRequireStoreSetup == true
      }
    }
  }

  verification recallDoesNotAbsorbVerify
    : MN_VER_13_S02_RecallDoesNotAbsorb;
  verification catalogModelSnapVerify
    : MN_VER_11_S17_CatalogModelSnap;
  verification durableCabinetHonestyVerify
    : MN_VER_06_S01_DurableCabinetHonesty;
  verification humanUsageLookOnlyVerify
    : MN_VER_06_S02_HumanUsageLookOnly;
  verification deviceFleetOneDropletMcpVerify
    : MN_VER_06_S03_DeviceFleetOneDropletMcp;
  verification ssotToCodeAllocateVerify
    : MN_VER_06_S04_SsotToCodeAllocate;
  verification expireSaveConfigurableVerify
    : MN_VER_01_S03_ExpireSaveConfigurable;
  verification snapshotLosslessRoundTripVerify
    : MN_VER_01_S04_SnapshotLosslessRoundTrip;
  verification sessionLifecycleAclWhoVerify
    : MN_VER_01_S05_SessionLifecycleAclWho;
  verification sessionCopyVerify
    : MN_VER_01_S06_SessionCopy;
  verification honourWherePredicateVerify
    : MN_VER_03_S01_HonourWherePredicate;
  verification consistentValueByteCapVerify
    : MN_VER_05_S01_ConsistentValueByteCap;
  verification consistentFieldCapVerify
    : MN_VER_05_S02_ConsistentFieldCap;
  verification sessionCapEvictOldestTouchVerify
    : MN_VER_05_S03_SessionCapEvictOldestTouch;
  verification sessionCapEvictSaveFirstVerify
    : MN_VER_05_S04_SessionCapEvictSaveFirst;
  verification sessionCapEvictSkipUnsaveableVerify
    : MN_VER_05_S05_SessionCapEvictSkipUnsaveable;
  verification sessionCapEvictNoneEvictableVerify
    : MN_VER_05_S06_SessionCapEvictNoneEvictable;
  verification sessionCapEvictExemptSelfAndLockedVerify
    : MN_VER_05_S07_SessionCapEvictExemptSelfAndLocked;
  verification sessionCapEvictReportNameNotIdVerify
    : MN_VER_05_S08_SessionCapEvictReportNameNotId;
  verification sessionCapEvictLoadRestoresVerify
    : MN_VER_05_S09_SessionCapEvictLoadRestores;
  verification liveSessionLimitsVerify
    : MN_VER_05_S10_LiveSessionLimits;
  verification storageRolesVerify : MN_VER_06_S06_StorageRoles;
  verification lanMcpFrontSeveralServesVerify
    : MN_VER_06_S07_LanMcpFrontSeveralServes;
  verification clusterRouteVsSliceHandCarryVerify
    : MN_VER_06_S08_ClusterRouteVsSliceHandCarry;
  verification serveRequestIsolationVerify
    : MN_VER_06_S11_ServeRequestIsolation;
  verification safeServeUpgradeVerify
    : MN_VER_06_S12_SafeServeUpgrade;
  verification serveCheckpointVerify
    : MN_VER_06_S13_ServeCheckpoint;
  verification snapshotAclVerify
    : MN_VER_06_S14_SnapshotAcl;
  verification restartRestoreNewestSetVerify
    : MN_VER_06_S15_RestartRestoreNewestSet;
  verification mcpExtraFailFastVerify
    : MN_VER_06_S16_McpExtraFailFast;
  verification frozenViewByteExactVerify
    : MN_VER_06_S18_FrozenViewByteExact;
  verification persistCrashRecoveryVerify
    : MN_VER_06_S19_PersistCrashRecovery;
  verification persistDrainOnStopVerify
    : MN_VER_06_S20_PersistDrainOnStop;
  verification persistFailureKeepsRamVerify
    : MN_VER_06_S21_PersistFailureKeepsRam;
  verification restoreFromLiveVerify
    : MN_VER_06_S22_RestoreFromLive;
  verification perVerbUsageCountersVerify
    : MN_VER_06_S23_PerVerbUsageCounters;
  verification persistSaveSpacingVerify
    : MN_VER_06_S24_PersistSaveSpacing;
  verification durableAckVerify
    : MN_VER_06_S25_DurableAck;
  verification oneFrontDeskVerify
    : MN_VER_06_S26_OneFrontDesk;
  verification serveLoadReportVerify
    : MN_VER_06_S27_ServeLoadReport;
  verification capacityPlacementVerify
    : MN_VER_06_S28_CapacityPlacement;
  verification mcpWarningsListVerify
    : MN_VER_06_S29_McpWarningsList;
  verification sharedExpiredSessionStoreVerify
    : MN_VER_06_S30_SharedExpiredSessionStore;
  verification deploymentDeclaresExpiredStoreVerify
    : MN_VER_06_S31_DeploymentDeclaresExpiredStore;
  verification housekeepEndpointIdentityVerify
    : MN_VER_04_S06_HousekeepEndpointIdentity;
  verification pinMapRelationDirectionFiltersVerify
    : MN_VER_04_S07_PinMapRelationAndDirectionFilters;
  verification pinMapShortestPathVerify
    : MN_VER_04_S08_PinMapShortestPath;
  verification def MN_VER_04_S11_PinMapMaxRowsCeiling {
    doc /*
      MN-REQ-04.16: pin_map max_rows ceiling. Method: test.
      Specified, not implemented.
      Call pin_map (CLI query pin-map and MCP pin_map, and through the
      product gateway) on a session with more than 500 rows, with
      max_rows 1, 50, 500, 501 and a very large value, and with max_rows
      omitted; also max_rows 0 and -1.
      Pass: 1, 50 and 500 are accepted and return at most that many rows;
      an omitted max_rows returns at most 50 rows; 501 and above are
      refused limit_out_of_range, not clamped, and change nothing; 0 and
      -1 stay refused limit_out_of_range (MN-REQ-04.3).
      Fail: any max_rows above 500 is accepted or clamped, or an omitted
      max_rows does not default to 50.
    */
    attribute verificationId : String = "MN-VER-04-S11";

    subject pinMap : PinMapShapedRead;

    objective pinMapMaxRowsCeiling {
      verify pinMapMaxRowsCeilingReq;
    }
  }

  verification declaredLocatorIndexVerify
    : MN_VER_04_S09_DeclaredLocatorIndex;
  verification pinMapMaxRowsCeilingVerify
    : MN_VER_04_S11_PinMapMaxRowsCeiling;
  verification fanoutClampBothDirectionsVerify
    : MN_VER_05_S11_FanoutClampBothDirections;
  verification whereRangeComparisonVerify
    : MN_VER_14_S01_WhereRangeComparison;
  verification pagedReadsPastCapVerify
    : MN_VER_14_S02_PagedReadsPastCap;
  verification typedDirectedWalksVerify
    : MN_VER_14_S03_TypedDirectedWalks;
  verification idIndexAndLinearLoadVerify
    : MN_VER_14_S04_IdIndexAndLinearLoad;
  verification raisableSessionRecordCapVerify
    : MN_VER_14_S05_RaisableSessionRecordCap;
  verification idDesignVerify
    : MN_VER_14_S06_IdDesign;
  verification agentHandlesNotIdsVerify
    : MN_VER_14_S07_AgentHandlesNotIds;
  verification developerSurfaceRealIdsVerify
    : MN_VER_14_S08_DeveloperSurfaceRealIds;
  verification valueCap32kVerify
    : MN_VER_14_S09_ValueCap32k;
  verification sessionTotalBytesCapVerify
    : MN_VER_14_S10_SessionTotalBytesCap;
  verification bypassPathCapsVerify
    : MN_VER_14_S11_BypassPathCaps;
  verification incrementalByteBudgetVerify
    : MN_VER_14_S12_IncrementalByteBudget;
  verification pagingCursorVerify
    : MN_VER_14_S13_PagingCursor;
  verification boundedGqlReadVerify
    : MN_VER_14_S14_BoundedGqlRead;
  verification whereSizeBoundVerify
    : MN_VER_14_S15_WhereSizeBound;
  verification proxyWriteShapeVerify
    : MN_VER_15_S01_ProxyWriteShape;
  verification followOneHopVerify
    : MN_VER_15_S02_FollowOneHop;
  verification gatewayHopAndHousekeepVerify
    : MN_VER_15_S03_GatewayHopAndHousekeep;
  verification proxyUpgradeSafetyVerify
    : MN_VER_15_S04_ProxyUpgradeSafety;
  verification crossSessionWalkVerify
    : MN_VER_15_S05_CrossSessionWalk;
  verification twoStepWalkRegressionVerify
    : MN_VER_14_D01_TwoStepWalkRegression;
  verification whereRelationSetRefusedAsDeleteVerify
    : MN_VER_14_D02_WhereRelationSetRefusedAsDelete;

  verification def MN_VER_03_S02_CreateAlwaysNewElement {
    doc /*
      Owner decision t358s1971 (2026-12-22): option (d).
      MN-REQ-03.1 as reworded: CREATE always creates a new GraphElement;
      a CREATE whose optional nickname is already held by one or more live
      elements still succeeds, the elements stay distinct, and a later
      nickname lookup reports CueConflict (|Q|>1). Runtime:
      tests/test_add_mutate.py::test_add_two_same_nickname_gql,
      tests/test_identity_cut.py::test_two_same_nickname_stay_two,
      tests/test_goldfish_paradox.py::test_v6_two_same_nickname_stay_two,
      tests/test_identity_cut.py::test_pin_map_cue_conflict_when_q_gt_1.
    */
    attribute verificationId : String = "MN-VER-03-S02";

    subject mutate : MutateGate;

    objective createAlwaysNewElement {
      verify requirement addFailsIfExistsReq : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_1_AddFailsIfExists;
    }
  }

  verification def MN_VER_03_S03_ReplaceAbsentIsNotFound {
    doc /*
      MN-REQ-03.2: SET or DELETE whose match (by optional nickname or by
      label + properties) hits nothing is refused not_found and writes
      nothing. Runtime: tests/test_add_mutate.py::test_mutate_set_not_found,
      tests/test_range_where.py::test_node_range_zero_hits_not_found,
      tests/test_mutate_same_batch_visibility.py::test_stored_delete_still_works_and_absent_is_not_found.
    */
    attribute verificationId : String = "MN-VER-03-S03";

    subject mutate : MutateGate;

    objective replaceAbsentIsNotFound {
      verify requirement updateFailsIfAbsentReq : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_2_UpdateFailsIfAbsent;
    }
  }

  verification def MN_VER_03_S04_NoSilentUpsert {
    doc /*
      MN-REQ-03.3: no silent upsert. Model level only: MutateGate keeps
      MERGE a per-write lookup of labels + properties
      (GraphStore.mergeByLabelsAndProps, mergeIsPerWriteLookup), and the
      update verb is gone
      (tests/test_add_mutate.py::test_update_verb_is_gone). Same-batch CREATE followed by MERGE of the same pattern sees the
      pending CREATE and reuses it (no duplicate node; realised by PR
      fix/mutate-same-batch-merge, tests/test_mutate_same_batch_merge.py).
    */
    attribute verificationId : String = "MN-VER-03-S04";

    subject mutate : MutateGate;

    objective noSilentUpsert {
      verify requirement noSilentUpsertReq : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_3_NoSilentUpsert;
    }
  }

  verification def MN_VER_03_S05_SameBatchSetsKeepEarlierSets {
    doc /*
      MN-REQ-03.5: two MATCH ... SET lines on one stored node in one
      mutate batch both apply (the second SET does not write back the
      pre-batch value of a property the first SET changed). Implemented by PR #483 (#471). Runtime:
      tests/test_cas_batch.py::test_two_sets_on_one_node_in_one_batch_both_apply.
      Matching stays as pinned by
      tests/test_cas_batch.py::test_batch_wheres_see_the_pre_batch_state.
    */
    attribute verificationId : String = "MN-VER-03-S05";

    subject mutate : MutateGate;

    objective sameBatchSetsKeepEarlierSets {
      verify requirement sameBatchSetsKeepEarlierSetsReq : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_5_SameBatchSetsKeepEarlierSets;
    }
  }

  verification def MN_VER_04_S10_AnchoredWalk {
    doc /*
      MN-REQ-04.5: query walk from --anchor lists hop lines over NODE and
      EDGE without loading the whole graph; no --anchor is refused
      no_anchor (walk_query.py::WalkQuery.hops). Runtime checks that the
      verb stays: tests/test_cut_unused_verbs.py::test_query_walk_and_follow_stay,
      tests/test_facade_leftover.py::test_leftover_query_walk_help_named_leftover.
      Hops emit display labels (walkEmitsHiddenHandles=false) and emit
      ## Truncation (reason=max_rows) when clipped at --max-rows
      (realised by PR fix/walk-handles-and-truncation,
      tests/test_walk_handles_truncation.py).
    */
    attribute verificationId : String = "MN-VER-04-S10";

    subject walk : WalkQuery;

    objective anchoredWalk {
      verify anchoredWalkReq;
    }
  }
  verification createAlwaysNewElementVerify
    : MN_VER_03_S02_CreateAlwaysNewElement;
  verification replaceAbsentIsNotFoundVerify
    : MN_VER_03_S03_ReplaceAbsentIsNotFound;
  verification noSilentUpsertVerify
    : MN_VER_03_S04_NoSilentUpsert;
  verification anchoredWalkVerify
    : MN_VER_04_S10_AnchoredWalk;

  verification def MN_VER_16_S01_OldLawRowsDroppedOnLoad {
    doc /*
      MN-REQ-16.1 / 16.2 / 16.3, run by tests/test_law_removed.py.
      Cases: a snapshot with SCHEMA LAW and @LAW: rows (and an edge to a
      LAW row) loads; no LAW row or LAW edge is in the session; the load
      reports one counted notice naming the dropped count; a map with
      CREATE (:LAW ...) rows loads the same way; the 0.19.x and 0.21.0
      fixtures with SCHEMA LAW load; a new session has no LAW rows and the
      engine lists no LAW tag.
    */
    attribute verificationId : String = "MN-VER-16-S01";

    subject system : MemNetSystem;

    objective lawS01 {
      doc /* Planned: tests/test_law_removed.py. */
      verify lawOldRowsDroppedOnLoadReq;
      verify lawOneCountedDropNoticeReq;
      verify noBuiltInLawTagReq;
    }
  }

  verification def MN_VER_16_S02_NewLawWriteRefused {
    doc /*
      MN-REQ-16.4, run by tests/test_law_removed.py. Cases: mutate
      CREATE (:LAW ...) and MERGE (:LAW ...), a leftover @LAW: add and a
      SCHEMA LAW declaration are each refused law_removed and write
      nothing; MCP session_open with a LAW seed line is refused the same.
    */
    attribute verificationId : String = "MN-VER-16-S02";

    subject system : MemNetSystem;

    objective lawS02 {
      doc /* Planned: tests/test_law_removed.py. */
      verify newLawWriteRefusedReq;
    }
  }

  verification def MN_VER_16_S03_NoLawSpecialCase {
    doc /*
      MN-REQ-16.5, run by tests/test_law_removed.py and the updated pin_map
      and cap tests. Cases: pin_map pages and row counts treat every row
      alike; the row cap counts every row; MEMNET_MAX_LAW has no effect;
      caps and help text name no LAW cap.
    */
    attribute verificationId : String = "MN-VER-16-S03";

    subject system : MemNetSystem;

    objective lawS03 {
      doc /* Planned: tests/test_law_removed.py. */
      verify noLawSpecialCaseReq;
    }
  }

  verification def MN_VER_08_S01_PinMapEdgeProperties {
    doc /*
      MN-REQ-08.10 (#475). Implemented by PR #478; run by
      tests/test_pin_map_edge_properties.py. Cases:
      an edge written with separate properties (citation, state) shows on
      pin_map as -[:equivalent {note: 'citation=sha256:9f2c;state=checked'}]->
      on the node and on the PROXY; an edge written with {note: '...'} shows
      the same note; a bare note shows as note; an edge with empty attrs
      keeps its line unchanged; port keys and carries stay beside note;
      the edge id is not shown; a WHERE SET of one property (r.state) is
      reflected on the next pin_map; the shown line, fed back to mutate as
      a CREATE, stores the same attrs; the line survives session save /
      load and expiry restore; the same line comes back through the
      product gateway. Expiry restore is covered by the save / load case
      (expire-save writes the same snapshot blob, MN-REQ-01.4).
      Runtime: tests/test_pin_map_edge_properties.py::test_separate_properties_show_as_note_on_node_and_proxy,
      ::test_note_property_shows_the_same, ::test_bare_note,
      ::test_empty_attrs_line_unchanged, ::test_ports_and_carries_beside_note,
      ::test_no_edge_id_shown, ::test_set_reflected_on_next_pin_map,
      ::test_shown_line_round_trips_through_mutate,
      ::test_survives_session_save_and_load,
      ::test_same_line_through_product_gateway.
    */
    attribute verificationId : String = "MN-VER-08-S01";

    subject system : MemNetSystem;

    objective pinMapEdgePropertiesS01 {
      doc /* Implemented: tests/test_pin_map_edge_properties.py (PR #478). */
      verify pinMapEdgePropertiesReq;
    }
  }

  // --- MN-REQ-17 verification: user lessons from platform step SM-R-6 ---

  verification def MN_VER_17_S01_KeepPassLessonsInOwnGraph {
    doc /*
      MN-REQ-17.1: Keep what a pass validated and taught in the user's own graph. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      Open a named session, write facts that stand for what a pass
      validated and taught, end the pass, then read the same session in
      the same process. Pass: the read returns every written fact
      unchanged. Fail: a written fact is missing or changed. Run on the
      local MemNet on the user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-17-S01";

    subject system : MemNetSystem;

    objective keepPassLessons {
      verify keepPassLessonsReq;
    }
  }

  verification def MN_VER_17_S02_NextPassStartsFromKeptGraph {
    doc /*
      MN-REQ-17.2: Every step of the next pass starts from the kept graph. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      At each step of the next pass, recall the user's graph with a
      bounded pin_map cue taken from an earlier pass. Pass: each reply
      holds the facts that earlier pass kept, within the pin_map caps.
      Fail: a kept fact that the cue names is missing at any step. Run
      on both deployments.
    */
    attribute verificationId : String = "MN-VER-17-S02";

    subject system : MemNetSystem;

    objective nextPassStartsFromKeptGraph {
      verify nextPassStartsFromKeptGraphReq;
    }
  }

  verification def MN_VER_17_S03_GraphGrowsAcrossPasses {
    doc /*
      MN-REQ-17.3: The user's graph grows across passes. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      Write facts in one pass, then write new facts in the next pass to
      the same graph, then read it. Pass: the read returns the earlier
      facts and the new facts. Fail: an earlier fact is lost or replaced
      without the user changing it. Run on both deployments.
    */
    attribute verificationId : String = "MN-VER-17-S03";

    subject system : MemNetSystem;

    objective graphGrowsAcrossPasses {
      verify graphGrowsAcrossPassesReq;
    }
  }

  verification def MN_VER_17_S04_KeptGraphSurvivesRestart {
    doc /*
      MN-REQ-17.4, MN-REQ-06.20: Kept graph survives a restart by default.
      Specified, not implemented: the current code still defaults to off.
      Derived from inkmirage-platform@426cfa56 SM-R-6.

      Start a test MemNet serve with MEMNET_PERSIST unset, write a fact, wait
      until the persistence worker has saved it, restart the process, then
      read the same session. Pass: the fact is returned. Fail: it is missing.
      Repeat with MEMNET_PERSIST=off: pass only if live persistence does not
      run. Run on the local MemNet on the user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-17-S04";

    subject system : MemNetSystem;

    objective keptGraphSurvivesRestart {
      verify keptGraphSurvivesRestartReq;
    }
  }

  verification def MN_VER_17_S05_RecallExpiredGraphForNextPass {
    doc /*
      MN-REQ-17.5, MN-REQ-01.3: Recall an expired graph for the next pass by
      default. Specified, not implemented: the current code still defaults to
      off. Derived from inkmirage-platform@426cfa56 SM-R-6.

      Start a test MemNet with MEMNET_SAVE_ON_EXPIRE unset, write a fact, let
      the session expire, recall it from the expired-session store, then read
      it. Pass: the fact is returned. Fail: it is missing. Repeat with
      MEMNET_SAVE_ON_EXPIRE explicitly off: pass only if expiry drops the
      session without an expire-save snapshot. Run on both deployments.
    */
    attribute verificationId : String = "MN-VER-17-S05";

    subject system : MemNetSystem;

    objective recallExpiredGraph {
      verify recallExpiredGraphReq;
    }
  }

  verification def MN_VER_17_S06_OwnGraphApartFromOtherProducts {
    doc /*
      MN-REQ-17.6: Online sessions kept apart per product by the gateway. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      On a test online MemNet, with two products' credentials, try through the
      product gateway from one product to list, read and change a session of
      the other, and open a new session. Pass: each attempt is refused
      gateway_forbidden_session, the list omits the other product's session,
      and the new session is placed on a backend configured for the calling
      product. Fail: any attempt succeeds, the session is listed, or the new
      session is placed on another backend. This checks separation between
      products only; it does not check separation between users.
    */
    attribute verificationId : String = "MN-VER-17-S06";

    subject system : MemNetSystem;

    objective ownGraphApartFromOtherProducts {
      verify ownGraphApartFromOtherProductsReq;
    }
  }

  verification def MN_VER_17_S07_OwnGraphKeptFromUngrantedCallers {
    doc /*
      MN-REQ-17.7: Calling product keeps each user's online graph apart. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      On a test online MemNet, with two different users of one SysteMirage
      product, write different facts for each user through that product, with
      each user working in a separate session chosen by the product. Then have
      each user read their graph through the product, and have one user ask
      the product for the other user's graph. Pass: each user reads only their
      own facts, and the product refuses the request for the other user's
      graph. Fail: one user reads or changes the other user's graph through
      the product. The separation verified here is done by the calling
      product; MemNet is not expected to separate accounts by itself.
    */
    attribute verificationId : String = "MN-VER-17-S07";

    subject system : MemNetSystem;

    objective ownGraphKeptFromUngrantedCallers {
      verify ownGraphKeptFromUngrantedCallersReq;
    }
  }

  verification def MN_VER_17_S08_SameKeepAndStartOnBothDeployments {
    doc /*
      MN-REQ-17.8: Same keep and start-from on both deployments. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      Run the same write of what a pass validated and taught, and the
      same later recall by session, once against a local MemNet on the
      user's PC and once against the online MemNet. Pass: both return
      the same kept facts. Fail: the two results differ.
    */
    attribute verificationId : String = "MN-VER-17-S08";

    subject system : MemNetSystem;

    objective sameOnBothDeployments {
      verify sameOnBothDeploymentsReq;
    }
  }

  verification def MN_VER_17_S09_OnlineAccessThroughProductGateway {
    doc /*
      MN-REQ-17.9: Online access through the product gateway with a product credential. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      On a test online MemNet, send the product gateway the same request with
      a valid product credential, with no credential, with an unknown
      credential and with a revoked credential. Inspect the online deployment
      for direct paths to backend serves. Pass: the valid request is
      forwarded, each other request is refused gateway_auth (HTTP 401) without
      forwarding, and users and agents have no direct network path to a
      backend serve. Fail: a request without a valid credential is forwarded,
      or a direct path is open to users or agents.
      Also present a retired ops-portal tip key and a retired plain-MCP token,
      and check that SysMLEdge reaches the online MemNet through the gateway.
      Pass only if both retired credentials are refused and SysMLEdge has no
      direct serve link.
    */
    attribute verificationId : String = "MN-VER-17-S09";

    subject system : MemNetSystem;

    objective onlineAccessThroughGateway {
      verify onlineAccessThroughGatewayReq;
    }
  }

  verification def MN_VER_17_S10_LocalGraphDirectAccess {
    doc /*
      MN-REQ-17.10: Direct access to the user's own local graph. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      On the user's PC, run a local MemNet with no product gateway. Write a
      fact directly to a local session and read it back, without a product
      credential. Pass: the write succeeds and the read returns the fact.
      Fail: either needs a product gateway or a product credential, or the
      fact is missing.
    */
    attribute verificationId : String = "MN-VER-17-S10";

    subject system : MemNetSystem;

    objective localGraphDirectAccess {
      verify localGraphDirectAccessReq;
    }
  }

  verification def MN_VER_17_S11_GraphDeliveryToUser {
    doc /*
      MN-REQ-17.11: Deliver the user's graph only through systemiragian or an online SysteMirage product. Specified, not implemented.
      Derived from inkmirage-platform@426cfa56 SM-R-6.
      With test data, write a known fact to a local MemNet on the user's PC
      and to a separate test online MemNet. Have the user read the local graph
      through systemiragian and the online graph through a SysteMirage
      product. Then try, as that user, to read the test online graph through
      its gateway without a product credential, and inspect the test
      deployment for any direct path from users or agents to the online
      backend serve. Pass: both product reads return the known fact, the
      gateway read is refused gateway_auth (HTTP 401) with no graph content,
      and no direct path to the online backend serve is open to users or
      agents. Fail: either product read misses the fact, or the user receives
      graph content straight from the online MemNet.
      Also try to receive the test online graph with a retired ops-portal tip
      key, through retired plain MCP, and through the retired SysMLEdge direct
      serve link. Pass only if none of them returns graph content.
    */
    attribute verificationId : String = "MN-VER-17-S11";

    subject system : MemNetSystem;

    objective graphDeliveryToUser {
      verify graphDeliveryToUserReq;
    }
  }

  verification def MN_VER_17_S12_MoveLessonsBetweenLocalAndOnline {
    doc /*
      MN-REQ-17.12: Move lessons between local and online graphs through
      systemiragian and the products. Specified, not implemented. Derived from
      inkmirage-platform@426cfa56 SM-R-6. With test data, move one lesson from
      a local MemNet through systemiragian and a SysteMirage product to the
      online MemNet, and move a different lesson from the online MemNet
      through a SysteMirage product and systemiragian to the local MemNet.
      Then attempt a transfer straight to the test online MemNet without a
      product. Pass: both transferred lessons are read back at the destination
      with the same values, and the direct transfer is refused or has no
      reachable path and transfers nothing. Fail: a lesson is missing or
      changed, or the direct transfer succeeds.
    */
    attribute verificationId : String = "MN-VER-17-S12";

    subject system : MemNetSystem;

    objective check {
      verify moveLessonsBetweenLocalAndOnlineReq;
    }
  }

  verification def MN_VER_18_S01_BoundedReadLatency {
    doc /*
      MN-REQ-18.1: Bounded read latency. Specified, not implemented.
      Derived from inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell.
      Load a session with the reference record count (TBD). Run the
      reference set of bounded reads (a one-node cue, a neighbourhood at
      the default depth and a locator cue list) many times on each
      deployment and record the 95th percentile reply time and the
      record count. Pass: each 95th percentile is at most its target.
      Fail: any is over. Until the targets are set, the run records the
      measured values and is not a pass. Run on the local MemNet on the
      user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-18-S01";

    subject system : MemNetSystem;

    objective boundedReadLatency {
      verify boundedReadLatencyReq;
    }
  }

  verification def MN_VER_18_S02_WriteLatency {
    doc /*
      MN-REQ-18.2: Write latency. Specified, not implemented. Derived
      from inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell.
      Send the reference write batch (TBD records) many times to a
      session of the reference size (TBD) on each deployment and record
      the 95th percentile reply time. Read the written records back.
      Pass: the 95th percentile is at most the target and every
      acknowledged record is returned. Fail: it is over, or a record is
      missing. Until the target is set, the run records the measured
      value and is not a pass. Run on the local MemNet on the user's PC
      and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-18-S02";

    subject system : MemNetSystem;

    objective writeLatency {
      verify writeLatencyReq;
    }
  }

  verification def MN_VER_18_S03_ThroughputUnderLoad {
    doc /*
      MN-REQ-18.3: Read throughput under load. Specified, not
      implemented. Derived from
      inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
      performWell.
      On a test serve of each deployment, run bounded reads from the
      reference number of concurrent sessions (TBD) for a fixed period
      and count the successful replies per second. Pass: the rate is at
      least the target and no read fails or returns another session's
      data. Fail: the rate is under the target, or a read fails or
      crosses sessions. Until the target is set, the run records the
      measured rate and is not a pass. Run on the local MemNet on the
      user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-18-S03";

    subject system : MemNetSystem;

    objective throughputUnderLoad {
      verify throughputUnderLoadReq;
    }
  }

  verification def MN_VER_18_S04_KeptGraphLoadTime {
    doc /*
      MN-REQ-18.4: Kept graph load time. Specified, not implemented.
      Derived from inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell.
      Save a session with the reference record count (TBD), load it on a
      fresh process of each deployment, and time from the load request
      to the first successful bounded read. Pass: the time is at most
      the target and the read returns the saved facts. Fail: it is over,
      or a fact is missing. Until the target is set, the run records the
      measured time and is not a pass. Run on the local MemNet on the
      user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-18-S04";

    subject system : MemNetSystem;

    objective keptGraphLoadTime {
      verify keptGraphLoadTimeReq;
    }
  }

  verification def MN_VER_18_S05_BoundedCostReads {
    doc /*
      MN-REQ-18.5: Bounded cost reads. Specified, not implemented.
      Derived from inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell.
      Build a base session and a larger one that adds TBD records
      outside the reach of the reference reads. Run each reference
      traversal and search (a neighbourhood, a path, a cue with and
      without a declared index, and a bounded tabular read) with the
      same depth and row limits on both, many times. Pass: each reply is
      the same on both sessions and its 95th percentile time on the
      larger one is at most TBD percent higher. Fail: a reply differs or
      a time rises more. Until the numbers are set, the run records the
      measured times and is not a pass. Run on the local MemNet on the
      user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-18-S05";

    subject system : MemNetSystem;

    objective boundedCostReads {
      verify boundedCostReadsReq;
    }
  }

  verification def MN_VER_18_S06_ChangesMatchModel {
    doc /*
      MN-REQ-18.6: Changes match the saved model. Specified, not
      implemented. Derived from
      inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
      performWell.
      On the head of a MemNet code change, run the stamp verify check
      against the saved model revision the change names. Then repeat on
      a copy with a planted mismatch. Pass: the change names a saved
      model revision, the check reports no mismatch on the change and
      reports the planted one. Fail: no revision is named, a mismatch is
      reported on the change, or the planted one is missed. Run on the
      MemNet repository that both deployments are built from.
    */
    attribute verificationId : String = "MN-VER-18-S06";

    subject system : MemNetSystem;

    objective changesMatchModel {
      verify changesMatchModelReq;
    }
  }

  verification def MN_VER_18_S07_CheckedSimpleChanges {
    doc /*
      MN-REQ-18.7: Checked, single-purpose, simple changes. Specified,
      not implemented. Derived from
      inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
      performWell.
      Take the last TBD merged MemNet code changes. For each, compare
      the check results with the time review was asked, have a reviewer
      who did not write it compare the edits with the stated purpose,
      and measure the length and cyclomatic complexity of each touched
      function. Pass: every required check passed before review was
      asked, every edit serves the one stated purpose, and no touched
      function is over either limit. Fail: any of these is not so. Until
      the limits are set, the run records the measured values and is not
      a pass. Run on the MemNet repository that both deployments are
      built from.
    */
    attribute verificationId : String = "MN-VER-18-S07";

    subject system : MemNetSystem;

    objective checkedSimpleChanges {
      verify checkedSimpleChangesReq;
    }
  }

  verification def MN_VER_19_S01_NeededSubgraphOnly {
    doc /*
      MN-REQ-19.1: Needed subgraph only. Specified, not implemented.
      Derived from inkmirage-platform@d909f319 SM-R-9.
      Build a session holding a cued element, its neighbours and many
      unrelated records. Read by the cue with a set depth and row cap.
      Pass: the reply holds the cued element and its neighbours within
      that depth, holds no unrelated record and no more rows than the
      cap, and marks any cut. Fail: an unrelated record appears, a bound
      is exceeded, or a cut is not marked. Run on the local MemNet on
      the user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-19-S01";

    subject system : MemNetSystem;

    objective neededSubgraphOnly {
      verify neededSubgraphOnlyReq;
    }
  }

  verification def MN_VER_19_S02_ContinueCutRead {
    doc /*
      MN-REQ-19.2: Continue a cut read. Specified, not implemented.
      Derived from inkmirage-platform@d909f319 SM-R-9.
      Read a neighbourhood larger than the row cap with paging on, then
      follow each cursor until none remains, with no writes between
      pages; repeat with a cue list and a bounded tabular read. Pass:
      the pages joined equal the rows of one unpaged read with a large
      enough cap, with no gap and no repeat. Fail: a row is missing or
      repeated. Run on the local MemNet on the user's PC and on the
      online MemNet.
    */
    attribute verificationId : String = "MN-VER-19-S02";

    subject system : MemNetSystem;

    objective continueCutRead {
      verify continueCutReadReq;
    }
  }

  verification def MN_VER_19_S03_ReplySizeBudget {
    doc /*
      MN-REQ-19.3: Reply size limit. Specified, not implemented. Derived
      from inkmirage-platform@d909f319 SM-R-9.
      Read a subgraph whose rows hold long values with a size limit
      smaller than the full reply. Pass: the reply is no larger than the
      limit, holds no partly cut record, and states that it was cut.
      Fail: the reply is larger, a record is cut inside, or the cut is
      not stated. Run on the local MemNet on the user's PC and on the
      online MemNet.
    */
    attribute verificationId : String = "MN-VER-19-S03";

    subject system : MemNetSystem;

    objective replySizeBudget {
      verify replySizeBudgetReq;
    }
  }

  verification def MN_VER_19_S04_ReplySizeReported {
    doc /*
      MN-REQ-19.4: Reply size reported. Specified, not implemented.
      Derived from inkmirage-platform@d909f319 SM-R-9.
      Run a one-node read, a neighbourhood read, a cue list and a
      bounded tabular read. Measure each reply independently in the
      stated unit. Pass: each reply states a size that matches the
      measurement by the documented counting rule. Fail: a reply states
      no size or a wrong one. Run on the local MemNet on the user's PC
      and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-19-S04";

    subject system : MemNetSystem;

    objective replySizeReported {
      verify replySizeReportedReq;
    }
  }

  verification def MN_VER_19_S05_ContextByElementOrDecision {
    doc /*
      MN-REQ-19.5: Context by element or decision. Specified, not
      implemented. Derived from inkmirage-platform@d909f319 SM-R-9.
      Write an element and a decision about it, each with links and a
      locator, to a session. With a fresh caller that is given only the
      session id and a name or locator, with no file and no earlier
      history, read each one. Pass: each reply holds the named node and
      its linked facts, and a name that matches several nodes lists them
      all as a cue conflict. Fail: a linked fact is missing or one match
      is picked silently. Run on the local MemNet on the user's PC and
      on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-19-S05";

    subject system : MemNetSystem;

    objective contextByElementOrDecision {
      verify contextByElementOrDecisionReq;
    }
  }

  verification def MN_VER_19_S06_CompactTextForm {
    doc /*
      MN-REQ-19.6: Compact text form. Specified, not implemented.
      Derived from inkmirage-platform@d909f319 SM-R-9.
      Read the reference subgraph (TBD) and count the reply's tokens
      with the chosen tokenizer (TBD). Pass: the count is at most the
      target, every node, edge and stored property of the reference
      subgraph is in the reply, and each returned node and edge line is
      accepted back by mutate. Fail: the count is over, a fact is
      missing, or a line is refused. Until the target is set, the run
      records the measured count and is not a pass. Run on the local
      MemNet on the user's PC and on the online MemNet.
    */
    attribute verificationId : String = "MN-VER-19-S06";

    subject system : MemNetSystem;

    objective compactTextForm {
      verify compactTextFormReq;
    }
  }

  verification def MN_VER_20_S01_DurableWriteAcknowledgement {
    doc /*
      MN-REQ-20.1: Every write acknowledged only when durable, by
      default. Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Start the serve with default settings. In a product desk session
      and in another session, create, change and delete nodes and edges,
      including a cross-session edge, without asking for durable
      acknowledgement and without marking either session. Also submit a
      refused write and a dry run. Once each reply arrives, record
      whether the write is on disk. Then stop the serve without a clean
      shutdown and start it again. Finally make the durable store fail
      and submit a write. Pass: every successful write is on disk when
      its reply arrives and is present after the restart; the refused
      write and the dry run change nothing; the write that cannot be
      made durable returns an error and no success. Fail: any write is
      acknowledged before it is durable or is missing after the restart,
      or a failed durable write is acknowledged as success. Run on the
      local MemNet on the user's PC and on the online MemNet through the
      product gateway.
      */
    attribute verificationId : String = "MN-VER-20-S01";

    subject system : MemNetSystem;

    objective durableWriteAck {
      verify durableWriteAckReq;
    }
  }

  verification def MN_VER_20_S02_PerSessionDurability {
    doc /*
      MN-REQ-20.2: RETIRED 2026-12-31. MN-REQ-20.2 is merged into
      MN-REQ-20.1, and this case verifies nothing. MN-VER-20-S01
      verifies the default durable acknowledgement of every write.
    */
    attribute verificationId : String = "MN-VER-20-S02";

    subject system : MemNetSystem;
  }

  verification def MN_VER_20_S03_AsOfRevisionRead {
    doc /*
      MN-REQ-20.3: Engine reads the graph as of a named revision.
      Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Commit several revisions to a session through the product gateway,
      changing and deleting nodes between them, with no revision records
      written by the product. Restart the serve. Read the session as of
      each revision the engine assigned. Pass: each read is answered by
      the engine and equals the graph as it stood at that revision, and
      the current graph is unchanged. Fail: a read shows a later change,
      misses an earlier record, needs the product to replay its own
      records, or changes the session. Run on the local MemNet on the
      user's PC and on the online MemNet.
      */
    attribute verificationId : String = "MN-VER-20-S03";

    subject system : MemNetSystem;

    objective asOfRevisionRead {
      verify asOfRevisionReadReq;
    }
  }

  verification def MN_VER_20_S04_DurableOperationLog {
    doc /*
      MN-REQ-20.4: Engine keeps a durable replayable log of mutations.
      Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Apply a series of mutations and one refused mutation to a session,
      without the product storing operation records. Restart the serve
      and restore a backup into a scratch copy. Pass: the engine's log
      holds every committed mutation once, in order, with its revision,
      holds nothing for the refused mutation, and replaying that log
      from the base snapshot equals the session after both the restart
      and the restore. Fail: a mutation is missing, repeated, out of
      order or lost, or the history depends on records kept by the
      product.
      */
    attribute verificationId : String = "MN-VER-20-S04";

    subject system : MemNetSystem;

    objective durableOperationLog {
      verify durableOperationLogReq;
    }
  }

  verification def MN_VER_20_S05_StablePagingCursor {
    doc /*
      MN-REQ-20.5: Cursor stays usable across writes, restart and
      restore. Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Start a paged read and keep its cursor. Write to the session, then
      continue with the cursor; repeat across a restart and a restore
      from backup. Pass: each continuation returns the next rows of the
      revision at which the cursor was issued, with no gap and no
      repeat. Fail: the cursor is refused as stale, or rows are missing
      or repeated.
    */
    attribute verificationId : String = "MN-VER-20-S05";

    subject system : MemNetSystem;

    objective stablePagingCursor {
      verify stablePagingCursorReq;
    }
  }

  verification def MN_VER_20_S06_CanonicalDeskCapacity {
    doc /*
      MN-REQ-20.6: Modest raised ceiling of 10000 rows. Specified, not
      implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Load a canonical desk, opted in to the raised ceiling, to 10000
      records. Then submit one more record and a batch containing a new
      record together with another change. Separately load 5000 records
      into a session that has not opted in and submit one more. Pass:
      all 10000 records of the raised session are stored and survive
      restart and restore; the additional writes are refused whole with
      no record lost; the session that has not opted in refuses its
      5001st record. Also check that the default
      MEMNET_MAX_SESSION_BYTES of 163840000 gives 16384 bytes per row at
      10000 rows. Fail: a record is refused below the cap, a cap is
      exceeded, or a record is lost.
      */
    attribute verificationId : String = "MN-VER-20-S06";

    subject system : MemNetSystem;

    objective canonicalDeskCapacity {
      verify canonicalDeskCapacityReq;
    }
  }

  verification def MN_VER_20_S07_DeskSplitAcrossSessions {
    doc /*
      MN-REQ-20.7: Large desk split into linked sessions as the primary
      path. Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Bring a desk close to the default cap and split it across two or
      more linked sessions, then grow the whole desk beyond 10000
      records by splitting again. Read it from one session across the
      links, and repeat after a restart. Pass: the read returns the
      elements of every linked session within the hop and row bounds,
      every element keeps its identity, each session stays within its
      cap, and any link not followed is marked. Fail: a linked session's
      elements are missing without a mark, an element changes identity,
      or a session passes its cap.
      */
    attribute verificationId : String = "MN-VER-20-S07";

    subject system : MemNetSystem;

    objective deskSplitAcrossSessions {
      verify deskSplitAcrossSessionsReq;
    }
  }

  verification def MN_VER_20_S08_DurableTypedCrossSessionEdges {
    doc /*
      MN-REQ-20.8: Durable typed edges between sessions. Specified, not
      implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Store a typed edge from a node in one session to a node in another
      session, then restart the serve and restore from backup. Pass: the
      edge, with its type and properties, is present after both, and
      points at the same target node. Fail: the edge, its type or its
      target is lost or changed.
    */
    attribute verificationId : String = "MN-VER-20-S08";

    subject system : MemNetSystem;

    objective typedCrossSessionEdge {
      verify typedCrossSessionEdgeReq;
    }
  }

  verification def MN_VER_20_S09_CrossSessionEdgeTraversal {
    doc /*
      MN-REQ-20.9: Traversal and queries across cross-session edges.
      Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Build three sessions linked by typed cross-session edges and
      traverse from the first with a hop bound. Pass: the traversal
      reaches the linked nodes within the bound and the row cap, and
      lists links not followed with a reason. Fail: a reachable linked
      node is missing without a reason, or a bound is exceeded.
    */
    attribute verificationId : String = "MN-VER-20-S09";

    subject system : MemNetSystem;

    objective crossSessionEdgeTraversal {
      verify crossSessionEdgeTraversalReq;
    }
  }

  verification def MN_VER_20_S10_CrossSessionFarEndChecks {
    doc /*
      MN-REQ-20.10: Existing edges flagged retired or deleted; access
      checked. Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Make cross-session edges to four existing accessible nodes and to
      a node the caller may not access. Then retire one node, delete
      another, make a third inaccessible, and leave the fourth
      unchanged. Read each edge before and after a restart. Pass: the
      edge to the retired node is kept and flagged retired, the edge to
      the deleted node is kept and flagged deleted, the unchanged node
      is returned as available, and each inaccessible node is reported
      not reachable without saying whether it exists, is retired or is
      deleted; the same holds for a node of another product. Fail:
      retired and deleted are reported with the same flag, an existing
      edge is dropped, a retired or deleted node is returned as
      available, or an inaccessible node is revealed.
      */
    attribute verificationId : String = "MN-VER-20-S10";

    subject system : MemNetSystem;

    objective crossSessionFarEndChecks {
      verify crossSessionFarEndChecksReq;
    }
  }

  verification def MN_VER_20_S11_CrossSessionEdgeExpiry {
    doc /*
      MN-REQ-20.11: Edges when a session expires, is expire-saved or
      deleted. Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Make a cross-session edge, then let the target session expire with
      expire-save on, recall it, and separately close a target session;
      repeat with the source session expiring. Pass: each case gives the
      defined result, and an edge kept with an expire-saved session
      returns when that session is recalled. Fail: a result differs, or
      an edge is lost although its session was recalled.
    */
    attribute verificationId : String = "MN-VER-20-S11";

    subject system : MemNetSystem;

    objective crossSessionEdgeExpiry {
      verify crossSessionEdgeExpiryReq;
    }
  }

  verification def MN_VER_20_S12_CrossSessionEdgeWriteCheck {
    doc /*
      MN-REQ-20.12: New edge to a missing or retired node refused.
      Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Write a new cross-session edge to an existing active target node,
      to a missing target node, to a retired target node, and as a
      caller without write access to the source session. Repeat for the
      missing and retired targets inside a batch that also creates
      another node. Pass: the first edge is stored, and each other write
      is refused and stores nothing. Fail: an edge to a missing or
      retired node is stored, or a refused write leaves any part of its
      batch.
      */
    attribute verificationId : String = "MN-VER-20-S12";

    subject system : MemNetSystem;

    objective crossSessionEdgeWriteCheck {
      verify crossSessionEdgeWriteCheckReq;
    }
  }

  verification def MN_VER_20_S13_CrossSessionEdgePersistence {
    doc /*
      MN-REQ-20.13: Edges kept in checkpoint, persist, expire-save and
      backup. Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Store cross-session edges, then take a checkpoint, a live persist
      snapshot and an expire-save, back them up, and restore each. Pass:
      every edge is present after each restore, in the session that
      stores it. Fail: an edge is missing after any restore.
    */
    attribute verificationId : String = "MN-VER-20-S13";

    subject system : MemNetSystem;

    objective crossSessionEdgePersistence {
      verify crossSessionEdgePersistenceReq;
    }
  }

  verification def MN_VER_20_S14_CrossSessionEdgesAsOfRevision {
    doc /*
      MN-REQ-20.14: Cross-session edges in as-of-revision reads.
      Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Store and later delete a cross-session edge across several
      revisions, and change the target node in the target session. Read
      as of an earlier revision. Pass: the read returns the edges stored
      at that revision, and each far end is reported with its state at
      the named target revision or, if none is named, now. Fail: an edge
      from another revision appears, or a far-end state is wrong or
      unmarked.
    */
    attribute verificationId : String = "MN-VER-20-S14";

    subject system : MemNetSystem;

    objective crossSessionEdgesAsOf {
      verify crossSessionEdgesAsOfReq;
    }
  }

  verification def MN_VER_20_S15_RestoreDrillBeforeGoLive {
    doc /*
      MN-REQ-20.15: Restore drill before go-live. Specified, not
      implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Before a release that changes stored data goes live, restore the
      latest backup to a scratch directory and verify it. Pass: every
      desk session, its operation log and its cross-session edges load
      and match the backup manifest. Fail: any session, log entry or
      edge is missing or differs.
    */
    attribute verificationId : String = "MN-VER-20-S15";

    subject system : MemNetSystem;

    objective restoreDrill {
      verify restoreDrillReq;
    }
  }

  verification def MN_VER_20_S16_RollbackReadability {
    doc /*
      MN-REQ-20.16: Rollback keeps sessions readable. Specified, not
      implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Upgrade a serve holding desk sessions, then roll back to the
      previous release. Pass: every session is readable on the previous
      release, or, if the new format cannot be read there, the backup in
      the previous format taken before the upgrade restores every
      session. Fail: a session cannot be read and no readable backup
      exists.
    */
    attribute verificationId : String = "MN-VER-20-S16";

    subject system : MemNetSystem;

    objective rollbackReadability {
      verify rollbackReadabilityReq;
    }
  }

  verification def MN_VER_20_S17_SplitDeskAtomicCommit {
    doc /*
      MN-REQ-20.17: One atomic commit and one revision for a split desk.
      Specified, not implemented.
      Derived from SysMLEdge graph-as-record decision, 2026-12-31.
      Through the product gateway, split one desk into three linked
      sessions on one backend, and add an edge from one of them to a
      separate desk. Commit one change to two of the three member
      sessions, including a new edge between them. Then submit a change
      to all three in which one member refuses its part, once because of
      a row cap and once because of a new edge to a missing node, and
      stop the serve during another commit, once before and once after
      its durable commit point. Pass: the first commit yields exactly
      one desk revision; reading every member session, including the
      unmodified one, as of that desk revision and as of the previous
      desk revision returns the matching state; each refused commit
      changes no member and creates no desk revision; after each restart
      every member is wholly before or wholly after the interrupted
      commit; a commit across members placed on different backends is
      refused and writes nothing. Fail: a partial change or a mixed desk
      revision is visible, more than one desk revision results, or a
      refused commit changes anything. Repeat with a separate commit on
      the separate desk: it need not create a revision on the first
      desk.
    */
    attribute verificationId : String = "MN-VER-20-S17";

    subject system : MemNetSystem;

    objective splitDeskAtomicCommit {
      verify splitDeskAtomicCommitReq;
    }
  }

  // --- MN-REQ-21 verification (graph-native desks, inkmirage-platform@360b1e9d SM-R-10 to SM-R-17) ---

  verification def MN_VER_21_S01_HistorySurvivesSessionEnd {
    doc /*
      MN-REQ-21.1: MemNet shall let a product find every kept revision and
      operation log entry of a desk record under that record's one stable record
      id after the record's session has been closed, has expired or has been
      reloaded.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-16, inkmirage-platform@360b1e9d
      SM-R-12, inkmirage-platform@360b1e9d SM-R-13.
      Through the product gateway, have one product attach a session to a desk
      record under a caller-supplied record id different from the session id,
      and write several revisions. Close that session, then open a new session
      with another session id attached to the same record id; check that its
      state and every kept revision and log entry are unchanged and that its
      next write takes the next revision number. Repeat after expiry and after a
      reload into a new session, then restart and restore a backup. Another
      product's attempt to attach to or read that record is refused and changes
      nothing.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S01";

    subject system : MemNetSystem;

    objective historySurvivesSessionEnd {
      verify historySurvivesSessionEndReq;
    }
  }

  verification def MN_VER_21_S02_PermanentRecordLifecycle {
    doc /*
      MN-REQ-21.2: MemNet shall let a product mark a desk record as permanent,
      so that its session, revisions and operation log are not removed by the
      session time-to-live.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-16, inkmirage-platform@360b1e9d
      SM-R-12, inkmirage-platform@360b1e9d SM-R-13.
      Through the product gateway, open a default session, a session attached to
      a non-permanent record, and a session attached to a permanent record.
      Advance the clock past the session time-to-live, restart, and check again.
      The default session and the non-permanent session expire; the
      non-permanent record keeps its history. The permanent session, its
      revisions and its operation log remain, also for a new session attached to
      that record. A product's attempt to delete the kept record is refused and
      changes nothing; an operator can delete it.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S02";

    subject system : MemNetSystem;

    objective permanentRecordLifecycle {
      verify permanentRecordLifecycleReq;
    }
  }

  verification def MN_VER_21_S03_SemanticOperationRecord {
    doc /*
      MN-REQ-21.3: MemNet shall let a product have each committed write recorded
      in the operation log as a semantic operation batch that names the writer,
      the agent label, the reason, the operation kind and the ids of the nodes
      and edges it changed.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12, inkmirage-platform@360b1e9d
      SM-R-16, inkmirage-platform@360b1e9d SM-R-14.
      Through the product gateway, write with each write command once with an
      agent label and a reason and once without either, using an authenticated
      account and an authenticated key. Check that every logged write records
      the authenticated principal (account or key identifier), the operation
      kind and the changed ids, and records an absent agent label or reason as
      empty. Send a write that tries to name another writer; check that it
      cannot record that other writer. Check that no secret credential appears
      in the log. A refused write and a dry run add no entry. Restart and
      restore, and read the same entries.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S03";

    subject system : MemNetSystem;

    objective semanticOperationRecord {
      verify semanticOperationRecordReq;
    }
  }

  verification def MN_VER_21_S04_ReadOperationHistory {
    doc /*
      MN-REQ-21.4: MemNet shall let a product read the recorded operation
      batches of a desk record as history, in revision order, from a named
      revision.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12, inkmirage-platform@360b1e9d
      SM-R-16, inkmirage-platform@360b1e9d SM-R-14.
      Through the product gateway, write to a desk record, close its session and
      write again through a new session attached to the same record id. Read the
      history by record id from revision 0, from a middle revision and from the
      head. Check that the batches are in revision order and show the
      authenticated principal, the optional agent label and reason, the
      operation kind and the changed ids. An unkept revision is refused and
      changes nothing.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S04";

    subject system : MemNetSystem;

    objective readOperationHistory {
      verify readOperationHistoryReq;
    }
  }

  verification def MN_VER_21_S05_NamedRevisionLabels {
    doc /*
      MN-REQ-21.5: MemNet shall let a product give a revision of a desk
      record a name, such as a tag or an edition, and read the record as
      of that name.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-16, inkmirage-platform@360b1e9d
      SM-R-14, inkmirage-platform@360b1e9d SM-R-15,
      inkmirage-platform@360b1e9d SM-R-13.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.27.0.
    */
    attribute verificationId : String = "MN-VER-21-S05";

    subject system : MemNetSystem;

    objective namedRevisionLabels {
      verify namedRevisionLabelsReq;
    }
  }

  verification def MN_VER_21_S06_CompactionKeepsNamedRevisions {
    doc /*
      MN-REQ-21.6: MemNet shall let an operator compact the operation
      log of a desk record while every revision that a name pins stays
      readable as of that revision.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-16, inkmirage-platform@360b1e9d
      SM-R-14, inkmirage-platform@360b1e9d SM-R-15,
      inkmirage-platform@360b1e9d SM-R-13.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.27.0.
    */
    attribute verificationId : String = "MN-VER-21-S06";

    subject system : MemNetSystem;

    objective compactionKeepsNamedRevisions {
      verify compactionKeepsNamedRevisionsReq;
    }
  }

  verification def MN_VER_21_S07_HistoryRetentionAndPurge {
    doc /*
      MN-REQ-21.7: MemNet shall let a product purge the history of a
      desk record older than a stated retention point, except revisions
      that a name pins, from the live store and from the operation log.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S07";

    subject system : MemNetSystem;

    objective historyRetentionAndPurge {
      verify historyRetentionAndPurgeReq;
    }
  }

  verification def MN_VER_21_S08_HistoryRedaction {
    doc /*
      MN-REQ-21.8: MemNet shall let a product redact a named value from
      every kept revision and operation log entry of a desk record, so
      that no later read, including an as-of read, returns it.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S08";

    subject system : MemNetSystem;

    objective historyRedaction {
      verify historyRedactionReq;
    }
  }

  verification def MN_VER_21_S09_PerAccountEncryptionAtRest {
    doc /*
      MN-REQ-21.9: MemNet shall let a product have each account's stored
      graph, snapshots and operation log encrypted at rest under that
      account's own key.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S09";

    subject system : MemNetSystem;

    objective perAccountEncryptionAtRest {
      verify perAccountEncryptionAtRestReq;
    }
  }

  verification def MN_VER_21_S10_ExpectedRevisionWrite {
    doc /*
      MN-REQ-21.10: MemNet shall let a product commit a write only when the
      session is still at the revision the write names as expected, and
      otherwise refuse the write and change nothing.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-13, inkmirage-platform@360b1e9d
      SM-R-14.
      Through the product gateway, commit a write that names the current
      revision as expected, then send writes naming a stale revision and a
      future revision; each is refused and changes neither the record nor its
      history. Send two concurrent writes naming the same expected revision;
      only one commits. Send a write without an expected revision; it commits.
      Attach a new session to the same record and repeat.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S10";

    subject system : MemNetSystem;

    objective expectedRevisionWrite {
      verify expectedRevisionWriteReq;
    }
  }

  verification def MN_VER_21_S11_NetChangesSinceRevision {
    doc /*
      MN-REQ-21.11: MemNet shall let a product read the net changes to nodes and
      edges of a session between a named revision and a later revision, without
      reading the full history.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-13.
      Through the product gateway, create, change and delete nodes and edges
      across several revisions of a desk record, continuing in a new session
      attached to the same record. Read the net changes from each earlier
      revision to a later one and compare them with the difference between the
      two as-of states. An element created and then deleted does not appear.
      Check that the product receives only the net changes. A reversed range or
      an unknown revision is refused and changes nothing.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S11";

    subject system : MemNetSystem;

    objective netChangesSinceRevision {
      verify netChangesSinceRevisionReq;
    }
  }

  verification def MN_VER_21_S12_StableIdNotRenamed {
    doc /*
      MN-REQ-21.12: MemNet shall let a product declare a session's ids stable,
      and in such a session refuse a write that renames an id, merges two ids or
      gives a retired id to a different element.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-13, inkmirage-platform@360b1e9d
      SM-R-14.
      Open each kind of desk session through the product gateway and check that
      every one declares stable ids. In a stable-id session, create nodes and
      edges with caller-supplied ids; a create without an id, a rename and a
      merge are refused. Delete an element, close the session and attach a new
      session to the same record. Creating another element with that deleted id
      is refused, as is giving the id to an element by renaming or merging.
      Reload content that holds the deleted element: without an explicit revival
      the deleted id is not silently reused; with an explicit revival the same
      element returns under the same id and the operation log records the
      revival. Restart and restore, and check that every id is still reserved.
      In a non-desk session without stable ids, check that creating without an
      id still works and the engine may assign an id (MN-REQ-02.8). Every
      refused write changes nothing.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S12";

    subject system : MemNetSystem;

    objective stableIdNotRenamed {
      verify stableIdNotRenamedReq;
    }
  }

  verification def MN_VER_21_S13_EngineEnforcedUniqueKey {
    doc /*
      MN-REQ-21.13: MemNet shall let a product declare a property of a node kind
      as a unique key, and refuse a write that would give two live nodes of that
      kind the same value of that key.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-13, inkmirage-platform@360b1e9d
      SM-R-14.
      Through the product gateway, declare a property of a node kind as a unique
      key on a desk session. Create, change and revive nodes so that two live
      nodes of that kind would hold the same value; each such write is refused
      and changes nothing. The same value on another kind, and nodes with no
      value or an empty value, are allowed. After deleting the first node,
      another node may use the value. Open each kind of desk session and check
      that it declares its unique keys; a non-desk session that declares none
      allows repeated values. Attach a new session to the same record, restart
      and restore, and check that uniqueness still holds.
      Pass: every stated outcome holds and every stated refusal changes nothing.
      Fail: any stated outcome does not hold, or a refused call changes the
      record or its history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S13";

    subject system : MemNetSystem;

    objective engineEnforcedUniqueKey {
      verify engineEnforcedUniqueKeyReq;
    }
  }

  verification def MN_VER_21_S14_LargeValueStoredOrReferenced {
    doc /*
      MN-REQ-21.14: MemNet shall let a product store a binary or large
      value larger than 32768 bytes, up to a TBD size limit, in the
      MemNet engine's own blob storage, attached to a node or edge of
      the desk record, and read back its exact bytes.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-16, inkmirage-platform@360b1e9d
      SM-R-14, inkmirage-platform@360b1e9d SM-R-15.
      Through the product gateway, store a binary blob and a text value,
      each larger than 32768 bytes, and a blob exactly at the TBD size
      limit, and note each revision. Replace one blob and delete
      another. Then restart the serve, replay the operation log from a
      point where a checkpoint is behind it, and restore a backup that
      holds the checkpoints and operation logs. Also submit a blob one
      byte above the TBD size limit. Pass: every stored blob is held in
      the engine's own blob storage and is on disk when its write is
      acknowledged; after each restart, log replay and restore, current
      reads return the exact current bytes; as-of reads return the exact
      bytes attached at each kept revision; the oversize blob is refused
      and changes neither the record nor its history. Fail: any bytes
      differ or are missing, the bytes are kept outside the engine, or a
      refused write changes anything. Record the measured values against
      the TBD targets. Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S14";

    subject system : MemNetSystem;

    objective largeValueStoredOrReferenced {
      verify largeValueStoredOrReferencedReq;
    }
  }

  verification def MN_VER_21_S15_GlobalRevision {
    doc /*
      MN-REQ-21.15: MemNet shall let a product read one global revision
      that orders the committed writes of all sessions on one backend,
      and name it in an as-of read.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-15, inkmirage-platform@360b1e9d
      SM-R-16.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.26.0.
    */
    attribute verificationId : String = "MN-VER-21-S15";

    subject system : MemNetSystem;

    objective globalRevision {
      verify globalRevisionReq;
    }
  }

  verification def MN_VER_21_S16_AsOfOnReadList {
    doc /*
      MN-REQ-21.16: MemNet shall let a product read a session as it
      stood at a named revision through read list, on the command line
      and on MCP.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-15, inkmirage-platform@360b1e9d
      SM-R-16.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.25.0.
    */
    attribute verificationId : String = "MN-VER-21-S16";

    subject system : MemNetSystem;

    objective asOfOnReadList {
      verify asOfOnReadListReq;
    }
  }

  verification def MN_VER_21_S17_RangeIndex {
    doc /*
      MN-REQ-21.17: MemNet shall let a product answer a query on a range
      of a property's values from an index, reading a number of rows
      bounded by the matches rather than every row of the kind.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-15.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S17";

    subject system : MemNetSystem;

    objective rangeIndex {
      verify rangeIndexReq;
    }
  }

  verification def MN_VER_21_S18_SignedEventKeptUnchanged {
    doc /*
      MN-REQ-21.18: MemNet shall let a product store each signed event
      unchanged with its signature, as opaque data.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-15.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S18";

    subject system : MemNetSystem;

    objective signedEventKeptUnchanged {
      verify signedEventKeptUnchangedReq;
    }
  }

  verification def MN_VER_21_S19_SignedEventChangeRefused {
    doc /*
      MN-REQ-21.19: MemNet shall let a product refuse a write that
      changes the stored content or signature of a signed event.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-15.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S19";

    subject system : MemNetSystem;

    objective signedEventChangeRefused {
      verify signedEventChangeRefusedReq;
    }
  }

  verification def MN_VER_21_S20_NamedDiscoverableSessions {
    doc /*
      MN-REQ-21.20: MemNet shall let a product give a session a name and
      find that session by its name, including a session that has
      expired and been saved.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12, inkmirage-platform@360b1e9d
      SM-R-13.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S20";

    subject system : MemNetSystem;

    objective namedDiscoverableSessions {
      verify namedDiscoverableSessionsReq;
    }
  }

  verification def MN_VER_21_S21_TenantAndProjectAccess {
    doc /*
      MN-REQ-21.21: MemNet shall let a product have the engine refuse
      access to a session that the tenant and project grants the product
      passes with the call do not allow.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12, inkmirage-platform@360b1e9d
      SM-R-13.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 1.0.0.
    */
    attribute verificationId : String = "MN-VER-21-S21";

    subject system : MemNetSystem;

    objective tenantAndProjectAccess {
      verify tenantAndProjectAccessReq;
    }
  }

  verification def MN_VER_21_S22_ScaleAtLargeSessions {
    doc /*
      MN-REQ-21.22: MemNet shall let a product write durably to, and
      read as of a revision, a session of 35000 to 50000 rows within a
      time bound of TBD.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12, inkmirage-platform@360b1e9d
      SM-R-13, inkmirage-platform@360b1e9d SM-R-14.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.27.0.
    */
    attribute verificationId : String = "MN-VER-21-S22";

    subject system : MemNetSystem;

    objective scaleAtLargeSessions {
      verify scaleAtLargeSessionsReq;
    }
  }

  verification def MN_VER_21_S23_TraversalDepthThirtyTwo {
    doc /*
      MN-REQ-21.23: MemNet shall let a product read a neighbourhood to a
      depth of 32 within the row and reply bounds of the read.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-13.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.27.0.
    */
    attribute verificationId : String = "MN-VER-21-S23";

    subject system : MemNetSystem;

    objective traversalDepthThirtyTwo {
      verify traversalDepthThirtyTwoReq;
    }
  }

  verification def MN_VER_21_S24_IncrementalDurableWrite {
    doc /*
      MN-REQ-21.24: MemNet shall let a product have each durable write
      made durable by writing the change and its operation log entry,
      without saving the whole session.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-12, inkmirage-platform@360b1e9d
      SM-R-13, inkmirage-platform@360b1e9d SM-R-14.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.27.0.
    */
    attribute verificationId : String = "MN-VER-21-S24";

    subject system : MemNetSystem;

    objective incrementalDurableWrite {
      verify incrementalDurableWriteReq;
    }
  }

  verification def MN_VER_21_S25_TombstoneSurvivesRestore {
    doc /*
      MN-REQ-21.25: MemNet shall let a product read that a deleted node
      or edge is deleted, rather than unknown, after a restart and a
      restore.
      Specified, not implemented.
      Derived from inkmirage-platform@360b1e9d SM-R-10,
      inkmirage-platform@360b1e9d SM-R-14.
      Set up a desk record session through the product gateway and
      exercise the behaviour the requirement states, including its
      refusal and boundary cases, across a restart and a restore where
      the requirement names them. Pass: every stated outcome holds and
      every stated refusal changes nothing. Fail: any stated outcome
      does not hold, or a refused call changes the record or its
      history. Record the measured values against the TBD targets.
      Release: NEW, proposed 0.27.0.
    */
    attribute verificationId : String = "MN-VER-21-S25";

    subject system : MemNetSystem;

    objective tombstoneSurvivesRestore {
      verify tombstoneSurvivesRestoreReq;
    }
  }
}
