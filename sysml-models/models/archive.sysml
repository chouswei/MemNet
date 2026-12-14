/*
  ARCHIVE shelf — leftover / retired fog. Honesty, not product nest.

  MUST NOT appear in sysml-models/config.yaml model_files.
  ProjectMemNet (root.sysml) MUST NOT import MemNetArchive.
  Teach path is GqlCodec + ProductGqlGate.rejectLayer. Do not sell
  Layer / Tier A / dashboard-as-API as product.

  Open this file when auditing leftovers. Do not delete history.
*/
package MemNetArchive {
  private import ScalarValues::*;

  attribute mustNotImportFromProjectMemNet : Boolean = true;
  attribute leftoverArchiveOffLoad : Boolean = true;
  attribute productTeach : Boolean = false;

  // =====================================================================
  // Retired Layer / Tier A item zoo; LegacyPipe* is LIVE (deprecated, kept 2026-12-14) (was connections.sysml)
  // =====================================================================

  item def LegacyLayerBatch {
    doc /*
      RETIRED archive — former Layer / Tier A NODE|EDGE ASCII (MemNetLayer.g4 /
      tier_a). Product accept REJECTED (M2 done; legacy_dialect_retired).
      MUST NOT be agent teach or nested on product path. Alias: TierABatch.
      Modules may remain for archive/tests only.
    */
  }

  item def LegacyPipeBatch {
    doc /*
      RETIRED archive — one-shot import of historical @TAG pipe session blobs.
      Not a standing store codec or agent dialect. MUST NOT nest on product path.
    */
  }

  port def TierAOutPort {
    doc /* RETIRED archive: former Tier A emit — MUST NOT nest on product path. */
    out item payload : LegacyLayerBatch;
  }
  port def TierAInPort {
    doc /* RETIRED archive: former Tier A consume — MUST NOT nest on product path. */
    in item payload : LegacyLayerBatch;
  }

  port def LegacyPipeOutPort {
    doc /* RETIRED archive: legacy pipe emit — MUST NOT nest on product path. */
    out item payload : LegacyPipeBatch;
  }
  port def LegacyPipeInPort {
    doc /* RETIRED archive: legacy pipe consume — MUST NOT nest on product path. */
    in item payload : LegacyPipeBatch;
  }

  connection def TierAFlow {
    doc /* RETIRED archive flow — MUST NOT nest on product path (M2 done). */
    end port source : TierAOutPort;
    end port sink : TierAInPort;
  }

  connection def LegacyPipeFlow {
    doc /* RETIRED archive: one-shot legacy pipe import — MUST NOT nest on product path. */
    end port source : LegacyPipeOutPort;
    end port sink : LegacyPipeInPort;
  }

  // =====================================================================
  // leftover_* invented-store honesty (was nested under Schema / GraphStore)
  // =====================================================================

  part def leftover_id_first {
    doc /* 0.9 leftover SCHEMA id_first. Archive shelf; not SchemaRegistry nest. */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "id_first";
    attribute productCommand : Boolean = false;
  }

  part def leftover_by_id {
    doc /* 0.9 leftover MemStore.by_id index. Archive shelf; not GraphStore nest. */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "by_id";
    attribute productCommand : Boolean = false;
    attribute targetImplemented : Boolean = false;
  }

  part def leftover_MERGE_by_id {
    doc /* 0.9 leftover MERGE-by-id as PK. Archive shelf; not GraphStore nest. */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "MERGE-by-id";
    attribute productCommand : Boolean = false;
    attribute targetImplemented : Boolean = false;
  }

  part def leftover_NEW_mint {
    doc /* 0.9 leftover NEW mint. Archive shelf; not IdAllocator nest. */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "NEW";
    attribute productCommand : Boolean = false;
    attribute targetImplemented : Boolean = false;
    attribute implemented : Boolean = true;
  }

  part def leftover_allocate_from_locator {
    doc /* 0.9 leftover PinMapIngest allocate_from_locator. Archive shelf. */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "locator-as-PK";
    attribute productCommand : Boolean = false;
    attribute targetImplemented : Boolean = false;
  }

  part def leftover_require_anchor {
    doc /*
      0.9 leftover pin_map require_anchor / by_id. Archive shelf.
      MUST NOT be the TARGET pin_map command.
    */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "require_anchor";
    attribute productCommand : Boolean = false;
    attribute targetImplemented : Boolean = false;
    attribute requireAnchorId : Boolean = true;
  }

  part def leftover_empty_seed_skip {
    doc /*
      leftover 0.10 empty Q skip ShapeWalk. Archive shelf.
      TARGET empty q is SessionOutline. MUST NOT be a product command.
    */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "empty-cue-skip";
    attribute productCommand : Boolean = false;
    attribute targetImplemented : Boolean = false;
  }

  part def leftover_ingestIsIdRule {
    doc /* 0.9 leftover ingestIsIdRule=true. TARGET Commit flag is false. */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "ingestIsIdRule";
    attribute productCommand : Boolean = false;
  }

  part def leftover_read_get {
    doc /*
      0.9 leftover MCP/CLI read_get(id) keyed on store-key. Archive shelf.
      MUST NOT nest under McpFacade / CliFacade as a product command.
    */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "read_get";
    attribute productCommand : Boolean = false;
    attribute implemented : Boolean = true;
    attribute targetImplemented : Boolean = false;
    attribute requiresStoreKeyId : Boolean = true;
  }

  part def leftover_AssignedIdMap {
    doc /*
      0.9 leftover required AssignedIdMap emit after NEW. Archive shelf.
      MUST NOT nest as a product command.
    */
    attribute leftoverAsIsEngine : Boolean = true;
    attribute leftoverIssue : String = "AssignedIdMap";
    attribute productCommand : Boolean = false;
    attribute implemented : Boolean = true;
    attribute targetImplemented : Boolean = false;
  }

  part def TierACodec {
    doc /*
      RETIRED / REJECTED on product path (ADR-001 M2 **done**): former Layer /
      Tier A NODE|EDGE ASCII (MemNetLayer.g4; former memnet.tier_a /
      memnet.layer modules, now deleted).
      MutateGate rejects with legacy_dialect_retired. MUST NOT be nested as
      accept or 1.x teach. Hierarchical reconstruct (Recall k-hop) is NOT
      Layer dialect. The parser, emit and codec modules are deleted from
      the wheel and the repo; the mutate record classes moved to
      memnet.records. Primary wire is GqlCodec.
    */
    port tierAIn : TierAInPort;
    port tierAOut : TierAOutPort;
    attribute productPathRetired : Boolean = true;
    attribute mustNotNestOnProductPath : Boolean = true;
    attribute leftoverIssue : String = "retire-from-wheel";
    attribute deleteThisPr : Boolean = false;
  }

  part def LegacyPipeImport {
    doc /*
      LIVE, DEPRECATED, KEPT by owner decision 2026-12-14. The pipe
      dialect import (parts/common/memnet/memnet/legacy_pipe_import.py)
      is used by memnet/mutate_gate.py and memnet_mcp/seed.py. It
      sits on this shelf only because it is not a product part and
      MUST NOT nest on the product path; the code ships and is not
      scheduled for deletion. One-shot import of historical @TAG pipe
      session blobs; convert then discard.
    */
    port legacyIn : LegacyPipeInPort;
    attribute implemented : Boolean = false;
    attribute codeLive : Boolean = true;
    attribute deprecated : Boolean = true;
  }

  // =====================================================================
  // Retired Neo4j cabinet (#187). Former product parts lived on the
  // durable cabinet, itself since removed (memnet.durable deleted). Bench: not faster at 80 / 229 / 504
  // nodes; JVM ~7 s / 811 MiB vs MemNet 0.87 s / 33 MiB; flush-then-hydrate
  // did not return the flushed node set. MUST NOT nest on product path.
  // =====================================================================

  part def liveNeo4jClaimed {
    doc /*
      RETIRED archive — former honesty nest for extra 0.14
      liveNeo4jClaimed. Product path no longer claims it (#187).
      MUST NOT nest on ProjectMemNet.
    */
    attribute claimed : Boolean = false;
    attribute productPathRetired : Boolean = true;
    attribute mustNotNestOnProductPath : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute retiredIssue : String = "187";
  }

  part def Neo4jAdapter {
    doc /*
      RETIRED archive — former cabinet client (the AgensGraph client is
      deleted too).
      Ego hydrate/flush only. Opt-in was MEMNET_NEO4J_URL (extra
      memnet-llm[neo4j]). Factory no longer binds it. Engine ignores
      MEMNET_NEO4J_* and starts. MUST NOT nest on product path.
      Historical 0.14 operator note (not a current claim): live round-trip
      yes; hid flush; leftover-nickname hydrate after hid miss.
      Hydrate-by-hid was not live-proven.
    */
    part honesty : liveNeo4jClaimed;
    attribute implemented : Boolean = false;
    attribute productPathRetired : Boolean = true;
    attribute mustNotNestOnProductPath : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute liveNeo4jClaimed : Boolean = false;
    attribute storageRole : String = "cabinet_ego";
    attribute hydrateByHidLiveProven : Boolean = false;
    attribute serverVendored : Boolean = false;
    attribute namespace : String = "cabinet";
    attribute phase : String = "retired";
    attribute retiredIssue : String = "187";
  }

  part def Neo4jLibraryPort {
    doc /*
      RETIRED archive — former extra 0.16 second Neo4j database on the
      same process as Neo4jAdapter. Locator-only. Retired with the
      cabinet (#187). MUST NOT nest on product path. MUST NOT hydrate
      session S. No host-search hook ships to read it.
    */
    attribute implemented : Boolean = false;
    attribute productPathRetired : Boolean = true;
    attribute mustNotNestOnProductPath : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute generate : Boolean = false;
    attribute skipUnlessNameSet : Boolean = true;
    attribute hydrateSession : Boolean = false;
    attribute flushSessionPins : Boolean = false;
    attribute snapOnSession : Boolean = false;
    attribute fuseRetrieveIntoPinMap : Boolean = false;
    attribute storageRole : String = "library_locators";
    attribute rejectSameNameAsCabinet : Boolean = true;
    attribute namespace : String = "library";
    attribute sameProcessAsCabinet : Boolean = true;
    attribute retiredIssue : String = "187";
  }

  part def Neo4jLibraryLocatorRoadmap {
    doc /*
      RETIRED archive — former behaviour roadmap for library locators.
      MUST NOT nest on product path.
    */
    attribute productPathRetired : Boolean = true;
    attribute mustNotNestOnProductPath : Boolean = true;
    attribute productCommand : Boolean = false;
    attribute retiredIssue : String = "187";
  }

  part def LeftoverArchiveShelf {
    doc /*
      One shelf for leftover honesty. Not Schema. Not GraphStore.
      Not MemNetSystem. ProjectMemNet does not load this package.
      Retired grammar, not a session archive. Retired Neo4j cabinet
      sits on this shelf (#187).
    */
    part leftoverLayer : TierACodec;
    part leftoverPipe : LegacyPipeImport;
    part leftover_id_first : leftover_id_first;
    part leftover_by_id : leftover_by_id;
    part leftover_MERGE_by_id : leftover_MERGE_by_id;
    part leftover_NEW_mint : leftover_NEW_mint;
    part leftover_allocate_from_locator : leftover_allocate_from_locator;
    part leftover_require_anchor : leftover_require_anchor;
    part leftover_empty_seed_skip : leftover_empty_seed_skip;
    part leftover_ingestIsIdRule : leftover_ingestIsIdRule;
    part leftover_read_get : leftover_read_get;
    part leftover_AssignedIdMap : leftover_AssignedIdMap;
    part retiredNeo4jClaim : liveNeo4jClaimed;
    part retiredNeo4j : Neo4jAdapter;
    part retiredNeo4jLibrary : Neo4jLibraryPort;
    part retiredNeo4jLibraryRoadmap : Neo4jLibraryLocatorRoadmap;
  }

  part leftoverArchiveShelf : LeftoverArchiveShelf;
}
