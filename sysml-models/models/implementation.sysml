/*
  MemNet implementation allocate — SSOT parts → live code in this checkout.

  One Hatch wheel (memnet-llm) for many hosts (gateway host + serve nodes).
  MemNet MCP module = tip/ops (tip≠face). Cousin sysmledge is NOT
  allocated here (thisRepoHasProductFace=false; mustNotInventUploadBind).
  Not N-server federation (#47). LAN MCP front catalogue (#191) stays
  invent-only (MemNetLanMcpFront / ClusterRoute / SnapshotHandCarry).
  SliceHandCarry (#47 cousin / MN-REQ-06.10) is invent-only; MUST NOT
  allocate a Python path for that copy. MemNetProductGateway
  (MN-REQ-06.12) is the shipped memnet-mcp capability and IS allocated.
*/
package MemNetImplementation {
  private import ScalarValues::*;
  private import MemNetRequirements::*;
  private import MemNet::*;

  allocation def SoftwareAllocate {
    doc /*
      Logical SysML part (SSOT) → code module on disk.
      Source end = logical; target end = code. Many hosts bind the
      same wheel; hosts are not extra packages.
    */
    end logical;
    end code;
  }

  part def CodeModule {
    doc /*
      Live Python module or package directory in this repo.
      Tracking record: implemented=true and inThisRepo=true means
      the path exists here; track=true means honesty tests watch it.
    */
    attribute path : String;
    attribute pyName : String;
    attribute implemented : Boolean = true;
    attribute inThisRepo : Boolean = true;
    attribute track : Boolean = true;
  }

  part def ImplementationTracker {
    doc /*
      Implementation ledger. Each SoftwareAllocate row tracks one
      SSOT part to a live path. Derived map:
      docs/case-studies/ssot-to-code-allocate-map.md
      Cue TSK_model_alloc / qname=MemNetImplementation. A missing
      path fails honesty tests — that is the tracker. MUST NOT
      track cousin sysmledge (sysmlEdgeTracked=false).
    */
    attribute trackAllocateRows : Boolean = true;
    attribute mapPath : String = "docs/case-studies/ssot-to-code-allocate-map.md";
    attribute sysmlEdgeTracked : Boolean = false;
    attribute missingPathFailsCi : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_7_SsotToCodeAllocate;
  }

  // ----- Wheel (one package, many hosts) -----

  part def CoreLibraryMod {
    attribute path : String = "parts/common/memnet/memnet";
    attribute pyName : String = "memnet";
    attribute hatchTarget : String = "parts/common/memnet/memnet";
    attribute implemented : Boolean = true;
    attribute inThisRepo : Boolean = true;
    attribute track : Boolean = true;
  }

  part def McpServerMod {
    doc /*
      memnet-mcp console: memnet_mcp.entry:main, which checks the [mcp]
      extra (anyio, then mcp.server.fastmcp, then uvicorn; the extra
      declares each module memnet_mcp imports, issue #372) before it parses any
      argument and then runs memnet_mcp.server main (MN-REQ-06.18). A
      missing module gives one stderr line, @ERR: mcp_extra_missing|...;
      install with: pip install 'memnet-llm[mcp]', and exit 2, for every
      transport and for --help (tests/test_mcp_extra_missing.py).
      Streamable-http is stateless with JSON replies (FastMCP
      stateless_http, json_response; MN-REQ-06.19): a restart drops no
      MCP session. Every tool reply lists the @ERR lines in errors and
      the @WRN lines in warnings (MN-REQ-06.26, #19).
      Tip/ops engine face. MUST NOT be taught as product invent face
      (tipIsFace=false).
    */
    attribute path : String = "parts/memnet-mcp/software/memnet_mcp/server.py";
    attribute pyName : String = "memnet_mcp.server";
    attribute consoleEntry : String = "memnet_mcp.entry:main";
    attribute entryPyName : String = "memnet_mcp.entry";
    attribute mcpExtraHint : String = "pip install 'memnet-llm[mcp]'";
    attribute errMcpExtraMissing : String = "mcp_extra_missing";
    attribute mcpExtraMissingExit : Integer = 2;
    attribute extraCheckBeforeArgs : Boolean = true;
    attribute everyTransportNeedsExtra : Boolean = true;
    attribute statelessHttp : Boolean = true;
    attribute jsonResponse : Boolean = true;
    attribute replyListsErrors : Boolean = true;
    attribute replyListsWarnings : Boolean = true;
    attribute tipIsFace : Boolean = false;
    attribute implemented : Boolean = true;
    attribute inThisRepo : Boolean = true;
    attribute track : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_18_McpExtraFailFast;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_19_RestartSafeTransport;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_26_McpWarningsList;
  }

  part def MemNetLlmWheel {
    doc /*
      Hatch memnet-llm. Droplet and device hosts instantiate this
      same wheel. MUST NOT nest a SysMLEdge product face in the wheel.
    */
    part core : CoreLibraryMod;
    part mcp : McpServerMod;
    attribute hatchPackage : String = "memnet-llm";
    attribute hatchCorePackage : String = "parts/common/memnet/memnet";
    attribute hatchMcpPackage : String = "parts/memnet-mcp/software/memnet_mcp";
    attribute consoleMemnet : String = "memnet.serve_client:main";
    attribute consoleMemnetMcp : String = "memnet_mcp.entry:main";
    attribute oneWheelManyHosts : Boolean = true;
    attribute sysmlEdgeInWheel : Boolean = false;
    attribute track : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_7_SsotToCodeAllocate;
  }

  // ----- Engine modules (names match SysML part defs) -----

  part def InProcessEngineMod {
    attribute path : String = "parts/common/memnet/memnet/in_process_engine.py";
    attribute pyName : String = "memnet.in_process_engine";
  }
  part def TcpServeBridgeMod {
    attribute path : String = "parts/common/memnet/memnet/serve.py";
    attribute pyName : String = "memnet.serve";
  }
  part def ServeDaemonMod {
    attribute path : String = "parts/common/memnet/memnet/serve.py";
    attribute pyName : String = "memnet.serve";
  }
  part def AdminUsageReportMod {
    doc /* Admin-only serve usage report (MN-REQ-06.11); not agent MCP. */
    attribute path : String = "parts/common/memnet/memnet/admin_usage.py";
    attribute pyName : String = "memnet.admin_usage";
  }
  part def VerbUsageMod {
    doc /*
      Per-verb usage counters (MN-REQ-06.21): record() once per request,
      the per-request rows-touched ContextVar, snapshot() for the verbs
      object and reset() for tests. request_log.finish, run_argv,
      admin_usage, the session verb-usage command and MCP serve_status
      call it. Runtime tests: tests/test_verb_usage.py.
    */
    attribute path : String = "parts/common/memnet/memnet/verb_usage.py";
    attribute pyName : String = "memnet.verb_usage";
    attribute implemented : Boolean = true;
  }
  part def SafeUpgradeMod {
    doc /*
      Serve drain, manifest, startup restore, and retire (MN-REQ-06.14).
      Start-up restore from the newest valid snapshot set, checkpoint or
      upgrade-prepare, on every start (MN-REQ-06.17; restore_candidates,
      restore_manifest, startup_restore_or_exit; runtime tests
      tests/test_restart_restore.py, tests/test_safe_upgrade.py). Retire
      is an audit mark; a retired manifest stays a candidate.
    */
    attribute path : String = "parts/common/memnet/memnet/upgrade.py";
    attribute pyName : String = "memnet.upgrade";
    attribute implemented : Boolean = true;
    attribute restoresCheckpointSet : Boolean = true;
    attribute restoresUpgradeSet : Boolean = true;
    attribute tieGoesToUpgrade : Boolean = true;
    attribute retiredStaysCandidate : Boolean = true;
    attribute laterRestartRestores : Boolean = true;
    attribute preflightBeforeLoad : Boolean = true;
    attribute warnRestoreFallback : String = "restore_fallback";
    attribute fallbackIsLoud : Boolean = true;
    attribute statRestoreSource : String = "restore_source";
    attribute printsRestoreSource : Boolean = true;
    attribute noneValidExit : Integer = 3;
    attribute noCandidateSkipped : Boolean = true;
    attribute loadFailureFallsBack : Boolean = false;
    attribute emptyNewestSetWins : Boolean = true;
    attribute retireOnlyUpgradeSource : Boolean = true;
    attribute writesCheckpointManifest : Boolean = false;

    perform action startRestore : MemNetBehaviour::RestartRestoreChoice;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_17_RestartRestoreNewestSet;
  }
  part def ServeRetryMod {
    doc /*
      Restart-safe client retry (MN-REQ-06.19). One READ / WRITE
      classification of serve requests (argv_kind, request_kind;
      unknown is WRITE), the serve_draining retry_after parse, the
      MEMNET_SERVE_RETRY_S budget and jittered backoff. The loop is
      ServePool.send (memnet/serve_pool.py); send_command, the product
      gateway and the memnet-mcp tcp client all go through it.
    */
    attribute path : String = "parts/common/memnet/memnet/serve_retry.py";
    attribute pyName : String = "memnet.serve_retry";
    attribute poolPath : String = "parts/common/memnet/memnet/serve_pool.py";
    attribute implemented : Boolean = true;
    attribute budgetEnv : String = "MEMNET_SERVE_RETRY_S";
    attribute defaultBudgetS : Real = 30.0;
    attribute backoffBaseS : Real = 0.1;
    attribute backoffCapS : Real = 2.0;
    attribute retriesNotDelivered : Boolean = true;
    attribute honoursRetryAfter : Boolean = true;
    attribute retriesReadAfterSend : Boolean = true;
    attribute replaysWriteAfterSend : Boolean = false;
    attribute unknownVerbIsWrite : Boolean = true;
    attribute gatewayProbeGate : Boolean = false;
    attribute nestedRetryLoops : Integer = 1;

    perform action retryChoice : MemNetBehaviour::ServeRetryChoice;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_19_RestartSafeTransport;
  }
  part def ServeCheckpointMod {
    doc /* Admin checkpoint of loaded sessions without drain (MN-REQ-06.15). */
    attribute path : String = "parts/common/memnet/memnet/checkpoint.py";
    attribute pyName : String = "memnet.checkpoint";
  }
  part def PersistMod {
    doc /*
      Live persist worker, stage 1 (MN-REQ-06.20; logical part
      PersistWorker in deploy.sysml): MEMNET_PERSIST config (refused at
      start when invalid), the memnet-persist thread and its watchdog,
      copy-on-write capture under the session lock only, off-lock emit,
      verify and atomic writes to <live>/<sid>/ through the PersistIO
      seam, STATE.json, live dir removal, failure backoff, the SIGTERM /
      SIGINT drain and the @STAT: persist lines. Started by serve.py
      after start-up restore; off starts nothing.
      Live candidate in start-up restore: SafeUpgradeMod (upgrade.py,
      PR 4, MN-REQ-06.17 (13)) reads the live dir before the worker
      starts; the worker adopts sessions restored from their own base
      without a rewrite.
    */
    attribute path : String = "parts/common/memnet/memnet/persist.py";
    attribute pyName : String = "memnet.persist";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist;
  }
  part def SnapshotAclMod {
    doc /*
      Session ACL in session save / load (MN-REQ-06.16): the #@ACL:
      line and @SNAP version 2 in snapshot.py. The shared ACL serialiser
      is acl.py (also used by the upgrade passport); the bind stores a
      SHA-256 lease digest there. Snapshot and manifest writes go through
      atomic_file.py (0600 temp, fsync, rename).
    */
    attribute path : String = "parts/common/memnet/memnet/snapshot.py";
    attribute pyName : String = "memnet.snapshot";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_16_SnapshotAcl;
  }
  part def CliFacadeMod {
    doc /*
      The memnet console script is memnet.serve_client:main: a call it
      forwards to a running serve does not import this module (typer,
      pydantic, graphglot); a call run in this process does. memnet.cli:main
      stays and does the same.
    */
    attribute path : String = "parts/common/memnet/memnet/cli.py";
    attribute pyName : String = "memnet.cli";
    attribute consoleEntry : String = "memnet.serve_client:main";
  }
  part def SessionLifecycleMod {
    doc /*
      Live session limits (MN-REQ-05.6): set_session_limits in session.py; the
      #@LIM: line and the effective byte budget in snapshot.py; the row cap in
      mem_store.py; CLI session limits / set-limits in cli.py.
      Session copy (MN-REQ-01.11): copy_session in snapshot.py (frozen view to a
      new entry), claim_slot keep= in session.py, MemStore.load_copied_rows,
      CLI session copy in cli.py, MCP session_copy.
    */
    attribute path : String = "parts/common/memnet/memnet/session.py";
    attribute pyName : String = "memnet.session";

    satisfy MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_6_LiveSessionLimits;
    satisfy MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_11_SessionCopy;
  }
  part def GraphStoreMod {
    attribute path : String = "parts/common/memnet/memnet/mem_store.py";
    attribute pyName : String = "memnet.mem_store";
  }
  part def MemStoreMod {
    doc /* Backing store aliased with GraphStore (system-design-notes). */
    attribute path : String = "parts/common/memnet/memnet/mem_store.py";
    attribute pyName : String = "memnet.mem_store";
  }
  part def WhereRangeCompare {
    doc /*
      Implemented (MN-REQ-14.1; gql.py _RANGE_OPS). < > <= >= on SET and
      DELETE WHERE, never on id. Verify MN-VER-14-S01; tests
      tests/test_range_where.py, tests/test_sysml_range_where_id_index.py.
    */
    attribute implemented : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_1_WhereRangeComparison;
  }

  part def RaisedSessionRowCap {
    doc /*
      Implemented (MN-REQ-14.5; config.py max_rows_raised). A session may
      opt in to the ceiling in MEMNET_MAX_ROWS_RAISED; off when unset. The
      Pi deployment sets MEMNET_MAX_ROWS=100000 and 50000 here (deploy.sysml
      CapsPolicy piDeployment*). Tests tests/test_raised_row_cap.py.
    */
    attribute implemented : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_5_RaisableSessionRecordCap;
  }

  part def ValueCap32k {
    doc /*
      Implemented (MN-REQ-14.9; config.py max_value_bytes 32768, enforced
      through snapshot.py and tag_map.py). Tests tests/test_value_cap_32k.py.
    */
    attribute implemented : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_9_ValueCap32k;
  }

  part def CapsPolicyMod {
    attribute path : String = "parts/common/memnet/memnet/config.py";
    attribute pyName : String = "memnet.config";
  }
  part def CapsAclMod {
    doc /* CapsPolicy ACL who / pin_map-vs-mutate / scope (acl.py). */
    attribute path : String = "parts/common/memnet/memnet/acl.py";
    attribute pyName : String = "memnet.acl";
  }
  part def GqlCodecMod {
    attribute path : String = "parts/common/memnet/memnet/gql_codec.py";
    attribute pyName : String = "memnet.gql_codec";
  }
  part def ProductGqlGateMod {
    doc /* Product gate + leftover lowering (memnet.gql); not GraphGlot parse. */
    attribute path : String = "parts/common/memnet/memnet/gql.py";
    attribute pyName : String = "memnet.gql";
  }
  part def GraphGlotParseFrontMod {
    attribute path : String = "parts/common/memnet/memnet/gql_parse_front.py";
    attribute pyName : String = "memnet.gql_parse_front";
  }
  part def MutateGateMod {
    attribute path : String = "parts/common/memnet/memnet/mutate_gate.py";
    attribute pyName : String = "memnet.mutate_gate";
  }
  part def PinMapComposerMod {
    doc /* PinMapShapedRead + BoundedMatchFind (FindResult). */
    attribute path : String = "parts/common/memnet/memnet/pin_map_composer.py";
    attribute pyName : String = "memnet.pin_map_composer";
  }
  part def PeakLMod {
    attribute path : String = "parts/common/memnet/memnet/peak_l.py";
    attribute pyName : String = "memnet.peak_l";
  }
  part def SameThingAbsorbMod {
    attribute path : String = "parts/common/memnet/memnet/same_thing_absorb.py";
    attribute pyName : String = "memnet.same_thing_absorb";
  }
  // ImportAbsorbMod (memnet.import_absorb) and CheapLlmImportGuardMod
  // (memnet.cheap_llm_import_guard) were deleted with import-slice in 1.0 (#375).
  // PinMapIngestMod (memnet.pin_map_ingest) and CatalogSnapMod
  // (memnet.catalog_snap) were deleted in 1.0 (#377): MemNet keeps no SysML reader.
  part def PinMapExportMod {
    attribute path : String = "parts/common/memnet/memnet/pin_map_export.py";
    attribute pyName : String = "memnet.pin_map_export";
  }
  part def SchemaRegistryMod {
    attribute path : String = "parts/common/memnet/memnet/tag_map.py";
    attribute pyName : String = "memnet.tag_map";
  }
  part def SnapshotStoreMod {
    attribute path : String = "parts/common/memnet/memnet/snapshot.py";
    attribute pyName : String = "memnet.snapshot";
  }
  part def HousekeepSettleMod {
    doc /* stats, stale_counts, dangling_rows, prune_rows; policy verbs removed in 1.0 (#375). */
    attribute path : String = "parts/common/memnet/memnet/housekeep.py";
    attribute pyName : String = "memnet.housekeep";
  }
  part def ProxyNodeMod {
    doc /* PROXY shape check, one-hop follow, dangling-proxy scan (MN-REQ-15). */
    attribute path : String = "parts/common/memnet/memnet/proxy.py";
    attribute pyName : String = "memnet.proxy";
  }
  part def CrossSessionWalkMod {
    doc /* Opt-in pin_map walk across sessions: links, hop read, walk (MN-REQ-15.1, #442). */
    attribute path : String = "parts/common/memnet/memnet/cross_session.py";
    attribute pyName : String = "memnet.cross_session";
  }

  // ----- MCP surface modules -----

  part def McpFacadeMod {
    attribute path : String = "parts/memnet-mcp/software/memnet_mcp/server.py";
    attribute pyName : String = "memnet_mcp.server";
  }
  part def McpServeBridgeMod {
    attribute path : String = "parts/memnet-mcp/software/memnet_mcp/client.py";
    attribute pyName : String = "memnet_mcp.client";
  }
  part def McpHttpTransportMod {
    doc /* Opt-in streamable-http; Multitask shared store with TCP. */
    attribute path : String = "parts/memnet-mcp/software/memnet_mcp/http_transport.py";
    attribute pyName : String = "memnet_mcp.http_transport";
  }
  part def ProductGatewayMod {
    doc /* Product gateway on memnet-mcp (MN-REQ-06.12). Not mn_tip_. */
    attribute path : String = "parts/memnet-mcp/software/memnet_mcp/product_gateway.py";
    attribute pyName : String = "memnet_mcp.product_gateway";
    attribute tipIsFace : Boolean = false;
    attribute reusesTipBearer : Boolean = false;
  }

  // ----- Cousin product face: NOT in this repo -----

  part def CousinSysMLEdgeNotInRepo {
    doc /*
      Product invent face is sysmledge (cousin). This MemNet checkout
      MUST NOT allocate or invent that upload/bind path.
    */
    attribute pyName : String = "sysmledge";
    attribute implemented : Boolean = false;
    attribute inThisRepo : Boolean = false;
    attribute track : Boolean = false;
    attribute mustNotInventUploadBind : Boolean = true;
  }

  // ----- Usages -----

  part wheel : MemNetLlmWheel;
  part inProcessMod : InProcessEngineMod;
  part tcpMod : TcpServeBridgeMod;
  part serveDaemonMod : ServeDaemonMod;
  part adminUsageMod : AdminUsageReportMod;
  part verbUsageMod : VerbUsageMod;
  part safeUpgradeMod : SafeUpgradeMod;
  part serveCheckpointMod : ServeCheckpointMod;
  part persistMod : PersistMod;
  part serveRetryMod : ServeRetryMod;
  part snapAclMod : SnapshotAclMod;
  part cliMod : CliFacadeMod;
  part sessionsMod : SessionLifecycleMod;
  part storeMod : GraphStoreMod;
  part memStoreMod : MemStoreMod;
  part capsMod : CapsPolicyMod;
  part capsAclMod : CapsAclMod;
  part gqlMod : GqlCodecMod;
  part gqlPyMod : ProductGqlGateMod;
  part parseFrontMod : GraphGlotParseFrontMod;
  part mutateMod : MutateGateMod;
  part pinMapMod : PinMapComposerMod;
  part peakLMod : PeakLMod;
  part sameThingMod : SameThingAbsorbMod;
  part exportMod : PinMapExportMod;
  part schemaMod : SchemaRegistryMod;
  part snapMod : SnapshotStoreMod;
  part housekeepMod : HousekeepSettleMod;
  part proxyMod : ProxyNodeMod;
  part crossSessionMod : CrossSessionWalkMod;
  part mcpFacadeMod : McpFacadeMod;
  part mcpBridgeMod : McpServeBridgeMod;
  part mcpHttpMod : McpHttpTransportMod;
  part productGatewayMod : ProductGatewayMod;
  part sysmlEdgeAbsent : CousinSysMLEdgeNotInRepo;
  part tracker : ImplementationTracker;

  // ----- Allocations (SSOT → code) -----

  allocation coreToWheel : SoftwareAllocate {
    end logical ::> memNetSystem.core;
    end code ::> wheel.core;
  }
  allocation mcpToWheel : SoftwareAllocate {
    doc /* Fleet MemNet MCP = tip/ops module; not sysmledge. */
    end logical ::> memNetSystem.mcp;
    end code ::> wheel.mcp;
  }
  allocation fleetToWheel : SoftwareAllocate {
    doc /* One wheel, many hosts (gateway host + serve nodes). */
    end logical ::> opsFleet;
    end code ::> wheel;
  }
  allocation dropletServiceToCore : SoftwareAllocate {
    end logical ::> opsFleet.droplet.memnet.core;
    end code ::> wheel.core;
  }
  allocation dropletMcpToTip : SoftwareAllocate {
    end logical ::> opsFleet.droplet.memnet.mcp;
    end code ::> wheel.mcp;
  }
  allocation deviceServiceToCore : SoftwareAllocate {
    end logical ::> opsFleet.devices.service;
    end code ::> wheel.core;
  }

  allocation inProcessToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess;
    end code ::> inProcessMod;
  }
  allocation tcpToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.tcp;
    end code ::> tcpMod;
  }
  allocation tcpDaemonToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.tcp;
    end code ::> serveDaemonMod;
  }
  allocation adminUsageToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.tcp.adminUsage;
    end code ::> adminUsageMod;
  }
  allocation verbUsageToMod : SoftwareAllocate {
    doc /* Per-verb usage counters, in-process and on memnet-serve (MN-REQ-06.21). */
    end logical ::> memNetSystem.core.transport.inProcess.verbUsage;
    end code ::> verbUsageMod;
  }
  allocation safeUpgradeToMod : SoftwareAllocate {
    doc /* Drain, manifest, startup restore (newest valid set, MN-REQ-06.17), and retire on memnet-serve. */
    end logical ::> memNetSystem.core.transport.tcp.safeUpgrade;
    end code ::> safeUpgradeMod;
  }
  allocation serveRetryToMod : SoftwareAllocate {
    doc /* Client pause through a serve restart or drain; never replays a write (MN-REQ-06.19). */
    end logical ::> memNetSystem.core.transport.tcp.clientRetry;
    end code ::> serveRetryMod;
  }
  allocation serveCheckpointToMod : SoftwareAllocate {
    doc /* Per-session checkpoint snaps on memnet-serve. Not agent MCP. */
    end logical ::> memNetSystem.core.transport.tcp.serveCheckpoint;
    end code ::> serveCheckpointMod;
  }
  allocation persistWorkerToMod : SoftwareAllocate {
    doc /* Live persist worker on memnet-serve (MN-REQ-06.20). On by default; specified, not implemented. */
    end logical ::> memNetSystem.core.transport.tcp.persistWorker;
    end code ::> persistMod;
  }
  allocation snapshotAclToMod : SoftwareAllocate {
    doc /* Session ACL in snapshot save / load (MN-REQ-06.16). */
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.snap;
    end code ::> snapAclMod;
  }
  allocation cliToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.cli;
    end code ::> cliMod;
  }
  allocation sessionsToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions;
    end code ::> sessionsMod;
  }
  allocation storeToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.store;
    end code ::> storeMod;
  }
  allocation memStoreToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.store;
    end code ::> memStoreMod;
  }
  allocation capsToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.caps;
    end code ::> capsMod;
  }
  allocation capsAclToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.caps;
    end code ::> capsAclMod;
  }
  allocation gqlToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.gqlWire;
    end code ::> gqlMod;
  }
  allocation parseFrontToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.gqlWire.parseFront;
    end code ::> parseFrontMod;
  }
  allocation productGateToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.gqlWire.productGate;
    end code ::> gqlPyMod;
  }
  allocation schemaToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.schema;
    end code ::> schemaMod;
  }
  allocation snapToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.snap;
    end code ::> snapMod;
  }
  allocation housekeepToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.housekeep;
    end code ::> housekeepMod;
  }
  allocation proxyNodeToMod : SoftwareAllocate {
    doc /* PROXY fixed tag write shape check (MN-REQ-15). */
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.schema;
    end code ::> proxyMod;
  }
  allocation followProxyToMod : SoftwareAllocate {
    doc /* query follow / follow_proxy one hop; dangling-proxy scan for housekeep (MN-REQ-15). */
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.recallCommit.recall.shapedRead;
    end code ::> proxyMod;
  }
  allocation crossSessionWalkToMod : SoftwareAllocate {
    doc /* pin_map --cross-hops walk and --cross-seed hop read (MN-REQ-15.1, #442). */
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.recallCommit.recall.shapedRead;
    end code ::> crossSessionMod;
  }
  allocation mutateToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.recallCommit.commit.mutate;
    end code ::> mutateMod;
  }
  allocation sameThingToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.recallCommit.commit.sameThing;
    end code ::> sameThingMod;
  }
  allocation pinMapToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.recallCommit.recall.shapedRead.pinMap;
    end code ::> pinMapMod;
  }
  allocation findToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.recallCommit.recall.shapedRead.find;
    end code ::> pinMapMod;
  }
  allocation peakLToMod : SoftwareAllocate {
    end logical ::> memNetSystem.core.transport.inProcess.memory.sessions.recallCommit.recall.seed.peak;
    end code ::> peakLMod;
  }
  allocation exportToMod : SoftwareAllocate {
    end logical ::> memNetSystem.pinMaps.export;
    end code ::> exportMod;
  }
  allocation mcpToolsToMod : SoftwareAllocate {
    end logical ::> memNetSystem.mcp.tools;
    end code ::> mcpFacadeMod;
  }
  allocation mcpToolsToServer : SoftwareAllocate {
    end logical ::> memNetSystem.mcp.tools;
    end code ::> wheel.mcp;
  }
  allocation mcpBridgeToMod : SoftwareAllocate {
    end logical ::> memNetSystem.mcp.bridge;
    end code ::> mcpBridgeMod;
  }
  allocation mcpHttpToMod : SoftwareAllocate {
    doc /* Streamable-http sibling of ServeBridge; Multitask shared store. */
    end logical ::> memNetSystem.multitask.sharedStore;
    end code ::> mcpHttpMod;
  }
  allocation productGatewayToMod : SoftwareAllocate {
    doc /* Shipped product gateway = the front desk (MN-REQ-06.22). #191 catalogue stays invent-only. */
    end logical ::> productGateway;
    end code ::> productGatewayMod;
  }

  // CousinSysMLEdge has no SoftwareAllocate in this package.

  // ----- Atelier-board asks (PROPOSAL; MN-REQ-14; 14.1, 14.3, 14.4, 14.9-14.15 implemented, 14.2 PARKED) -----
  // 14.9 to 14.12 are shipped with runtime tests (SessionByteBudget in snapshot.py,
  // BypassPathCaps in bypass_caps.py, SessionByteLedger in session_bytes.py; config.py holds the caps).
  // 14.1 and 14.4 are implemented (tests/test_range_where.py, tests/test_id_opaque_range.py,
  // tests/test_id_index.py, tests/test_id_index_perf.py);
  // 14.3 (typed walks) was removed in 1.0 (#376); 14.14 (bounded GQL read) was removed
  // too and restored by #440 (BoundedGqlRead); the adjacency index stays (tests/test_walk_index.py);
  // 14.5 is amended to an opt-in per-session raise (config.py effective_max_rows,
  // mem_store.py, session.py set_session_limits, snapshot.py, persist.py _full_limit);
  // 14.6-14.8 are PROPOSAL target only: no SoftwareAllocate, no CodeModule path.
  // 14.2 is PARKED.
  part def AtelierBoardAskPlan {
    doc /*
      Engine touch points for MN-REQ-14 (parts/common/memnet/memnet/;
      line numbers at the range-where-id-index combine). 14.1, 14.4 and
      14.9-14.12 are implemented and listed where they landed; 14.3 was
      implemented and removed in 1.0 (#376); the other
      items are where a later cut would land, and the tracker MUST NOT
      list those as implemented.
      14.1 range WHERE (implemented): parse gql.py::parse_where_clause (range on id
           refused unsupported_predicate, gql.py::_WhereParser._comparison), three-valued
           evaluation gql.py::_eval3; relationship WHERE ... DELETE
           RelDropRec gql.py::RelDropRec and gql.py::_parse_match, resolved in
           mutate_gate.py::MutateGate._resolve_edge_drop.
      14.2 paged reads (PARKED): config.py::DEFAULT_QUERY_MAX_ROWS cap; gql_parse_front.py::_FORBIDDEN.
      14.3 typed directed walks (removed in 1.0, #376; the verb and
           typed_walk.py are gone): the adjacency index in RecordTable
           (MemStore.typed_edges, verify_indexes adjacency check) and the
           order-exact rollback (MutateGate._roll_back) stay; node handles
           moved to handles.py (still taken by query follow).
      14.4 id index and linear load (implemented): RecordTable
           mem_store.py::RecordTable (high-water kept by clear(), mem_store.py::RecordTable._hw),
           match_nickname mem_store.py::MemStore.match_nickname, load_records mem_store.py::MemStore.load_records, snapshot load
           load_snapshot_rows mem_store.py::MemStore.load_snapshot_rows; #@IDHW: line
           snapshot.py::_idhw_line and load snapshot.py::_parse_idhw; cue by id
           (bounded_match_find) in pin_map_composer.py.
      14.5 record cap: config.py effective_max_rows / MEMNET_MAX_ROWS_RAISED; opt-in in session.py set_session_limits.
      14.6 id design (mint, tombstone, dup refusal): same index as 14.4.
      14.7 MCP surface: engine-side handle-to-id map; replies carry handles only.
      14.8 developer surface: separate listener/transport, own credential;
           replies carry real ids.
      14.9 value cap: config.py::Caps.max_value_bytes (4,096 -> 32,768 bytes) and line cap
           config.py::Caps.max_line_bytes (32,768 -> 135,168 = 4 x 32,768 + 4,096 bytes);
           mutate-time whole-line escaped-size line_bytes refusal; docs/cap-contract.md
           lines 153-158 change in the code PR (#238).
      14.10 per-session total-bytes cap (escaped snapshot line bytes): new knob
           MEMNET_MAX_SESSION_BYTES, default 163,840,000 (escaped
           snapshot line bytes); refusal limit_exceeded|session_bytes.
      14.11 bypass paths: bypass_caps.py (checkpoint, verify, rollback) used by
           cli.py delete and housekeep.py prune (import_absorb.py removed, #375); snapshot.py refuse_session_budget (save; write_snapshot runs
           the same check on its emitted lines, _refuse_emitted_budget) and
           refuse_snapshot_text_budget (load).
      14.12 incremental budget check: session_bytes.py (SessionBytes ledger,
           incremental_total, full_recount_total, check_budget) with a
           dirty journal on MemStore; wire.py join_payload via str.translate.
    */
    attribute implemented : Boolean = false;
    attribute parkedItems : String = "MN-REQ-14.2";
    attribute dependsOn : String = "MN-REQ-14.5 after MN-REQ-14.4 (14.4 implemented)";
    // No satisfy: implemented=false must not look done to a tracker.
  }

  // ----- Atelier-board target structure (PROPOSAL 14.5-14.8; MN-REQ-14) -----
  // Target design only: implemented=false, no SoftwareAllocate, no CodeModule
  // path, no satisfy. Each part traces to its MN-REQ-14 leaves by a plain
  // dependency targetTrace_<Part>_<Req>, which the tracker does not count.
  // Exception: IdIndex is implemented for 14.4 and satisfies it; its 14.6
  // part stays a target trace. (TypedWalk, implemented for 14.3, was
  // removed in 1.0 with the verb, #376.)

  part def IdIndex {
    doc /*
      Implemented (MN-REQ-14.4; RecordTable, mem_store.py::RecordTable, is
      MemStore._by_hid; tests tests/test_id_index.py,
      tests/test_id_index_perf.py). In-memory index by nickname
      fields['id'] to hid, kept on every dict mutator (rollback included;
      reindex(hid) after an in-place edit; verify_indexes() checks it);
      duplicate nicknames stay allowed (B-D2), so one nickname may map to
      several hids, in first-insert order. Rebuilt on load, never stored;
      reads return the same rows in the same order. Equality lookup only:
      an id is opaque identity, with no meaning from its value, order or
      sequence, and a range WHERE on id is refused (MN-REQ-14.1). Minted
      ids are unique among live rows and never minted again, even after a
      delete or a refused batch; for that only, RecordTable keeps a
      per-prefix high-water that is never lowered, clear() 
      (mem_store.py::RecordTable._hw). It persists through the snapshot "#@IDHW:"
      line only (snapshot.py::_idhw_line). Still target (MN-REQ-14.6): a real-id key, UUIDv7
      minting, tombstones and refusal of a duplicate or tombstoned id.
    */
    attribute implemented : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_4_IdIndexAndLinearLoad;
  }
  dependency targetTrace_IdIndex_14_6
    from IdIndex
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_6_IdDesign {
    doc /* PROPOSAL target trace; not a satisfy; tracker does not count it. */
  }

  part def TombstoneStore {
    doc /*
      PROPOSAL (MN-REQ-14.6 / 14.10). Id-only entries (id + deleted marker)
      in the index and the snapshot; a legacy snapshot loads with an empty
      set. Not counted against the record cap; counted toward the
      per-session byte budget.
    */
    attribute implemented : Boolean = false;
  }
  dependency targetTrace_TombstoneStore_14_6
    from TombstoneStore
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_6_IdDesign {
    doc /* PROPOSAL target trace; not a satisfy; tracker does not count it. */
  }

  part def HandleTable {
    doc /*
      PROPOSAL (MN-REQ-14.7). Engine-side map handle -> real id for the
      LLM-facing MCP surface. Handles are process-unique (never reused
      within the process) or carry their session; persisted in the
      session's snapshot, valid across evict/restore/save/load. A bad,
      stale or deleted handle is refused, and a foreign handle (minted in
      another session) is refused, never resolved to another record.
    */
    attribute implemented : Boolean = false;
  }
  dependency targetTrace_HandleTable_14_7
    from HandleTable
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_7_AgentHandlesNotIds {
    doc /* PROPOSAL target trace; not a satisfy; tracker does not count it. */
  }

  port def DeveloperCredentialPort {
    doc /*
      PROPOSAL (MN-REQ-14.8). Credential check for the developer surface,
      its own credential, separate from the MCP credential. The MCP
      credential is refused here.
    */
    in item credential : String;
  }

  part def DeveloperListener {
    doc /*
      PROPOSAL (MN-REQ-14.8). Separate listener/transport for tool
      integration (never a flag on the MCP endpoint); replies carry stable
      real ids. A caller without the developer credential is refused.
    */
    attribute implemented : Boolean = false;
    port credentialIn : DeveloperCredentialPort;
  }
  dependency targetTrace_DeveloperListener_14_8
    from DeveloperListener
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_8_DeveloperSurfaceRealIds {
    doc /* PROPOSAL target trace; not a satisfy; tracker does not count it. */
  }

  part def SessionByteBudget {
    doc /*
      Implemented (MN-REQ-14.10; engine enforcement in snapshot.py). Per-session total of
      escaped snapshot line bytes; set by env var MEMNET_MAX_SESSION_BYTES (maxSessionBytes);
      default 163,840,000 bytes (config.py DEFAULT_MAX_SESSION_BYTES; counted as escaped snapshot line bytes); an
      over-budget write, load or save is
      refused limit_exceeded|session_bytes and stores nothing.
      The total is kept incrementally by SessionByteLedger (MN-REQ-14.12).
    */
    attribute implemented : Boolean = true;
    attribute maxSessionBytes : Integer = 163840000;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_10_SessionTotalBytesCap;
  }

  part def BypassPathCaps {
    doc /*
      Implemented (MN-REQ-14.11; bypass_caps.py). Whole-line and field
      caps on housekeep prune, atomic: a refusal restores the store,
      relations and indexes. Prune skips the byte budget but keeps the line
      cap. The CLI delete verb and snapshot import (import_absorb) were
      removed in 1.0 (#375).
    */
    attribute implemented : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_11_BypassPathCaps;
  }

  part def SessionByteLedger {
    doc /*
      Implemented (MN-REQ-14.12; memnet/session_bytes.py: SessionBytes,
      incremental_total, full_recount_total, check_budget; dirty journal on
      MemStore). Per-session running sum of escaped UTF-8 line bytes,
      updated on create, update, delete and load; a write
      re-encodes the changed nodes plus the incident edges of changed
      nodes. The
      total equals full_recount_total at every point
      (MEMNET_DEBUG_SESSION_BYTES=1 asserts it). Snapshot load builds it
      once (SessionBytes.seed, snapshot._seed_write_state), equal to the
      rebuild the first write used to run. A bypass_guard rollback or
      a failure inside the sync invalidates the ledger; the next check
      rebuilds it from the store.
    */
    attribute implemented : Boolean = true;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_12_IncrementalByteBudget;
  }

  part def PagingCursor {
    doc /*
      Implemented (MN-REQ-14.13; behaviour PagedRead; verify MN-VER-14-S13;
      tests/test_paging_cursor.py). Engine module memnet/paging.py
      (fingerprint, encode_cursor, decode_cursor; query kind "pin_map");
      PinMapComposer.compose offset and next_offset, through
      bounded_match_find offset; read verb cli.py query pin-map
      (--cursor, --paged; @STAT: pin_map_cursor|<token>|-) and
      memnet_mcp.server pin_map (cursor, paged). Since 1.0 (#376) it pages
      the pin-map cue list (query find and query typed-walk, which it
      paged before, are removed) and, since #438, a pin-map neighbourhood
      (query kind pin_map_walk; paging.cursor_kind, MemStore.context_pack
      page, PinMapComposer walk_offset / next_walk_offset). Stateless on the server: the token holds the position,
      so it survives evict and restore only while MemStore.change_count is
      unchanged (otherwise stale_cursor).
    */
    attribute implemented : Boolean = true;
    attribute pagesCueList : Boolean = true;
    attribute pagesNeighbourhood : Boolean = true;
    attribute neighbourhoodFingerprintHoldsWalkShape : Boolean = true;

    perform action page : MemNetBehaviour::PagedRead;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_13_PagingCursor;
  }

  part def WhereSizeBound {
    doc /*
      Implemented (MN-REQ-14.15; verify MN-VER-14-S15;
      tests/test_where_size_bound.py). memnet/gql.py: WHERE_MAX_DEPTH = 32,
      WHERE_MAX_TERMS = 256, check_where_size (one WHERE body) and
      check_statement_where_size (every WHERE in a mutate statement, run in
      _accept_parse before GraphGlot, which then parses the statement with
      each WHERE body replaced by true). parse_where_clause runs the check
      first (the WHERE surfaces are mutate and, since #440 restored it,
      query gql-read; query typed-walk --where was removed in 1.0, #376). Refusal:
      ParseError code where_too_complex.
    */
    attribute implemented : Boolean = true;
    attribute whereMaxDepth : Integer = 32;
    attribute whereMaxTerms : Integer = 256;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_15_WhereSizeBound;
  }

  part def BoundedGqlRead {
    doc /*
      Implemented (MN-REQ-14.14; restored by #440 after its 1.0 removal, #376; behaviour BoundedGqlReadAction; verify
      MN-VER-14-S14; tests/test_gql_read.py). Engine module
      memnet/gql_read.py (parse_read, run_read, bounded_read, emit_read,
      parse_reply); property-on-the-right WHERE in memnet/gql.py
      (parse_where_clause allow_props, compare_props), off for mutate; read verb cli.py query gql-read (--query, --cursor,
      --paged, --caller); serve_retry read-verb list; memnet_mcp.server
      gql_read. Uses MemStore.match_nodes for candidates and
      MemStore.typed_edges for one-hop expansion; paging by memnet/paging.py
      (kind "read").
    */
    attribute implemented : Boolean = true;

    perform action read : MemNetBehaviour::BoundedGqlReadAction;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_14_BoundedGqlRead;
  }

  // ----- One-hop PROXY nodes (MN-REQ-15, implemented) -----

  part def ProxyNode {
    doc /*
      Implemented (MN-REQ-15; behaviour WriteProxy; verify MN-VER-15-S01;
      tests/test_proxy_nodes.py). Fixed node tag PROXY in fixed_tags.py
      (PROXY_FIELDS: id, target_session, target, target_backend; not in
      config.RESERVED_TAGS; in ORPHAN_EXEMPT_TAGS so the housekeep orphans
      count skips it). A user SCHEMA PROXY (map file or 0.20.8
      snapshot) is refused user_proxy_tag in tag_map._register_user_tag
      before any row is parsed; a failed restore drops the session
      (upgrade._drop_restored). Write shape check
      proxy.check_proxy_fields, called from tag_map.parse_line (pipe add /
      update, snapshot load and restore), mutate_gate (the GQL batch and the
      merged stored rows). Snapshot save
      leaves the PROXY SCHEMA line out (fixed_tags.SNAPSHOT_OMIT_SCHEMA,
      tag_map.tag_map_to_lines).
    */
    attribute implemented : Boolean = true;
    attribute fixedTag : String = "PROXY";
    attribute targetMustExistOnWrite : Boolean = false;
    attribute path : String = "parts/common/memnet/memnet/fixed_tags.py";

    perform action write : MemNetBehaviour::WriteProxy;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes;
  }

  part def FollowProxy {
    doc /*
      Implemented (MN-REQ-15; behaviour FollowProxy; verify MN-VER-15-S02 to
      S04). Engine proxy.follow / proxy.read_node / proxy.dangling_proxy_rows;
      CLI cli.py query follow (--id, --resolved-id), housekeep dangling and
      housekeep stats (dangling_proxies; target pin_map ACL, ACL miss is
      not_reachable); follow checks the target ACL before TTL renew; prune
      dangling skips PROXY rows (prune orphans / stale removed, #375). MCP
      memnet_mcp.server follow_proxy (23 MCP tools total after 1.0 verb
      removals; note: action counterpart MemNetBehaviour::FollowProxy is
      intentionally homonymous across packages). Gateway memnet_mcp.product_gateway _follow_hop: one second
      hop by the owners map only. serve_retry classes query follow a read.
    */
    attribute implemented : Boolean = true;
    attribute maxHops : Integer = 1;
    attribute autoFollowOnPinMap : Boolean = false;
    attribute pruneDeletesProxy : Boolean = false;
    attribute routesByTargetBackend : Boolean = false;
    attribute path : String = "parts/common/memnet/memnet/proxy.py";
    attribute cliPath : String = "parts/common/memnet/memnet/cli.py";
    attribute mcpPath : String = "parts/memnet-mcp/software/memnet_mcp/server.py";
    attribute gatewayPath : String = "parts/memnet-mcp/software/memnet_mcp/product_gateway.py";

    perform action follow : MemNetBehaviour::FollowProxy;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes;
  }

  part def CrossSessionWalk {
    doc /*
      Implemented (MN-REQ-15.1, #442; behaviour CrossSessionWalk; verify
      MN-VER-15-S05). Engine memnet.cross_session: links_of (PROXY and
      session= locators among a read's nodes), read_seed (one hop read
      under one session lock), local_reader (sessions of this process,
      ACL before touch), walk (breadth first, hop bound, follow cap, row
      and byte budgets, frontier and stat lines). PinMapComposer.walk_rows
      gives the first read's rows. CLI query pin-map --cross-hops and the
      gateway's hop read --cross-seed. MCP pin_map cross_hops. Gateway
      memnet_mcp.product_gateway _cross_pin_map / _cross_hop: the source
      serve reads with --cross-hops 0 and the gateway makes every hop by
      the owners map, same product only.
    */
    attribute implemented : Boolean = true;
    attribute optIn : Boolean = true;
    attribute maxHops : Integer = 3;               // CROSS_HOPS_MAX
    attribute maxFollows : Integer = 16;           // CROSS_FOLLOW_MAX
    attribute maxSectionBytes : Integer = 262144;  // CROSS_MAX_BYTES
    attribute followsBareSessionLocator : Boolean = false;
    attribute gatewayMakesEveryHop : Boolean = true;
    attribute followsOtherProduct : Boolean = false;
    attribute routesByTargetBackend : Boolean = false;
    attribute path : String = "parts/common/memnet/memnet/cross_session.py";
    attribute cliPath : String = "parts/common/memnet/memnet/cli.py";
    attribute mcpPath : String = "parts/memnet-mcp/software/memnet_mcp/server.py";
    attribute gatewayPath : String = "parts/memnet-mcp/software/memnet_mcp/product_gateway.py";

    perform action walk : MemNetBehaviour::CrossSessionWalk;

    satisfy MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk;
  }

  part def AtelierBoardTargetEngine {
    doc /*
      PROPOSAL (MN-REQ-14; target only). Composes the MN-REQ-14 target
      parts and wires the behaviour: range WHERE (14.1), cap enforcement on
      write and load at line cap 135,168 (14.9 / 14.10), the D02 WHERE+SET
      fix (implemented; MN-VER-14-D02 fixed), the id lifecycle (14.6) and the session byte budget
      (14.10). The typed walk (14.3) was removed in 1.0 (#376). 14.2
      paging stays PARKED and is not composed here.
    */
    attribute implemented : Boolean = false;
    part idIndex : IdIndex;
    part tombstones : TombstoneStore;
    part handles : HandleTable;
    part developer : DeveloperListener;
    part byteBudget : SessionByteBudget;
    part bypassCaps : BypassPathCaps;

    perform action rangeWhere : MemNetBehaviour::RangeWhereCompare;
    perform action capEnforce : MemNetBehaviour::ValueLineCapEnforce;
    perform action bypassCapEnforce : MemNetBehaviour::BypassPathCapEnforce;
    perform action whereSetFix : MemNetBehaviour::WhereSetRefusalFix;
    perform action idMint : MemNetBehaviour::IdMintAndRetire;
    perform action handleResolve : MemNetBehaviour::HandleResolve;
    perform action developerLookup : MemNetBehaviour::DeveloperIdLookup;
    perform action boardWake : MemNetBehaviour::BoardWakeRead;
    perform action loadLinear : MemNetBehaviour::SessionLoadLinear;
    exhibit state idLifecycle : MemNetBehaviour::IdLifecycle;
    exhibit state byteBudgetStates : MemNetBehaviour::SessionByteBudgetStates;
  }
}
