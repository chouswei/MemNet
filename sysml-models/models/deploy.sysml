/*
  MemNet deploy — TARGET architecture after ADR-001.

  Product framing (2026-08-13): MemNet = shared LLM memory (SharedLlmMemory);
  session id = pass-by-reference handle for a MissionWorkingSet. No durable
  cabinet ships (memnet.durable removed); the file snapshot is the durable copy.
  Neo4jAdapter / Neo4jLibraryPort / liveNeo4jClaimed: models/archive.sysml.

  Nesting (coarse → fine):
    MemNetSystem                    // SharedLlmMemory product
    ├── AgentMemory                 // session-scoped working set + GQL wire
    │   └── SessionLifecycle        // usage: sessions.recallCommit
    │       ├── GraphStore
    │       ├── GqlWire             // GraphGlot parse front + product gate
    │       │   ├── GraphGlotParseFront  // implemented=true — PyPI graphglot
    │       │   └── ProductGqlGate       // implemented=true — after parse
    │       ├── RecallCommit        // 0.5 cut: TWO operators only
    │       │   ├── Recall          // TWO-operator child: seed then Shape
    │       │   │   ├── RelativeSeed     // MATCH_L → Q walk roots; Peak_L last-resort cue
    │       │   │   │     └── Peak_L     // ρ* residual local max; never default goldfish
    │       │   │   ├── SessionOutline   // empty q = census of S (0.11 TARGET)
    │       │   │   └── AgentShapedRead
    │       │   │       ├── RelativeSeed + ShapeWalk  // seedToWalk: Q → k-hop
    │       │   │       ├── PinMapShapedRead    // ShapeWalk emit; CueConflict when |Q|>1
    │       │   │       └── BoundedMatchFind    // RelativeSeed MATCH_L; CueConflict on emit
    │       │   └── Commit          // ONE gate; TARGET GraphElement identity
    │       │       ├── MutateGate
    │       │       ├── IdAllocator // leftover mint honesty flags; leftover_* parts off this nest
    │       │       └── SameThingAbsorb // in-session collapse; not ImportAbsorb
    │       └── Schema / Caps (size + shipped ACL) / …
    // leftover_* / TierACodec : models/archive.sysml (off ProjectMemNet load); LegacyPipe* there is live, deprecated, kept 2026-12-14
    ├── TransportBoundary           // InProcess / TcpServe (LocalIpc door removed 2026-12-14)
    ├── MemNetMcpServer             // MemNet tip/ops MCP (GQL); fleet: one at droplet; tip≠face
    │   └── McpFacade               // TARGET cue/pattern commands only
    │                                 // Neo4j cabinet: models/archive.sysml (#187)
    ├── PinMapRoadmap               // PinMapExport (0.19); SysML ingest + CatalogSnap removed (#377)
    └── MultitaskOperatingModel
        ├── MultitaskCoordinator          // team lead
        │   ├── SessionHandoffEmit        // session id + scope handoff
        │   ├── AsyncTaskDispatch         // spawn N workers; end turn
        │   └── SessionImportReceive      // REMOVED in 1.0 (#375); record only
        │       ├── ImportGuard           // removed (hook + CheapLlmImportGuard)
        │       └── ImportAbsorb          // removed (import-slice engine)
        ├── WorkerPool
        │   └── MultitaskWorker[1..*]     // WorkingMemorySliceExport removed (#375)
        └── MultitaskSharedStoreBinding
  Path A: shared mission sessionId → pin_map only (no import nest).
  Path B import (import-slice: WorkingMemorySlice → ImportGuard →
  ImportAbsorb) is removed in 1.0 (#375): unused in the 2026-12-16 usage
  audit; MemNet is a data service engine with no product or memory-policy
  logic. Its part defs below are kept as the record and are not
  implemented. Path-B SysML ingest and catalog Snap are removed in 1.0
  (#377): MemNet keeps no SysML reader. Not N-server federation.
  SameThingAbsorb is a distinct Commit rule (in-session same-thing collapse).
  Goldfish writeback is still not called Absorb.

  APPLICATION / OPS LOOK (not in MemNetSystem): MemNetUsageDashboard —
  human read-only usage look (serve_status, sessions n/max, housekeep).
  MUST NOT nest manage/mutate ports.
  HTTP/UI parked (httpImplemented=false). tip is not face; not Foam
  product MCP. Manage = Memnetor + Devicor.
  SERVE ADMIN LOOK (on TcpServeBridge, not agent MCP): AdminUsageReport
  — admin-credential usage JSON (counts/caps; opaque session alias;
  MN-REQ-06.11). Distinct from 06.5 listed ids. SysteMirage admin MCP
  is the later caller; not nested here.
  APPLICATION / OPS FLEET (not in MemNetSystem): MemNetOpsFleet —
  device hosts run MemNetCoreLibrary services; the droplet hosts
  the one MemNet MCP (tip/ops engine face; tip≠face). Product invent
  face is cousin SysMLEdge (`sysmledge`; mustNotInventUploadBind).
  Device MAY run tip memnet-mcp for ops; MUST NOT nest a second
  product MCP / SysMLEdge-as-product. Not N-server federation (#47).
  APPLICATION / OPS ACCESS (not in MemNetSystem): TipMemNetAccessPortal —
  RETIRED 2026-12-30 (former description follows):
  Szu-Wei mints invites; invited users Google-login and fetch a Bearer
  for the keyed tip MemNet MCP on droplet WWW
  (https://memnet.139-59-255-181.nip.io/mcp). TipMcpGate refuses
  unauthenticated WWW MemNet and forwards to the Pi tip. tip≠face.
  Not a sysmledge product and not an openProject key page. Portal web
  is the ops sidecar (portalWebImplemented=true; inventOnly=false).
  sellsInvent2Green=false. Status look of services and Bearer
  clients is look-only and MUST NOT unpark MemNetUsageDashboard
  HTTP. Free strangers stay on the SysMLEdge free tier or
  memnet-llm self-host.
  APPLICATION / OPS LAN FRONT (not in MemNetSystem): MemNetLanMcpFront —
  Later invent (#191): named move ClusterRoute — where the session
  lives. One MCP catalogue in front of N LAN memnet serve backends.
  SessionOwnerRegistry is owner (explicit pin allowed; silent hash
  is not sole routing). One owner per session; no cross-backend
  graph merge. pin_map SHALL NOT span backends. Distinct
  from SliceHandCarry (MN-REQ-06.10 / #47 cousin). tip≠face;
  inventOnly; no SemVer. Sibling MemNetProductGateway (MN-REQ-06.12,
  MN-REQ-06.22) is the shipped memnet-mcp cut and THE front desk for
  every desk (SysMLEdge, Endleaf, Atelier, Datumleaf); plain MCP through
  the gateway is RETIRED 2026-12-30. The front desk has per-product
  credentials, one owning serve per session, exact serve-envelope
  pass-through.
  The #191 catalogue union and SnapshotHandCarry stay inventOnly.
  APPLICATION / OPS TWO MOVES (not in MemNetSystem): MemNetTwoMoves —
  one nest ClusterRoute vs SliceHandCarry so agents do not conflate
  routing (where the session lives) with an explicit copy into
  another session. inventOnly #191 + #47 cousin.
  APPLICATION (not in MemNetSystem): CousinPointingContrast — TARGET vs
  eight cousin pointing/identity designs (sysml-models/models/cousins.sysml),
  including SysMLEdge (distinct pin_map / desk; not MemNet session strata;
  SysMLEdge graph is not MemNet SSOT; this engine repo and modelbasedPrj-*
  are repo-based — MUST NOT use SysMLEdge as model SSOT; SysMLEdgePrj-*
  bound desk is working model SSOT). MUST NOT thicken Recall/Commit; operatorCount stays 2.

  Satisfy: MN-REQ-00 on MemNetSystem only; leaves on implementing parts.
*/
package MemNet {
  private import ScalarValues::*;
  private import MemNetConnections::*;
  private import MemNetRequirements::*;

  // =====================================================================
  // Caps / schema / identity (leaves under AgentMemory)
  // =====================================================================

  part def CapsPolicy {
    doc /*
        Size caps plus the shipped CapsPolicy ACL cut:
        As-is NOW (0.4.x engine): memnet.config.Caps supplies resource/query
          size limits (rows, relations, kinds/fields, value/line/batch
          bytes, sessions, depth, fanout), and memnet.acl enforces, when
          session ACL is enabled, (1) who-check (CallerId ≈ role/user),
          (2) pin_map (≈ TRAVERSE/MATCH) versus mutate (≈ WRITE),
          (3) WorkerWriteScope HARD reject (≈ label/id GRANT, cumulative OR),
          and (4) optional SessionBind (missionId + lease — MemNet-only).
          ACL is off by default for the legacy-green path.
      Expected live session payload: tens of MiB typical, hundreds of MiB
      still in role; not a GB RAG index.
      Privilege grain steals Neo4j/AgensGraph-class RBAC shape only —
      MUST NOT Bolt agent wire, LLM↔Neo4j teach, or MemNet-as-Cypher-proxy.
      Analogy table once: outputs/system-design-notes.md (CapsPolicy ACL).
      In-process MAY skip bind under MEMNET_SERVE_INTERNAL; an
      InvestorApi-style boundary with require_bind=true enforces it when
      configured. sessionId is a secret capability and never waives mutate.
      engineAclShipped=true. MutateGate and PinMapShapedRead apply the
      engine ACL cut; SessionHandoff carries the capability and scope.
      NeighbourhoodReserve (RSV leases) is removed in 1.0 (#375).
      Path-B SysML ingest is removed in 1.0 (#377); full private/shared/open
      session_token modes WAIT. No EvidenceCentre / MissionDock /
      CompanyMemory nest under MemNetSystem (HostSearchBridge removed in
      1.0, #375).
      Expire session_save: Caps.save_on_expire from MEMNET_SAVE_ON_EXPIRE
      (default on; specified, not implemented: the current code defaults to
      off). File dir MEMNET_EXPIRE_SNAPSHOT_DIR. Not Neo4j.
    */
    attribute maxRows : Integer = 5000;                          // code default (config.py)
    // Pi deployment value (deployment attribute, not the code default):
    // MEMNET_MAX_ROWS=100000 with MEMNET_MAX_ROWS_RAISED=50000 as the
    // per-session opt-in (MN-REQ-14.5).
    attribute piDeploymentMaxRows : Integer = 100000;
    attribute piDeploymentMaxRowsRaised : Integer = 50000;
    // MN-REQ-14.5 per-session opt-in raised cap. Off when the env is unset.
    attribute envMaxRowsRaised : String = "MEMNET_MAX_ROWS_RAISED";
    attribute maxRowsRaisedDefault : Integer = 0;                // 0 = off; operator sets e.g. 50000
    attribute maxRowsRaisedIsPerSessionOptIn : Boolean = true;
    attribute maxRowsRaisedOptInRefusedWhenOff : Boolean = true;
    attribute maxRelations : Integer = 200;
    attribute maxSessions : Integer = 1024;
    // MN-REQ-05.5 session cap LRU evict: released in 0.19.26.
    // Each flag is a spec record; its runtime check is the pytest on the same
    // line in tests/test_session_evict.py.
    attribute evictShipped : Boolean = true;
    attribute evictOnSessionCap : Boolean = true;               // test_evicts_oldest_touched_first
    attribute envMaxSessions : String = "MEMNET_MAX_SESSIONS";
    attribute envSnapshotDir : String = "MEMNET_EXPIRE_SNAPSHOT_DIR";  // reused; no second eviction knob
    attribute envSnapshotDirAlias : String = "MEMNET_SNAPSHOT_DIR";     // optional neutral alias; same path or refuse start
    attribute evictSnapshotDirAliasConflictRefuses : Boolean = true;    // test_snapshot_dir_alias_conflict_refuses
    attribute evictSnapshotDirDefault : String = "unset";       // test_no_snapshot_dir_refuses_without_eviction
    attribute evictCapFullWithDirEvicts : Boolean = true;       // test_cap_full_with_snapshot_dir_evicts_oldest
    attribute evictPicksOldestTouch : Boolean = true;           // test_evicts_oldest_touched_first
    attribute evictTouchOnReadOrWrite : Boolean = true;         // test_reads_and_writes_are_touches
    attribute evictNonTouchReadsNotTouch : Boolean = true;      // test_non_touch_reads_do_not_touch
    attribute evictMaintenanceSavesNotTouch : Boolean = true;   // test_maintenance_save_is_not_a_touch
    attribute evictNeverReadOpenIsVictim : Boolean = true;      // test_never_read_earliest_open_is_victim
    attribute evictOpenIsFirstTouch : Boolean = true;           // tests/test_read_touch_regression.py::test_open_stamps_first_touch
    // Tie order (MN-REQ-05.5): pick is (modified_at, touch_seq). touch_seq is a
    // process-wide monotonic counter on SessionEntry, not persisted in snapshots
    // (a load is a fresh touch). Name-then-id fallback is unused: the counter is held.
    // Both tie tests: test_tie_touch_order_a_then_b_evicts_a, test_tie_touch_order_b_then_a_evicts_b
    attribute touchSeqMonotonic : Boolean = true;
    attribute touchSeqInSnapshot : Boolean = false;             // test_touch_seq_not_in_snapshot_fresh_on_load
    attribute evictSavesFirstFsync : Boolean = true;            // test_victim_saved_before_drop_atomic_fsync
    attribute evictVictimLockHeld : Boolean = true;             // test_victim_lock_held_from_pick_through_drop
    attribute evictOneCapLock : Boolean = true;                 // test_cap_two_concurrent_opens_one_victim_per_slot
    attribute evictVictimKeepsSlot : Boolean = true;            // test_cap_two_concurrent_opens_one_victim_per_slot
    attribute evictSkipsUnsaveable : Boolean = true;            // test_unsaveable_victim_skipped_next_oldest_tried
    attribute evictUnsaveableNotAutoDropped : Boolean = true;   // test_unsaveable_held_counted_on_serve_status
    attribute evictRefusesWhenNoneEvictable : Boolean = true;   // test_all_in_use_refusal_drops_nothing
    attribute evictNeverSelf : Boolean = true;                  // test_session_being_loaded_is_not_evicted
    attribute evictNeverWriteLocked : Boolean = true;           // test_write_locked_session_exempt
    attribute evictNeverOpenBind : Boolean = true;              // test_open_bind_exempt
    attribute evictCallerNoEvictionField : Boolean = true;      // test_caller_result_has_no_eviction_field
    attribute evictResultNoCapFields : Boolean = true;          // test_open_and_load_results_carry_no_cap_fields
    attribute evictReportAdminOnlyNameNotId : Boolean = true;   // test_admin_report_names_victim_never_mn_id
    attribute evictLoadRestores : Boolean = true;               // test_restore_keeps_rows_edges_and_acl
    attribute evictReopenRestoredTrue : Boolean = true;         // test_reopen_restored_true_no_alerts
    attribute evictLoadFreshTtl : Boolean = true;               // test_load_is_touch_with_fresh_ttl
    // MN-REQ-05.5 lost lease (mutate rid= refused lease_lost) is removed in
    // 1.0 with neighbourhood reserves (#375): mutate takes no rid or llm_id.
    attribute maxDepth : Integer = 4;
    attribute defaultQueryMaxRows : Integer = 50;
    attribute defaultQueryDepth : Integer = 2;
    // Shipped CapsPolicy ACL flags; ACL is enabled per session.
    attribute aclWhoCheck : Boolean = true;
    attribute aclPinMapVsMutate : Boolean = true;
    attribute aclWorkerWriteScopeHardReject : Boolean = true;
    attribute aclOptionalBindMatch : Boolean = true;
    attribute engineAclShipped : Boolean = true;
    attribute doctrineAsIs : Boolean = false;
    attribute saveOnExpireDefault : Boolean = true;
    attribute saveOnExpireConfigurable : Boolean = true;
    attribute envSaveOnExpire : String = "MEMNET_SAVE_ON_EXPIRE";
    attribute envExpireSnapshotDir : String = "MEMNET_EXPIRE_SNAPSHOT_DIR";
    attribute envMaxValueBytes : String = "MEMNET_MAX_VALUE_BYTES";
    attribute envMaxSessionBytes : String = "MEMNET_MAX_SESSION_BYTES";
    attribute maxSessionBytesDefault : Integer = 163840000;
    attribute maxValueBytesDefault : Integer = 32768;
    attribute valueBytesOnDecodedRaw : Boolean = true;
    attribute gqlMutateEnforcesValueBytes : Boolean = true;
    attribute envMaxFields : String = "MEMNET_MAX_FIELDS";
    attribute maxFieldsDefault : Integer = 64;
    attribute gqlMutateEnforcesMaxFields : Boolean = true;
    attribute saveUsesSameFieldCountAsMutate : Boolean = true;
    attribute lineBytesOnEmittedLine : Boolean = true;
    attribute sessionSaveLoadCloseAclWho : Boolean = true;
    // MN-REQ-05.6 live session limits. Runtime: tests/test_session_live_limits.py.
    attribute liveLimitsShipped : Boolean = true;
    attribute liveLimitsEffectiveIsMinOfOverrideAndProcess : Boolean = true;
    attribute liveLimitsAboveProcessCapAllowed : Boolean = false;
    attribute liveLimitsBelowUsageRefuses : Boolean = true;      // test_row_cap_below_usage_refuses_and_drops_nothing
    attribute liveLimitsDropsRows : Boolean = false;
    attribute liveLimitsRaiseRowsFlag : String = "--raise-rows";   // MCP raise_rows; MN-REQ-14.5
    attribute liveLimitsRaiseRowsKey : String = "rows_raised";     // #@LIM: key
    attribute liveLimitsAllOrNothing : Boolean = true;           // test_bad_values_refuse_and_change_nothing
    attribute liveLimitsTtlRestartsAtCall : Boolean = true;      // test_lowered_ttl_never_makes_the_session_overdue_at_the_call
    attribute liveLimitsSlideAtomic : Boolean = true;            // test_sliding_renew_racing_set_limits_never_keeps_an_old_ttl_expiry
    attribute liveLimitsSetPermission : String = "mutate";
    attribute liveLimitsReadPermission : String = "pin_map";
    attribute liveLimitsSnapshotLinePrefix : String = "#@LIM:";
    attribute liveLimitsLineOnlyWhenSet : Boolean = true;        // test_default_clears_the_lim_line_and_file_is_byte_identical
    attribute liveLimitsMalformedFailsClosed : Boolean = true;   // test_malformed_lim_line_is_bad_snapshot
    attribute liveLimitsOldReaderLoadsProcessCaps : Boolean = true;  // test_real_0_20_8_reader_loads_a_file_with_lim

    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_1_StoreResourceCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_3_ConsistentValueByteCap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_4_ConsistentFieldCap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_5_SessionCapEvictLru;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_6_LiveSessionLimits;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_10_SessionLifecycleAclWho;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_2_PinMapMustFitContext;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
  }

  part def SchemaRegistry {
    doc /*
      Session schema: node Labels and Properties; relationship-type set;
      validate ingest; reject unknown/reserved kinds.
      TARGET: SHALL NOT put id first as a required field (MN-REQ-02.8).
      leftover_id_first is leftover invented store, not grammar. Positional
      TagMap is legacy surface. 0.9 leftover: memnet.tag_map id_first /
      validate_id (leftoverIdFirst=true).
    */
    port schemaIn : SchemaInPort;
    port schemaOut : SchemaOutPort;
    port errOut : ErrorSignalOutPort;
    attribute leftoverIdFirstProductCommand : Boolean = false;
    attribute idFirstRequired : Boolean = false;
    attribute leftoverIdFirst : Boolean = true;
    attribute leftoverIssue : String = "id_first";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_7_SchemaValidatedIngest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
  }

  part def GraphGlotParseFront {
    doc /*
      Official-grammar parse front. As-is Python calls PyPI graphglot>=0.14.2
      (Apache-2.0; NOTICE attribution; MemNet stays MIT; do not vendor source).
      GraphGlot dialect id neo4j is the registered dialect that parses CREATE ()
      and CREATE (:TSK {goal:'…'}); ISO fullgql rejects CREATE (INSERT spelling).
      Package dialect name only — MemNet is not Cypher. No TCK compliance claim.
      Grammar spelling SSOT: vendored docs/grammar/openCypher.bnf
      (Apache-2.0; NOTICE-openCypher.md). Not TCK; not a second accept path.
      Module: memnet.gql_parse_front. Does not invent a store key.
    */
    port gqlIn : GqlWireInPort;
    port astOut : ParsedGqlProgramOutPort;
    port errOut : ErrorSignalOutPort;
    attribute implemented : Boolean = true;
    attribute packageName : String = "graphglot";
    attribute minVersion : String = "0.14.2";
    attribute dialectName : String = "neo4j";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_1_CanonicalParserSsot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_5_GraphGlotParseThenProductGate;
  }

  part def ProductGqlGate {
    doc /*
      MemNet product gate AFTER a successful GraphGlot parse. Rejects Layer /
      Tier A and free WITH / UNWIND / CALL / unbounded MATCH…RETURN even when
      GraphGlot accepts them. A bare $name value is refused
      parameter_unsupported (gql.py _parse_value; MN-REQ-09.2). Goldfish
      bounds stay (pin_map + mutate / bounded pin-map cue). MUST NOT invent a
      store key. Module: memnet.gql_parse_front gate_programs +
      memnet.gql._accept_parse.
    */
    port astIn : ParsedGqlProgramInPort;
    port errOut : ErrorSignalOutPort;
    attribute implemented : Boolean = true;
    attribute rejectFreeWith : Boolean = true;
    attribute rejectUnwind : Boolean = true;
    attribute rejectCall : Boolean = true;
    attribute rejectUnboundedReturn : Boolean = true;
    attribute rejectLayer : Boolean = true;
    attribute rejectParameter : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_5_GrammarExpressesNodeAndEdge;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_2_RejectInvalidWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_5_GraphGlotParseThenProductGate;
  }

  part def GqlCodec {
    doc /*
      Primary agent wire SSOT (1.x teach, ADR-001): GraphGlot parse front,
      then ProductGqlGate, then leftover lowering/emit. Grammar
      spelling/identity SSOT is the vendored official BNF
      docs/grammar/openCypher.bnf (Apache-2.0;
      docs/grammar/NOTICE-openCypher.md) -- not a MemNet-invented id law.
      MUST NOT generate a parser/visitor from that BNF as a second accept
      path. MUST NOT claim TCK compliance or describe MemNet as Cypher /
      openCypher. External dialect authority:
        - vendored grammar/openCypher.bnf (this repo: docs/grammar/openCypher.bnf)
        - openCypher CIP tree (github.com/opencypher/openCypher/tree/main/cip)
        - oC9 baseline under cip/0.baseline (adopted/testable CIPs)
        - ISO/IEC 39075 for GQL-native features
      Agent surface remains MemNet-gated (pin_map + mutate subset) — not full
      language / WITH / UNWIND / CALL / unbounded MATCH…RETURN. Mutate
      accepts gated GQL patterns; pin_map emit is a shaped subgraph
      (Write = display). MUST NOT treat raw tabular RETURN as primary goldfish
      read. Engine accept path = ADR migration M2 (**shipped**) with GraphGlot
      wired on parse. TARGET: GraphElement is identity; CREATE () is legal;
      properties() MAY be empty. NicknameIdProperty MAY be omitted.
      leftover_NEW_mint is leftover sugar. HiddenStoreHandle stays in the
      store, off the wire -- not a property, not a business key. SHALL NOT
      invent a replacement application store key. leftover by_id / id_first /
      NEW stay leftover honesty. Detail: docs/grammar/gql-wire-profile.md.
    */
    port gqlIn : GqlWireInPort;
    port gqlOut : GqlWireOutPort;
    port shapedOut : ShapedSubgraphOutPort;
    port recordsOut : GraphRecordOutPort;
    port recordsIn : GraphRecordInPort;
    port errOut : ErrorSignalOutPort;
    part parseFront : GraphGlotParseFront;
    part productGate : ProductGqlGate;
    connection parseThenGate : ParsedGqlProgramFlow {
      end port source ::> parseFront.astOut;
      end port sink ::> productGate.astIn;
    }

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_1_ExactlyNodeAndEdge;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_2_NodesHoldAtomisedFacts;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_3_EdgesAreFirstClass;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_5_GrammarExpressesNodeAndEdge;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_6_ParserRecoversNodeAndEdge;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_1_LlmFriendlyStdio;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_3_NoHostilePositionalDump;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_4_BoundaryFriendlyIfInternalDiffers;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_5_IoActorIsLlm;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_6_FollowPromptRules;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_7_WriteApproxDisplay;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_8_TemplateCopyableShapes;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_9_PinMapEmitSameAsMutate;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_1_CanonicalParserSsot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_2_RejectInvalidWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_4_NoAdHocConsumerSplits;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_5_GraphGlotParseThenProductGate;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_5_GrammarMustBeLlmLearnable;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_6_PreferTemplateFriendlyPins;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_7_HumanVerifyViaParser;
  }

  // leftover_* / TierACodec / LegacyPipeImport part defs: models/archive.sysml
  // (MemNetArchive; off ProjectMemNet load). Product nest uses flags only.
  // Neo4jAdapter / Neo4jLibraryPort / liveNeo4jClaimed: same shelf (#187).

  part def IdAllocator {
    doc /*
      Leftover 0.9 invented store: leftover_NEW_mint and leftover_by_id.
      (1) LLM goldfish mutate -- NEW -> engine id keyed in by_id;
      (2) the removed PinMapIngest_* leftover_allocate_from_locator (gone
      with memnet.pin_map_ingest in 1.0, #377). TARGET:
      GraphElement is identity; locators remain properties, not a
      replacement store key. NicknameIdProperty only. HiddenStoreHandle
      stays inside the store, off the wire. Honesty: memnet.id_allocator
      / validate_id still run; TARGET required-id mint is NOT claimed
      (implemented=false).
    */
    port recordsIn : GraphRecordInPort;
    port recordsOut : GraphRecordOutPort;
    port idsOut : AssignedIdOutPort;
    port errOut : ErrorSignalOutPort;
    attribute leftoverNewMintProductCommand : Boolean = false;
    attribute leftoverAssignedIdMapProductCommand : Boolean = false;
    attribute implemented : Boolean = false;
    attribute targetImplemented : Boolean = false;
    attribute productCommand : Boolean = false;
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "NEW-by_id";
    attribute teachHiddenStorageHandle : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_1_AddFailsIfExists;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_4_ExternalGroundTruthRequired;
  }

  // =====================================================================
  // Graph store / shaped read / mutate
  // =====================================================================

  part def GraphStore {
    doc /*
      In-memory Net of Memory: property-graph working set with Node and
      Edge indexes, adjacency, properties, labels; strict create/replace.
      Dual EDGE: bind vs relation as relationship types / endpoint grain.
      Law-on-node as node properties (+ port structure). Agent wire is GQL
      via GqlCodec. Realises session-scoped SharedLlmMemory content.
      TARGET: GraphElement is identity (graphElementIsIdentity=true).
      CREATE () is legal (emptyCreateLegal=true). properties() MAY be
      empty (propertiesMayBeEmpty=true). NicknameIdProperty is optional
      (requiredIdProperty=false). HiddenStoreHandle is NOT a property,
      NOT on the wire, NOT a business key. Later MATCH/MERGE = labels +
      properties; edge = type + end elements (mergeIsPerWriteLookup=true).
      SHALL NOT invent a replacement application store key
      (noReplacementStoreKey=true). 0.9 leftover invented store:
      leftover_by_id / leftover_MERGE_by_id (leftoverByIdIndex). As-is
      module: memnet.mem_store.MemStore.
    */
    port recordsIn : GraphRecordInPort;
    port recordsOut : GraphRecordOutPort;
    port errOut : ErrorSignalOutPort;
    part caps : CapsPolicy;
    attribute leftoverByIdProductCommand : Boolean = false;
    attribute leftoverMergeByIdProductCommand : Boolean = false;
    attribute leftoverReadGetProductCommand : Boolean = false;
    attribute leftoverReadGetTargetImplemented : Boolean = false;
    attribute requiredIdProperty : Boolean = false;
    attribute leftoverByIdIndex : Boolean = true;
    attribute leftoverIssue : String = "by_id";
    attribute mergeByLabelsAndProps : Boolean = true;
    attribute graphElementIsIdentity : Boolean = true;
    attribute mergeIsPerWriteLookup : Boolean = true;
    attribute noReplacementStoreKey : Boolean = true;
    attribute emptyCreateLegal : Boolean = true;
    attribute propertiesMayBeEmpty : Boolean = true;
    attribute hiddenHandleIsProperty : Boolean = false;
    attribute hiddenHandleOnWire : Boolean = false;
    attribute hiddenHandleIsBusinessKey : Boolean = false;
    attribute hiddenHandleIsRankingKey : Boolean = false;
    attribute nicknameIdOptional : Boolean = true;
    attribute nicknameIdIsRankingKey : Boolean = false;
    attribute createOrderIsRankingKey : Boolean = false;
    attribute storageRole : String = "working_memory";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_1_ExactlyNodeAndEdge;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_2_NodesHoldAtomisedFacts;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_3_EdgesAreFirstClass;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_4_QueryOverNodeEdgeGraph;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_11_PinMapOrderFromObservables;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_1_AddFailsIfExists;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_2_UpdateFailsIfAbsent;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_3_NoSilentUpsert;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_1_NoChatAsDurableStore;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_4_ExternalGroundTruthRequired;
  }

  part def MutateGate {
    doc /*
      Orchestrates GQL parse -> schema validate -> leftover_NEW_mint ->
      strict add/update into GraphStore -> ack.
      TARGET create: CREATE () is legal; CREATE (:Label {props}) with no
      required id; properties MAY be empty. MERGE is a per-write lookup
      of labels + properties, not a primary key. Ends MATCH by label +
      properties. Edge = type + end elements. Goldfish OUT Δ lands here
      (current session) — not ImportAbsorb. Owns leftover IdAllocator
      (implemented=false TARGET). Layer/Tier A accept retired (M2).
      0.9 leftover invented store: leftover_by_id / leftover_NEW_mint.
      Edge E-id minting: mutate_gate.py (IdAllocator) mints E-ids for
      id-less edge CREATE and legacy EDG patches.
      CLI write flags: --dry-run (skips durability and exclusive lock),
      --allow-new-relation; shared CLI flags: --state-dir, --before,
      --max-bytes, --loose.
    */
    port gqlIn : GqlWireInPort;
    port gqlOut : GqlWireOutPort;
    port recordsOut : GraphRecordOutPort;
    port recordsIn : GraphRecordInPort;
    port idsOut : AssignedIdOutPort;
    port errOut : ErrorSignalOutPort;
    attribute statementSplitLfOnly : Boolean = true;
    attribute labelMatchCaseFold : Boolean = true;
    part allocator : IdAllocator;
    part caps : CapsPolicy;
    attribute honourWhereOrRefuse : Boolean = true;
    attribute whereTrueEdgeDeleteKept : Boolean = true;
    attribute matchMapEqualityKept : Boolean = true;
    attribute gqlValueBytesHardCap : Boolean = true;
    attribute gqlFieldsHardCap : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_1_AddFailsIfExists;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_2_UpdateFailsIfAbsent;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_3_NoSilentUpsert;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_4_HonourWherePredicate;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_3_ConsistentValueByteCap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_4_ConsistentFieldCap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_7_SchemaValidatedIngest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
  }

  part def RelativeSeed {
    doc /*
      TARGET algorithm under ONE Recall — not a third operator.
      Query is discrete codebook tokens (not a store-key id, not a
      prose/embedding sentence): kind / primary label, properties
      (locators as properties), keyword, optional nickname id only if
      the agent already set one. NOT tokens: leftover store-key,
      elementId/handle, free MATCH RETURN, rag_query / cosine / ANN.
      q + S → Q. MATCH_L on those tokens (hard LIMIT L) yields seed
      set Q of graph elements (relative nodes). Those Q elements ARE
      the walk roots. Empty token / empty q ⇒ SessionOutline (census
      of S); inventOnEmpty=false. leftover_empty_seed_skip is leftover
      0.10, not TARGET. Peak_L is a last-resort residual cue (0.18) when
      MATCH_L is empty and q is a non-empty codebook token — not a third
      operator, not empty-q outline, not default goldfish. leftover 0.9:
      seed = {node id}; copy a listed id then pin_map(anchor=id);
      require_anchor. BoundedMatchFind / CmdPinMap (cue list) realize
      this part.
      SHALL emit Q honestly when |Q| > 1. SHALL NOT absorb, SHALL NOT
      silent MERGE-by-name, SHALL NOT call an LLM to collapse inside Recall.
      Same name is a candidate only. The pin_map emit SHALL carry
      CueConflict (Q listed, cardinality visible). SHALL NOT silently
      pick one root.
    */
    port cueIn : CueInPort;
    port seedOut : SeedSetOutPort;
    port emptySkip : EmptySkipOutPort;
    attribute cueByLabelsAndProps : Boolean = true;
    attribute cueByKeyword : Boolean = true;
    attribute hardLimit : Boolean = true;
    attribute seedsAreWalkRoots : Boolean = true;
    attribute requireStoreKeyAnchor : Boolean = false;
    attribute inventOnEmpty : Boolean = false;
    attribute emptySeedSkip : Boolean = false;
    attribute emptyCueIsOutline : Boolean = true;
    attribute peakLDefault : Boolean = false;
    attribute defaultGoldfish : Boolean = false;
    attribute leftoverCopiedIdThenAnchor : Boolean = false;
    attribute leftoverIssue : String = "copy-id-anchor";
    attribute queryIsTokens : Boolean = true;
    attribute tokenKind : Boolean = true;
    attribute tokenProps : Boolean = true;
    attribute tokenKeyword : Boolean = true;
    attribute tokenNicknameOptional : Boolean = true;
    attribute notEmbedding : Boolean = true;
    attribute notStoreKey : Boolean = true;
    attribute absorbs : Boolean = false;
    attribute silentMergeByName : Boolean = false;
    attribute llmCollapseInsideRecall : Boolean = false;
    attribute sameNameIsCandidateOnly : Boolean = true;
    attribute emitQHonestWhenMulti : Boolean = true;
    attribute silentPickOneRoot : Boolean = false;
    attribute leftoverEmptySkipProductCommand : Boolean = false;
    attribute leftoverEmptySkipTargetImplemented : Boolean = false;
    part peak : Peak_L;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_4_QueryOverNodeEdgeGraph;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_10_PeakLLastResort;
  }

  part def Peak_L {
    doc /*
      Last-resort residual topology cue under RelativeSeed — not a third
      operator. Fires only when codebook tokens are present and MATCH_L
      is empty. Empty q stays SessionOutline (0.11). ρ* = incident edges
      except hierarchical contains (hide recycled); Peak_L is the typed
      residual local max of ρ* inside one S. Not raw contains-tree
      degree. Not a nest fix. CueConflict if two peaks / two roots.
      SHALL NOT absorb in Recall. SHALL NOT silent MERGE-by-name.
      defaultGoldfish=false. MUST NOT density-peak cluster assignment,
      Leiden from peaks, or global top-k degree as goldfish.
      As-is: memnet.peak_l.peak_l (0.18 extra; package 0.19.0).
    */
    port cueIn : CueInPort;
    port seedOut : SeedSetOutPort;
    port emptySkip : EmptySkipOutPort;
    attribute implemented : Boolean = true;
    attribute notAThirdOperator : Boolean = true;
    attribute lastResort : Boolean = true;
    attribute codebookMissOnly : Boolean = true;
    attribute emptyQIsOutline : Boolean = true;
    attribute defaultGoldfish : Boolean = false;
    attribute residualRhoStar : Boolean = true;
    attribute notRawContainsDegree : Boolean = true;
    attribute notNestFix : Boolean = true;
    attribute notDensityPeakCluster : Boolean = true;
    attribute notLeidenFromPeaks : Boolean = true;
    attribute notGlobalTopKDegree : Boolean = true;
    attribute cueConflictOnTwoPeaks : Boolean = true;
    attribute absorbs : Boolean = false;
    attribute silentMergeByName : Boolean = false;
    attribute elementIdOnWire : Boolean = false;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_10_PeakLLastResort;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
  }

  part def SessionOutline {
    doc /*
      Teach name = outline. TARGET empty-q branch of ONE Recall —
      not a third operator. Join the handed session id; ask the
      session, not a node. Empty q → census of S: kinds that exist
      plus a few real nodes of each, with their actual labels and
      properties, under one hard LIMIT. Browser-shaped (Neo4j
      Browser / db.labels / AGE ag_label + LIMIT exemplars).
      SHALL NOT MATCH a seed node (no leftover id, no --anchor).
      SHALL NOT skip empty seed as TARGET. SHALL NOT dump edges,
      dump S, absorb, MATCH-all, RAG search, getAllPages,
      Pattern C tour, or Pattern D seeded RAG. view=shell is grain
      on an already-seeded walk — not this census. Leftover ids
      are not the next law; after outline the agent picks one seen
      cue and pin_maps. CueConflict if exemplars collide on a name
      cue (two roots stay two). Modelled; engine cut not this PR
      (implemented=false). leftover_empty_seed_skip honesty nested.
    */
    port cueIn : CueInPort;
    port censusOut : OutlineCensusOutPort;
    port shapedOut : ShapedSubgraphOutPort;
    port gqlOut : GqlWireOutPort;
    attribute implemented : Boolean = false;
    attribute notAThirdOperator : Boolean = true;
    attribute emptyCue : Boolean = true;
    attribute asksSessionNotNode : Boolean = true;
    attribute noMatchSeedNode : Boolean = true;
    attribute noLeftoverAnchor : Boolean = true;
    attribute kindsCatalog : Boolean = true;
    attribute realExemplars : Boolean = true;
    attribute actualLabelsAndProps : Boolean = true;
    attribute oneHardLimit : Boolean = true;
    attribute dumpEdges : Boolean = false;
    attribute dumpS : Boolean = false;
    attribute absorbOnOutline : Boolean = false;
    attribute leftoverIdsAreNextLaw : Boolean = false;
    attribute afterOutlinePickCueThenPinMap : Boolean = true;
    attribute viewShellIsOutline : Boolean = false;
    attribute matchAll : Boolean = false;
    attribute ragSearch : Boolean = false;
    attribute getAllPages : Boolean = false;
    attribute patternCPrecomputedTour : Boolean = false;
    attribute patternDSeededRag : Boolean = false;
    attribute browserShaped : Boolean = true;
    attribute dbLabelsStyle : Boolean = true;
    attribute ageAgLabelStyle : Boolean = true;
    attribute requiredPropertyId : Boolean = false;
    attribute elementIdOnWire : Boolean = false;
    attribute cueConflictIfExemplarNameCollides : Boolean = true;
    attribute twoRootsStayTwo : Boolean = true;
    attribute leftoverEmptySkipProductCommand : Boolean = false;
    attribute leftoverEmptySkipTargetImplemented : Boolean = false;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
  }

  part def ShapeWalk {
    doc /*
      TARGET pin_map reconstruct under ONE Recall — not a third operator.
      Q → X̃: k-hop from every seed in Q, diameter ≤ k, |X̃| ≤ one M
      (not M×|Q|). Hide recycled. Emit shaped subgraph (GQL family).
      leftover 0.9 require_anchor / by_id / copied-id is leftover, not
      this mechanism. PinMapShapedRead / CmdPinMap realize this part.
      When |Q| > 1 the shaped emit SHALL carry CueConflict. SHALL NOT
      silently pick one root.
    */
    port seedIn : SeedSetInPort;
    port shapedOut : ShapedSubgraphOutPort;
    port pinMapOut : LivePinMapOutPort;
    attribute unionUnderOneM : Boolean = true;
    attribute goldfishBudgetTimesAnchors : Boolean = false;
    attribute hideRecycled : Boolean = true;
    attribute requireStoreKeyAnchor : Boolean = false;
    attribute leftoverRequireAnchor : Boolean = false;
    attribute leftoverIssue : String = "require_anchor";
    attribute rankingIndependentOfHid : Boolean = true;
    attribute rankingIndependentOfNicknameId : Boolean = true;
    attribute rankingIndependentOfCreateOrder : Boolean = true;
    attribute hiddenHandleIsRankingKey : Boolean = false;
    attribute nicknameIdIsRankingKey : Boolean = false;
    // #441, MN-REQ-05.2: max_fanout clamps incoming edges as well as outgoing
    // (MemStore._clamp_fanout, each direction on its own).
    attribute fanoutClampsOutgoing : Boolean = true;
    attribute fanoutClampsIncoming : Boolean = true;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_1_AnchoredPinMap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_2_RecycleHiddenFromPinMap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_11_PinMapOrderFromObservables;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_9_PinMapEmitSameAsMutate;
  }

  part def PinMapShapedRead {
    doc /*
      Realizes ShapeWalk: k-hop from seed set Q; emits bounded shaped
      openCypher-family subgraph (ShapedSubgraph / LivePinMap) —
      redefined Write = display. Hide recyclable rows; depth/row/view
      caps. Recall window only: not a store.
      SHALL NOT require a store-key
      anchor. Emit MAY omit {id:'…'}. Product compression = Shape
      (Recall X̃ of session S) — not host Snap. Nested under Recall /
      AgentShapedRead beside BoundedMatchFind.
      0.10: PinMapComposer pin_map from cue; leftoverRequireAnchor=false.
      leftover --anchor remains a nickname cue. MUST NOT emit raw unbounded RETURN tables as primary agent read.
      As-is: memnet.pin_map_composer.PinMapComposer / query pin-map (M2).
      Empty q SHALL emit SessionOutline, not view=shell grain and not
      leftover require_anchor. view=shell remains grain on a seeded walk.
      Codebook miss MAY use RelativeSeed.Peak_L last-resort (0.18);
      this part SHALL NOT re-own Peak_L. defaultGoldfish=false.
      Ranking key = kind + observable payload (MN-REQ-04.11). Hid and
      nickname id are not ranking keys. CREATE order is not a ranking key.
      Hid stays off the emit. When a hard cap clips the neighbourhood
      the shaped emit SHALL carry Truncation (visible; not a command);
      caps stay hard. As-is: memnet.observable_rank +
      PinMapComposer / MemStore neighbors / context_pack / BoundedMatchFind.
      Walk filters (MN-REQ-04.13, #436, #437): relations (edge types) and
      dir = out | in | both, applied during the walk before the fan-out
      and max_rows caps; unknown_relation / invalid_relation /
      invalid_direction. As-is: pin_map_composer.resolve_relation_filter
      and resolve_direction, MemStore.neighbors(relations, direction)
      reading MemStore.typed_edges.
    */
    port seedIn : SeedSetInPort;
    port pinMapOut : LivePinMapOutPort;
    port shapedOut : ShapedSubgraphOutPort;
    port gqlOut : GqlWireOutPort;
    port errOut : ErrorSignalOutPort;
    attribute lawPrepend : Boolean = true;
    attribute implemented : Boolean = true;
    attribute compressionKind : String = "shape";
    attribute requireAnchorId : Boolean = false;
    attribute requireStoreKeyAnchor : Boolean = false;
    attribute leftoverRequireAnchor : Boolean = false;
    attribute leftoverIssue : String = "require_anchor";
    attribute unionUnderOneM : Boolean = true;
    attribute goldfishBudgetTimesAnchors : Boolean = false;
    attribute emptyCueIsOutline : Boolean = true;
    attribute viewShellIsOutline : Boolean = false;
    attribute defaultGoldfish : Boolean = false;
    attribute codebookMissOnly : Boolean = true;
    attribute rankingIndependentOfHid : Boolean = true;
    attribute rankingIndependentOfNicknameId : Boolean = true;
    attribute rankingIndependentOfCreateOrder : Boolean = true;
    attribute hiddenHandleIsRankingKey : Boolean = false;
    attribute nicknameIdIsRankingKey : Boolean = false;
    attribute leftoverRequireAnchorProductCommand : Boolean = false;
    attribute relationFilter : Boolean = true;
    attribute directionFilter : Boolean = true;
    attribute filtersBeforeCaps : Boolean = true;
    attribute filtersInCursorFingerprint : Boolean = false;   // cue-list cursor only (MN-REQ-04.13)
    attribute filtersInNeighbourhoodCursorFingerprint : Boolean = true;  // query kind pin_map_walk (#438, MN-REQ-14.13)
    attribute unfilteredReplyUnchanged : Boolean = true;
    attribute unknownRelationRefused : Boolean = true;
    attribute shortestPathMode : Boolean = true;      // #439, MN-REQ-04.14
    attribute pathSearchBudget : Integer = 200000;    // PATH_MAX_EXAMINED
    attribute allSimplePaths : Boolean = false;
    attribute crossSessionWalk : Boolean = true;      // #442, MN-REQ-15.1, opt-in
    part walk : ShapeWalk;
    part outline : SessionOutline;
    part caps : CapsPolicy;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_4_QueryOverNodeEdgeGraph;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_1_AnchoredPinMap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_2_RecycleHiddenFromPinMap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_4_EngineLawPrepend;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_10_PeakLLastResort;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_11_PinMapOrderFromObservables;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_13_PinMapRelationAndDirectionFilters;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_14_PinMapShortestPath;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_7_WriteApproxDisplay;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_9_PinMapEmitSameAsMutate;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_2_PinMapMustFitContext;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_3_MinimiseTokenRoundTrips;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_13_MapOfPins;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
  }

  part def BoundedMatchFind {
    doc /*
      Realizes RelativeSeed: MATCH_L cue/pattern (labels + properties +
      keyword, hard LIMIT L) → Q of graph elements. SHALL NOT copy a
      store-key id into pin_map --anchor. Distinct from leftover mutate
      MATCH (n {id}) SET. Nested under Recall / AgentShapedRead beside
      PinMapShapedRead. Shipped as CLI query find / MCP find (#73);
      folded into the pin_map cue list in 1.0 (#376): the reply lists Q
      under CueConflict, pages it (--paged / cursor, page = max_rows),
      and --depth 0 gives the seed(s) only. query find / MCP find are
      removed. MUST NOT claim the cue list is a k-hop walk.
      When |Q| > 1 SHALL emit CueConflict (Q listed, cardinality visible).
      SHALL NOT silently pick one root. SHALL NOT be a name_conflict command.
    */
    port cueIn : CueInPort;
    port seedOut : SeedSetOutPort;
    port emptySkip : EmptySkipOutPort;
    port shapedOut : ShapedSubgraphOutPort;
    port gqlOut : GqlWireOutPort;
    port errOut : ErrorSignalOutPort;
    attribute implemented : Boolean = true;
    attribute leftoverIssue : String = "#73";
    attribute limitRequired : Boolean = true;
    attribute emitShapedSubgraph : Boolean = true;
    attribute allowTabularReturn : Boolean = false;
    attribute variableLengthPathDefault : Boolean = false;
    attribute doctrineAsIs : Boolean = false;
    part seed : RelativeSeed;
    part caps : CapsPolicy;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_4_QueryOverNodeEdgeGraph;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_11_PinMapOrderFromObservables;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_9_PinMapEmitSameAsMutate;
    // #444, MN-REQ-04.15: a kind + locator cue on a declared index key is O(hits).
    attribute declaredLocatorIndex : Boolean = true;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_15_DeclaredLocatorIndex;
  }

  part def AgentShapedRead {
    doc /*
      Honesty nest under Recall so the pin_map walk cannot be misread as
      its cue list.       Mechanism: RelativeSeed (Q) → seedToWalk → ShapeWalk
      (X̃); empty q → SessionOutline (census of S); codebook miss →
      RelativeSeed.Peak_L last-resort then ShapeWalk (never default
      goldfish). Peak_L lives only under RelativeSeed — this nest uses
      that cue (defaultGoldfish=false; codebookMissOnly) and SHALL NOT
      re-own Peak_L. Children: PinMapShapedRead realizes ShapeWalk and
      empty-q outline; BoundedMatchFind realizes RelativeSeed MATCH_L
      (not Peak). Parent has no single implemented=true — that flag lives
      on children only. WalkQuery remains a sibling under SessionLifecycle.
      MUST NOT add a third operator beside Recall and Commit.
    */
    port cueIn : CueInPort;
    port pinMapOut : LivePinMapOutPort;
    port shapedOut : ShapedSubgraphOutPort;
    port gqlOut : GqlWireOutPort;
    port errOut : ErrorSignalOutPort;
    attribute defaultGoldfish : Boolean = false;
    attribute codebookMissOnly : Boolean = true;
    part seed : RelativeSeed;
    part walk : ShapeWalk;
    part outline : SessionOutline;
    part pinMap : PinMapShapedRead;
    part find : BoundedMatchFind;
    connection seedToWalk : SeedSetFlow {
      end port source ::> seed.seedOut;
      end port sink ::> walk.seedIn;
    }
    connection seedToPinMap : SeedSetFlow {
      end port source ::> seed.seedOut;
      end port sink ::> pinMap.seedIn;
    }
  }

  part def CueConflict {
    doc /*
      Emit mark on the existing pin_map shaped subgraph when a
      cue yields |Q| > 1. Usual case: shared name. Any shared cue with
      several roots is the same signal — including two Peak_L residual
      local maxima. Q listed; cardinality visible.
      SHALL NOT silently pick one root. Two different world-things that
      share a name stay two roots. NOT a product command (no
      name_conflict / merge / absorb tool). Not a third operator.
      SameThingAbsorb remains a Commit rule after the agent sees this.
    */
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute qListed : Boolean = true;
    attribute cardinalityVisible : Boolean = true;
    attribute silentPickOneRoot : Boolean = false;
    attribute usualCaseSharedName : Boolean = true;
    attribute anySharedCue : Boolean = true;
    attribute differentWorldThingsStayTwoRoots : Boolean = true;
    attribute notAThirdOperator : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
  }

  part def SameThingAbsorb {
    doc /*
      In-session collapse of two live elements the agent judged as one
      world-thing. Commit rule — not a product verb, not Recall, not
      RelativeSeed / ShapeWalk / pin_map. Distinct from ImportAbsorb
      (Path-B WorkingMemorySlice + leftover id_policy). Agent-gated;
      pattern match labels+properties (rel type+ends). SHALL NOT leftover
      MERGE-by-id / store-key / elementId. Same name is a candidate only.
      Two same-name nodes that are different world-things remain two.
      Name-change: optional aka on the same node; SHALL NOT mint a second
      thing-node. CHANGED between two thing-nodes only if the world split.
      Collapse SHALL wait until Recall has pointed CueConflict out on
      pin_map emit. SHALL NOT be a product command.
      Modelled; engine cut not this PR.
    */
    attribute implemented : Boolean = false;
    attribute gateKind : String = "agent";
    attribute 'actor' : String = "llm_then_commit";
    attribute notAProductVerb : Boolean = true;
    attribute notRecall : Boolean = true;
    attribute distinctFromImportAbsorb : Boolean = true;
    attribute matchByLabelsAndProps : Boolean = true;
    attribute leftoverMergeByIdForbidden : Boolean = true;
    attribute sameNameIsCandidateOnly : Boolean = true;
    attribute differentWorldThingsRemainTwo : Boolean = true;
    attribute akaOnSameNode : Boolean = true;
    attribute mintSecondNodeOnRename : Boolean = false;
    attribute nameTokenHistoryRequired : Boolean = false;
    attribute changedEdgeOnlyIfWorldSplit : Boolean = true;
    attribute goldfishWritebackNaming : Boolean = false;
    attribute afterCueConflictVisible : Boolean = true;
    attribute notAProductCommand : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_9_MustNotCopyCousinStoreKey;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_3_NoSilentUpsert;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_2_SameThingAbsorb;
  }

  part def Recall {
    doc /*
      Operator Recall(q) over session graph S (MN-REQ-13). ONE operator:
      RelativeSeed then ShapeWalk. Cue q is labels + properties + keyword
      (optional nickname id if already set). Peak_L is a last-resort
      residual cue when MATCH_L misses a non-empty codebook token — not a
      third operator and not default goldfish. seed(q,S) = MATCH_L → Q of
      graph elements; empty q ⇒ SessionOutline census of S
      (inventOnEmpty=false; leftover skip is leftover_empty_seed_skip);
      codebook miss ⇒ Peak_L then ShapeWalk. Reconstruct X̃ = k-hop from Q
      (|Q|≤L) under ONE M. Hide recycled. Goldfish IN = that slice (or the
      outline census when q is empty).
      leftover 0.9 copy-id then require_anchor is leftover, not TARGET.
      Grammar SSOT: docs/grammar/math-skeleton.md. Extra 0.18 engine cut:
      Peak_L last-resort residual cue is implemented (memnet.peak_l);
      empty q stays SessionOutline; Peak_L is not a third operator and
      not default goldfish. Do not claim 1.0.
      Cousin pointing contrast lives outside MemNetSystem
      (CousinPointingContrast); this nest is not thickened.
      SHALL NOT absorb / MERGE-by-name / LLM-collapse Q. Same name is a
      candidate only; agent may later SameThingAbsorb under Commit
      after CueConflict is visible on the emit.
    */
    port cueIn : CueInPort;
    port shapedOut : ShapedSubgraphOutPort;
    port gqlOut : GqlWireOutPort;
    port errOut : ErrorSignalOutPort;
    attribute emptySeedSkip : Boolean = false;
    attribute emptyCueIsOutline : Boolean = true;
    attribute hopMetric : String = "hops";
    attribute cosineMetric : Boolean = false;
    attribute compressionKind : String = "shape";
    attribute snapOnSession : Boolean = false;
    attribute unionUnderOneM : Boolean = true;
    attribute goldfishBudgetTimesAnchors : Boolean = false;
    attribute absorbs : Boolean = false;
    attribute silentMergeByName : Boolean = false;
    attribute llmCollapseInsideRecall : Boolean = false;
    attribute sameNameIsCandidateOnly : Boolean = true;
    attribute cueConflictOnMultiRoot : Boolean = true;
    attribute defaultGoldfish : Boolean = false;
    attribute codebookMissOnly : Boolean = true;
    part seed : RelativeSeed;
    part outline : SessionOutline;
    attribute leftoverEmptySkipProductCommand : Boolean = false;
    attribute leftoverEmptySkipTargetImplemented : Boolean = false;
    part shapedRead : AgentShapedRead;
    connection seedToWalk : SeedSetFlow {
      end port source ::> seed.seedOut;
      end port sink ::> shapedRead.walk.seedIn;
    }

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_4_QueryOverNodeEdgeGraph;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_1_AnchoredPinMap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_10_PeakLLastResort;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
  }

  part def Commit {
    doc /*
      Operator Commit(Δ) — ONE gate. TARGET: GraphElement is identity;
      CREATE () legal; createRequiresId=false; properties MAY be empty.
      MERGE is a per-write lookup of labels + properties / rel type+ends
      (mergeIsPerWriteLookup=true). SHALL NOT invent a replacement store
      key. leftover_MERGE_by_id is leftover when a nickname exists.
      Leftover 0.9 invented store: leftover_NEW_mint → leftover_by_id
      (IdAllocator.implemented=false TARGET; leftoverNewMint=true).
      Ingest locators remain properties, not PK (ingestIsIdRule=false;
      leftover_ingestIsIdRule as-is). Two absorb *rules* under Commit (not
      extra operators): ImportAbsorb stays Path-B WorkingMemorySlice +
      leftover id_policy (absorbPathBOnly — goldfish writeback is still
      not called Absorb; ImportAbsorb SHALL NOT entity-resolve); SameThingAbsorb
      is in-session collapse, nested here. Python cut not this PR.
      Recall/Commit operatorCount stays 2.
    */
    port gqlIn : GqlWireInPort;
    port recordsOut : GraphRecordOutPort;
    port recordsIn : GraphRecordInPort;
    port idsOut : AssignedIdOutPort;
    port errOut : ErrorSignalOutPort;
    attribute oneGate : Boolean = true;
    attribute productVerbs : String = "Commit";
    attribute ingestIsIdRule : Boolean = false;
    attribute leftoverIngestIdRule : Boolean = true;
    attribute absorbPathBOnly : Boolean = true;
    attribute goldfishWriteback : String = "commit";
    attribute sparseDelta : Boolean = true;
    attribute echoFetchedSlice : Boolean = false;
    attribute createRequiresId : Boolean = false;
    attribute leftoverNewMint : Boolean = true;
    attribute mergeByLabelsAndProps : Boolean = true;
    attribute leftoverMergeById : Boolean = true;
    attribute mergeIsPerWriteLookup : Boolean = true;
    attribute noReplacementStoreKey : Boolean = true;
    attribute sameThingAbsorbIsCommitRule : Boolean = true;
    part mutate : MutateGate;
    part sameThing : SameThingAbsorb;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_1_AddFailsIfExists;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_3_NoSilentUpsert;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_9_LeadOwnsSessionImport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_2_SameThingAbsorb;
  }

  part def RecallCommit {
    doc /*
      0.5 mechanism parent under SessionLifecycle: TWO operators only —
      Recall(q) and Commit(Δ). Existing PinMapShapedRead / BoundedMatchFind
      nest under Recall; MutateGate / SameThingAbsorb nest under Commit. PinMapIngest_* (removed,
      #377) and ImportAbsorb (removed, #375) stay in PinMapRoadmap /
      SessionImportReceive as records, not extra operators (ImportAbsorb
      is Path-B only; SameThingAbsorb is the in-session collapse).
      Two compressions: Snap (host corpus, outside MemNet) vs Shape
      (Recall X̃).
      Goldfish I/O: slice in (Recall), Δ out (Commit); pin topics then
      fetch slices. Extra 0.18: Peak_L last-resort residual cue is
      implemented under RelativeSeed (not a third operator; empty q stays
      outline; never default goldfish). operatorCount stays 2. Do not
      claim 1.0. Docs:
      docs/grammar/math-skeleton.md.
    */
    port shapedOut : ShapedSubgraphOutPort;
    port gqlIn : GqlWireInPort;
    port gqlOut : GqlWireOutPort;
    port recordsOut : GraphRecordOutPort;
    port recordsIn : GraphRecordInPort;
    port errOut : ErrorSignalOutPort;
    attribute operatorCount : Integer = 2;
    part recall : Recall;
    part commit : Commit;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
  }

  part def WalkQuery {
    doc /*
      Anchored walk hop lines over Node|Edge without loading whole graph.
      As-is: mem_store query walk (leftover hop debug, not goldfish).
      Hops emit display labels/nicknames (never hidden _elN handles;
      hiddenHandleOnWire=false) and emit ## Truncation (reason=max_rows)
      when clipped at max_rows (realised by PR fix/walk-handles-and-truncation).
    */
    port walkOut : WalkSliceOutPort;
    port errOut : ErrorSignalOutPort;
    attribute walkEmitsHiddenHandles : Boolean = false;
    attribute walkEmitsTruncation : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_4_QueryOverNodeEdgeGraph;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_5_AnchoredWalk;
  }

  part def HousekeepSettle {
    doc /*
      Stats, stale/orphan/dangling/recyclable counts, dangling list and
      prune dangling. Removed in 1.0 (#375): housekeep stale, orphans and
      recyclable and prune stale, orphans and recyclable (unused in the
      2026-12-16 usage audit; a data service engine carries no
      memory-policy prune). The warnings name no removed verb: stale_in_store
      says pin-map hides recyclable rows, stale_orphans gives the count,
      stale_graph points at housekeep stats.
      The stale warnings after a command take their recyclable / dangling /
      orphan counts from an incremental index kept by the row table
      (stale_counts, housekeep.py; stale_index.py; warnings.py). A write
      costs the rows it touches, not the session size; load and restore
      build it once while they load (StaleIndex._build, one pass), so the
      first command after a load does not. The full categorising pass (_categorise) stays as the
      reference and as the source for housekeep stats and prune dangling.
      Note: housekeep prune dangling operates via the store path without
      the incremental byte-budget path.
      Index and scan give the same warning text
      (tests/test_stale_index_random.py, tests/test_stale_scan_cache.py,
      tests/test_command_cost.py::test_stale_warnings_one_pass_same_lines).
      Recycle policy feeds PinMapShapedRead hide rules.
      This part deletes dangling edges only. recycle=delete_on_settle and
      recycle=delete_on_expire hide a row from pin_map. That mark is
      not TTL expire-save and not a second store.
      usageLookOut is a read-only stats snapshot for MemNetUsageDashboard
      — not a manage/prune command from the page.
      Orphan / dangling / stale counts resolve edge ends by hid and nickname
      (MN-REQ-04.12). prune dangling --apply recomputes and refuses a node
      an edge still names.
    */
    port statsOut : GqlWireOutPort;
    port usageLookOut : ServeUsageLookOutPort;
    port errOut : ErrorSignalOutPort;
    attribute endpointIdentityResolvesHid : Boolean = true;
    attribute pruneApplyRefusesReferenced : Boolean = true;
    attribute autoPruneApply : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_2_RecycleHiddenFromPinMap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_12_HousekeepEndpointIdentity;
  }

  part def SnapshotAcl {
    doc /*
      Session ACL in the snapshot (MN-REQ-06.16). @SNAP version 2
      carries one comment line #@ACL: after @SNAP. Version 2 without
      the line fails bad_snapshot. Version 1 loads ACL off and prints
      @ACL: absent|off. A malformed line fails the load. The bind
      stores the SHA-256 of the lease only; the lease is never printed.
      Snapshot and manifest files are written atomically at mode 0600.
      The first format 2 write over a format 1 file first copies the v1
      bytes once to <file>.v1.bak (mode 0600, atomic); an existing backup
      is never overwritten; no dual write (the file itself is always v2).
      Rollback to 0.19.23 restores the .v1.bak files over the snapshots;
      writes made after the upgrade are lost; a v2 file with no backup is
      refused by an old build. No SemVer bump.
    */
    attribute aclLinePersisted : Boolean = true;
    attribute aclLineCommentPrefix : String = "#@ACL:";
    attribute snapshotFormatVersion : Integer = 2;
    attribute snapshotFormatV1Loads : Boolean = true;
    attribute aclRestoredOnLoad : Boolean = true;
    attribute aclRestoredOnKeepIdLoad : Boolean = true;
    attribute aclAbsentLoadsOff : Boolean = true;
    attribute aclAbsentStat : String = "@ACL: absent|off";
    attribute v2MissingAclFailsBadSnapshot : Boolean = true;
    attribute aclMalformedFailsClosed : Boolean = true;
    attribute aclLeaseNotPrinted : Boolean = true;
    attribute bindStoresLeaseDigestOnly : Boolean = true;
    attribute leaseDigestAlgorithm : String = "sha256";
    attribute snapshotFileMode : String = "0600";
    attribute atomicPrivateWrite : Boolean = true;
    attribute v1BackupBeforeFirstV2Write : Boolean = true;
    attribute v1BackupOnlyWhenFormat1 : Boolean = true;
    attribute v1BackupName : String = ".v1.bak";
    attribute v1BackupMode : String = "0600";
    attribute v1BackupNeverOverwritten : Boolean = true;
    attribute dualWriteV1 : Boolean = false;
    attribute rollbackRestoresV1Backup : Boolean = true;
    attribute rollbackLosesPostUpgradeWrites : Boolean = true;
    attribute v2RefusedByOldBuild : Boolean = true;
    attribute noSemVerBump : Boolean = true;
  }

  part def SnapshotStore {
    doc /*
      Named-session durable file: save/load schema + records + relations
      (MN-REQ-01.4--01.6). MUST NOT be taken as MN-REQ-11 pin-map export.
      Expire-time save is on by default and configurable (MEMNET_SAVE_ON_EXPIRE;
      specified, not implemented: the current code defaults to off). Unless
      explicitly turned off, TTL drops RAM and MAY write a file
      (MEMNET_EXPIRE_SNAPSHOT_DIR and/or session save --file) unless
      the write fails: then RAM stays (expireSaveFailureKeepsRam),
      still counts against maxSessions, and retries warn
      expire_snapshot_failed. The file remains until the user deletes
      it. session_load restores a live session. Explicit session_save
      and expire-save write one blob (explicitSaveAndExpireSaveOneBlob).
      MUST NOT treat this as Neo4j cabinet dump. storageRole file_snapshot.
    */
    port snapOut : SessionSnapshotOutPort;
    port snapIn : SessionSnapshotInPort;
    port errOut : ErrorSignalOutPort;
    attribute saveOnExpireDefault : Boolean = true;
    attribute saveOnExpireConfigurable : Boolean = true;
    attribute envSaveOnExpire : String = "MEMNET_SAVE_ON_EXPIRE";
    attribute envExpireSnapshotDir : String = "MEMNET_EXPIRE_SNAPSHOT_DIR";
    attribute ramDropsOnTtl : Boolean = true;
    attribute fileUntilUserDrop : Boolean = true;
    attribute loadRestoresRam : Boolean = true;
    attribute storageRole : String = "file_snapshot";
    attribute explicitSaveAndExpireSaveOneBlob : Boolean = true;
    attribute notNeo4j : Boolean = true;
    attribute notWholeCabinetDump : Boolean = true;
    attribute loadByKnownSid : Boolean = true;
    attribute expireMissHonest : Boolean = true;
    attribute losslessPropertyRoundTrip : Boolean = true;
    attribute failClosedUnsaveable : Boolean = true;
    attribute expireSaveUnsaveableNoFile : Boolean = true;
    attribute expireSaveFailureKeepsRam : Boolean = true;
    attribute expireSaveFailureCountsCap : Boolean = true;
    attribute expireSaveFailureWarnRetry : Boolean = true;
    attribute expireSaveFailureOverdueAccess : Boolean = true;
    attribute expireSaveFailureClearedBySaveOrClose : Boolean = true;
    attribute expireSaveOffDropsRam : Boolean = true;
    attribute legacy01918Load : Boolean = true;
    attribute escapeLfCrPipeBackslash : Boolean = true;
    attribute splitlinesSeparatorsEscaped : Boolean = true;
    attribute recordSplitLfOnly : Boolean = true;
    attribute persistUndeclaredProperties : Boolean = true;
    attribute idColumnWidenedWhenAbsent : Boolean = true;
    attribute lineBytesOnEmittedLine : Boolean = true;
    attribute saveNeverStricterThanMutate : Boolean = true;
    attribute sharedEffectiveFieldCount : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_6_OptionalKeepSessionId;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_3_ConsistentValueByteCap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_4_ConsistentFieldCap;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_4_DistinctFromSessionSnapshot;

    part snapshotAcl : SnapshotAcl;
  }

  // =====================================================================
  // AgentMemory — nested working-memory product heart
  // =====================================================================

  part def SessionLifecycle {
    doc /*
      Process-wide registry of named sessions with TTL purge; per-session
      GraphStore + SchemaRegistry + RecallCommit (Recall + Commit) facades.
      Each session id is the pass-by-reference handle for a MissionWorkingSet
      (SOMETHING). Nested under AgentMemory (SharedLlmMemory). As-is:
      memnet.registry + session.
      Sliding TTL; expire save via nested SnapshotStore (configurable).
      The session id is the mission working-set handle, not the model
      SSOT and not a second graph.
    */
    port sessionOut : SessionIdOutPort;
    port sessionIn : SessionIdInPort;
    port schemaIn : SchemaInPort;
    port snapOut : SessionSnapshotOutPort;
    port snapIn : SessionSnapshotInPort;
    // Path B import entry ports live on SessionImportReceive / ImportAbsorb
    // only — do not dual-name slice/importReq here.
    port errOut : ErrorSignalOutPort;
    part caps : CapsPolicy;
    part schema : SchemaRegistry;
    part gqlWire : GqlCodec;
    part store : GraphStore;
    part recallCommit : RecallCommit;
    part walk : WalkQuery;
    part housekeep : HousekeepSettle;
    part snap : SnapshotStore;
    attribute slidingTtl : Boolean = true;
    attribute ramDropsOnTtl : Boolean = true;
    attribute expireSaveFailureKeepsRam : Boolean = true;

    connection gqlParseToMutate : GraphRecordFlow {
      end port source ::> gqlWire.recordsOut;
      end port sink ::> recallCommit.commit.mutate.recordsIn;
    }
    connection mutateToStore : GraphRecordFlow {
      end port source ::> recallCommit.commit.mutate.recordsOut;
      end port sink ::> store.recordsIn;
    }

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_1_NamedSessions;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_2_SessionLifecycleOps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_6_OptionalKeepSessionId;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_7_SessionAsSsotHandle;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_8_NoGraphDumpHandoff;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_1_InProcessPrimary;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_1_NoChatAsDurableStore;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_9_LeadOwnsSessionImport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  part def AgentMemory {
    doc /*
      SharedLlmMemory realisation: session-scoped property-graph working
      memory with GQL wire. Nested SessionLifecycle holds GraphStore,
      GqlCodec (GraphGlotParseFront + ProductGqlGate), RecallCommit (Recall /
      AgentShapedRead / PinMapShapedRead + BoundedMatchFind; Commit /
      MutateGate).
      Brand = MemNet. TierACodec not nested (retire-from-wheel leftover).
    */
    part sessions : SessionLifecycle;
    port sessionOut : SessionIdOutPort;
    port gqlIn : GqlWireInPort;
    port shapedOut : ShapedSubgraphOutPort;
    port pinMapOut : LivePinMapOutPort;
  }

  // =====================================================================
  // Transport boundary
  // =====================================================================

  part def InProcessEngine {
    doc /*
      Primary binding: AgentMemory / SessionLifecycle in the same process
      as the caller (MCP or library). Lowest latency; no serialised hop.
      Hosts GraphStore. Not a second graph.
    */
    port apiIn : InProcessInPort;
    port envelopeOut : JsonEnvelopeOutPort;
    part memory : AgentMemory;
    part verbUsage : VerbUsageTally;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_1_InProcessPrimary;
  }

  part def AdminCredentialGate {
    doc /*
      Serve-process admin secret MEMNET_ADMIN_TOKEN. Not CapsPolicy
      agent ACL. Unset/blank → @ERR: admin_unconfigured (no report
      body). Present token mismatch → @ERR: admin_denied.
    */
    attribute envName : String = "MEMNET_ADMIN_TOKEN";
    attribute isAgentAcl : Boolean = false;
    attribute refuseUnconfigured : Boolean = true;
    attribute errUnconfigured : String = "admin_unconfigured";
    attribute errDenied : String = "admin_denied";
  }

  part def CapPressureTally {
    doc /*
      Process-wide counts since serve start: hard refusals by @ERR
      code and signalled Truncation by reason. leftover silent clips
      SHALL NOT increment Truncation.
    */
    port tallyOut : CapPressureTallyOutPort;
    attribute sinceServeStart : Boolean = true;
    attribute leftoverSilentClipCountsAsTruncation : Boolean = false;
  }

  part def AdminUsageReport {
    doc /*
      Read-only admin usage snapshot on memnet-serve (MN-REQ-06.11).
      JSON stdout. Opaque session alias (HMAC keyed by admin token).
      Peek registry only — SHALL NOT open/close/load/save/mutate/
      purge/slide TTL. Counts and caps only. Missing fields named
      in unavailable. SHALL NOT appear on agent MCP tool list.
      In-process CLI reuses this command (same argv).
      mcpProductLabelOpen: in-process MCP-only gates have no shipped
      product-label attach without growing session_open — unbuilt.
    */
    port credIn : AdminCredentialInPort;
    port cmdIn : AdminUsageCommandInPort;
    port reportOut : AdminUsageReportOutPort;
    part cred : AdminCredentialGate;
    part tally : CapPressureTally;
    attribute lookOnly : Boolean = true;
    attribute onAgentMcp : Boolean = false;
    attribute emitsRealSessionId : Boolean = false;
    attribute emitsGraphContent : Boolean = false;
    attribute emitsLocators : Boolean = false;
    attribute peekOnly : Boolean = true;
    attribute slidesTtl : Boolean = false;
    attribute purgesOnLook : Boolean = false;
    attribute jsonStdout : Boolean = true;
    attribute mcpProductLabelOpen : Boolean = true;
    attribute productLabelOnMcpSessionOpen : Boolean = false;
    attribute productLabelOnCliSessionOpen : Boolean = true;
    attribute implemented : Boolean = true;
    attribute noSemVerBump : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_11_AdminServeUsageReport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_3_NoDomainProductTools;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_1_StoreResourceCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps;
  }

  part def CmdAdminUsageReport {
    doc /*
      CLI/serve: memnet admin usage-report. Optional envelope
      {admin_usage:true, admin_token}. NOT an agent MCP tool.
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute onAgentMcp : Boolean = false;
  }

  part def CmdAdminUpgradePrepare {
    doc /*
      CLI/serve: memnet admin upgrade-prepare. Optional envelope
      {upgrade_prepare:true, admin_token}. NOT an agent MCP tool.
      Allow-unsaved is an explicit operator override.
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute onAgentMcp : Boolean = false;
    attribute allowUnsavedOverride : Boolean = true;
  }

  part def SafeServeUpgrade {
    doc /*
      Drain, manifest, and startup restore inside memnet serve
      (MN-REQ-06.14). Lossless snapshot path. No silent session
      loss. Older patch snapshot format v1 loads. Corrupt restore
      fails loud and leaves snapshot files in place. A clean
      restore of the upgrade set retires the manifest in that
      same startup; retire is an audit mark and no longer stops
      a later restore: every start restores the newest valid
      set, checkpoint or upgrade-prepare (MN-REQ-06.17). Clients
      pause through it (ServeClientRetry, MN-REQ-06.19). No systemd
      or gateway-pin helper.
    */
    attribute implemented : Boolean = true;
    attribute noSemVerBump : Boolean = true;
    attribute onAgentMcp : Boolean = false;
    attribute adminCredEnv : String = "MEMNET_ADMIN_TOKEN";
    attribute refusesNewSessionOpen : Boolean = true;
    attribute errDraining : String = "serve_draining";
    attribute finishesInFlight : Boolean = true;
    attribute usesLosslessSnapshot : Boolean = true;
    attribute manifestBeforeStop : Boolean = true;
    attribute blocksOnUnsaveable : Boolean = true;
    attribute allowUnsavedOverride : Boolean = true;
    attribute silentSessionLoss : Boolean = false;
    attribute restoreVerifiesChecksum : Boolean = true;
    attribute restoreVerifiesCounts : Boolean = true;
    attribute keepsFilesUntilVerified : Boolean = true;
    attribute olderPatchSnapshotLoads : Boolean = true;
    attribute corruptFailsLoud : Boolean = true;
    attribute corruptDeletesSnapshots : Boolean = false;
    attribute preservesSessionId : Boolean = true;
    attribute preservesAcl : Boolean = true;
    attribute preservesTtlClock : Boolean = true;
    attribute preservesHouse : Boolean = true;
    attribute retiresAfterCleanRestore : Boolean = true;
    attribute statUpgradeRestore : String = "upgrade_restore";
    // Live candidate (MN-REQ-06.17 (13), MN-REQ-06.20): implemented in PR 4.
    attribute liveCandidatePlanned : Boolean = false;
    attribute liveCandidateImplemented : Boolean = true;
    attribute liveReadBeforeWorker : Boolean = true;
    attribute restoredLiveSessionRewritten : Boolean = false;
    attribute setAsideOverwrites : Boolean = false;
    attribute liveIgnoredWhenOff : Boolean = true;
    attribute closedSessionsReturnFromLive : Boolean = false;
    attribute invalidLiveDirDeleted : Boolean = false;
    attribute statRestoreLive : String = "restore_live";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_14_SafeServeUpgrade;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_3_NoDomainProductTools;
  }

  part def CmdAdminCheckpoint {
    doc /*
      CLI/serve: memnet admin checkpoint. Envelope
      {checkpoint:true, admin_token}. NOT an agent MCP tool.
      Does not drain and does not refuse a new session open.
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute onAgentMcp : Boolean = false;
  }

  part def CmdAdminCheckpointVerify {
    doc /*
      CLI/serve: memnet admin checkpoint-verify <dir>. Loads
      snapshots into a throwaway store and checks the manifest.
      NOT an agent MCP tool. Does not load the live registry.
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute onAgentMcp : Boolean = false;
  }

  part def ServeCheckpoint {
    doc /*
      Admin checkpoint of every loaded session (MN-REQ-06.15).
      Per-session lock, lossless atomic snapshot under
      MEMNET_STATE_DIR/checkpoint. Unsaveable sessions are
      named and skipped. Does not drain, retire, or load;
      serve start-up restore reads its manifest (MN-REQ-06.17).
    */
    attribute implemented : Boolean = true;
    attribute noSemVerBump : Boolean = true;
    attribute onAgentMcp : Boolean = false;
    attribute adminCredEnv : String = "MEMNET_ADMIN_TOKEN";
    attribute refusesNewSessionOpen : Boolean = false;
    attribute drainsServe : Boolean = false;
    attribute sessionLockOnly : Boolean = true;
    attribute usesLosslessSnapshot : Boolean = true;
    attribute atomicWrite : Boolean = true;
    attribute skipsUnsaveable : Boolean = true;
    attribute unsaveableFatal : Boolean = false;
    attribute exitNonZeroWhenSkipped : Boolean = true;
    attribute removesStale : Boolean = true;
    attribute preservesSessionId : Boolean = true;
    attribute preservesAcl : Boolean = true;
    attribute preservesTtlClock : Boolean = true;
    attribute retiresOrLoads : Boolean = false;
    attribute statCheckpoint : String = "checkpoint";
    attribute statCheckpointVerify : String = "checkpoint_verify";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_15_ServeCheckpoint;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_3_NoDomainProductTools;
  }

  part def ServeClientRetry {
    doc /*
      Client side of the serve wire (MN-REQ-06.19). ServePool.send
      pauses through a serve restart or drain: bounded retry
      (MEMNET_SERVE_RETRY_S, default 30 s), backoff with jitter,
      retry_after honoured. Not delivered or serve_draining: retry
      any request. Reset after send: READ only; a WRITE is never
      replayed. Gateway and memnet-mcp tcp client inherit it.
    */
    attribute implemented : Boolean = true;
    attribute noSemVerBump : Boolean = true;
    attribute budgetEnv : String = "MEMNET_SERVE_RETRY_S";
    attribute defaultBudgetS : Real = 30.0;
    attribute errDraining : String = "serve_draining";
    attribute honoursRetryAfter : Boolean = true;
    attribute replaysWriteAfterSend : Boolean = false;

    perform action retryChoice : MemNetBehaviour::ServeRetryChoice;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_19_RestartSafeTransport;
  }

  part def PersistWorker {
    doc /*
      Incremental live persist, stage 1 (MN-REQ-06.20). Worker
      implemented (PR 3, PersistMod memnet/persist.py); restore from
      live is PR 4 (SafeServeUpgrade.liveCandidateImplemented=true). MEMNET_PERSIST full (default; specified, not implemented: the current code
      defaults to off) | off (explicit); off is zero change (no
      thread, no files, no SIGTERM handler; restore ignores the live
      dir). When full: one in-process daemon thread memnet-persist in
      serve, started after start-up restore.
      Each tick it captures a dirty session's copy-on-write
      FrozenSessionView under the session lock only (try-acquire; after
      5 misses one blocking acquire, 2 s timeout), then emits, runs the
      unchanged full verify guard and the budget check, and writes
      <live>/<sid>/base.<G>.snap (byte-identical to write_snapshot) and
      MANIFEST.json off the lock: tmp, fsync, rename, fsync dir; 0600
      files, 0700 dirs. Ack = applied in RAM. Over fullMaxRowsDefault
      rows: MANIFEST "skipped":"oversize", no base. Close, expire drop
      or evict deletes <live>/<sid>. OSError or snapshot_unsaveable keeps
      the previous files and RAM, backs off 1 s to 60 s and keeps
      accepting writes. After a successful save a session waits
      saveGapFactorDefault x that save (float seconds) before its next
      save (busy share about 1/(1+k)); drain and flush_all ignore the
      gap. SIGTERM / SIGINT: quiesce, drain, flush_all,
      STATE heartbeat, shutdown. Stage 2 (delta log, compaction) is
      planned, not approved, and not modelled here.
    */
    attribute implemented : Boolean = true;
    attribute noSemVerBump : Boolean = true;
    attribute modeEnv : String = "MEMNET_PERSIST";
    attribute defaultMode : String = "full";
    attribute allowedModes : String = "off|full";
    attribute dirEnv : String = "MEMNET_PERSIST_DIR";
    attribute liveDirDefault : String = "<MEMNET_STATE_DIR>/live";
    attribute intervalMsEnv : String = "MEMNET_PERSIST_INTERVAL_MS";
    attribute intervalMsDefault : Integer = 1000;
    attribute metaSecondsEnv : String = "MEMNET_PERSIST_META_S";
    attribute metaSecondsDefault : Integer = 60;
    attribute fullMaxRowsEnv : String = "MEMNET_PERSIST_FULL_MAX_ROWS";
    attribute fullMaxRowsDefault : Integer = 20000;
    attribute fullMaxRowsBypassedByRaisedSession : Boolean = true; // MN-REQ-14.5: limit is max(this, session cap)
    attribute saveGapFactorEnv : String = "MEMNET_PERSIST_SAVE_GAP_FACTOR";
    attribute saveGapFactorDefault : Integer = 99;
    attribute saveGapFactorMin : Integer = 0;
    attribute saveGapUsesFloatSaveTime : Boolean = true;
    attribute saveGapIgnoredOnDrain : Boolean = true;
    attribute saveGapUsedForFailureBackoff : Boolean = false;
    attribute threadName : String = "memnet-persist";
    attribute inProcessThread : Boolean = true;
    attribute sessionLockOnlyForCapture : Boolean = true;
    attribute lockHeldDuringEmitOrIo : Boolean = false;
    attribute captureTryMisses : Integer = 5;
    attribute captureBlockingTimeoutS : Real = 2.0;
    attribute baseByteIdenticalToSave : Boolean = true;
    attribute fullVerifyGuard : Boolean = true;
    attribute ackBeforePersist : Boolean = true;
    // #314: mutate --durable replies after its base is committed (group commit).
    attribute durableAckOptIn : Boolean = true;
    attribute durableAckGroupCommit : Boolean = true;
    attribute durableAckIgnoresSaveGap : Boolean = true;
    attribute durableAckWaitS : Real = 30.0;
    attribute drainFlushOnSigterm : Boolean = true;
    attribute offIsZeroChange : Boolean = true;
    attribute fileMode : String = "0600";
    attribute dirMode : String = "0700";
    attribute atomicWrite : Boolean = true;
    attribute deletesLiveDirOnSessionRemoval : Boolean = true;
    attribute blocksSessionRemoval : Boolean = false;
    attribute keepAcceptingOnPersistFailure : Boolean = true;
    attribute backoffMinS : Real = 1.0;
    attribute backoffMaxS : Real = 60.0;
    attribute lagWarnS : Integer = 10;
    attribute lagAlertS : Integer = 60;
    attribute watchdogRestartsThread : Boolean = true;
    attribute logsSessionIds : Boolean = false;
    attribute warnOversize : String = "persist_oversize";
    attribute statPersist : String = "persist";
    attribute statPersistFlush : String = "persist_flush";
    attribute statPersistHealth : String = "persist_health";
    attribute deltaLogApproved : Boolean = false;
    attribute statLinesOnlyWhenFull : Boolean = true;
    attribute statUnsafeField : String = "persist.unsafe";
    attribute statSchemaDropField : String = "persist_health.schema_drop";
    attribute holdsTwoSessionLocks : Boolean = false;
    attribute unregisteredDirAtStart : String = "stale rename if MANIFEST, else delete";
    attribute secondSignalExitStatus : String = "128+signum";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
  }

  part def VerbUsageTally {
    doc /*
      Per-verb usage counters (MN-REQ-06.21), one tally per process,
      always on, in memory, reset at process start. Keyed by op (the
      request-log family; MCP tools under the argv they build; unknown
      names as other). Per op: n, errors, rows_touched (measured only,
      null when none), server_ms histogram counts. Recorded once per
      request: from request_log.finish on serve, from run_argv only
      when no request trace is active (in-process CLI and MCP). Under
      MEMNET_MCP_TRANSPORT=tcp the serve counts, not the MCP client.
      Exposed as the verbs object on admin usage-report and on MCP
      serve_status (serve totals via session verb-usage when TCP
      serve is up). Counts only: no mn_ ids, no payload, no paths.
    */
    attribute implemented : Boolean = true;
    attribute noSemVerBump : Boolean = true;
    attribute processLifetime : Boolean = true;
    attribute alwaysOn : Boolean = true;
    attribute durableFile : Boolean = false;
    attribute noSessionIds : Boolean = true;
    attribute emitsGraphContent : Boolean = false;
    attribute perSessionBreakdown : Boolean = false;
    attribute inProcessMcpCounted : Boolean = true;
    attribute tcpCountedOnServe : Boolean = true;
    attribute tcpCountedOnMcpClient : Boolean = false;
    attribute doubleCounts : Boolean = false;
    attribute skipsProbes : Boolean = true;
    attribute unmeasuredRowsAreNull : Boolean = true;
    attribute rowsTouchedRule : String = "max(writes, reads)";
    attribute histogramBuckets : String = "le_1|le_5|le_10|le_25|le_50|le_100|le_250|le_500|le_1000|le_2500|le_5000|gt_5000";
    attribute histogramRawSamples : Boolean = false;
    attribute histogramMetric : String = "server_ms";
    attribute serveStatusExposesAggregates : Boolean = true;
    attribute adminReportExposesAggregates : Boolean = true;
    attribute serveStatusNeedsAdminToken : Boolean = false;
    attribute peekArgv : String = "session verb-usage";
    attribute requestLogNodesTouched : Boolean = true;
    attribute requestLogClientAddr : Boolean = true;
    attribute requestLogClientNonTcpMarkers : String = "unix|pipe";
    attribute doorCallLine : String = "MEMNET_CALL door=<gateway|mcp-http|mcp-stdio> op|tool=<name> caller=<class> [outcome=<code>]";
    attribute doorCallLineCarriesPayload : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_21_PerVerbUsageCounters;
  }

  part def TcpServeBridge {
    doc /*
      Migration / multi-process fallback: length-prefixed JSON over TCP
      localhost. Under Multitask this path (or streamable-http)
      is the shared-store binding (MN-REQ-12.2).
      usageLookOut = serve_status (up/host/port + expire-save booleans;
      path redacted) for MemNetUsageDashboard.
      adminUsage = MN-REQ-06.11 admin JSON (opaque aliases; not 06.5).
      safeUpgrade = MN-REQ-06.14 drain, manifest, and startup restore.
      serveCheckpoint = MN-REQ-06.15 per-session checkpoint; no drain.
      clientRetry = MN-REQ-06.19 client pause through restart or drain.
      persistWorker = MN-REQ-06.20 live persist (worker built; on by default, specified, not implemented).
      Many mn_* sessions in one registry. Not a projectId map.
      Not a second graph. Admin report MUST NOT emit those mn_* ids.
    */
    port cmdIn : ServeCommandInPort;
    port envelopeOut : JsonEnvelopeOutPort;
    port usageLookOut : ServeUsageLookOutPort;
    port adminCmdIn : AdminUsageCommandInPort;
    port adminReportOut : AdminUsageReportOutPort;
    part adminUsage : AdminUsageReport;
    part verbUsage : VerbUsageTally;
    part safeUpgrade : SafeServeUpgrade;
    part serveCheckpoint : ServeCheckpoint;
    part clientRetry : ServeClientRetry;
    part persistWorker : PersistWorker;
    attribute host : String = "127.0.0.1";
    attribute listenPort : Integer = 18765;
    attribute requestOutputIsolated : Boolean = true;
    attribute serialisesRequests : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_3_TcpServeMigration;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_11_AdminServeUsageReport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_13_ServeRequestIsolation;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_14_SafeServeUpgrade;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_15_ServeCheckpoint;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_2_SharedStoreTransport;
  }

  part def TransportBoundary {
    doc /*
      How clients bind to AgentMemory: in-process primary,
      TCP/http for shared Multitask.
    */
    part inProcess : InProcessEngine;
    part tcp : TcpServeBridge;
  }

  // =====================================================================
  // Facades / MCP
  // =====================================================================

  // =====================================================================
  // TARGET agent/CLI/MCP commands (cue/pattern; no store-key id)
  // Leftover 0.9 id tools live under engine leftover_* — not here.
  // =====================================================================

  part def CmdSessionOpen {
    doc /*
      TARGET: session_open. Session handle is not a graph store key.
      CLI MAY take optional --product (gate-side label for admin
      usage). MCP session_open SHALL NOT grow this arg
      (productLabelOnMcp=false; mcpProductLabelOpen remains an
      open question for in-process MCP-only gates).
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute optionalProductLabel : Boolean = true;
    attribute productLabelOnMcp : Boolean = false;
  }

  part def CmdSessionCurrent {
    doc /* TARGET: session current. Session handle is not a graph store key. */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
  }

  part def CmdSessionList {
    doc /*
      TARGET: CLI session list / MCP session_list. Emits header
      sessions|n/max then ids. Catalog session= pins went with catalog
      Snap in 1.0 (#377).
      Session handle is not a graph store key.
      SHALL NOT ANN-rank sessions. Look remains pin_map of a listed id.
      usageLookOut repeats n/max + ids for the human dashboard (look
      only — SHALL NOT session_close from that surface).
    */
    port usageLookOut : ServeUsageLookOutPort;
    attribute requiresStoreKeyId : Boolean = false;
    attribute annRankSessions : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
  }

  part def CmdSessionClose {
    doc /*
      TARGET: CLI session close / MCP session_close. SessionLifecycle.close
      of that id. SHALL NOT dump S. Not a third operator (Recall + Commit).
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute dumpsS : Boolean = false;
    attribute acceptsCaller : Boolean = true;
    attribute aclWhoWhenEnabled : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_2_SessionLifecycleOps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_10_SessionLifecycleAclWho;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
  }

  part def CmdSessionSave {
    doc /*
      TARGET: session save. Session handle is not a graph store key.
      After TTL, save unless MEMNET_SAVE_ON_EXPIRE explicitly turns it off; then
      RAM id drops
      when the snapshot writes. A failed expire-save keeps RAM until
      an explicit successful session_save or session_close.
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute saveOnExpireConfigurable : Boolean = true;
    attribute saveOnExpireDefault : Boolean = true;
    attribute ramDropsAfterExpireSave : Boolean = true;
    attribute expireSaveFailureKeepsRam : Boolean = true;
    attribute acceptsCaller : Boolean = true;
    attribute aclWhoWhenEnabled : Boolean = true;
    attribute failClosedUnsaveable : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_10_SessionLifecycleAclWho;
  }

  part def CmdSessionLoad {
    doc /*
      TARGET: session load. Session handle is not a graph store key.
      Restores RAM from file; new id unless keep_id; TTL window resets.
      Load-by-known-sid (no client file path) resolves
      MEMNET_EXPIRE_SNAPSHOT_DIR/{sid}.snap with keep_id. Honest miss:
      snap_available / snap_missing / unknown session. MUST NOT echo sid.
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute newIdDefault : Boolean = true;
    attribute keepIdOptional : Boolean = true;
    attribute ttlResetsOnLoad : Boolean = true;
    attribute loadByKnownSid : Boolean = true;
    attribute expireSnapKeepId : Boolean = true;
    attribute mustNotEchoSid : Boolean = true;
    attribute acceptsCaller : Boolean = true;
    attribute aclWhoWhenEnabled : Boolean = true;
    attribute legacy01918Load : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_10_SessionLifecycleAclWho;
  }

  part def CmdSessionCopy {
    doc /*
      TARGET: session copy --from <sid> / MCP session_copy (MN-REQ-01.11).
      Exact in-memory copy under a new id; no file; source untouched and
      never the cap victim; registered only after the save checks.
      Runtime: tests/test_session_copy.py.
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute writesFile : Boolean = false;
    attribute buildsThroughSnapshotText : Boolean = false;   // test_copy_reads_equal_the_source_where_save_then_load_reorders
    attribute readsEqualSource : Boolean = true;             // test_copy_equals_source_after_random_writes
    attribute touchesSource : Boolean = false;               // test_source_clocks_and_marks_are_untouched_and_copy_gets_fresh_clocks
    attribute dropsOverdueSource : Boolean = false;          // test_expired_source_is_refused_and_left_in_place
    attribute evictsSource : Boolean = false;                // test_cap_refuses_when_the_only_victim_is_the_source
    attribute registersOnlyAfterCheck : Boolean = true;      // test_failed_consistency_check_registers_nothing_and_releases_the_slot
    attribute freshTtlClock : Boolean = true;                // test_source_clocks_and_marks_are_untouched_and_copy_gets_fresh_clocks
    attribute copiesAcl : Boolean = true;                    // test_acl_who_check_and_acl_copied
    attribute independentOfSource : Boolean = true;          // test_copy_and_source_are_independent
    attribute pointInTimeUnderSourceLock : Boolean = true;   // test_concurrent_writes_do_not_tear_the_copy
    attribute mustNotEchoSid : Boolean = true;               // test_reply_shape_and_no_source_id
    attribute gatewayOwnsSourceFrom : Boolean = true;        // test_gateway_checks_ownership_of_the_copy_source
    attribute acceptsCaller : Boolean = true;
    attribute aclWhoWhenEnabled : Boolean = true;
    attribute sourcePermission : String = "pin_map";
    attribute serveRetryClass : String = "write";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_2_SessionLifecycleOps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_11_SessionCopy;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
  }

  part def CmdPinMap {
    doc /*
      TARGET command realizing ShapeWalk from seed set Q (not a required
      store-key --anchor). Empty q SHALL emit SessionOutline (census of
      S), not leftover skip and not view=shell. leftover_require_anchor
      is leftover engine. When |Q| > 1 the emit SHALL carry CueConflict.
      SHALL NOT nest name_conflict / merge / absorb as a product command.
      The one read since 1.0 (#376): it also realizes RelativeSeed MATCH_L
      by kind / labels / properties / keyword (hard LIMIT = max_rows),
      which the removed query find / MCP find did. The CueConflict seed
      list pages opt-in (CLI --paged / --cursor, MCP paged / cursor;
      reply ends @STAT: pin_map_cursor|<token>|-; MN-REQ-14.13), and
      --depth 0 returns the seed node(s) only. Without the paging flags
      the reply bytes are unchanged.
    */
    port cueIn : CueInPort;
    port seedIn : SeedSetInPort;
    attribute requiresStoreKeyId : Boolean = false;
    attribute requireAnchorId : Boolean = false;
    attribute requireStoreKeyAnchor : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute emptyCueIsOutline : Boolean = true;
    attribute viewShellIsOutline : Boolean = false;
    attribute cueByLabelsAndProps : Boolean = true;
    attribute cueByKeyword : Boolean = true;
    attribute hardLimit : Boolean = true;
    attribute pagesCueList : Boolean = true;
    attribute pagingOptIn : Boolean = true;
    attribute depthZeroIsSeedOnly : Boolean = true;
    part seed : RelativeSeed;
    part walk : ShapeWalk;
    part outline : SessionOutline;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_13_PagingCursor;
  }

  part def CmdPinMapExport {
    doc /*
      0.19 product command: write out a cue pin_map (or empty-q outline)
      as shaped GQL. Ingest is not export. Empty q is SessionOutline, not
      a dump of S. Hard bounds stay. CueConflict if |Q|>1. Distinct from
      session save/load. MUST NOT Absorb, MERGE-by-id, rag_query, or treat
      leftover ids as law. Hidden handle off the wire. Re-ingest later.
      SysML v2 model representation (MN-REQ-11.1) is SysMLEdge's, not
      MemNet's (#66).
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute requireAnchorId : Boolean = false;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute emptyCueIsOutline : Boolean = true;
    attribute dumpsWholeS : Boolean = false;
    attribute absorb : Boolean = false;
    attribute sysmlFileGeneration : Boolean = false;
    attribute hiddenHandleOnWire : Boolean = false;
    attribute elementIdOnWire : Boolean = false;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_13_MapOfPins;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_4_DistinctFromSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
  }

  part def CmdMutate {
    doc /*
      TARGET Commit of GQL: CREATE () legal; MERGE/SET/DELETE by
      labels+properties; edge = type + two end elements. No NEW.
      No AssignedIdMap. SHALL NOT fail for missing store-key id.
      SET n.id = 'B' renames an element's id (edges follow); with
      n.merge = true it folds onto a taken id (#369: renames moved here
      from the removed leftover update verb). A write that moves a TSK
      to settled warns mission_settled. leftover add remains engine
      honesty for Path-B pipe seeds. No llm_id / rid args: neighbourhood
      reserves are removed in 1.0 (#375).
    */
    attribute requiresStoreKeyId : Boolean = false;
    attribute createRequiresId : Boolean = false;
    attribute mergeByLabelsAndProps : Boolean = true;
    attribute noNewVerb : Boolean = true;
    attribute noAssignedIdMapRequired : Boolean = true;
    attribute renamesId : Boolean = true;
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
  }

  // CmdPathBIngest (ingest sysml) and CmdCatalogSnap (snap model) were
  // removed in 1.0 (#377): MemNet keeps no SysML reader. A SysML tool maps
  // its model to nodes and edges itself and writes them with mutate.
  // ingest codebase / pcba / skills went earlier, in 1.0 (#375).

  part def CliFacade {
    doc /*
      Agent/human CLI. Presents GQL wire on stdio (target / product path).
      TARGET commands are cue/pattern only (MN-REQ-07.1 / 07.5): session
      open/current/save/load, session list, session close, pin_map, mutate/Commit,
      pin-map export. Path-B import (import-slice) is removed in 1.0
      (#375); ingest sysml and snap model are removed in 1.0 (#377):
      MemNet keeps no SysML reader. MUST NOT nest
      leftover_read_get, leftover_NEW_mint,
      leftover_AssignedIdMap, leftover_by_id, leftover_MERGE_by_id,
      leftover_require_anchor, leftover_allocate_from_locator, or
      leftover id_policy as product commands. MUST NOT nest name_conflict /
      merge / absorb as product commands (CueConflict is an emit mark;
      SameThingAbsorb is a Commit rule). TierA / Layer line codecs
      are RETIRED on product path (M2 done). As-is: memnet.cli
      (+ serve_client). Command flow: every argv (in-process run_argv, as MCP uses it,
      serve request, serve_client fallback) runs on one click command
      built once per process (cli_command / invoke_cli,
      in_process_engine.py::cli_command, in_process_engine.py::invoke_cli; serve.py, serve_client.py call invoke_cli);
      a serve usage error keeps exit 2 and SystemExit codes are kept
      (tests/test_command_cost.py::test_run_argv_builds_click_command_once,
      ::test_serve_and_mcp_build_click_command_once,
      ::test_serve_usage_error_stays_exit_2, ::test_system_exit_codes_kept).
      The in-process path (MCP, run_argv) maps a usage error the same way:
      exit 2, @ERR: usage|..., never internal. A missing, empty, blank or
      non-string (JSON null) argv word, such as a session or node id, is a
      usage error on every path; an unknown well-formed id stays
      session_not_found (issue #366; tests/test_bad_id_usage_error.py).
      The same holds for the option value of session copy --from (issue #374).
      Removed in 1.0 (#375; unused in the 2026-12-16 usage audit; MemNet is
      a data service engine with no product or memory-policy logic):
      ingest codebase / pcba / skills, query path / context / neighbors
      (query walk and query follow stay), delete (mutate MATCH ...
      DETACH DELETE covers it) and session resume (session current
      re-reads a session).
      Python rewrite out of scope.
    */
    port apiOut : InProcessOutPort;
    port cmdOut : ServeCommandOutPort;
    port gqlIn : GqlWireInPort;
    port gqlOut : GqlWireOutPort;
    port sessionOut : SessionIdOutPort;
    port errOut : ErrorSignalOutPort;
    part sessionOpen : CmdSessionOpen;
    part sessionCurrent : CmdSessionCurrent;
    part sessionSave : CmdSessionSave;
    part sessionLoad : CmdSessionLoad;
    part sessionCopy : CmdSessionCopy;
    part sessionList : CmdSessionList;
    part sessionClose : CmdSessionClose;
    part pinMap : CmdPinMap;
    part mutate : CmdMutate;
    part exportPinMap : CmdPinMapExport;
    part adminUsageReport : CmdAdminUsageReport;
    part upgradePrepare : CmdAdminUpgradePrepare;
    part checkpoint : CmdAdminCheckpoint;
    part checkpointVerify : CmdAdminCheckpointVerify;
    attribute leftoverReadGetNested : Boolean = false;
    attribute leftoverUpdateNested : Boolean = false;
    attribute leftoverFindNested : Boolean = false;
    attribute leftoverGqlReadNested : Boolean = false;
    attribute leftoverTypedWalkNested : Boolean = false;
    attribute leftoverIngestCodebaseNested : Boolean = false;
    attribute leftoverIngestPcbaNested : Boolean = false;
    attribute leftoverIngestSkillsNested : Boolean = false;
    attribute leftoverIngestSysmlNested : Boolean = false;
    attribute leftoverSnapModelNested : Boolean = false;
    attribute leftoverQueryPathNested : Boolean = false;
    attribute leftoverQueryContextNested : Boolean = false;
    attribute leftoverQueryNeighborsNested : Boolean = false;
    attribute leftoverDeleteNested : Boolean = false;
    attribute leftoverSessionResumeNested : Boolean = false;
    attribute leftoverImportSliceNested : Boolean = false;
    attribute leftoverReserveNested : Boolean = false;
    attribute leftoverHousekeepPolicyNested : Boolean = false;
    attribute leftoverNewNested : Boolean = false;
    attribute leftoverAssignedIdMapNested : Boolean = false;
    attribute leftoverByIdNested : Boolean = false;
    attribute leftoverMergeByIdNested : Boolean = false;
    attribute leftoverRequireAnchorNested : Boolean = false;
    attribute leftoverAllocateFromLocatorNested : Boolean = false;
    attribute leftoverIdPolicyCommandNested : Boolean = false;
    attribute leftoverNameConflictCommandNested : Boolean = false;
    attribute leftoverMergeCommandNested : Boolean = false;
    attribute leftoverAbsorbCommandNested : Boolean = false;
    attribute leftoverElementIdOnWire : Boolean = false;
    attribute leftoverEmptySeedSkipCommandNested : Boolean = false;
    attribute emptyCueIsOutline : Boolean = true;
    attribute noRequiredIdTools : Boolean = true;
    attribute adminUsageOnAgentMcp : Boolean = false;
    attribute upgradePrepareOnAgentMcp : Boolean = false;
    attribute checkpointOnAgentMcp : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_2_SessionLifecycleOps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_11_AdminServeUsageReport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_14_SafeServeUpgrade;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_15_ServeCheckpoint;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_6_OptionalKeepSessionId;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_10_SessionLifecycleAclWho;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_1_GenericToolSurface;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_1_LlmFriendlyStdio;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_3_NoHostilePositionalDump;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_4_BoundaryFriendlyIfInternalDiffers;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_5_IoActorIsLlm;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_6_FollowPromptRules;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_7_WriteApproxDisplay;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_3_ParseFaithfulInspect;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_3_MinimiseTokenRoundTrips;
  }

  part def ServeBridge {
    doc /*
      Optional TCP client to TcpServeBridge (Multitask shared store).
    */
    port cmdOut : ServeCommandOutPort;
    port envelopeIn : JsonEnvelopeInPort;
    port sessionOut : SessionIdOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_2_SharedStoreTransport;
  }

  part def McpFacade {
    doc /*
      Generic FastMCP tools. TARGET commands are cue/pattern only
      (MN-REQ-07.1 / 07.5): session_open / current / save / load,
      session_list, session_close, pin_map, mutate/Commit, pin-map
      export. Path-B import (import_slice) is removed in 1.0 (#375);
      ingest_sysml and snap_model are removed in 1.0 (#377). MUST NOT nest
      leftover_read_get, leftover_NEW_mint, leftover_AssignedIdMap,
      leftover_by_id, leftover_MERGE_by_id, leftover_require_anchor,
      leftover_allocate_from_locator, or leftover id_policy as product
      commands. MUST NOT nest name_conflict / merge / absorb as product
      commands (CueConflict is an emit mark; SameThingAbsorb is a Commit
      rule). Agent memory payloads: GQL mutate + shaped pin_map.
      Structured JSON envelopes. No domain-product tools. LLM agents
      connect here to MemNet, never to a store. Python rewrite
      out of scope. Streamable-http is stateless (MN-REQ-06.19).
      Removed in 1.0 (#375; unused in the 2026-12-16 usage audit): the
      ingest_codebase, ingest_pcba and ingest_skills tools.
      Removed in 1.0 (#377): ingest_sysml and snap_model. A SysML tool
      maps its model to nodes and edges itself and writes with mutate.
    */
    port apiOut : InProcessOutPort;
    port hostOut : JsonEnvelopeOutPort;
    port fromHost : GqlWireInPort;
    port errOut : ErrorSignalOutPort;
    part sessionOpen : CmdSessionOpen;
    part sessionCurrent : CmdSessionCurrent;
    part sessionSave : CmdSessionSave;
    part sessionLoad : CmdSessionLoad;
    part sessionCopy : CmdSessionCopy;
    part sessionList : CmdSessionList;
    part sessionClose : CmdSessionClose;
    part pinMap : CmdPinMap;
    part mutate : CmdMutate;
    part exportPinMap : CmdPinMapExport;
    attribute leftoverReadGetNested : Boolean = false;
    attribute leftoverUpdateNested : Boolean = false;
    attribute leftoverFindNested : Boolean = false;
    attribute leftoverGqlReadNested : Boolean = false;
    attribute leftoverTypedWalkNested : Boolean = false;
    attribute leftoverIngestCodebaseNested : Boolean = false;
    attribute leftoverIngestPcbaNested : Boolean = false;
    attribute leftoverIngestSkillsNested : Boolean = false;
    attribute leftoverIngestSysmlNested : Boolean = false;
    attribute leftoverSnapModelNested : Boolean = false;
    attribute leftoverQueryPathNested : Boolean = false;
    attribute leftoverQueryContextNested : Boolean = false;
    attribute leftoverQueryNeighborsNested : Boolean = false;
    attribute leftoverDeleteNested : Boolean = false;
    attribute leftoverSessionResumeNested : Boolean = false;
    attribute leftoverImportSliceNested : Boolean = false;
    attribute leftoverReserveNested : Boolean = false;
    attribute leftoverHousekeepPolicyNested : Boolean = false;
    attribute leftoverNewNested : Boolean = false;
    attribute leftoverAssignedIdMapNested : Boolean = false;
    attribute leftoverByIdNested : Boolean = false;
    attribute leftoverMergeByIdNested : Boolean = false;
    attribute leftoverRequireAnchorNested : Boolean = false;
    attribute leftoverAllocateFromLocatorNested : Boolean = false;
    attribute leftoverIdPolicyCommandNested : Boolean = false;
    attribute leftoverNameConflictCommandNested : Boolean = false;
    attribute leftoverMergeCommandNested : Boolean = false;
    attribute leftoverAbsorbCommandNested : Boolean = false;
    attribute leftoverElementIdOnWire : Boolean = false;
    attribute leftoverEmptySeedSkipCommandNested : Boolean = false;
    attribute emptyCueIsOutline : Boolean = true;
    attribute noRequiredIdTools : Boolean = true;
    attribute adminUsageToolNested : Boolean = false;
    attribute productLabelOnSessionOpen : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_6_OptionalKeepSessionId;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_10_SessionLifecycleAclWho;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_1_InProcessPrimary;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_1_GenericToolSurface;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_2_StructuredToolEnvelope;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_3_NoDomainProductTools;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_2_LlmFriendlyMcp;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_3_NoHostilePositionalDump;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_5_IoActorIsLlm;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_6_FollowPromptRules;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_7_WriteApproxDisplay;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_8_TemplateCopyableShapes;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_5_GrammarExpressesNodeAndEdge;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_3_ParseFaithfulInspect;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_5_GrammarMustBeLlmLearnable;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
  }

  part def MemNetCoreLibrary {
    doc /*
      Target core composite allocated to parts/common/memnet.
      Nest: TransportBoundary (InProcessEngine owns AgentMemory) + CliFacade.
      AgentMemory lives under transport.inProcess.memory — one instance.
      Legal on a device host as a MemNet service without nesting a
      product MCP (MN-REQ-06.6). Tip memnet-mcp on the device for
      engine ops is allowed and remains tip≠face. The fleet MemNet
      MCP (tip/ops) sits on the droplet; product invent face is
      sysmledge (cousin; mustNotInventUploadBind).
    */
    part transport : TransportBoundary;
    part cli : CliFacade;
    attribute deviceHostLegal : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_6_DeviceServicesOneDropletMcp;
  }

  part def MemNetMcpServer {
    doc /*
      parts/memnet-mcp — generic MemNet tools only. This is the MemNet
      tip/ops MCP (CompanyMemory / engine tool face). NOT the product invent face
      (tip≠face; tipIsFace=false). Product LLM face is
      cousin SysMLEdge (`sysmledge`; mustNotInventUploadBind).
      Ops fleet: at most one fleet MemNet MCP, on the droplet host
      (MN-REQ-06.6; mcpCount=1). Device hosts SHALL NOT nest a second
      product MCP / SysMLEdge-as-product; a Pi MAY run tip memnet-mcp
      for engine ops (still tip≠face; not sold as product).
    */
    part tools : McpFacade;
    part bridge : ServeBridge;
    port fromHost : GqlWireInPort;
    attribute fleetSingleton : Boolean = true;
    attribute defaultHostKind : String = "droplet";
    attribute tipIsFace : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_6_DeviceServicesOneDropletMcp;
  }

  // =====================================================================
  // MN-REQ-11 Path-B PinMapIngest (selective external artefact → pins)
  // Removed in 1.0. Codebase, PcbaAto and SkillsRules went in #375
  // (unused in the 2026-12-16 usage audit); Sysml (#31) and CatalogSnap
  // went in #377: MemNet keeps no SysML reader. A SysML tool maps its
  // model to nodes and edges itself and writes them with mutate.
  // PinMapIngestBase is kept as the record. Module memnet.pin_map_ingest
  // and memnet.catalog_snap were deleted (#377).
  // PinMapExport (0.19 / #66) is the cue pin_map GQL write-out and stays.
  // Distinct from SnapshotStore + live PinMapShapedRead. MUST NOT invent
  // N-server federation.
  // =====================================================================

  part def PinMapIngestBase {
    doc /*
      Removed in 1.0 (#377); record only, not implemented. Was: shared
      Path-B ingest interface: project a bounded NODE|EDGE pin map from
      an external artefact using locator properties (path=, qname=, …). TARGET: Commit create of GraphElement; CREATE () legal; no
      required id; locators are properties, not a mint law or store key.
      Leftover 0.9: leftover_allocate_from_locator / leftover_by_id
      (leftoverLocatorMint) and leftover_ingestIsIdRule. leftover_NEW_mint
      is leftover sugar, not TARGET. Wire = GQL family. Commit via
      MutateGate. Module memnet.pin_map_ingest was deleted (#377).
      A pin is a node: defaultMaxNodes is the pin budget (one number).
      defaultMaxEdges is the only other ingest cap. Over either default
      SHALL hard-refuse ingest_budget. SHALL NOT silent-clip. SHALL NOT
      invent a third pin-vs-node budget.
    */
    attribute domainVariant : String;
    attribute implemented : Boolean = false;
    attribute roadmapOnly : Boolean = true;
    attribute rejectsClientNew : Boolean = true;
    attribute wireDialect : String = "gql";
    attribute defaultMaxNodes : Integer = 2000;
    attribute defaultMaxEdges : Integer = 2000;
    attribute leftoverAllocateFromLocatorProductCommand : Boolean = false;
    attribute leftoverIngestIsIdRuleProductCommand : Boolean = false;
    attribute leftoverLocatorMint : Boolean = true;
    attribute leftoverIssue : String = "locator-as-PK";
    attribute leftoverAllocateIsProductCommand : Boolean = false;
    attribute matchByLabelsAndProps : Boolean = true;
    attribute locatorsAreProperties : Boolean = true;
    port pinOut : PinMapOutPort;
    port recordsOut : GraphRecordOutPort;
  }

  part def PinMapExport {
    doc /*
      0.19 product command. Write out a cue pin_map (or empty-q outline) as
      shaped GQL. Ingest ≠ export. Distinct from SnapshotStore (MN-REQ-11.4)
      and from the removed ImportAbsorb / WorkingMemorySliceExport (#375;
      MUST NOT treat export as Absorb). Chat dump is not export. Hard bounds stay. CueConflict if
      |Q|>1. Hidden handle off the wire. leftover ids are not law.
      Re-ingest / MERGE-by-id identity merge is later (roundTripClaimed=
      false). SysML v2 text export and round-trip (MN-REQ-11.1–11.3, 11.5)
      are allocated to SysMLEdge, not MemNet (#66; sysmlFileGeneration=
      false).
      Module: memnet.pin_map_export. CLI: memnet export pin-map.
      MCP: export_pin_map.
      --out PATH creates missing parent directories; a PATH that cannot be
      written (a directory, a parent that cannot be made) is export_io
      (issue #371; tests/test_pin_map_export.py).
    */
    attribute implemented : Boolean = true;
    attribute productCommand : Boolean = true;
    attribute emptyCueIsOutline : Boolean = true;
    attribute dumpsWholeS : Boolean = false;
    attribute absorb : Boolean = false;
    attribute leftoverIdsAsLaw : Boolean = false;
    attribute mergeByIdOnExport : Boolean = false;
    attribute ragQuery : Boolean = false;
    attribute roundTripClaimed : Boolean = false;
    attribute sysmlFileGeneration : Boolean = false;
    attribute hiddenHandleOnWire : Boolean = false;
    attribute elementIdOnWire : Boolean = false;
    attribute wireDialect : String = "gql";
    port gqlOut : GqlWireOutPort;
    part cueConflict : CueConflict;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_13_MapOfPins;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_4_DistinctFromSessionSnapshot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;
  }

  part def PinMapRoadmap {
    doc /*
      0.19 PinMapExport plus the PinMapIngestBase record. No ingest domain
      ships: Codebase, PcbaAto and SkillsRules were removed in 1.0 (#375);
      Sysml and the 0.15 CatalogSnap were removed in 1.0 (#377), so MemNet
      keeps no SysML reader. A SysML tool maps its model to nodes and edges
      itself and writes them with mutate. Not N-server federation. Export
      is cue pin_map GQL write-out (#66); MUST NOT treat ingest as export.
      As-is module: memnet.pin_map_export.
    */
    attribute roadmapOnly : Boolean = false;
    attribute leftoverCodebasePcbaSkillsDomains : Boolean = false;
    attribute leftoverSysmlDomain : Boolean = false;
    attribute leftoverCatalogSnap : Boolean = false;
    part 'interface' : PinMapIngestBase;
    part export : PinMapExport;
  }

  // =====================================================================
  // Multitask Mode (MN-REQ-12) — nested until clear
  // Path B product verb was import (SessionImport*). No SessionMerge* types.
  // micro merge=true = in-session re-id only — not this nest.
  // Removed in 1.0 (#375): import-slice (CLI import-slice, MCP import_slice),
  // its engine memnet.import_absorb and the CheapLlmImportGuard adapter.
  // Unused in the 2026-12-16 usage audit; MemNet is a data service engine
  // with no product or memory-policy logic. The Path B part defs below
  // (WorkingMemorySliceExport .. SessionImportReceive) are kept as the
  // record of the removed surface; none is implemented. Callers move a
  // neighbourhood with export pin-map and mutate (or session save/load).
  // =====================================================================

  // --- Path B export (member side; engine hard + LLM MAY choose anchors) ---

  part def WorkingMemorySliceExport {
    doc /*
      Removed in 1.0 (#375); record only, not implemented. Was: engine
      SHALL export a bounded WorkingMemorySlice from a member session
      (export_working_memory_slice). In: anchors[+], depth, view, caps.
      Out: WorkingMemorySlice (nodes then edges). SHALL require ≥1 anchor;
      SHALL enforce slice budget (max_rows × anchors); SHALL exclude session-local
      vocabulary rows; SHALL NOT dump the whole store. LLM MAY choose anchors /
      depth / view. Not N-server federation.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    attribute doctrineAsIs : Boolean = true;
    port sliceOut : WorkingMemorySliceOutPort;
    part requireAnchors : SliceAnchorsRequired;
    part enforceBudget : SliceBudgetGate;
    part excludeLawVocab : LawVocabExclude;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  part def SliceAnchorsRequired {
    doc /*
      Engine SHALL: WorkingMemorySlice export fails (no_anchor) when anchors
      are empty. Who: engine. In: anchor list. Out: validated anchors.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
  }

  part def SliceBudgetGate {
    doc /*
      Engine SHALL: reject slice_budget when record count exceeds
      max_rows × anchors. Caps whole-store dump. Who: engine.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  part def LawVocabExclude {
    doc /*
      Engine SHALL: session-local vocabulary rows do not import (and
      are skipped on export). Who: engine. Soft guard MUST NOT reintroduce
      session-local vocabulary as payload.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
  }

  // --- Path B ImportAbsorb (lead side; engine SHALL hard) ---

  part def DistinctSessionGate {
    doc /*
      Engine SHALL: path B absorb requires lead sessionId ≠ member
      sourceSessionId (same_session_import → use path A re-pin_map).
      Who: engine. Path A never enters ImportAbsorb.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_9_LeadOwnsSessionImport;
  }

  part def AclConsultAbsorb {
    doc /*
      Engine SHALL: consult CapsPolicy ACL on lead mutate path (who /
      mutate permission / optional SessionBind / WorkerWriteScope) before
      commit. Who: engine. Soft ImportGuard MUST NOT waive ACL.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    part caps : CapsPolicy;
  }

  part def SchemaValidateImport {
    doc /*
      Engine SHALL: schema-validate each imported record against lead
      session schema (unknown/reserved kinds fail). Who: engine.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
  }

  part def IdPolicyKeep {
    doc /*
      id_policy=keep: TARGET MERGE = labels+props / rel type+ends into
      lead SSOT (GraphElement lookup). Not a store key. leftover_MERGE_by_id
      is 0.9 leftover, not this keep, not a TARGET product command.
      Not a second copy. Not append. Not product name "merge". Distinct from
      micro merge=true re-id.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    attribute idPolicy : String = "keep";
    attribute matchByLabelsAndProps : Boolean = true;
    attribute leftoverKeyedOnStoreKey : Boolean = true;
    attribute leftoverIdPolicyIsProductCommand : Boolean = false;
    attribute leftoverMergeByIdProductCommand : Boolean = false;
  }

  part def IdPolicyReject {
    doc /*
      leftover id_policy=reject (not a TARGET product command): engine
      SHALL raise conflict and MUST NOT mutate the lead session when a
      Path-B import pattern already matches in lead (labels+props /
      type+ends). SHALL NOT teach reject as store-key id conflict.
      leftoverKeyedOnStoreKey records 0.9 honesty.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    attribute idPolicy : String = "reject";
    attribute productCommand : Boolean = false;
    attribute leftoverIdPolicyIsProductCommand : Boolean = false;
    attribute matchByLabelsAndProps : Boolean = true;
    attribute leftoverKeyedOnStoreKey : Boolean = true;
  }

  part def IdPolicyRemint {
    doc /*
      id_policy=remint leftover: leftover_NEW_mint / leftover_by_id for
      conflicts; lead old rows stay; edges retarget. TARGET: no NEW mint
      law; GraphElement is identity; NicknameIdProperty only.
      leftoverInventedMint=true. Not TARGET store-key law.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    attribute idPolicy : String = "remint";
    attribute leftoverInventedMint : Boolean = true;
    attribute leftoverIssue : String = "NEW-by_id";
    attribute productCommand : Boolean = false;
    attribute leftoverIdPolicyIsProductCommand : Boolean = false;
    part allocator : IdAllocator;
  }

  part def IdPolicyApply {
    doc /*
      Engine SHALL apply owner-gated id_policy from SessionImportRequest:
      keep | reject | remint (aliases merge/upsert → keep only at normalise).
      Who: engine. LLM MAY propose keep vs remint via ImportGuard soft
      judgment; engine still applies the chosen policy hard.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    part keep : IdPolicyKeep;
    part reject : IdPolicyReject;
    part remint : IdPolicyRemint;
    attribute leftoverKeyedOnStoreKey : Boolean = true;
    attribute leftoverIdPolicyIsProductCommand : Boolean = false;
    attribute matchByLabelsAndProps : Boolean = true;
  }

  part def NodesThenEdgesCommit {
    doc /*
      Engine SHALL commit imported nodes then edges into lead GraphStore
      under the active id policy. Who: engine. Out: lead SSOT updated.
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
  }

  part def GuardDecisionAtomRecord {
    doc /*
      Engine MAY record ImportGuardDecision as a structured atom (IGD/SYS)
      in the lead session when a soft decision exists. MUST NOT treat guard
      chat as SSOT. Who: engine (optional write).
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    attribute optional : Boolean = true;
  }

  part def ImportAbsorb {
    doc /*
      Removed in 1.0 (#375); record only, not implemented. Was: engine
      SHALL hard-gate absorb of an allowed/trimmed WorkingMemorySlice
      into the lead/mission session (absorb_working_memory_slice /
      import_slice). Composition of DistinctSessionGate, SliceBudget (on
      export), LawVocabExclude, AclConsultAbsorb, SchemaValidateImport,
      IdPolicyApply (keep|reject|remint), NodesThenEdgesCommit, optional
      GuardDecisionAtomRecord. Path-B Commit create of elements
      (keep|reject|remint) — not a third operator beside Recall/Commit.
      keep = MERGE per-write lookup (labels+props / type+ends), not a
      store key; leftover_MERGE_by_id is leftover. remint is leftover
      leftover_NEW_mint / leftover_by_id.
      leftover id_policy keep|reject|remint keyed on store-key is NOT a
      TARGET product command (MN-REQ-07.5). TARGET Path-B import is
      pattern match (labels+properties).
      Product verb = import. Path A never enters.
      Distinct from SameThingAbsorb: this nest SHALL NOT entity-resolve
      two live mission-session nodes that share a name.
      When ImportGuard skipped/disabled, absorb after SessionImportRequest
      + slice alone. Module memnet.import_absorb was deleted (#375).
    */
    attribute gateKind : String = "hard";
    attribute 'actor' : String = "engine";
    attribute doctrineAsIs : Boolean = false;
    attribute implemented : Boolean = false;
    attribute leftoverIdPolicyIsProductCommand : Boolean = false;
    attribute matchByLabelsAndProps : Boolean = true;
    port sliceIn : WorkingMemorySliceInPort;
    port decisionIn : ImportGuardDecisionInPort;
    port importReqIn : SessionImportRequestInPort;

    part distinctSession : DistinctSessionGate;
    part excludeLawVocab : LawVocabExclude;
    part acl : AclConsultAbsorb;
    part schema : SchemaValidateImport;
    part idPolicy : IdPolicyApply;
    part nodesThenEdges : NodesThenEdgesCommit;
    part decisionAtom : GuardDecisionAtomRecord;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_9_LeadOwnsSessionImport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  // --- Path B ImportGuard nest (OPTIONAL soft; PinMapIngest-style split) ---
  // Removed in 1.0 (#375): ImportGuardHook (was #49) and CheapLlmImportGuard
  // (was #63 / 12.11; MEMNET_IMPORT_GUARD_API_KEY) are gone. Record only.

  part def SoftScopeFitReview {
    doc /*
      LLM MAY soft-check: does the slice fit assigned WorkerWriteScope /
      mission anchors? Outcome feeds ImportGuardDecision. MUST NOT replace
      engine ACL / write-scope hard reject.
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm_or_host";
  }

  part def SoftJunkTrim {
    doc /*
      LLM MAY soft-trim junk / off-mission / settle noise. Trim is
      subtractive only (keep_ids); MUST NOT invent new rows. Engine then
      drops edges whose endpoints were trimmed.
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm_or_host";
    attribute trimMode : String = "subtractive";
  }

  part def SoftInventedIdReview {
    doc /*
      LLM MAY soft-check invented ids vs copy-from-member-pin_map. Reject
      soft when ids look fabricated. Engine hard gates still apply after.
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm_or_host";
  }

  part def SoftSizeNoiseReview {
    doc /*
      LLM MAY soft-flag oversized / settle-noise slices before absorb.
      Engine SliceBudgetGate remains the hard budget.
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm_or_host";
  }

  part def SoftIdPolicyAdvice {
    doc /*
      LLM MAY advise keep vs remint judgment (soft only). Engine IdPolicyApply
      still executes the owner-gated id_policy hard. MUST NOT rename product
      import to SessionMerge.
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm_or_host";
  }

  part def SoftDecisionEmit {
    doc /*
      Emit ImportGuardDecision on parent ImportGuard.decisionOut: outcome
      allow|trim|reject + short reason (+ keep_ids when trim). Structured
      atoms only — never chat SSOT. allow/trim → ImportAbsorb; reject → no
      lead mutate. Used when a guard ran (host hook or cheap-LLM adapter).
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm_or_host";
  }

  part def GuardPassthrough {
    doc /*
      When ImportGuardHook is skipped/disabled (host enable_guard=false,
      --no-guard, or no set_import_guard function): identity passthrough of
      WorkingMemorySlice to ImportAbsorb; no ImportGuardDecision. Skipping
      the guard is valid. Path A never uses this nest.
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "host";
    attribute skipped : Boolean = true;
  }

  part def ImportGuardHook {
    doc /*
      Removed in 1.0 (#375); record only, not implemented. Was: host
      plug-in for Path B soft ImportGuard, shipped in 0.4.4 / #49.
      Surfaces: set_import_guard / --no-guard / enable_guard. GuardPassthrough
      when no function or skipped (skipping is valid). When a guard ran,
      ImportGuardDecision allow|trim|reject atoms only. MUST NOT replace
      ImportAbsorb hard gates. Path A never enters. Hook shipped ≠ cheap LLM
      adapter shipped (see CheapLlmImportGuard / issue #63).
      Module memnet.import_absorb was deleted (#375).
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "host";
    attribute implemented : Boolean = false;
    attribute optionalSoftPolicy : Boolean = true;
    attribute doctrineAsIs : Boolean = false;
    part passthrough : GuardPassthrough;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  part def CheapLlmImportGuard {
    doc /*
      Removed in 1.0 (#375); record only, not implemented. Was: the
      OPTIONAL default cheap-LLM ImportGuard adapter inside memnet-llm
      (MN-REQ-12.11; GitHub issue #63); memnet.cheap_llm_import_guard and
      the MEMNET_IMPORT_GUARD_* settings are gone. Off unless env set
      (MEMNET_IMPORT_GUARD_API_KEY required; optional
      MEMNET_IMPORT_GUARD_BASE_URL / MEMNET_IMPORT_GUARD_MODEL —
      OpenAI-compatible HTTP; default gpt-4.1-mini). Does not vendor a
      model. Returns only ImportGuardDecision; guard chat is not SSOT.
      Host MAY skip via ImportGuardHook / GuardPassthrough / --no-guard.
      Transport/parse failure soft-skips (passthrough + @WRN). LLM MAY
      soft-review; engine MUST still hard-gate ImportAbsorb.
      implemented=false since 1.0 (#375). costTier = cost/latency
      class only (no vendor model id).
      armedLookOut = env-presence armed flag for MemNetUsageDashboard
      (display only; MUST NOT carry MEMNET_IMPORT_GUARD_API_KEY).
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm";
    attribute costTier : String = "cheap";
    attribute implemented : Boolean = false;
    attribute optionalSoftPolicy : Boolean = true;
    attribute offUnlessEnvSet : Boolean = true;
    attribute vendorsModel : Boolean = false;
    attribute doctrineAsIs : Boolean = false;
    attribute leftoverIssue : String = "#63";
    port armedLookOut : ImportGuardArmedLookOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_11_CheapLlmImportGuardSoft;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  part def ImportGuard {
    doc /*
      Removed in 1.0 (#375); record only, not implemented. Was: the
      OPTIONAL soft-policy nest under SessionImportReceive path B before
      ImportAbsorb — PinMapIngest-style parent (hook vs cheap LLM must not
      be misread as one flag). Children: ImportGuardHook (was #49) and
      CheapLlmImportGuard (was #63 / MN-REQ-12.11); both implemented=false.
      Soft* leaves = shared soft vocabulary (LLM MAY / host MAY).
      GuardPassthrough lives under the hook. Happy path A = shared session
      re-pin_map without this nest. MUST NOT replace engine hard gates
      (schema, ACL, slice budget, id_policy, session-local vocabulary exclude). Parent has no
      implemented flag; it lives on children only.
    */
    attribute gateKind : String = "soft";
    attribute 'actor' : String = "llm_or_host";
    attribute optionalSoftPolicy : Boolean = true;
    attribute doctrineAsIs : Boolean = false;
    attribute costTier : String = "cheap";
    port sliceIn : WorkingMemorySliceInPort;
    port sliceOut : WorkingMemorySliceOutPort;
    port decisionOut : ImportGuardDecisionOutPort;

    part hook : ImportGuardHook;
    part cheapLlm : CheapLlmImportGuard;

    part scopeFit : SoftScopeFitReview;
    part junkTrim : SoftJunkTrim;
    part inventedIds : SoftInventedIdReview;
    part sizeNoise : SoftSizeNoiseReview;
    part idAdvice : SoftIdPolicyAdvice;
    part 'decide' : SoftDecisionEmit;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  part def SessionImportReceive {
    doc /*
      Removed in 1.0 (#375); record only, not implemented. Was: Path B
      only: lead imports a member's WorkingMemorySlice into the
      mission session. Spine: optional ImportGuard nest (ImportGuardHook;
      CheapLlmImportGuard #63) → ImportAbsorb (engine
      SHALL hard) → lead may settle TSK_*. Path A (shared mission sessionId
      → pin_map only) never enters this nest — no ImportGuard, no
      ImportAbsorb. Single entry ports (no dual proxy): guard.sliceIn
      (member slice), absorb.importReqIn (lead request); guard → absorb for
      trimmed slice + decision. Hosts behaviour SessionImportReceive states.
      Disambiguation (once): product verb = import (SessionImport*); micro
      merge=true ≠ this; keep = MERGE per-write lookup (labels+props /
      type+ends) inside IdPolicyKeep; leftover 0.9 may still key by_id.
      MN-REQ-12.11 is satisfied by CheapLlmImportGuard (not the hook /
      not this parent alone).
    */
    part guard : ImportGuard;
    part absorb : ImportAbsorb;

    connection guardSliceToAbsorb : WorkingMemorySliceFlow {
      end port source ::> guard.sliceOut;
      end port sink ::> absorb.sliceIn;
    }
    connection guardDecisionToAbsorb : ImportGuardDecisionFlow {
      end port source ::> guard.decisionOut;
      end port sink ::> absorb.decisionIn;
    }

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_9_LeadOwnsSessionImport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  }

  part def SessionHandoffEmit {
    doc /*
      Lead / module-A stage: emit SessionHandoff (SessionCapability sessionId
      + CallerId; optional missionId / lease / anchors / WorkerWriteScope).
      Hosts SessionHandoffById. Consults the shipped CapsPolicy ACL (who /
      optional SessionBind) before emit; sessionId MUST NOT dump in chat,
      queue, MissionDock, or HTTP body (EvDumpGraphInChat forbidden).
      As-is NOW: the CapsPolicy ACL cut is shipped for the downstream
      pin_map/mutate and WorkerWriteScope hard-reject gates when session ACL
      is enabled. Neighbourhood reserves are removed in 1.0 (#375).
      engineAclShipped=true.
    */
    attribute doctrineAsIs : Boolean = true;
    port handoffOut : SessionHandoffOutPort;
    part caps : CapsPolicy;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_7_SessionAsSsotHandle;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_8_NoGraphDumpHandoff;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_1_SharedSessionMissionSsot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
  }

  part def AsyncTaskDispatch {
    doc /*
      Lead stage: spawn N background MultitaskWorker members via
      EvDelegateWorker after WorkerWriteScope assignment; then MUST
      EvEndCoordinatorTurn (no same-turn poll/await). Asynchronous
      parallel only when scopes are disjoint anchors OR separate session
      ids (MN-REQ-12.5 / 12.12). Overlapping shared-session scopes →
      serial / single writer (MUST NOT dual-write).
      As-is NOW: CapsPolicy.aclWorkerWriteScopeHardReject is shipped and
      hard-rejects out-of-scope mutate when session ACL is enabled.
      Overlap coordination stays host-controlled; neighbourhood reserves
      (RSV) are removed in 1.0 (#375).
      EvWorkerReturn is host-driven async completion on a later turn.
    */
    attribute doctrineAsIs : Boolean = true;
    attribute allowsParallelWhenDisjointOrSeparate : Boolean = true;
    port handoffIn : SessionHandoffInPort;
    port handoffOut : SessionHandoffOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_5_PreferOneWorkerOrDisjoint;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_6_ParentEndTurnNoPoll;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_12_HostDrivenAsyncParallel;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
  }

  part def MultitaskCoordinator {
    doc /*
      Team lead. Nest: SessionHandoffEmit → AsyncTaskDispatch → (workers
      run async) → next turn pin_map. Path A shared sessionId: pin_map only
      (SessionImportReceive skipped). Path B import (SessionImportReceive:
      ImportGuard nest + ImportAbsorb) is removed in 1.0 (#375); the
      importReceive usage is kept as the record and is not implemented.
      Owns parent TSK_* / USR_* settle.
    */
    attribute doctrineAsIs : Boolean = true;
    port sessionOut : SessionIdOutPort;
    port handoffOut : SessionHandoffOutPort;
    port importReqOut : SessionImportRequestOutPort;
    port gqlOut : GqlWireOutPort;
    port pinIn : PinMapInPort;
    part handoffEmit : SessionHandoffEmit;
    part dispatch : AsyncTaskDispatch;
    part importReceive : SessionImportReceive;

    connection emitToDispatch : SessionHandoffFlow {
      end port source ::> handoffEmit.handoffOut;
      end port sink ::> dispatch.handoffIn;
    }
    // Lead handoffOut is the mission-facing SessionHandoff emit (same
    // doctrine as handoffEmit / dispatch); OperatingModel wires it to
    // WorkerPool.handoffIn.
    connection leadImportReqToAbsorb : SessionImportRequestFlow {
      end port source ::> importReqOut;
      end port sink ::> importReceive.absorb.importReqIn;
    }

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_1_SharedSessionMissionSsot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_3_ParentOwnsTaskLifecycle;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_5_PreferOneWorkerOrDisjoint;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_6_ParentEndTurnNoPoll;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_8_AppliesToRelevantTasks;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_9_LeadOwnsSessionImport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_12_HostDrivenAsyncParallel;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_7_SessionAsSsotHandle;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_8_NoGraphDumpHandoff;
  }

  part def MultitaskWorker {
    doc /*
      Team member. Accepts SessionHandoff; hosts WorkerScopedTurn
      (pin_map first → mutate under WorkerWriteScope). Path B slice export
      (nested WorkingMemorySliceExport for lead ImportAbsorb) is removed in
      1.0 (#375); wmExport is kept as the record. MUST NOT settle parent TSK_* unless delegated; chat
      is not SSOT. CapsPolicy ACL: out-of-scope mutate hard-rejects when
      session ACL is enabled. NeighbourhoodReserve is removed in 1.0
      (#375). Path-B ingest is removed in 1.0 (#375, #377).
      Full private/shared/open + session_token modes not claimed.
    */
    attribute doctrineAsIs : Boolean = true;
    port sessionIn : SessionIdInPort;
    port handoffIn : SessionHandoffInPort;
    port sliceOut : WorkingMemorySliceOutPort;
    port pinIn : PinMapInPort;
    port gqlOut : GqlWireOutPort;
    // Behavioural host marker for WorkerScopedTurn (see behaviour.sysml).
    attribute hostsWorkerScopedTurn : Boolean = true;
    part wmExport : WorkingMemorySliceExport;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_1_SharedSessionMissionSsot;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_4_WorkerPinMapAndScopedWrite;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_8_AppliesToRelevantTasks;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_12_HostDrivenAsyncParallel;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_7_SessionAsSsotHandle;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_8_NoGraphDumpHandoff;
  }

  part def WorkerPool {
    doc /*
      Logical pool of MultitaskWorker[1..*] under MultitaskOperatingModel.
      Members run asynchronously in parallel when WorkerWriteScope anchors
      are disjoint OR each has a separate session id; otherwise serial /
      single writer (MN-REQ-12.5 / 12.12). Fan-in WorkingMemorySlice for
      path B lead import was removed with import-slice (#375).
      CapsPolicy WorkerWriteScope hard reject is shipped when session ACL is
      enabled. Path-B SysML ingest is removed in 1.0 (#377).
      NeighbourhoodReserve (RSV, MN-REQ-12.13) is removed in 1.0 (#375):
      overlap coordination stays with the host (doctrineAsIs).
    */
    attribute doctrineAsIs : Boolean = true;
    port handoffIn : SessionHandoffInPort;
    port sliceOut : WorkingMemorySliceOutPort;
    part members : MultitaskWorker[1..*];

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_5_PreferOneWorkerOrDisjoint;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_12_HostDrivenAsyncParallel;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
  }

  part def MultitaskSharedStoreBinding {
    doc /*
      Multitask MUST bind to one shared store (TCP / streamable-http).
    */
    attribute doctrineAsIs : Boolean = true;
    attribute prefersTcpOrHttp : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_2_SharedStoreTransport;
  }

  part def MultitaskOperatingModel {
    doc /*
      Nested Multitask spine (MN-REQ-12) — asynchronous parallel doctrine:
        coordinator (lead)
          ├── handoffEmit     // SessionHandoff by id
          ├── dispatch        // spawn N; EvEndCoordinatorTurn
          └── importReceive   // removed in 1.0 (#375); record only
                ├── guard
                └── absorb
        workerPool
          └── members[1..*]   // MultitaskWorker; WorkerScopedTurn each
        sharedStore
      Story: SessionHandoffById → AsyncTaskDispatch (end turn) → workers
      async → host EvWorkerReturn → lead pin_map (ImportReceive removed, #375).
      Parallel only if disjoint scopes or separate sessions.
    */
    part coordinator : MultitaskCoordinator;
    part workerPool : WorkerPool;
    part sharedStore : MultitaskSharedStoreBinding;

    connection sessionHandoff : SessionHandoffFlow {
      end port source ::> coordinator.handoffOut;
      end port sink ::> workerPool.handoffIn;
    }
    connection memberSliceToLeadImport : WorkingMemorySliceFlow {
      end port source ::> workerPool.sliceOut;
      end port sink ::> coordinator.importReceive.guard.sliceIn;
    }
  }

  // =====================================================================
  // System composite
  // =====================================================================

  part def MemNetSystem {
    doc /*
      SharedLlmMemory product. Nest: AgentMemory (via core; RecallCommit
      two-operator cut) + Transport + MCP (LLM ↔ MemNet) +
      PinMapRoadmap (PinMapExport 0.19; ingest and CatalogSnap removed) +
      MultitaskOperatingModel (Coordinator → HandoffEmit /
      AsyncTaskDispatch / SessionImportReceive; WorkerPool).
      leftover_* / TierACodec / LegacyPipeImport (live, deprecated, kept) live on MemNetArchive
      (models/archive.sysml; off ProjectMemNet load). MUST NOT nest
      here.
      EvidenceCentre / CousinPointingContrast /
      MemNetUsageDashboard / MemNetOpsFleet MUST NOT nest here.
      TipMemNetAccessPortal MUST NOT nest here.
      MemNetLanMcpFront MUST NOT nest here.
      MemNetTwoMoves / SliceHandCarry MUST NOT nest here.
      Only MN-REQ-00 satisfied here.
      usageDashboardInsideSystem=false (ops look is outside; not MCP face).
      opsFleetInsideSystem=false (device services + one droplet MemNet
      MCP tip/ops is outside; product face is sysmledge).
      tipAccessPortalInsideSystem=false (keyed tip access is outside;
      tip≠face; not a sysmledge product).
      lanMcpFrontInsideSystem=false (LAN MCP catalogue over N serves
      is outside; inventOnly #191; ClusterRoute, not SliceHandCarry).
      twoMovesInsideSystem=false (ClusterRoute vs SliceHandCarry
      contrast is outside; inventOnly).
      AdminUsageReport lives on TcpServeBridge (inside transport),
      not as a second MCP tool (adminUsageOnAgentMcp=false).
      durableCabinetShipped=false: no cabinet client or sync owner ships
      (memnet.durable removed); the file snapshot is the durable copy.
      retiredNeo4jEnvIgnored=true: no code reads MEMNET_NEO4J_* (#187).
    */
    part core : MemNetCoreLibrary;
    part mcp : MemNetMcpServer;
    part pinMaps : PinMapRoadmap;
    part multitask : MultitaskOperatingModel;
    attribute usageDashboardInsideSystem : Boolean = false;
    attribute adminUsageOnAgentMcp : Boolean = false;
    attribute opsFleetInsideSystem : Boolean = false;
    attribute tipAccessPortalInsideSystem : Boolean = false;
    attribute lanMcpFrontInsideSystem : Boolean = false;
    attribute twoMovesInsideSystem : Boolean = false;
    attribute leftoverFogNested : Boolean = false;
    attribute leftoverArchiveOffLoad : Boolean = true;
    attribute leftoverLayerDeleteThisPr : Boolean = false;
    attribute leftoverLayerMustNotNestOnProductPath : Boolean = true;
    attribute durableCabinetShipped : Boolean = false;
    attribute retiredNeo4jEnvIgnored : Boolean = true;

    connection mcpInProcess : InProcessFlow {
      end port source ::> mcp.tools.apiOut;
      end port sink ::> core.transport.inProcess.apiIn;
    }
    connection cliInProcess : InProcessFlow {
      end port source ::> core.cli.apiOut;
      end port sink ::> core.transport.inProcess.apiIn;
    }
    connection mcpTcpFallback : ServeCommandFlow {
      end port source ::> mcp.bridge.cmdOut;
      end port sink ::> core.transport.tcp.cmdIn;
    }
    connection tcpToMcp : JsonEnvelopeFlow {
      end port source ::> core.transport.tcp.envelopeOut;
      end port sink ::> mcp.bridge.envelopeIn;
    }
    connection cliTcpFallback : ServeCommandFlow {
      end port source ::> core.cli.cmdOut;
      end port sink ::> core.transport.tcp.cmdIn;
    }

    satisfy MN_REQ_00_MissionBridge;
  }

  part memNetSystem : MemNetSystem;

  // =====================================================================
  // OPS LOOK — MemNetUsageDashboard (MUST NOT instantiate under
  // MemNetSystem). Human read-only usage; manage = Memnetor + Devicor.
  // HTTP/UI parked (httpImplemented=false) until Core GO.
  // =====================================================================

  part def ServeStatusLook {
    doc /*
      Display serve_status: up / host / port plus expire-save booleans
      (save_on_expire, expire_snapshot_dir_set) and the count of
      sessions held because expire-save failed
      (expire_snapshot_failed). Path redacted. Look only.
      MN-REQ-05.5 (released in 0.19.26): sessions_evicted and
      sessions_unsaveable_held for cap evictions. Admin only: the evicted
      session's name or tag, never a real mn_ id. Caller results carry no
      eviction field. Runtime: tests/test_session_evict.py.
    */
    attribute lookOnly : Boolean = true;
    attribute saveOnExpireFlag : Boolean = true;
    attribute expireSnapshotDirSetFlag : Boolean = true;
    attribute expireSnapshotFailedCount : Boolean = true;
    attribute sessionsEvictedCounter : Boolean = true;
    attribute sessionsUnsaveableHeld : Boolean = true;
    attribute pathRedacted : Boolean = true;
  }

  part def SessionCensusLook {
    doc /*
      Display @STAT sessions|n/max and listed session ids (cheap row
      counts when available). Look only — SHALL NOT session_close.
    */
    attribute lookOnly : Boolean = true;
    attribute sessionClose : Boolean = false;
  }

  part def HousekeepLook {
    doc /*
      Display housekeep_stats caps / row counts. Look only —
      SHALL NOT prune / settle from the page.
    */
    attribute lookOnly : Boolean = true;
    attribute pruneFromPage : Boolean = false;
  }

  part def ImportGuardArmedDisplay {
    doc /*
      Removed in 1.0 (#375) with CheapLlmImportGuard: there is no guard to
      show armed. Was: display ImportGuard armed/disarmed from env presence.
      MUST NOT show or accept the API key. MUST NOT enable/disable.
    */
    attribute lookOnly : Boolean = true;
    attribute keyOnPage : Boolean = false;
    attribute writable : Boolean = false;
  }

  part def MemNetUsageDashboard {
    doc /*
      Human look surface for MemNet serve usage (MN-REQ-06.5).
      Observes TcpServeBridge / CmdSessionList / HousekeepSettle /
      MultitaskSharedStoreBinding (the CheapLlmImportGuard armed flag went
      with import-slice, #375)
      (shared registry). SHALL NOT own SessionLifecycle. SHALL NOT nest
      under MemNetSystem (not MCP/CLI face; tip is not face; not Foam
      product MCP). Manage of serve / MCP / roll / housekeep
      = Memnetor + Devicor.
      HTTP/UI parked: httpImplemented=false until Core GO.
      MUST NOT ports: session_close, mutate, import_slice (removed, #375),
      key entry, reproject.
    */
    port serveLookIn : ServeUsageLookInPort;
    port sessionLookIn : ServeUsageLookInPort;
    port housekeepLookIn : ServeUsageLookInPort;
    port armedLookIn : ImportGuardArmedLookInPort;
    port pageOut : HumanLookOutPort;
    part serveStatus : ServeStatusLook;
    part sessionCensus : SessionCensusLook;
    part housekeep : HousekeepLook;
    part importGuardArmed : ImportGuardArmedDisplay;
    attribute lookOnly : Boolean = true;
    attribute httpImplemented : Boolean = false;
    attribute agentWire : Boolean = false;
    attribute foamProductMcp : Boolean = false;
    attribute tipIsFace : Boolean = false;
    attribute localBindDefault : Boolean = true;
    attribute manageViaPage : Boolean = false;
    attribute sessionClosePort : Boolean = false;
    attribute mutatePort : Boolean = false;
    attribute importSlicePort : Boolean = false;
    attribute keyEntryPort : Boolean = false;
    attribute reprojectPort : Boolean = false;
    attribute ownsSessionLifecycle : Boolean = false;
    attribute insideMemNetSystem : Boolean = false;
    attribute manageOwners : String = "Memnetor+Devicor";
    attribute lookActor : String = "human";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_5_HumanUsageLook;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_1_StoreResourceCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_3_NoDomainProductTools;
  }

  part usageDashboard : MemNetUsageDashboard;

  connection tcpStatusToDashboard : ServeUsageLookFlow {
    doc /* serve_status observe; dashboard does not send ServeCommand. */
    end port source ::> memNetSystem.core.transport.tcp.usageLookOut;
    end port sink ::> usageDashboard.serveLookIn;
  }

  connection sessionListToDashboard : ServeUsageLookFlow {
    doc /* sessions|n/max + ids from MCP session_list (look only). */
    end port source ::> memNetSystem.mcp.tools.sessionList.usageLookOut;
    end port sink ::> usageDashboard.sessionLookIn;
  }

  connection housekeepStatsToDashboard : ServeUsageLookFlow {
    doc /* housekeep_stats observe; no prune from the page. */
    end port source ::> memNetSystem.core.transport.inProcess.memory.sessions.housekeep.usageLookOut;
    end port sink ::> usageDashboard.housekeepLookIn;
  }

  // =====================================================================
  // OPS FLEET — MemNetOpsFleet (MUST NOT instantiate under MemNetSystem).
  // Multiple device MemNet services; one MemNet MCP (tip/ops) at droplet.
  // Product invent face = cousin sysmledge (tip≠face). Not #47.
  // =====================================================================

  part def DropletHost {
    doc /*
      Role: gateway host of an ops fleet (any machine; the type name
      is historical). Hosts the fleet's one MemNetSystem, hence
      the one MemNetMcpServer (MemNet tip/ops engine face; tip≠face)
      plus local core / CompanyMemory. mcpCount=1 counts that MemNet
      MCP, not the product invent face. The product LLM face on this
      host is cousin SysMLEdge (`sysmledge`; MUST NOT nest under
      MemNetSystem; mustNotInventUploadBind). MUST NOT add a second
      product MCP on this host. Which machine fills the role, and its
      addresses, is a deployment value (see InkMirageExampleDeployment).
      The hostKind value "droplet" is the historical label of this role.
    */
    part memnet : MemNetSystem;
    attribute hostKind : String = "droplet";
    attribute mcpCount : Integer = 1;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_6_DeviceServicesOneDropletMcp;
  }

  part def MemNetDeviceHost {
    doc /*
      Role: serve node of an ops fleet (any compute device: Pi,
      workstation, SBC). Hosts a MemNet service
      (engine + serve + CLI) as a local notepad / device working set.
      MUST NOT nest a second product MCP. MUST NOT nest
      SysMLEdge-as-product on the device. mcpNested=false /
      productMcpNested=false mean no product MCP nested — not a ban
      on ops tip. A tip MemNet MCP (memnet-mcp) MAY run here for
      engine ops and remains tip≠face (tipMcpLegal=true; not sold
      as product). Session registry is this host's own; MUST NOT
      mash handles with the gateway host. Software-only host (no ISQ/SI).
    */
    part service : MemNetCoreLibrary;
    attribute hostKind : String = "device";
    attribute mcpNested : Boolean = false;
    attribute productMcpNested : Boolean = false;
    attribute tipMcpLegal : Boolean = true;
    attribute nServerPeer : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_6_DeviceServicesOneDropletMcp;
  }

  part def MemNetOpsFleet {
    doc /*
      OPS nest outside MemNetSystem (MN-REQ-06.6). Serve nodes (devices)
      run MemNetCoreLibrary services; the gateway host (droplet) hosts
      the one MemNet MCP (tip/ops engine face; tip≠face; mcpCount=1). Product invent
      face is cousin SysMLEdge (`sysmledge`; mustNotInventUploadBind).
      Dual-MCP remeter: product questions → sysmledge only; MemNet
      tip/ops → droplet MemNet MCP and/or Pi tip. MUST NOT answer
      product questions on the MemNet tip path. Each service keeps
      its own session handles. Handoff remains session id (Path-B
      ImportAbsorb was removed in 1.0, #375).
      nServerFederation=false (#47 stays research).
    */
    part droplet : DropletHost;
    part devices : MemNetDeviceHost[1..*];
    attribute mcpCount : Integer = 1;
    attribute nServerFederation : Boolean = false;
    attribute insideMemNetSystem : Boolean = false;
    attribute fleetMcpHost : String = "droplet";
    attribute productInventFace : String = "sysmledge";
    attribute mustNotInventUploadBind : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_6_DeviceServicesOneDropletMcp;
  }

  part opsFleet : MemNetOpsFleet;

  // =====================================================================
  // OPS ACCESS — TipMemNetAccessPortal (MUST NOT instantiate under
  // MemNetSystem). Gated keys for tip MemNet MCP only. tip≠face.
  // Not a sysmledge product. Portal web is the ops sidecar
  // (ops/tip_access_portal). sellsInvent2Green=false.
  // =====================================================================

  part def TipAccessAdmin {
    doc /*
      Portal admin. Display name Szu-Wei. Mints invite links and
      revokes Bearers. Not a SysMLEdge product owner screen.
    */
    attribute displayName : String = "Szu-Wei";
    attribute role : String = "admin";
    port mintOut : InviteMintOutPort;
    port revokeOut : TipBearerOutPort;
  }

  part def InvitedTipUser {
    doc /*
      User who redeemed an invite. Signs in with Google, then fetches
      and sees their tip MCP Bearer. Strangers without an invite get
      no key.
    */
    attribute allowlistRedeem : Boolean = true;
    port loginOut : GoogleLoginOutPort;
    port keyViewIn : TipBearerInPort;
  }

  part def GoogleIdP {
    doc /*
      Google OAuth identity provider for the portal. Asserts a
      signed-in subject. MUST NOT gate the sysmledge product face.
    */
    attribute provider : String = "google";
    port loginIn : GoogleLoginInPort;
    port assertOut : GoogleAssertOutPort;
  }

  part def InviteStore {
    doc /*
      Stores admin-minted invites and the allowlist redeem. Mint is
      admin-only.
    */
    attribute adminMintOnly : Boolean = true;
    port mintIn : InviteMintInPort;
    port redeemOut : InviteMintOutPort;
  }

  part def KeyStore {
    doc /*
      Issues, shows, and revokes Bearer keys for the tip MCP.
      Shown only after invite redeem and Google login. Tracks last
      used time and call count for the portal look page (hashed
      keys only; plaintext never stored).
    */
    attribute bearerShownAfterLogin : Boolean = true;
    attribute revokeSupported : Boolean = true;
    attribute lastUsedTracked : Boolean = true;
    attribute useCountTracked : Boolean = true;
    port issueIn : TipBearerInPort;
    port bearerOut : TipBearerOutPort;
    port showOut : TipBearerOutPort;
    port revokeIn : BearerRevokeInPort;
  }

  part def PortalWeb {
    doc /*
      Droplet WWW page: Google login, invite redeem, show Bearer,
      and look-only status of configured MemNet listeners plus
      Bearer client last-used. Implemented as the ops sidecar
      ops/tip_access_portal (portalWebImplemented=true). Google
      client secrets stay in the environment, not in this model.
      Not an openProject key page. Status look MUST NOT unpark
      MemNetUsageDashboard HTTP (unparksUsageDashboard=false;
      dashboard httpImplemented stays false). MUST NOT restart,
      mutate, or session_close from the page.
    */
    attribute portalWebImplemented : Boolean = true;
    attribute serviceLookImplemented : Boolean = true;
    attribute clientLookImplemented : Boolean = true;
    attribute statusLookOnly : Boolean = true;
    attribute unparksUsageDashboard : Boolean = false;
    port googleIn : GoogleAssertInPort;
    port inviteIn : InviteMintInPort;
    port keyFetchOut : TipBearerOutPort;
    port showIn : TipBearerInPort;
    port showOut : TipBearerOutPort;
  }

  part def TipMcpGate {
    doc /*
      nginx/auth forward on droplet WWW in front of tip MemNet MCP
      only: https://memnet.139-59-255-181.nip.io/mcp.
      Requires Authorization: Bearer. Refuses unauthenticated MemNet
      on that URL. Forwards to the Pi tip. Does not gate sysmledge.
      Keyed tip MemNet on WWW stays; free/unauthenticated MemNet on
      WWW does not.
    */
    attribute wwwUrl : String = "https://memnet.139-59-255-181.nip.io/mcp";
    attribute authorizationScheme : String = "Bearer";
    attribute keyedAuthRequired : Boolean = true;
    attribute unauthenticatedAllowed : Boolean = false;
    attribute forwardHost : String = "pi-tip";
    attribute gatesSysmlEdge : Boolean = false;
    attribute nginxAuthForward : Boolean = true;
    port bearerIn : TipBearerInPort;
    port forwardOut : TipForwardOutPort;
  }

  part def PiTipMemNetMcp {
    doc /*
      Forward target: tip memnet-mcp on the Pi. tip≠face. Not the
      public WWW listener and not a nested MemNetSystem. Public
      callers reach it only through TipMcpGate.
    */
    attribute hostKind : String = "pi-tip";
    attribute tipIsFace : Boolean = false;
    attribute unauthenticatedPublic : Boolean = false;
    port mcpIn : TipForwardInPort;
  }

  part def TipMemNetAccessPortal {
    doc /*
      RETIRED (owner decision 2026-12-30): the online MemNet has no fences
      between accounts; users reach it only through a SysteMirage product. The
      description and attributes below record the former portal; retirement is
      specified, not implemented.
      OPS nest outside MemNetSystem (MN-REQ-06.8). Admin (Szu-Wei)
      mints invites. Invited user signs in with Google, then the
      portal shows their Bearer for the tip MemNet MCP. TipMcpGate
      checks that Bearer and forwards to the Pi tip. tip≠face.
      isSysmlEdgeProduct=false; openProjectKeyPage=false;
      grantsOpenMemNet=false. Free for strangers is the SysMLEdge
      free tier or memnet-llm self-host (freeStrangerPath). The
      portal web is implemented (inventOnly=false;
      portalWebImplemented=true) and MUST NOT be sold as
      invent_2_green (sellsInvent2Green=false). Status look of
      services and Bearer clients is look-only
      (statusLookOnly=true; serviceLookImplemented=true;
      clientLookImplemented=true) and MUST NOT unpark the
      usage dashboard HTTP (unparksUsageDashboard=false).
    */
    part admin : TipAccessAdmin;
    part user : InvitedTipUser;
    part google : GoogleIdP;
    part portal : PortalWeb;
    part invites : InviteStore;
    part keys : KeyStore;
    part gate : TipMcpGate;
    part piTip : PiTipMemNetMcp;
    attribute insideMemNetSystem : Boolean = false;
    attribute tipIsFace : Boolean = false;
    attribute isSysmlEdgeProduct : Boolean = false;
    attribute openProjectKeyPage : Boolean = false;
    attribute grantsOpenMemNet : Boolean = false;
    attribute unauthenticatedWwwMcp : Boolean = false;
    attribute keyedWwwMcp : Boolean = true;
    attribute inventOnly : Boolean = false;
    attribute portalWebImplemented : Boolean = true;
    attribute sellsInvent2Green : Boolean = false;
    attribute serviceLookImplemented : Boolean = true;
    attribute clientLookImplemented : Boolean = true;
    attribute statusLookOnly : Boolean = true;
    attribute unparksUsageDashboard : Boolean = false;
    attribute gatesTipMcpOnly : Boolean = true;
    attribute freeStrangerPath : String = "sysmledge-free-tier-or-memnet-llm-self-host";

    connection adminMintsInvite : InviteMintFlow {
      doc /* Admin → Invite. */
      end port source ::> admin.mintOut;
      end port sink ::> invites.mintIn;
    }
    connection inviteRedeem : InviteMintFlow {
      doc /* Allowlist redeem into the portal. */
      end port source ::> invites.redeemOut;
      end port sink ::> portal.inviteIn;
    }
    connection userToGoogle : GoogleLoginFlow {
      doc /* User → Google. */
      end port source ::> user.loginOut;
      end port sink ::> google.loginIn;
    }
    connection googleToPortal : GoogleAssertFlow {
      doc /* Google → Portal. */
      end port source ::> google.assertOut;
      end port sink ::> portal.googleIn;
    }
    connection portalToKey : TipBearerFlow {
      doc /* Portal → Key. */
      end port source ::> portal.keyFetchOut;
      end port sink ::> keys.issueIn;
    }
    connection keyToPortalShow : TipBearerFlow {
      doc /* Key store returns the Bearer to the portal for display. */
      end port source ::> keys.showOut;
      end port sink ::> portal.showIn;
    }
    connection portalShowsKey : TipBearerFlow {
      doc /* Portal shows the Bearer to the invited user. */
      end port source ::> portal.showOut;
      end port sink ::> user.keyViewIn;
    }
    connection adminRevokesKey : BearerRevokeFlow {
      doc /* Admin revoke into the key store. */
      end port source ::> admin.revokeOut;
      end port sink ::> keys.revokeIn;
    }
    connection keyToGate : TipBearerFlow {
      doc /* Key → TipMcpGate. */
      end port source ::> keys.bearerOut;
      end port sink ::> gate.bearerIn;
    }
    connection gateToPiTip : TipForwardFlow {
      doc /* TipMcpGate → Pi tip MemNet MCP. */
      end port source ::> gate.forwardOut;
      end port sink ::> piTip.mcpIn;
    }

    // Former satisfy of MN-REQ-06.8 removed: MN-REQ-06.8 retired 2026-12-30.
  }

  part tipAccessPortal : TipMemNetAccessPortal {
    doc /* RETIRED (owner decision 2026-12-30): the online MemNet has no fences between accounts; users reach it only through a SysteMirage product. Former portal kept as a record. */
  }

  // =====================================================================
  // OPS LAN FRONT — MemNetLanMcpFront (MUST NOT instantiate under
  // MemNetSystem). Later invent #191: one MCP catalogue, N serve
  // backends. tip≠face. Cousin of #47, not the same invent.
  // inventOnly; implemented=false; no SemVer.
  // =====================================================================

  part def ServeBackend {
    doc /*
      One memnet serve process (TCP) with its own GraphStore,
      session registry, Caps, Commit gate, and expire snapshot dir.
      A session that this backend owns lives only here. SHALL NOT
      merge another backend's graph. Snapshot dir is this host's
      by default (shared NFS optional ops, not required).
      Implemented (#431, MN-REQ-06.27): the expire snapshot dir
      becomes the deployment's one SharedExpiredSessionStore.
    */
    attribute hostKind : String = "lan-serve";
    attribute oneOwnerHere : Boolean = true;
    attribute snapshotDirPerBackend : Boolean = true;
    attribute sharedNfsRequired : Boolean = false;
    attribute commitGateLocal : Boolean = true;
    attribute sessionAclLocal : Boolean = true;
    port mcpIn : RoutedMcpCallInPort;
    port statusOut : BackendServeStatusOutPort;
    port authIn : LanFrontAuthInPort;
    port truncationOut : TruncationHonestyOutPort;
    port snapOut : SnapshotHandCarryOutPort;
    port snapIn : SnapshotHandCarryInPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
  }

  part def SessionOwnerRegistry {
    doc /*
      Maps session id → backendId. Registry row is the owner.
      Explicit pin of a new session to a live backend is allowed.
      Silent hash of sid is not the sole routing policy (hash MAY
      hint placement; owner is this row). One owner per session.
    */
    attribute registryPreferred : Boolean = true;
    attribute silentHashRouting : Boolean = false;
    attribute explicitPinAllowed : Boolean = true;
    attribute oneOwnerPerSession : Boolean = true;
    port pinIn : SessionOwnerRecordInPort;
    port ownerOut : SessionOwnerRecordOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
  }

  part def FrontBackendAuth {
    doc /*
      Auth on the LAN hop between the MCP front and each serve
      backend. Not an open port. Session ACL still lives on the
      owning backend with the session. Public internet remains
      the SysteMirage CEO lock: no unauthenticated MemNet MCP.
    */
    attribute lanAuthRequired : Boolean = true;
    attribute openPort : Boolean = false;
    attribute unauthenticatedPublicMcp : Boolean = false;
    port tokenOut : LanFrontAuthOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
  }

  part def SessionOpenRoute {
    doc /*
      session_open: honour explicit pin if the backend is live;
      else pick a live backend and WRITE the registry; forward
      open to that serve. SHALL NOT route solely by hashing sid.
    */
    attribute writesRegistry : Boolean = true;
    attribute explicitPinFirst : Boolean = true;
    attribute silentHashSolePolicy : Boolean = false;
  }

  part def SessionListUnion {
    doc /*
      session_list: union reachable backend catalogues; tag each
      row with owner backendId. MUST NOT look complete if any
      backend clipped or was unreachable.
    */
    attribute ownerTagged : Boolean = true;
    attribute incompleteIfAnyClippedOrUnreachable : Boolean = true;
  }

  part def SessionCurrentBind {
    doc /*
      session_current: one current sid for this MCP connection,
      owned by exactly one backend. Owner down → loud fail.
    */
    attribute oneCurrentSid : Boolean = true;
    attribute oneOwner : Boolean = true;
    attribute loudFailOwnerDown : Boolean = true;
  }

  part def SnapshotHandCarry {
    doc /*
      ClusterRoute optional relocate: session_save on the owner,
      copy the snapshot file, session_load on the dest, then
      update the registry. Same session identity; new owner.
      Not silent migrate. Not SliceHandCarry (copy into another
      session). import_slice(from_url) is not shipped.
    */
    attribute silentMigrate : Boolean = false;
    attribute saveThenLoad : Boolean = true;
    attribute importSliceFromUrl : Boolean = false;
    attribute isClusterRelocate : Boolean = true;
    attribute isSliceCopy : Boolean = false;
    port snapIn : SnapshotHandCarryInPort;
    port snapOut : SnapshotHandCarryOutPort;
  }

  part def ClusterRoute {
    doc /*
      Named move A (#191 / MN-REQ-06.9): where the session lives.
      Realised by MemNetLanMcpFront. SHALL NOT duplicate that nest
      (no second SessionOwnerRegistry / ServeBackend here).
      One owner per session. pin_map SHALL NOT span backends.
      Loud incomplete if a backend is down or clipped. Commit stays
      the owning serve's one gate. Optional SnapshotHandCarry
      relocates the SAME sid (still this move). Copying atoms into
      a DIFFERENT session is SliceHandCarry, not this move.
    */
    part openRoute : SessionOpenRoute;
    part listUnion : SessionListUnion;
    part currentBind : SessionCurrentBind;
    attribute isWhereSessionLives : Boolean = true;
    attribute isExplicitCopy : Boolean = false;
    attribute isLiveHop : Boolean = false;
    attribute oneOwnerPerSession : Boolean = true;
    attribute pinMapSpansBackends : Boolean = false;
    attribute findSpansBackends : Boolean = false;
    attribute incompleteIfAnyClippedOrUnreachable : Boolean = true;
    attribute loudFailOwnerDown : Boolean = true;
    attribute realisedByLanFront : Boolean = true;
    attribute importSliceFromUrl : Boolean = false;
    attribute sharedGraphDb : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
  }

  part def SharedExpiredSessionStore {
    doc /*
      MN-REQ-06.27 (implemented #431, released in 0.22.7, with known gaps;
      see the requirement). The one expired-session
      store of a deployment. Every node's expire-save and evict-save
      land here; any service node recalls from here. Only the store
      node's serve reads or writes the directory; other nodes reach it
      through that serve over the tailnet (MN-REQ-06.27.1). The store
      node, its directory and its path are deployment values, not
      product values (see InkMirageExampleDeployment).
      Snapshot rules unchanged: @SNAP v2 ACL fail-closed, mode 0600,
      lossless round-trip, load restores the same ACL.
    */
    attribute implemented : Boolean = true;
    attribute oneStorePerDeployment : Boolean = true;
    attribute storeDirectoryIsConfig : Boolean = true;          // path is configuration, not a code constant
    attribute reachedViaStoreNodeServe : Boolean = true;
    attribute networkFilesystemMount : Boolean = false;         // rejected alternative
    attribute recallLoaderBecomesOwner : Boolean = true;
    attribute recallWritesOwnerRegistry : Boolean = true;
    attribute recallRemovesStoreCopy : Boolean = true;
    attribute storeDownFailsLoud : Boolean = true;
    attribute silentPerNodeFallback : Boolean = false;
    attribute dualWrite : Boolean = false;
    attribute undeclaredStoreRefusesStart : Boolean = true;     // startup refusal, not serve_status not-ready
    attribute singleNodeLocalDirIsStore : Boolean = true;
    attribute deployDocsRequireStoreSetup : Boolean = true;     // MN-REQ-06.27.6
    attribute snapV2AclFailClosed : Boolean = true;
    attribute fileMode0600 : Boolean = true;
    attribute losslessRoundTrip : Boolean = true;
    attribute loadRestoresSameAcl : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::reachViaStoreNodeServe;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::recallMovesOwnership;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::storeDownFailsLoud;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::deploymentDeclaresOneStore;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::undeclaredStoreRefusesStart;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore::deployDocsSetupSteps;
  }

  part def EnvSurface {
    doc /*
      Env knobs read by the code that had no model element (audit 1.1,
      sysml-models 27 of 70 MEMNET_*). One attribute per variable; the
      trailing comment gives default, code path (under parts/common/memnet/
      memnet/ or parts/memnet-mcp/software/memnet_mcp/), owning MN-REQ and
      meaning. Product-flavoured ones are removal candidates, not promises.
      MEMNET_SERVE_HOST and MEMNET_SERVE_PORT are read by serve_status
      on the in-process and tcp transports only; with
      MEMNET_MCP_TRANSPORT=gateway serve_status asks the front desk and
      reads neither (code path changed by #390, MN-REQ-06.22 (2)).
      #383 stays open until the live service drop-in no longer sets
      MEMNET_SERVE_HOST and MEMNET_SERVE_PORT.
    */
    attribute envAcl : String = "MEMNET_ACL";   // default off (false); config.py::Caps.acl_default_enabled; acl.py::acl_globally_enabled; MN-REQ-06.16; session ACL enabled for new sessions
    attribute envAclSkipBind : String = "MEMNET_ACL_SKIP_BIND";   // default off; acl.py::skip_bind_allowed; MN-REQ-06.16; skip the mission/lease bind check (in-process, test)
    attribute envAgent : String = "MEMNET_AGENT";   // default unset; cli.py::_acl_check; proxy.py::_acl; MN-REQ-06.16; caller agent id; product-flavoured, REMOVAL CANDIDATE
    attribute envLease : String = "MEMNET_LEASE";   // default unset; acl.py::check_bind; cli.py::_ingest_lines; MN-REQ-06.16; session bind lease
    attribute envMissionId : String = "MEMNET_MISSION_ID";   // default unset; acl.py::check_bind; cli.py::_ingest_lines; MN-REQ-06.16; session bind mission id; product-flavoured, REMOVAL CANDIDATE
    attribute envLockTimeoutMs : String = "MEMNET_LOCK_TIMEOUT_MS";   // default 2000; config.py::Caps.lock_timeout_ms; MN-REQ-05.1; store lock wait in ms
    attribute envMaxBatchLines : String = "MEMNET_MAX_BATCH_LINES";   // default 1000; config.py::Caps.max_batch_lines; MN-REQ-05.1; mutate batch line cap
    attribute envMaxDepth : String = "MEMNET_MAX_DEPTH";   // default 4; config.py::Caps.max_depth; MN-REQ-05.2; query depth cap
    attribute envMaxFanout : String = "MEMNET_MAX_FANOUT";   // default 256; config.py::Caps.max_fanout; MN-REQ-05.2; query fanout cap
    attribute envMaxTags : String = "MEMNET_MAX_TAGS";   // default 64; config.py::Caps.max_tags; MN-REQ-05.1; tags per record cap
    attribute envMcpHttpHost : String = "MEMNET_MCP_HTTP_HOST";   // default 127.0.0.1; http_transport.py::mcp_http_host; MN-REQ-06.22; streamable-HTTP listener host
    attribute envMcpHttpPath : String = "MEMNET_MCP_HTTP_PATH";   // default /mcp; http_transport.py::mcp_http_path; MN-REQ-06.22; listener path
    attribute envMcpHttpPort : String = "MEMNET_MCP_HTTP_PORT";   // default 18766; http_transport.py::mcp_http_port; MN-REQ-06.22; listener port
    attribute envMcpHttpTrustedHosts : String = "MEMNET_MCP_HTTP_TRUSTED_HOSTS";   // default unset (loopback only); http_transport.py::mcp_http_trusted_hosts; MN-REQ-06.22; extra Host allowlist; * / off / disable turns the Host check off
    attribute envRequestLog : String = "MEMNET_REQUEST_LOG";   // default unset (off); config.py::request_log_path; MN-REQ-06.11; JSONL request log path for memnet serve
    attribute envRequestLogBackups : String = "MEMNET_REQUEST_LOG_BACKUPS";   // default 3; config.py::request_log_backups; MN-REQ-06.11; rotated request-log files kept
    attribute envRequestLogMaxBytes : String = "MEMNET_REQUEST_LOG_MAX_BYTES";   // default 10485760; config.py::request_log_max_bytes; MN-REQ-06.11; request-log rotation size
    attribute envServeAllowRemote : String = "MEMNET_SERVE_ALLOW_REMOTE";   // default off; config.py::serve_allow_remote; MN-REQ-06.3; allow a non-loopback serve bind
    attribute envServeIdleS : String = "MEMNET_SERVE_IDLE_S";   // default 60; serve.py::serve_idle_s; MN-REQ-06.3; kept-alive socket idle seconds
    attribute envServeKeepalive : String = "MEMNET_SERVE_KEEPALIVE";   // default on (0/false/no/off disables); serve_pool.py::keepalive_enabled; MN-REQ-06.3; ServePool socket keep-alive
    attribute envServeMaxFrameBytes : String = "MEMNET_SERVE_MAX_FRAME_BYTES";   // default 4194304; config.py::serve_max_frame_bytes; MN-REQ-06.3; serve request frame ceiling
    attribute envSession : String = "MEMNET_SESSION";   // default unset; cli.py::session_current; session.py::resolve_session_id; client.py::run_memnet; MN-REQ-06.3; default session id hint
    attribute envSessionTtlMinutes : String = "MEMNET_SESSION_TTL_MINUTES";   // default 60; config.py::default_ttl_minutes; MN-REQ-05.6; default live session TTL
    attribute envTestInline : String = "MEMNET_TEST_INLINE";   // default unset; client.py::_transport; serve_client.py::_inline_mode; in_process_engine.py::_run_argv; MN-REQ-06.1; test-only in-process switch
    attribute envUpgradeRetryAfterS : String = "MEMNET_UPGRADE_RETRY_AFTER_S";   // default 5; upgrade.py::_retry_after_s; MN-REQ-06.14; retry-after seconds in an upgrade refusal

    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_1_StoreResourceCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_6_LiveSessionLimits;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_3_TcpServeMigration;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_14_SafeServeUpgrade;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_16_SnapshotAcl;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk;
  }

  part def MemNetProductGateway {
    doc /*
      THE front desk (MN-REQ-06.22): the one gateway on the gateway host
      for every desk built on MemNet (SysMLEdge, Endleaf, Atelier,
      Datumleaf). Plain MCP through the gateway is retired (2026-12-30). A
      cluster of memnet serves
      (ServeBackend, registry ids) sits behind it. No desk has its
      own gateway. Each desk is one products.<p> entry in MEMNET_GATEWAY_CONFIG. Shipped capability of
      memnet-mcp (MN-REQ-06.12, product_gateway.py). Not a separate
      droplet shim and not nested under MemNetLanMcpFront: the
      shipped cut sits beside the invent-only catalogue.
      Plain MCP, its streamable-HTTP memnet-mcp listener, products.plain-mcp and
      MEMNET_MCP_HTTP_TOKEN are retired for the online MemNet (2026-12-30): the
      online MemNet has no fences between accounts; users reach it only through
      a SysteMirage product. The current code still serves plain MCP; retirement
      is specified, not implemented. Client transport
      MEMNET_MCP_TRANSPORT=gateway in memnet_mcp/client.py
      posts the serve envelope to the gateway (MEMNET_GATEWAY_URL,
      bearer MEMNET_GATEWAY_TOKEN), through HTTP_PROXY / HTTPS_PROXY
      unless NO_PROXY matches (#398, MN-REQ-06.22 (2)). The backend list
      and its order are deployment values (see InkMirageExampleDeployment).
      In-process and tcp are dev modes. Open gaps: the
      code default is still in-process (set by deployment env).
      serve_status on the gateway transport asks the front desk for
      `session expire-status` and no longer reads MEMNET_SERVE_HOST
      (code path changed by #390; #383 stays open until the live
      service drop-in no longer sets MEMNET_SERVE_HOST and
      MEMNET_SERVE_PORT).
      A set proxy the client cannot use fails closed, never direct;
      ALL_PROXY is not read; a changed proxy closes the old
      connection (#407).
      Session-less
      verbs and adopting sids already on a serve are refused by the
      gateway today (LATER, needs server change).
      Registry maps backend id to host:port (no host literal
      in code). Credential is per product, sha256 only, scoped
      to that product's backends, rotatable and revocable.
      Does not accept mn_tip_ keys. One owner per session.
      No silent cross-backend move. Failover only for a new
      session when house and backend are unnamed. Args and
      stdin pass through. Engine control lines pass through
      except the session-list membership filter. No caps below
      the backend except the declared body ceiling. Version
      pin per product. List is filtered. Foreign session is
      gateway_forbidden_session. Bind is loopback or tailnet
      unless MEMNET_GATEWAY_ALLOW_PUBLIC=1. Admin counts omit
      content and session ids. The #191 catalogue
      (MemNetLanMcpFront) stays inventOnly.
    */
    attribute insideMemNetSystem : Boolean = false;
    attribute tipIsFace : Boolean = false;
    attribute isSysmlEdgeProduct : Boolean = false;
    attribute inventOnly : Boolean = false;
    attribute implemented : Boolean = true;
    attribute codeApproved : Boolean = true;
    attribute noSemVerBump : Boolean = true;
    attribute reusesTipBearer : Boolean = false;
    attribute hashedCredentials : Boolean = true;
    attribute credentialScopedToProductBackends : Boolean = true;
    attribute rotateAndRevoke : Boolean = true;
    attribute oneOwnerPerSession : Boolean = true;
    attribute silentCrossBackendMove : Boolean = false;
    attribute failoverOnlyForNewSession : Boolean = true;
    attribute passThroughGql : Boolean = true;
    attribute passThroughStdin : Boolean = true;
    attribute verbatimEngineControlLines : Boolean = true;
    attribute gatewayCapsBelowBackend : Boolean = false;
    attribute bodyCeilingDeclared : Boolean = true;
    attribute versionPinPerProduct : Boolean = true;
    attribute pausesThroughBackendRestart : Boolean = true;
    attribute listFilteredByProduct : Boolean = true;
    attribute foreignSessionGatewayErr : Boolean = true;
    attribute publicBindDefault : Boolean = false;
    attribute loopbackOrTailnetOnly : Boolean = true;
    attribute adminCountsOmitContent : Boolean = true;
    attribute adminCountsOmitSessionId : Boolean = true;
    attribute singleBackendUnchanged : Boolean = true;
    attribute hardcodedHost : Boolean = false;
    attribute isFrontDesk : Boolean = true;
    attribute oneFrontDeskForAllDesks : Boolean = true;
    attribute deskHasOwnGateway : Boolean = false;
    attribute serveClusterBehind : Boolean = true;
    attribute deskProducts : String = "sysmledge,endleaf,atelier,datumleaf";
    attribute plainMcpIsProduct : Boolean = false;    // retired 2026-12-30; specified, not implemented
    attribute plainMcpRoutedThroughDesk : Boolean = false;    // retired 2026-12-30; specified, not implemented
    attribute plainMcpGatewayOnProductDeployment : Boolean = false;    // retired 2026-12-30; specified, not implemented
    attribute plainMcpInProcessIsDevModeOnly : Boolean = true;
    attribute plainMcpCodeDefaultIsGateway : Boolean = false;    // open gap: code default in-process
    attribute serveStatusBypassesGateway : Boolean = false;      // code path changed by #390 (gateway transport asks the desk); #383 stays open for the drop-in
    attribute probeEachBackend : Boolean = true;                 // #391: each_backend asks every backend of the product
    attribute serveStatusListsEachBackend : Boolean = true;      // #391: serve_status lists each backend by id
    attribute plainMcpHttpAuthIsProduct : Boolean = false;    // retired 2026-12-30; specified, not implemented
    attribute legacyHttpTokenDeprecated : Boolean = true;
    attribute gatewayClientTransportImplemented : Boolean = true;
    attribute gatewayClientUnusableProxyFailsClosed : Boolean = true;   // #407: socks5 or a bad proxy URL is gateway_unreachable, never direct
    attribute gatewayClientReadsAllProxy : Boolean = false;             // #407: urllib parity, only HTTP_PROXY / HTTPS_PROXY
    attribute gatewayClientClosesOldProxyConn : Boolean = true;         // #407: a changed proxy closes the thread's old connection

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
  }

  part def ServeLoadReport {
    doc /*
      MN-REQ-06.23. One JSON line from `session load-report`: sessions,
      rows, bytes, rssBytes, the caps and the headroom derived from
      them. Counts only. The engine reports; it decides nothing.
      Headroom is free session slots only (rows, bytes, rss ignored;
      weighted headroom LATER). On a shared serve it shows whole-serve
      counts to any authenticated product bearer: no sids, no owner data.
      Rows and bytes are the sums of counts each session publishes under
      its own lock (end of a write, release of the lock); the report takes
      no session lock and runs no ledger sync or recount (#387).
    */
    attribute sessionsLive : Integer;
    attribute sessionsMax : Integer;
    attribute rows : Integer;
    attribute bytes : Integer;
    attribute rssBytes : Integer;
    attribute maxRows : Integer;
    attribute maxSessionBytes : Integer;
    attribute carriesSessionIds : Boolean = false;
    attribute carriesContent : Boolean = false;
    attribute readOnly : Boolean = true;
    attribute sessionLess : Boolean = true;
    attribute takesSessionLock : Boolean = false;
    attribute runsLedgerSync : Boolean = false;
    attribute readsPublishedCounts : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_23_ServeLoadReport;
  }

  part def CapacityPlacement {
    doc /*
      MN-REQ-06.24. Gateway policy for a new unpinned session: the live
      pin-matching backend with the most headroom; a good report is
      cached like version_cache_s. Ranking: reported room above zero
      (most wins, ties in list order), then unknown reports (list
      order), then reported zero room (list order). Load reports are
      probed in parallel with their own short timeout
      (load_probe_timeout_s, default min(1.0, backend_timeout_s));
      version probes stay serial for the MN-REQ-06.19 restart pause.
      A failed report is cached as unknown for
      min(load_fail_cache_s, version_cache_s), default 5 s.
      Headroom is free session slots, weighed by an optional
      per-backend memory_budget_bytes (#388): room = slots *
      max(0, 1 - rss_bytes / budget) when both are known, else slots.
      The budget ranks only; it never refuses or evicts. A placement
      decrements the chosen backend's cached free slots (burst
      spread) and keeps the cached memory share. Moves nothing
      (relocation is MN-REQ-06.25, LATER).
    */
    attribute placementPolicy : String = "most_headroom";
    attribute loadCacheS : Integer = 15;
    attribute loadProbeTimeoutS : Real = 1.0;
    attribute loadFailCacheS : Integer = 5;
    attribute parallelLoadProbes : Boolean = true;
    attribute serialVersionProbes : Boolean = true;
    attribute rankReportedBeforeUnknown : Boolean = true;
    attribute rankUnknownBeforeFull : Boolean = true;
    attribute decrementsCachedRoomOnPlace : Boolean = true;
    attribute cachesFailedReport : Boolean = true;
    attribute weighsMemoryBudget : Boolean = true;
    attribute memoryBudgetDefaultSet : Boolean = false;
    attribute memoryBudgetRefusesPlacement : Boolean = false;
    attribute movesExistingSessions : Boolean = false;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_24_CapacityAwarePlacement;
  }

  part def MemNetLanMcpFront {
    doc /*
      OPS nest outside MemNetSystem (MN-REQ-06.9 / #191). One
      MemNet MCP catalogue in front of N LAN serve backends.
      Agents see one tool surface. tip≠face.
      isSysmlEdgeProduct=false. inventOnly=true;
      implemented=false; codeApproved=false; noSemVerBump.
      Distinct from MemNetOpsFleet (MN-REQ-06.6: one droplet MCP
      bound to that host) and from SliceHandCarry (MN-REQ-06.10 /
      #47 cousin: explicit copy into another session).
      Named move: ClusterRoute — where the session lives.
      pin_map SHALL NOT span backends. Truncation flags
      survive routing. Rate cap stays per-session; per-backend
      overlay is optional ops. One serve already hosts many
      sessions (singleServeHostsManySessions); this nest makes
      the complexity-versus-capacity trade-off visible without
      approving that catalogue. Nothing under this part is
      shipped: the shipped memnet-mcp cut (MN-REQ-06.12) is the
      sibling part productGateway (MemNetProductGateway, the
      front desk, MN-REQ-06.22), promoted out so no shipped part
      sits under inventOnly=true. MCP tool union and
      SnapshotHandCarry stay inventOnly. #191 is closed as done
      by productGateway.
    */
    part clusterRoute : ClusterRoute;
    part registry : SessionOwnerRegistry;
    part backends : ServeBackend[1..*];
    part auth : FrontBackendAuth;
    part handCarry : SnapshotHandCarry;
    port routeOut : RoutedMcpCallOutPort;
    port pinOut : SessionOwnerRecordOutPort;
    port ownerIn : SessionOwnerRecordInPort;
    port statusIn : BackendServeStatusInPort;
    port truncationIn : TruncationHonestyInPort;
    attribute insideMemNetSystem : Boolean = false;
    attribute tipIsFace : Boolean = false;
    attribute isSysmlEdgeProduct : Boolean = false;
    attribute inventOnly : Boolean = true;
    attribute implemented : Boolean = false;
    attribute codeApproved : Boolean = false;
    attribute noSemVerBump : Boolean = true;
    attribute nServerPeerHandoff : Boolean = false;
    attribute sharedGraphDb : Boolean = false;
    attribute pinMapSpansBackends : Boolean = false;
    attribute findSpansBackends : Boolean = false;
    attribute truncationFlagsSurviveRouting : Boolean = true;
    attribute incompleteIfAnyClippedOrUnreachable : Boolean = true;
    attribute loudFailOwnerDown : Boolean = true;
    attribute silentMigrate : Boolean = false;
    attribute snapshotDirPerBackend : Boolean = true;
    attribute sessionAclFollowsSession : Boolean = true;
    attribute rateCapPerSession : Boolean = true;
    attribute rateCapPerBackendOptional : Boolean = true;
    attribute importSliceFromUrl : Boolean = false;
    attribute cousinIssue47 : Boolean = true;
    attribute singleServeHostsManySessions : Boolean = true;
    attribute worthBuildingVisible : Boolean = true;
    attribute unauthenticatedPublicMcp : Boolean = false;

    connection frontRoutesToOwner : RoutedMcpCallFlow {
      doc /* Front forwards a call to the owning serve only. */
      end port source ::> routeOut;
      end port sink ::> backends.mcpIn;
    }
    connection pinIntoRegistry : SessionOwnerRecordFlow {
      doc /* Open / explicit pin writes the owner row. */
      end port source ::> pinOut;
      end port sink ::> registry.pinIn;
    }
    connection ownerToFront : SessionOwnerRecordFlow {
      doc /* Registry row is the owner; not silent hash. */
      end port source ::> registry.ownerOut;
      end port sink ::> ownerIn;
    }
    connection authToBackend : LanFrontAuthFlow {
      doc /* LAN hop is authenticated; not an open port. */
      end port source ::> auth.tokenOut;
      end port sink ::> backends.authIn;
    }
    connection backendStatusToFront : BackendServeStatusFlow {
      doc /* Per-backend serve_status; owner down is loud. */
      end port source ::> backends.statusOut;
      end port sink ::> statusIn;
    }
    connection truncationThroughFront : TruncationHonestyFlow {
      doc /* Caps / truncation flags survive routing. */
      end port source ::> backends.truncationOut;
      end port sink ::> truncationIn;
    }
    connection handCarryBetweenBackends : SnapshotHandCarryFlow {
      doc /* Optional save+load move; not a live MERGE. */
      end port source ::> backends.snapOut;
      end port sink ::> handCarry.snapIn;
    }
    connection handCarryOntoDest : SnapshotHandCarryFlow {
      doc /* Load the copied snapshot on the dest backend. */
      end port source ::> handCarry.snapOut;
      end port sink ::> backends.snapIn;
    }

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_1_GenericToolSurface;
  }

  part lanMcpFront : MemNetLanMcpFront;

  // The one front desk (MN-REQ-06.22). Outside MemNetSystem; sibling
  // of lanMcpFront, shipped (implemented=true), not a child of it.
  part productGateway : MemNetProductGateway;

  // =====================================================================
  // OPS TWO MOVES — ClusterRoute vs SliceHandCarry (MUST NOT
  // instantiate under MemNetSystem). One diagram: where the
  // session lives versus an explicit copy into another session.
  // inventOnly; implemented=false; no SemVer. tip≠face.
  // =====================================================================

  part def SliceExportCarry {
    doc /*
      Source side of SliceHandCarry. SHALL emit export_pin_map
      (bounded cue GQL) or session_save (snapshot file).
      TruncationHonestyMark SHALL ride with the file. SHALL NOT
      claim a complete extract when clipped. SHALL NOT be a live
      MCP hop. SHALL NOT call import_slice(from_url).
    */
    attribute exportPinMapAllowed : Boolean = true;
    attribute sessionSaveAllowed : Boolean = true;
    attribute isLiveHop : Boolean = false;
    attribute importSliceFromUrl : Boolean = false;
    attribute clippedMustNotLookComplete : Boolean = true;
    port sliceOut : WorkingMemorySliceOutPort;
    port fileOut : SliceFileOutPort;
    port truncOut : TruncationHonestyOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_10_SliceHandCarryAcrossServes;
  }

  part def LanFileCopy {
    doc /*
      Operator copies SliceHandCarryFile on the LAN from source
      serve to dest serve. SHALL NOT be an MCP hop. SHALL NOT be
      import_slice(from_url). SHALL NOT be ClusterRoute routing.
    */
    attribute isLiveHop : Boolean = false;
    attribute importSliceFromUrl : Boolean = false;
    attribute isClusterRoute : Boolean = false;
    port fileIn : SliceFileInPort;
    port fileOut : SliceFileOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_10_SliceHandCarryAcrossServes;
  }

  part def DestSessionAbsorb {
    doc /*
      Destination of SliceHandCarry. import_slice was removed in
      1.0 (#375), so SAME serve and OTHER serve alike: session_load
      of a snapshot, or a mutate of the copied export_pin_map GQL
      into the dest session. import_slice across hosts SHALL be
      false.
      Dest SHALL be a different session. Source session stays
      on its owner. Commit after absorb is the dest serve gate.
    */
    attribute importSliceSameServeOnly : Boolean = false;
    attribute importSliceAcrossHosts : Boolean = false;
    attribute sessionLoadOnDest : Boolean = true;
    attribute destIsDifferentSession : Boolean = true;
    attribute sourceSessionStays : Boolean = true;
    attribute importSliceFromUrl : Boolean = false;
    attribute commitGateOnDestOwner : Boolean = true;
    port fileIn : SliceFileInPort;
    port sliceIn : WorkingMemorySliceInPort;
    port truncIn : TruncationHonestyInPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_10_SliceHandCarryAcrossServes;
  }

  part def SliceHandCarry {
    doc /*
      Named move B (#47 cousin / MN-REQ-06.10): explicit copy of
      a bounded WorkingMemorySlice into another session (same
      host or other host). NOT ClusterRoute. NOT a live hop.
      NOT import_slice across hosts. Path: export_pin_map or
      session_save → LAN file copy → mutate/session_load on dest.
      import_slice (once SAME serve only) is removed in 1.0 (#375).
      Caps and truncation flags survive. A clipped extract SHALL
      NOT look complete. inventOnly; implemented=false.
      Public operator text: SysteMirage only.
    */
    part exportCarry : SliceExportCarry;
    part lanCopy : LanFileCopy;
    part destAbsorb : DestSessionAbsorb;
    attribute insideMemNetSystem : Boolean = false;
    attribute tipIsFace : Boolean = false;
    attribute isSysmlEdgeProduct : Boolean = false;
    attribute inventOnly : Boolean = true;
    attribute implemented : Boolean = false;
    attribute codeApproved : Boolean = false;
    attribute noSemVerBump : Boolean = true;
    attribute isWhereSessionLives : Boolean = false;
    attribute isExplicitCopy : Boolean = true;
    attribute isLiveHop : Boolean = false;
    attribute importSliceSameServeOnly : Boolean = false;
    attribute importSliceAcrossHosts : Boolean = false;
    attribute importSliceFromUrl : Boolean = false;
    attribute destIsDifferentSession : Boolean = true;
    attribute sourceSessionStays : Boolean = true;
    attribute truncationFlagsSurvive : Boolean = true;
    attribute clippedMustNotLookComplete : Boolean = true;
    attribute sharedGraphDb : Boolean = false;
    attribute commitGateOnOwningServe : Boolean = true;
    attribute cousinIssue47 : Boolean = true;
    attribute isClusterRoute : Boolean = false;

    connection sameServeSlice : WorkingMemorySliceFlow {
      doc /* Removed in 1.0 (#375): was same-serve import_slice. */
      end port source ::> exportCarry.sliceOut;
      end port sink ::> destAbsorb.sliceIn;
    }
    connection exportToCopy : SliceFileFlow {
      doc /* export_pin_map or session_save file toward LAN copy. */
      end port source ::> exportCarry.fileOut;
      end port sink ::> lanCopy.fileIn;
    }
    connection copyToDest : SliceFileFlow {
      doc /* Copied file onto dest; not import_slice(from_url). */
      end port source ::> lanCopy.fileOut;
      end port sink ::> destAbsorb.fileIn;
    }
    connection truncThroughCarry : TruncationHonestyFlow {
      doc /* Caps / truncation flags survive the file. */
      end port source ::> exportCarry.truncOut;
      end port sink ::> destAbsorb.truncIn;
    }

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_10_SliceHandCarryAcrossServes;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps;
  }

  part def MemNetTwoMoves {
    doc /*
      OPS nest outside MemNetSystem. ONE diagram of the two
      named moves agents keep conflating: ClusterRoute (A —
      where the session lives; realised by MemNetLanMcpFront)
      versus SliceHandCarry (B — explicit copy into another
      session). SHALL NOT duplicate ServeBackend / registry
      here. SHALL NOT be a live hop. SHALL NOT ship
      import_slice(from_url). Caps survive both moves.
      inventOnly; implemented=false; no SemVer. tip≠face.
      Public operator text: SysteMirage only.
    */
    part clusterRoute : ClusterRoute;
    part sliceHandCarry : SliceHandCarry;
    attribute insideMemNetSystem : Boolean = false;
    attribute tipIsFace : Boolean = false;
    attribute isSysmlEdgeProduct : Boolean = false;
    attribute inventOnly : Boolean = true;
    attribute implemented : Boolean = false;
    attribute codeApproved : Boolean = false;
    attribute noSemVerBump : Boolean = true;
    attribute clusterIsWhereSessionLives : Boolean = true;
    attribute sliceIsExplicitCopy : Boolean = true;
    attribute liveHop : Boolean = false;
    attribute importSliceAcrossHosts : Boolean = false;
    attribute importSliceFromUrl : Boolean = false;
    attribute sharedGraphDb : Boolean = false;
    attribute truncationFlagsSurviveBothMoves : Boolean = true;
    attribute clippedMustNotLookComplete : Boolean = true;
    attribute commitGateOnOwningServe : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_10_SliceHandCarryAcrossServes;
  }

  part sliceHandCarry : SliceHandCarry;
  part twoMoves : MemNetTwoMoves;

  // =====================================================================
  // DEPLOYMENT ROLES (generic; owner 2026-12-22 "generic the devices").
  // Roles, not machines: gateway host, serve node, store node, agent
  // host, tailnet transport. Outside MemNetSystem. The one example
  // configuration that names real machines is InkMirageExampleDeployment.
  // =====================================================================

  part def TailnetTransport {
    doc /*
      The private network between deployment hosts. Listeners bind
      loopback or the tailnet by default (MN-REQ-06.12, MN-REQ-06.22);
      a node that does not hold the store reaches the store node's serve
      over it (MN-REQ-06.27.1). Addresses are deployment values.
    */
    attribute loopbackOrTailnetOnly : Boolean = true;
    attribute carriesStoreRequests : Boolean = true;
  }

  part def AgentHost {
    doc /*
      Role: a host that runs agents or desk products as MemNet clients.
      On a product deployment its clients reach a serve only through the
      gateway host (MN-REQ-06.22); in-process and tcp are dev modes.
    */
    attribute reachesServeOnlyThroughGateway : Boolean = true;
    port gatewayOut : RoutedMcpCallOutPort;
  }

  part def GatewayHostRole {
    doc /*
      Role: the host of the one product gateway, the front desk
      (MemNetProductGateway, MN-REQ-06.22) and, in the ops fleet, of the
      one MemNet tip/ops MCP (DropletHost, MN-REQ-06.6). Routes each call
      to the serve node that owns the session.
    */
    part gateway : MemNetProductGateway;
    part fleetHost : DropletHost;
    attribute oneFrontDesk : Boolean = true;
    port agentIn : RoutedMcpCallInPort;
    port backendOut : RoutedMcpCallOutPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk;
  }

  part def ServeNodeRole {
    doc /*
      Role: a host that runs a memnet serve (ServeBackend) with its own
      session registry and owns the sessions placed on it. A serve node
      that does not hold the expired-session store declares the store
      node's serve as its remote store (MN-REQ-06.27.1, MN-REQ-06.27.4).
    */
    part backend : ServeBackend;
    part service : MemNetDeviceHost;
    attribute ownsItsSessions : Boolean = true;
    attribute holdsExpiredStore : Boolean = false;
    port gatewayIn : RoutedMcpCallInPort;
    port storeOut : SessionSnapshotOutPort;
  }

  part def StoreNodeRole :> ServeNodeRole {
    doc /*
      Role: the one serve node of a deployment that holds the shared
      expired-session store (SharedExpiredSessionStore, MN-REQ-06.27).
      Its serve is the only process that reads or writes the store
      directory; other serve nodes reach it through that serve over the
      tailnet (MN-REQ-06.27.1). A single-node deployment is its own
      store node (MN-REQ-06.27.4).
    */
    part expiredStore : SharedExpiredSessionStore;
    attribute :>> holdsExpiredStore = true;
    port storeIn : SessionSnapshotInPort;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore;
  }

  part def MemNetDeployment {
    doc /*
      Generic deployment: agent hosts call the one gateway host, which
      routes to serve nodes; every serve node's expire-save and
      evict-save land in the one store node; hops between hosts run over
      the tailnet transport. A single-node deployment has one serve node
      that is also the store node.
    */
    part agentHosts : AgentHost[0..*];
    part gatewayHost : GatewayHostRole;
    part serveNodes : ServeNodeRole[0..*];
    part storeNode : StoreNodeRole;
    part tailnet : TailnetTransport;
    attribute oneStorePerDeployment : Boolean = true;
    attribute oneFrontDesk : Boolean = true;

    connection agentsToGateway : RoutedMcpCallFlow {
      doc /* Agent hosts and desks reach serves only through the gateway. */
      end port source ::> agentHosts.gatewayOut;
      end port sink ::> gatewayHost.agentIn;
    }
    connection gatewayToServeNodes : RoutedMcpCallFlow {
      doc /* The gateway forwards a call to the owning serve node. */
      end port source ::> gatewayHost.backendOut;
      end port sink ::> serveNodes.gatewayIn;
    }
    connection gatewayToStoreNode : RoutedMcpCallFlow {
      doc /* The store node is a serve node too and can own sessions. */
      end port source ::> gatewayHost.backendOut;
      end port sink ::> storeNode.gatewayIn;
    }
    connection serveNodesToStore : SessionSnapshotFlow {
      doc /* Expire-save, evict-save and recall go to the store node's serve (MN-REQ-06.27.1). */
      end port source ::> serveNodes.storeOut;
      end port sink ::> storeNode.storeIn;
    }
  }

  part deployment : MemNetDeployment;

  // =====================================================================
  // EXAMPLE CONFIGURATION (SysteMirage lab). NOT product values: the only
  // place in the model that names lab machines, addresses and paths.
  // Read from repo docs and the model history; checked read-only on
  // the live hosts on 2026-12-28.
  // =====================================================================

  part def InkMirageExampleDeployment :> MemNetDeployment {
    doc /*
      EXAMPLE ONLY. Checked read-only on the live hosts on 2026-12-28:
      deployed memnet-llm 0.23.1 on the gateway, mcp-http and both
      serve nodes. Gateway host: the droplet, gateway on loopback
      127.0.0.1:18770 (product_gateway.py DEFAULT_PORT = 18770;
      docs/operations/product-gateway-contract.md sample bind/port),
      mcp-http on 127.0.0.1:18766 (README default). Serve nodes:
      pi-serve 100.118.79.40:18765 and pi-labour 100.71.172.111:18765.
      The gateway registry still lists backend pi-endleaf
      100.118.79.40:18795 (same host as pi-serve, other port): a
      leftover with no listener, being removed by ops. Store node:
      pi-labour 100.71.172.111:18765, store directory
      /srv/labraid/memnet-expired on the RAID mounted at
      /srv/labraid (docs/operations/shared-expire-store.md). Agent
      host: the bot box running the desk and MCP clients.
      The SysMLEdge face's direct TCP link to pi-serve 100.118.79.40:18765
      (MEMNET_MCP_TRANSPORT=tcp), recorded on 2026-12-28, is RETIRED (owner
      decision 2026-12-30): the online MemNet has no fences between accounts;
      users reach it only through a SysteMirage product. SysMLEdge SHALL use the
      product gateway. Specified, not implemented.
    */
    attribute exampleOnly : Boolean = true;
    attribute gatewayHostName : String = "droplet";
    attribute gatewayListen : String = "127.0.0.1:18770";
    attribute mcpHttpListen : String = "127.0.0.1:18766";
    attribute serveNodeNames : String = "pi-serve,pi-labour";
    attribute serveNodeAddresses : String = "100.118.79.40:18765,100.71.172.111:18765";
    attribute leftoverRegistryBackend : String = "pi-endleaf 100.118.79.40:18795, no listener, being removed by ops";
    attribute deployedVersion : String = "0.23.1";
    attribute deployedCheckedOn : String = "2026-12-28";
    attribute sysmlEdgeFaceTransport : String = "product gateway; direct TCP to pi-serve 100.118.79.40:18765 retired 2026-12-30";
    attribute sysmlEdgeGatewayMove : String = "required; decided 2026-12-30; specified, not implemented";
    attribute storeNodeName : String = "pi-labour";
    attribute storeNodeAddress : String = "100.71.172.111:18765";
    attribute expiredStorePath : String = "/srv/labraid/memnet-expired";
    attribute raidMount : String = "/srv/labraid";
    attribute agentHostName : String = "bot box";
  }

  part inkMirageExample : InkMirageExampleDeployment;

  // =====================================================================
  // PRODUCT USAGE VIEW (SysteMirage lab, checked read-only 2026-12-28,
  // owner card t470s2210). How each SysteMirage product uses MemNet today.
  // Records facts; changes no requirement.
  // =====================================================================

  part def ProductMemNetUsage {
    doc /*
      One product's use of MemNet: how it connects (transport), its
      gateway product entry, its session layout or schema, the graph
      reads it uses, and whether that MemNet use is on by default.
    */
    attribute product : String;
    attribute transport : String;
    attribute gatewayProduct : String;
    attribute sessionLayout : String;
    attribute graphReads : String;
    attribute onByDefault : Boolean;
    attribute note : String;
  }

  part def InkMirageProductUsage {
    doc /*
      Per-product usage view of the SysteMirage lab deployment, checked
      read-only on 2026-12-28 against the live services and each
      product's code. inkmiragian does not use MemNet.
    */
    part sysmlEdge : ProductMemNetUsage {
      attribute :>> product = "SysMLEdge";
      attribute :>> transport = "HTTP to the product gateway (required 2026-12-30; specified, not implemented). Formerly direct TCP to pi-serve 100.118.79.40:18765 (MEMNET_MCP_TRANSPORT=tcp), recorded 2026-12-28: RETIRED (owner decision 2026-12-30): the online MemNet has no fences between accounts; users reach it only through a SysteMirage product.";
      attribute :>> gatewayProduct = "sysmledge (configured on the gateway; required for the face since 2026-12-30)";
      attribute :>> sessionLayout = "SysML session map: SCHEMA PKG, PRT, REQ, CST, POR, CON, TSK, USR (MEMNET_MAP_FILE), plus built-in EDG";
      attribute :>> graphReads = "pin_map (desk reads, pin walk), gql_read";
      attribute :>> onByDefault = true;
      attribute :>> note = "MemNet is the desk graph engine. Direct serve link retired 2026-12-30; move to the gateway is specified, not implemented.";
    }
    part datumleaf : ProductMemNetUsage {
      attribute :>> product = "Datumleaf";
      attribute :>> transport = "HTTP to the gateway 127.0.0.1:18770/gateway";
      attribute :>> gatewayProduct = "datumleaf";
      attribute :>> sessionLayout = "one session per part: SCHEMA PART, REC, LINK, EVT, HEAD; links as edges to PROXY nodes; catalog session: PART, SRC, EVT, HEAD";
      attribute :>> graphReads = "read list; neighbours, traverse and path are answered by Datumleaf over read list";
      attribute :>> onByDefault = true;
      attribute :>> note = "Mirror on (DATUMLEAF_MEMNET=1). DATUMLEAF_SPEC_STORE=memnet is off, so the spec store stays hybrid (SQLite authority, MemNet cache). Client pins MemNet v0.23.0.";
    }
    part endleaf : ProductMemNetUsage {
      attribute :>> product = "Endleaf";
      attribute :>> transport = "HTTP to the gateway 127.0.0.1:18770/gateway, house syson, routed to pi-serve";
      attribute :>> gatewayProduct = "endleaf";
      attribute :>> sessionLayout = "one session per document: SCHEMA TitleBlock, CheckPlan, Section, Paragraph, Figure, Sheet, Table, TableRow, Equation, BibItem, LatexPart and chunks";
      attribute :>> graphReads = "pin_map, read list";
      attribute :>> onByDefault = true;
      attribute :>> note = "Document store (ENDLEAF_DOCUMENTS_ENABLED=1).";
    }
    part atelier : ProductMemNetUsage {
      attribute :>> product = "Atelier";
      attribute :>> transport = "HTTP to the gateway (ATELIER_MEMNET_GATEWAY_URL)";
      attribute :>> gatewayProduct = "atelier";
      attribute :>> sessionLayout = "one MemNet session per Atelier session plus one account session: SCHEMA AtSession, Counter, Row, Grant, Summary, Pending";
      attribute :>> graphReads = "pin_map, read list";
      attribute :>> onByDefault = false;
      attribute :>> note = "ATELIER_STORE defaults to sqlite; ATELIER_STORE_MEMNET_ACCOUNTS lists accounts moved to MemNet. Both unset on live.";
    }
    attribute inkmiragianUsesMemNet : Boolean = false;
    attribute checkedOn : String = "2026-12-28";
  }

  part inkMirageProductUsage : InkMirageProductUsage;
}
