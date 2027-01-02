/*
  MemNet requirements -- nested + atomic baseline (2026-07).

  ID scheme:
    MN-REQ-00          mission root (sole parent)
    MN-REQ-NN          group requirement (organisational; short framing doc)
    MN-REQ-NN.M        atomic leaf (one SHALL/SHOULD idea)
    MN-REQ-10          LLM assumed properties + limitation leaves
    MN-ASM-01          Goldfish caller assumption (in MN-REQ-10; constraint def, not a
                       requirement, not a caller policy): the caller forgets and drifts;
                       engine requirements trace to it by goldfishTrace_* dependencies (#378)
    MN-REQ-11          Snapshot / interoperability (map of pins)
    MN-REQ-12          Multitask Mode (parent/worker; shared session as-is)
    MN-REQ-13          0.5 Recall/Commit (thin; math skeleton; no engine cut)
    MN-REQ-13.2        SameThingAbsorb — in-session Commit rule (not ImportAbsorb)
    MN-REQ-02.8        GraphElement identity; optional nickname; leftover mint/store-key
    MN-REQ-02.9        MUST NOT copy cousin store-key / unique-name / embedding Recall
    MN-REQ-04.8        Cue |Q|>1 stays RelativeSeed bounded + honest; CueConflict
                       on pin_map emit; same name is a candidate only
    MN-REQ-04.9        Empty-q session outline: Recall census of S (kinds +
                       LIMIT exemplars); leftover empty-seed skip not TARGET
    MN-REQ-04.10       Peak_L last-resort residual cue on codebook miss;
                       never default goldfish
    MN-REQ-04.11       pin_map order is a function of Shape observables,
                       not hid / nickname id / CREATE order (gauge)
    MN-REQ-04.12       Housekeep orphan/dangling counts resolve edge ends by
                       hid and nickname; prune --apply refuses a referenced node
                       (stale/orphans/recyclable verbs removed in 1.0, #375)
    MN-REQ-04.13       pin_map edge-type and direction filters (relations, dir =
                       out | in | both) applied during the walk, before the fan-out
                       and max_rows caps; unknown_relation / invalid_direction;
                       replies unchanged without them (#436, #437; implemented;
                       tests/test_pin_map_filters.py)
    MN-REQ-04.14       pin_map path mode: one shortest path between two nodes
                       within depth (ceiling max_depth), same walk filters; ## Path
                       hops=N or none within=D; search budget signalled (#439;
                       implemented; tests/test_pin_map_path.py)
    MN-REQ-04.15       Declared locator index: SCHEMA ; index=k (up to 4 fields,
                       never id) makes a pin_map kind + locator cue on k O(hits);
                       declaration saved, index rebuilt on load (#444, #450; implemented;
                       MN-VER-04-S09, tests/test_declared_locator_index.py)
    MN-REQ-04.16       pin_map max_rows bounded 1..500, matching gql_read: above 500
                       refused limit_out_of_range, never clamped; default stays 50
                       (specified, not implemented; MN-VER-04-S11)
    MN-REQ-06.5        Human usage look (read-only dashboard; not agent wire)
    MN-REQ-06.6        Device MemNet services; one MemNet MCP (tip/ops) on the gateway host; product face is sysmledge (tip≠face)
    MN-REQ-06.7        Allocate SSOT parts to live code in this checkout (one Hatch wheel, many hosts; sysmledge not in wheel)
    MN-REQ-06.8        RETIRED 2026-12-30. Tip MemNet access portal (ops): admin invite, Google login, Bearer for keyed tip MCP; tip≠face
    MN-REQ-06.9        LAN MCP front invent (#191, closed): ClusterRoute — where the session lives; one MCP catalogue, N LAN serves; cousin of #47; shipped cut is MN-REQ-06.12, rest inventOnly
    MN-REQ-06.10       SliceHandCarry invent (#47 cousin): bounded WorkingMemorySlice copy into another session; not a live hop; inventOnly
    MN-REQ-01.9        Snapshot save/load lossless property round-trip; fail-closed save;
                       expire-save failure keeps RAM and counts against the session cap
    MN-REQ-01.10       CapsPolicy who-check on session save / load-into-ACL / close
    MN-REQ-01.11       Session copy --from: exact in-memory copy under a new id; source untouched
    MN-REQ-03.4        MATCH WHERE SET/DELETE SHALL honour the predicate or refuse
    MN-REQ-09.2        Invalid wire refused, not stored: a bare $name value is refused parameter_unsupported (implemented; tests/test_gql_codec.py)
    MN-REQ-05.3        One decoded value_bytes cap on pipe mutate, GQL mutate, snapshot load
    MN-REQ-05.4        One effective-field cap (default 64) on SCHEMA register, mutate, snapshot save/load; save never stricter than write
    MN-REQ-05.5        Session cap evicts least-recently-touched saveable session (released in 0.19.26); save victim first; none evictable refuses limit_exceeded ("all sessions are in use"); restore: same ACL, no lease carried over; snapshot dir bounded by file count and bytes, oldest first (#322; default 100k files / 10 GiB applies to fallback dir only, operator-named dir defaults to 0/unbounded unless configured); a load pins its snapshot across processes by flock on POSIX only (Windows: in-process only), and the prune usually skips a file a newer save replaced (#326)
    MN-REQ-05.6        Live session TTL and size-cap change (session limits / set-limits); cap = min(override, process cap); below usage refuses, never drops rows; #@LIM snapshot line
    MN-REQ-06.11       Admin-only serve usage report (counts/caps; opaque session alias; not agent MCP)
    MN-REQ-06.12       Product gateway on memnet-mcp: per-product route to owning serve (not mn_tip_)
    MN-REQ-06.13       Serve request isolation: each command's stdout, stderr, and exit_code
    MN-REQ-06.14       Safe serve upgrade inside memnet serve: drain, manifest, restore, retire (audit mark; a later restart still restores, 06.17); no silent session loss
    MN-REQ-06.15       Admin checkpoint of every loaded session: lossless snaps, no drain, no traffic refuse
    MN-REQ-06.16       Session snapshot carries the ACL (enabled, grants, digest-only bind); format 2 SHALL carry #@ACL:; format 1 loads ACL off (@ACL: absent|off); files 0600; first v2 write over v1 keeps <file>.v1.bak once (0600); no dual write
    MN-REQ-06.17       Restart restore from the newest valid snapshot set (checkpoint or upgrade-prepare); every restart restores; loud fallback (@WARN: restore_fallback); none valid exits 3; (13) live candidate when MEMNET_PERSIST=full (implemented; tests/test_restart_restore.py, tests/test_restore_live.py)
    MN-REQ-06.18       memnet-mcp fails fast without the [mcp] extra: one stderr line mcp_extra_missing, exit 2 (implemented; tests/test_mcp_extra_missing.py)
    MN-REQ-06.19       Restart-safe transport: stateless memnet-mcp-http; ServePool/gateway pause through a serve restart or drain by bounded retry (30 s); a write is never replayed after send (implemented; tests/test_serve_restart_retry.py)
    MN-REQ-06.20       Incremental live persist, stage 1: MEMNET_PERSIST=full (default; specified, not implemented) | off (explicit, zero change); persist worker writes byte-identical full snapshots to R/live off the session lock; SIGTERM drain; @STAT: persist lines; opt-in durable ack mutate --durable (17, implemented, #314) (worker implemented in PR 3; restore from live implemented in PR 4; stage 2 delta planned, not approved)
    MN-REQ-06.23       Serve load report: read-only session-less `session load-report`; counts and caps only, headroom derived; no session id or content (implemented)
    MN-REQ-06.24       Capacity-aware placement: a new unpinned session goes to the live pin-matching backend with the most headroom; reported room ranks first, unknown next, full last; short parallel load probes, short negative cache; known sessions stay with their owner (implemented)
    MN-REQ-06.25       Session relocate, same id between serves (LATER, not approved)
    MN-REQ-06.26       MCP reply lists @WRN lines in warnings beside errors (#19; implemented)
    MN-REQ-06.27       Shared expired-session store: one store per deployment, any service node recalls from it; declared at deploy, undeclared refuses start (implemented #431, released in 0.22.7, with known gaps)
    MN-REQ-11.16       Path-B pin ingest (ingest sysml): removed in 1.0 (#377)
    MN-REQ-11.17       Catalog Snap / model Snap — session strata (0.15); 11.17 to 11.17.5 removed in 1.0 (#377)
    MN-REQ-11.17.1     Cross-cut satisfy locators on the catalog; SysMLEdge
                       pin_map is a different tool (not this catalog)
    MN-REQ-11.17.2     Snap session grain is package / kind-band / nested
                       package; never one session per part or requirement
    MN-REQ-11.17.3     Snap budget pre-check; refuse named; mint all-or-nothing
    MN-REQ-11.17.4     Caller gone or wait exceeded: named refuse; rollback
    MN-REQ-11.17.5     Repeat Snap of the same model identity replaces, not doubles
    MN-REQ-14          Atelier-board engine asks (PROPOSAL, 2026-11-02; Atelier Keeper
                       benchmarks, synthetic, origin/master bb4a4dc); 14.1, 14.4, 14.9-14.15 implemented (14.14 removed in 1.0, #376, and restored, #440); 14.3 removed in 1.0 (#376); 14.2 PARKED; 14.5 amended (code follows), 14.6-14.8 PROPOSAL
    MN-REQ-14.1        WHERE range comparisons < > <= >= on SET / DELETE WHERE, never on id; a quoted number or a quoted string against a stored number is refused where_type_mismatch (implemented; tests/test_range_where.py, test_range_type_refusal.py)
    MN-REQ-14.2        Paged reads past the 50-row cap (PARKED: Elon review; since-filter note)
    MN-REQ-14.3        Typed directed walks: query typed-walk / MCP typed_walk (removed in 1.0, #376: pin-map is the one read; the adjacency index stays, tests/test_walk_index.py)
    MN-REQ-14.4        Nickname id index and linear session load (implemented; tests/test_id_index.py, test_id_index_perf.py)
    MN-REQ-14.5        Per-session opt-in raised record cap, MEMNET_MAX_ROWS_RAISED ceiling (amended from process-wide; 14.4 implemented)
    MN-REQ-14.6        Id design: UUIDv7 minted, never reused, tombstoned (PROPOSAL; traced to 14.4)
    MN-REQ-14.7        MCP surface: handles only, never real ids (PROPOSAL; traced to 14.6)
    MN-REQ-14.8        Developer surface: real ids, stable outside references (PROPOSAL; traced to 14.6)
    MN-REQ-14.9        Value cap 4096 -> 32768 bytes and line cap 135168, no chunking (implemented; tests/test_value_cap_32k.py, test_line_cap_whole_line.py, test_line_cap_edge_schema.py, test_line_cap_widening.py)
    MN-REQ-14.10       Per-session total-bytes cap: escaped snapshot line bytes (default 163,840,000 bytes)
    MN-REQ-14.11       Write paths that bypass the mutate gate enforce the same caps (import, housekeep prune; load and save budget)
    MN-REQ-14.12       Budget check is incremental: re-encodes changed nodes + their incident edges, total equal to a full recount (implemented; tests/test_session_bytes_incremental.py, test_join_payload_vectorised.py)
    MN-REQ-14.13       Opaque paging cursor for pin-map cue lists, neighbourhoods (#438), and bounded GQL reads (kind: read, MN-REQ-14.14) (find and typed walks removed, #376): --paged / cursor in, @STAT: pin_map_cursor out; bad_cursor / cursor_mismatch / stale_cursor; opt-in, replies unchanged otherwise (implemented; tests/test_paging_cursor.py, tests/test_pin_map_neighbourhood_paging.py)
    MN-REQ-14.14       Bounded GQL read: query gql-read / MCP gql_read, MATCH..WHERE..RETURN props, count, ORDER BY, LIMIT 1..500, property-to-property WHERE, 20,000-read budget refuses (removed in 1.0, #376; restored, #440; implemented; tests/test_gql_read.py)
    MN-REQ-14.15       WHERE size bound on every WHERE surface (mutate): nesting depth <= 32, AND/OR/NOT/XOR <= 256; over refuses where_too_complex, never internal; GraphGlot gets each WHERE body as true (implemented; tests/test_where_size_bound.py)
    MN-REQ-15          One-hop PROXY nodes: fixed tag (target_session, target, target_backend), shape-checked writes, no auto-follow; query follow / follow_proxy one hop (ok / dangling / not_reachable); gateway hop by owners map; housekeep lists, prune keeps; user PROXY tag refused user_proxy_tag (implemented; tests/test_proxy_nodes.py)
    MN-REQ-15.1        Cross-session walk: opt-in pin_map --cross-hops N (0-3) follows PROXY nodes and session= + qname= / requirementId= locators within the hop bound and the reply's max_rows; @FRONTIER lists unfollowed links with a reason; gateway hops by owners map only, never another product; replies unchanged without it (#442; implemented; tests/test_cross_session_walk.py)
    MN-REQ-17          User lessons from platform step SM-R-6 (inkmirage-platform@426cfa56):
                       keep what each pass validated and taught in the user's own graph, so
                       every step of the next pass starts from it and the graph grows;
                       local MemNet on the user's PC and online MemNet
    MN-REQ-17.1        Keep what a pass validated and taught in the user's own graph (specified)
    MN-REQ-17.2        Every step of the next pass starts from the kept graph (specified)
    MN-REQ-17.3        The user's graph grows across passes (specified)
    MN-REQ-17.4        Kept graph survives a restart by default (specified)
    MN-REQ-17.5        An expired graph can be recalled for the next pass by default (specified)
    MN-REQ-17.6        Online sessions kept apart per product by the gateway (specified)
    MN-REQ-17.7        Calling product keeps each user's online graph apart (specified)
    MN-REQ-17.8        Same keep and start-from on the local and the online MemNet (specified)
    MN-REQ-17.9        Online access through the product gateway with a product credential (specified)
    MN-REQ-17.10       Direct access to the user's own local graph (specified)
    MN-REQ-17.11       Deliver the user's graph only through systemiragian or an online SysteMirage product (specified)
    MN-REQ-17.12       Move lessons between local and online graphs through systemiragian and the products (specified)
    MN-REQ-18          Good performance, from inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell
    MN-REQ-18.1        Bounded read latency (specified)
    MN-REQ-18.2        Write latency (specified)
    MN-REQ-18.3        Read throughput under load (specified)
    MN-REQ-18.4        Kept graph load time (specified)
    MN-REQ-18.5        Bounded cost reads (specified)
    MN-REQ-18.6        Changes match the saved model (specified)
    MN-REQ-18.7        Checked, single-purpose, simple changes (specified)
    MN-REQ-19          Token-efficient context, from inkmirage-platform@d909f319 SM-R-9
    MN-REQ-19.1        Needed subgraph only (specified)
    MN-REQ-19.2        Continue a cut read (specified)
    MN-REQ-19.3        Reply size limit (specified)
    MN-REQ-19.4        Reply size reported (specified)
    MN-REQ-19.5        Context by element or decision (specified)
    MN-REQ-19.6        Compact text form (specified)
    MN-REQ-20          Graph record engine, from the SysMLEdge graph-as-record decision, 2026-12-31
    MN-REQ-20.1         Every write acknowledged only when durable, by default (specified)
    MN-REQ-20.2         RETIRED 2026-12-31; merged into MN-REQ-20.1
    MN-REQ-20.3         Engine reads the graph as of a named revision (specified)
    MN-REQ-20.4         Engine keeps a durable replayable log of mutations (specified)
    MN-REQ-20.5         Cursor stays usable across writes, restart and restore (specified)
    MN-REQ-20.6         Modest raised ceiling of 10000 rows (specified)
    MN-REQ-20.7         Large desk split into linked sessions as the primary path (specified)
    MN-REQ-20.8         Durable typed edges between sessions (specified)
    MN-REQ-20.9         Traversal and queries across cross-session edges (specified)
    MN-REQ-20.10        Existing edges flagged retired or deleted; access checked (specified)
    MN-REQ-20.11        Edges when a session expires, is expire-saved or deleted (specified)
    MN-REQ-20.12        New edge to a missing or retired node refused (specified)
    MN-REQ-20.13        Edges kept in checkpoint, persist, expire-save and backup (specified)
    MN-REQ-20.14        Cross-session edges in as-of-revision reads (specified)
    MN-REQ-20.15        Restore drill before go-live (specified)
    MN-REQ-20.16        Rollback keeps sessions readable (specified)
    MN-REQ-20.17        One atomic commit and one revision for a split desk (specified)

  Nesting: requirement def inside requirement def only (SysML requirements
  tree). Deploy software elements satisfy leaves; they are not the
  requirement structure.

  Formal derivation (SysML v2 idiom for SysML 1.x deriveReqt):
    import RequirementDerivation::*; then
    #derivation connection {
      end #original ::> <parent usage>;
      end #derive ::> <child usage>;
    }
    Groups derive from MN-REQ-00; leaves derive from their group.
    Nesting = structure; #derivation = formal deriveReqt edge.

  Breaking rename: MN-R1...MN-R9 retired. Do not map old numbers 1:1.

  Etymology: MemNet = Net of Memory -- durable facts + relations, not a chat
  notepad and not the search corpus.

  Mission SSOT: Net of Memory between LLM pipelines and data searching; aids
  system, programme, software, firmware, hardware, and documentation
  development; save time and tokens; high factual accuracy; LLM-friendly
  grammar on stdio/MCP; canonical parser for human inspection. GQL/openCypher
  has no store key: GraphElement (node or edge) is the identity.
  CREATE () is legal. properties() MAY be empty. Later MATCH/MERGE =
  labels + properties; an edge is type + end elements. NicknameIdProperty
  id is optional -- not identity. HiddenStoreHandle (elementId-style)
  is not a property, not on the wire, not a business key. 0.9 leftover
  invented store: leftover_by_id / leftover_id_first / leftover_NEW_mint /
  leftover_MERGE_by_id / leftover_allocate_from_locator /
  leftover_ingestIsIdRule. SHALL NOT invent a replacement application
  store key. Grammar spelling/identity SSOT is docs/grammar/openCypher.bnf
  (official file, Apache-2.0; NOTICE-openCypher.md) -- not a MemNet-invented
  id law, not TCK compliance, not a second accept path.

  Current realisation notes (not eternal identity):
    Target agent wire is openCypher-shaped GQL (ADR-001); Write = display
    redefined as bounded shaped pin_map subgraph wrapping GQL.
    Layer / Tier A = leftover engine only (not product accept; M2
    retired MutateGate accept; the memnet.tier_a / memnet.layer codecs are
    deleted, and the mutate record classes live in memnet.records).
    Legacy @TAG pipe may still appear in old session files (import once).
    Store is in-memory Node|Edge property-graph records; process binding
    prefers in-process, TCP serve as fallback; fixed engine laws
    often LAW01-LAW05. No durable cabinet ships; the file snapshot is the
    durable copy (any future store sits behind MemNet, not LLM-direct). Requirements state behavioural contracts;
    surface spellings may change if the boundary still meets the contract.

  Stakeholders (comment only -- no structural defs in this file):
    LLM pipelines; data-search steps; MCP host; human inspectors who verify
    what the memory net knows via parse-faithful inspect/render.

  Out of scope: novel-writer product and general application framework.
  Structure (software elements, ports, connections) lives in deploy.sysml,
  connections.sysml, and implementation.sysml (allocate).
*/
package MemNetRequirements {
  private import ScalarValues::*;
  private import RequirementDerivation::*;

  // --- Mission root (nested requirement tree only) ---

  requirement def MN_REQ_00_MissionBridge {
    doc /*
      SHALL provide a Net of Memory (MemNet): an in-memory working-memory
      network of facts and relations -- not a chat notepad and not the
      search corpus -- that sits between pipelines of LLM calls and data
      searching, aiding the LLM for system, programme, software, firmware,
      hardware, and documentation development, with the aims of saving
      wall-clock time and token usage while keeping high accuracy when
      presenting facts. The live graph is working memory. Durability is a
      file snapshot (explicit save and expire-save are one blob) or an
      optional cabinet ego slice. The session id is the mission handle.
      The model SSOT is git sysml-models/ on this repo and on
      modelbasedPrj-*. A bound SysMLEdge desk is the working model only
      on SysMLEdgePrj-*.
    */
    attribute requirementId : String = "MN-REQ-00";

    // ----- Session lifecycle -----

    requirement def MN_REQ_01_SessionLifecycle {
      doc /*
        Group: named session working memory across pipeline turns.
        The live graph is working memory. The session id is the mission
        handle, not the model SSOT. Durability is the file snapshot
        (explicit save and expire-save write one blob) or an optional
        cabinet ego slice.
      */
      attribute requirementId : String = "MN-REQ-01";

      requirement def MN_REQ_01_1_NamedSessions {
        doc /*
          SHALL provide named sessions that retain working-memory state across
          turns so pipeline facts outlive chat context.
        */
        attribute requirementId : String = "MN-REQ-01.1";
      }

      requirement def MN_REQ_01_2_SessionLifecycleOps {
        doc /*
          SHALL support open, resume, and close for each named session.
          A live session MAY be copied under a new id (MN-REQ-01.11).
        */
        attribute requirementId : String = "MN-REQ-01.2";
      }

      requirement def MN_REQ_01_3_SessionTtlAndCaps {
        doc /*
          SHALL apply configurable session TTL and a cap on concurrent
          sessions. Sliding TTL: live access extends expires_at. After
          TTL the in-memory session SHALL drop, except when expire-save
          is on and the snapshot cannot be written: RAM SHALL stay
          (MN-REQ-01.9) and the session still counts against
          MEMNET_MAX_SESSIONS. Expire session_save SHALL be on by default (owner decision
          2026-12-30). It remains configurable (MEMNET_SAVE_ON_EXPIRE): it is on
          unless explicitly turned off. The file
          snapshot MAY remain on disk until the user deletes it;
          session_load restores RAM. The default change is specified, not implemented: the current code
          still defaults to off. When save-on-expire is explicitly turned off,
          TTL drops RAM as before. SHALL NOT auto-flush Neo4j. Explicit
          session_save and this expire-save write one
          SessionSnapshotBlob.
        */
        attribute requirementId : String = "MN-REQ-01.3";
      }

      requirement def MN_REQ_01_4_SaveSessionSnapshot {
        doc /*
          SHALL persist a named session to one durable file snapshot so
          working-memory state can outlive the process (schema, records,
          relations). Explicit session_save and expire-save write that
          same blob. The file is not the cabinet and not the model SSOT.
        */
        attribute requirementId : String = "MN-REQ-01.4";
      }

      requirement def MN_REQ_01_5_LoadSessionSnapshot {
        doc /*
          SHALL restore a named session from a durable snapshot into an active
          working-memory session.
        */
        attribute requirementId : String = "MN-REQ-01.5";
      }

      requirement def MN_REQ_01_6_OptionalKeepSessionId {
        doc /*
          On load, SHALL allow the caller to optionally keep the session id
          from the snapshot (keep_id); otherwise assign a new id.
        */
        attribute requirementId : String = "MN-REQ-01.6";
      }

      requirement def MN_REQ_01_7_SessionAsSsotHandle {
        doc /*
          A named session MAY be the SSOT for a mission SOMETHING
          (MissionWorkingSet). When so, an LLM SHALL pass that SOMETHING by
          delivering the session id only (SessionHandoff; module A → B pipe).
          Peers SHALL re-pin_map; chat, MissionDock payloads, and HTTP bodies
          SHALL NOT be treated as SSOT (extends MN-REQ-10.1; Multitask
          MN-REQ-12.1). This SSOT is the mission working-set handle. It
          is not the model SSOT (git sysml-models/ on this repo and on
          modelbasedPrj-*; a bound SysMLEdge desk only on SysMLEdgePrj-*).
        */
        attribute requirementId : String = "MN-REQ-01.7";
      }

      requirement def MN_REQ_01_8_NoGraphDumpHandoff {
        doc /*
          Session handoff SHALL NOT carry a full graph dump (or mission SSOT
          prose blob) as the handoff payload. SessionHandoff carries sessionId
          and caller, plus optional missionId, lease, anchors, and writeScope.
          Chat, MissionDock, and HTTP bodies SHALL NOT carry the graph.
          Mutate still hits CapsPolicy (who / what / bind).
        */
        attribute requirementId : String = "MN-REQ-01.8";
      }

      requirement def MN_REQ_01_9_SnapshotLosslessRoundTrip {
        doc /*
          Anything the write path accepts SHALL session_save and
          session_load byte-for-byte as the same property values.
          That includes LF, CR, tab, VT, FF, file/group/record
          separators, NEL, line/paragraph separators, backslash,
          both quote kinds, dollar, braces, pipe, and CJK. Snapshot
          emit SHALL escape those losslessly; load SHALL decode them.
          Record split SHALL be LF-only (MUST NOT use
          str.splitlines(), which splits on CR/VT/FF/NEL/LS/PS
          before unescape). Mutate stdin, leftover pipe batches,
          and GQL statement breaks SHALL use that same LF-only
          split (optional trailing CR stripped). A raw VT, FF,
          FS, GS, RS, NEL, LS, or PS inside a value SHALL stay
          inside that value and SHALL NOT start another statement.
          Properties mutate stores that are absent from the live
          tag SCHEMA SHALL persist by widening the snapshot SCHEMA
          (GraphElement extras and Path-B locators such as qname),
          including when the CREATE label spelling differs in case
          from the SCHEMA tag. A live SCHEMA that omits the id
          column SHALL still save: the snapshot SCHEMA gains an
          id column and a minted nickname. Live session SCHEMA is
          unchanged until load. Fixed
          tag EDG SHALL NOT widen; extras there SHALL fail
          closed. A CREATE, SET, or MERGE that would make a tag's
          effective field set (declared SCHEMA fields, undeclared
          extras on any row of that tag, and the id column save
          appends) exceed max_fields SHALL refuse
          limit_exceeded|fields n/max and SHALL NOT write
          (MN-REQ-05.4). Mutate and snapshot save SHALL share one
          effective-field count so save is never stricter than a
          mutate that succeeded. Default max_fields is 64
          (MEMNET_MAX_FIELDS). Snapshot load SHALL refuse a SCHEMA
          over that cap with the same fields n/max code. Save SHALL
          fail closed (snapshot_unsaveable naming the row) as a
          backstop rather than write an unloadable file,
          including when extras would exceed max_fields or the
          escaped line exceeds line_bytes. The backstop checks the
          header lines (ACL, LIM, SCHEMA) reload, each record line
          against line_bytes and value_bytes, and the byte budget;
          it SHALL NOT re-parse every record line by default, because
          the codec round trip holds for every accepted write
          (tests/test_snapshot_codec_property.py). With
          MEMNET_DEBUG_SNAPSHOT_VERIFY=1 save, persist, checkpoint
          and copy SHALL also parse every line back and refuse
          snapshot_unsaveable on any difference
          (tests/test_snapshot_reload_debug.py). Expire-save that cannot
          write (snapshot_unsaveable or any other save failure,
          such as an unwritable disk or directory) SHALL NOT write
          a file and SHALL NOT drop RAM. The session stays live,
          still counts against MEMNET_MAX_SESSIONS, and every sweep
          or access that retries expiry SHALL emit
          @WRN: expire_snapshot_failed|<code>. Access after TTL
          SHALL report the session overdue
          (session_expired|overdue) so the caller can fix and save,
          or close. An explicit session_save that succeeds, or an
          explicit session_close, ends that hold. When
          MEMNET_SAVE_ON_EXPIRE is off, TTL still drops RAM as
          MN-REQ-01.3. Snapshots written by 0.19.18 (pipe and
          backslash escapes only) SHALL still load.
        */
        attribute requirementId : String = "MN-REQ-01.9";
      }

      requirement def MN_REQ_01_10_SessionLifecycleAclWho {
        doc /*
          When session ACL is enabled, session_save, session_load into
          that ACL'd session, and session_close SHALL accept --caller /
          MEMNET_CALLER and enforce CapsPolicy who-check with the same
          codes as pin_map / mutate (acl_who, acl_denied, acl_forbidden).
          MCP SHALL pass caller through on those tools. Without ACL,
          behaviour is unchanged.
        */
        attribute requirementId : String = "MN-REQ-01.10";
      }

      requirement def MN_REQ_01_11_SessionCopy {
        doc /*
          session copy --from <sid> (CLI, serve argv, MCP session_copy)
          SHALL register a new session id holding an exact in-memory
          copy of the live source: same hids, nicknames, write order,
          id high-water, properties in their stored order, labels,
          relations, tag map, cap overrides, product label and ACL
          (bind included). Reads on the copy (pin_map, walk)
          SHALL equal the source, order included; the build SHALL NOT
          go through snapshot text. The copy gets a fresh TTL clock from
          the source's ttl_minutes and no eviction mark, and is independent of the source
          afterwards. The source SHALL NOT be touched: no TTL slide, no
          modified_at or eviction-mark change, no expire drop; a missing
          or overdue source refuses session_not_found / session_expired.
          The copy is built and checked privately (the save checks:
          header lines reload, line and value caps, byte budget; the
          full re-parse only under MEMNET_DEBUG_SNAPSHOT_VERIFY=1) and
          registered only after the checks pass; a failure registers
          nothing. The session cap SHALL NOT evict the source
          (limit_exceeded instead). Caller needs pin_map on the source
          (MN-REQ-01.10 codes). The reply names the new id only.
          The product gateway checks ownership on --from and gives the
          new id to the copier. Serve retry treats it as a WRITE. Verify: MN-VER-01-S06
          (tests/test_session_copy.py).
        */
        attribute requirementId : String = "MN-REQ-01.11";
      }
    }

    // ----- Memory net information model: GQL node, edge, property -----

    requirement def MN_REQ_02_MemoryNetGraph {
      doc /*
        Group: the Net of Memory is a GQL property graph whose three elements
        are node (ISO synonym vertex), edge (ISO synonym relationship), and
        property (ADR-001; gql-wire-profile). GraphElement is the identity
        (CREATE () legal; properties MAY be empty). Grammar has no store
        key. Labels name kinds; they are not a fourth element. MUST NOT
        invent PORT (or nested graph) as a graph-element kind — those facts
        live as property values. MUST NOT invent an application store key.
        Agent wire is openCypher-shaped GQL; primary read is shaped pin_map
        (not raw MATCH/RETURN tables). NicknameIdProperty is optional
        (MN-REQ-02.8), not identity. HiddenStoreHandle off-wire.
        Layer / Tier A are archived (not product accept); @TAG pipe
        remains import-once only.
      */
      attribute requirementId : String = "MN-REQ-02";

      requirement def MN_REQ_02_1_ExactlyNodeAndEdge {
        doc /*
          SHALL model the Net of Memory as a GQL property graph with three
          elements: node (vertex), edge (relationship), and property. Topology
          is node--edge--node; property values attach to nodes and to edges.
          The graph element is the identity. CREATE () is legal. properties()
          MAY be empty. GQL grammar has no store key. SHALL NOT add a fourth
          graph-element kind (PORT nodes, nested graphs, prose blobs) and
          SHALL NOT invent an application store key in place of the element.
        */
        attribute requirementId : String = "MN-REQ-02.1";
      }

      requirement def MN_REQ_02_2_NodesHoldAtomisedFacts {
        doc /*
          Nodes SHALL hold atomised facts as property values --
          one idea per property -- not free-form prose or merged
          multi-idea blobs.
        */
        attribute requirementId : String = "MN-REQ-02.2";
      }

      requirement def MN_REQ_02_3_EdgesAreFirstClass {
        doc /*
          Edges (relationships) SHALL be first-class links between nodes,
          not buried in node property values or narrative.
        */
        attribute requirementId : String = "MN-REQ-02.3";
      }

      requirement def MN_REQ_02_4_QueryOverNodeEdgeGraph {
        doc /*
          Pin map, walk, bounded MATCH find, and query SHALL operate over the
          node/edge graph (property values included). Recall SHALL seed from
          a cue or pattern (find); pin_map then walks a shape. An optional
          nickname id MAY seed pin_map when present -- SHALL NOT require
          --anchor as law. Bounded MATCH find (hard LIMIT; shaped subgraph
          emit) is the un-nicknamed seed (Recall seed = MATCH; leftover #73)
          -- still not unbounded raw MATCH/RETURN dumps as goldfish. Both
          seeds are one Recall operator (MN-REQ-13).
        */
        attribute requirementId : String = "MN-REQ-02.4";
      }

      requirement def MN_REQ_02_5_GrammarExpressesNodeAndEdge {
        doc /*
          Agent-facing grammar and I/O SHALL express node, edge, and property as
          openCypher-shaped GQL (labels, edge/relationship types, property maps).
          Spelling/identity SSOT is the vendored official BNF
          docs/grammar/openCypher.bnf (Apache-2.0; NOTICE-openCypher.md) -- not
          a MemNet-invented id law, not TCK compliance, not a second accept
          path. Write = display means shaped subgraph emit matches mutate family.
          Layer / Tier A SHALL NOT be accepted on the product mutate path.
        */
        attribute requirementId : String = "MN-REQ-02.5";
      }

      requirement def MN_REQ_02_6_ParserRecoversNodeAndEdge {
        doc /*
          The canonical parser SHALL recover node, edge, and property structure for
          human inspection. Grammar parse front is GraphGlot (official grammar);
          MemNet product gate is a separate part after parse.
        */
        attribute requirementId : String = "MN-REQ-02.6";
      }

      requirement def MN_REQ_02_7_SchemaValidatedIngest {
        doc /*
          SHALL validate ingest against the session schema and reject unknown
          or reserved surface kinds. Tags MAY realise node labels; GQL
          elements remain node (vertex), edge (relationship), and property.
          SCHEMA SHALL NOT put id first as a required field. 0.9 leftover
          tag_map id_first remains engine as-is, not TARGET.
        */
        attribute requirementId : String = "MN-REQ-02.7";
      }

          requirement def MN_REQ_02_8_IdNotRequiredOnWire {
        doc /*
          Headline: GraphElement is identity. CREATE () is legal.
          properties() MAY be empty. Later MATCH/MERGE looks up labels +
          properties; an edge is type + end elements. HiddenStoreHandle
          stays inside the store -- not a property, not on the wire, not
          a business key. Agent wire SHALL NOT require NicknameIdProperty.
          Create and pin_map MAY omit it. When present, id is a
          nickname only -- not identity. SHALL NOT invent a replacement
          application store key (locator-as-PK, qname-as-PK, minted
          string-as-PK). Not-found (MN-REQ-03.2) remains valid only when
          an optional nickname is present; id-exists is a
          repeated-element (hid) or leftover pipe refusal, not a
          nickname rule (owner decision t358s1971 (2026-12-22): option (d)).
          0.9 leftover invented store (not TARGET SHALL): leftover_by_id,
          leftover_id_first, leftover_NEW_mint, leftover_MERGE_by_id,
          leftover_allocate_from_locator, leftover_ingestIsIdRule,
          pin_map require_anchor.

          Exception for desk sessions: every desk session declares stable ids
          under MN-REQ-21.12, and the caller supplies the stable id of each
          element it creates; that id identifies the element within its desk
          record and is reserved forever. This is not an engine-invented store
          key. Non-desk sessions that do not declare stable ids follow the rules
          above: CREATE () is legal and the caller may omit the id, and the
          engine may assign ids as before.
        */
        attribute requirementId : String = "MN-REQ-02.8";
      }

      requirement def MN_REQ_02_9_MustNotCopyCousinStoreKey {
        doc /*
          Cousin pointing contrast (not a product switch). SHALL keep
          GraphElement identity and TARGET cue → RelativeSeed → ShapeWalk
          → pin_map emit. MAY copy cue-without-store-key and neighbourhood
          emit. SHALL NOT copy: GQL engine; content-hash-of-entire-property-map
          as identity; SQLite-clone product job; unique-name MERGE as
          universal identity; silent LLM merge of same-name nodes into
          the store (Recall SHALL NOT collapse; SameThingAbsorb is an
          agent-gated Commit rule); vector/fulltext as pointing; elementId
          writeback; Unicode id-normalization; substring/IDF as identity;
          Leiden; Cypher export as the query API; type:path:name as agent
          language; Fuse+embeddings as TARGET; commit-the-JSON as the
          memory product; SiYuan minted block id; NL2GQL vid / id(n) on
          the query wire; Logseq unique :block/name as required identity
          law. GraphLite SHALL remain a cabinet/store cousin — SHALL NOT
          replace the MemNet session-memory product. Cousins confirm
          TARGET; they SHALL NOT force a store-key back onto the wire.
        */
        attribute requirementId : String = "MN-REQ-02.9";
      }
    }

    // ----- Strict mutate -----

    requirement def MN_REQ_03_StrictMutate {
      doc /*
        Group: explicit create vs replace; no silent upsert.
      */
      attribute requirementId : String = "MN-REQ-03";

      requirement def MN_REQ_03_1_AddFailsIfExists {
        doc /*
          Owner decision t358s1971 (2026-12-22): option (d).
          CREATE SHALL always create a new GraphElement. When an optional
          nickname id is present on create and that nickname is already
          held by one or more live elements, CREATE SHALL still succeed;
          the elements stay distinct, and later nickname lookup reports
          CueConflict (|Q|>1). SHALL NOT require id on create. TARGET
          create is CREATE () / CREATE
          (:Label {props}) without id; properties MAY be empty.
          leftover_NEW_mint / leftover_by_id is 0.9 as-is, not this
          contract.
        */
        attribute requirementId : String = "MN-REQ-03.1";
      }

      requirement def MN_REQ_03_2_UpdateFailsIfAbsent {
        doc /*
          When an optional nickname id is present on replace (update), SHALL
          fail with a not-found error if that nickname is absent. Ends MATCH
          by label + properties when no nickname. SHALL NOT treat missing id
          as not-found of identity.
        */
        attribute requirementId : String = "MN-REQ-03.2";
      }

      requirement def MN_REQ_03_3_NoSilentUpsert {
        doc /*
          Silent upsert SHALL NOT be offered.
        */
        attribute requirementId : String = "MN-REQ-03.3";
      }

      requirement def MN_REQ_03_4_HonourWherePredicate {
        doc /*
          MATCH ... WHERE ... SET and MATCH ... WHERE ... DELETE SHALL
          NOT ignore the WHERE predicate. If lowering cannot honour it,
          the whole statement SHALL refuse with unsupported_predicate
          naming that predicate, and SHALL apply nothing. Forms that
          work today SHALL remain: MATCH (n WHERE true)-[r {id}]->()
          DELETE r (edge delete); property-map equality in MATCH.
          Honoured WHERE forms (equality, CONTAINS, STARTS WITH,
          ENDS WITH, =~, IN, true/false, AND/OR/NOT of those) SHALL
          actually filter.
        */
        attribute requirementId : String = "MN-REQ-03.4";
      }

      requirement def MN_REQ_03_5_SameBatchSetsKeepEarlierSets {
        doc /*
          When two or more MATCH ... SET lines of one mutate batch write
          properties of the same stored node, each later SET SHALL apply
          to that node as the earlier lines of the batch left it, so that
          no earlier SET of the batch is lost (#471). The batch stays
          ordered: the last SET of a property wins.
        */
        attribute requirementId : String = "MN-REQ-03.5";
      }
    }

    // ----- Slice economy (pin map / recycle / walk) -----

    requirement def MN_REQ_04_SliceEconomy {
      doc /*
        Group: bounded live pin map for LLM turns (not the whole net);
        hide recyclable rows; optional relation walk; bounded MATCH find
        as cue/pattern seed (MN-REQ-04.6; shipped seed-only). Dark session
        empty q is session outline (MN-REQ-04.9) — census of S, not a
        neighbourhood and not leftover skip. 0.5 names this family
        Recall(q) (MN-REQ-13); pin_map seeds by nickname or by a
        bounded cue list (the former find, folded in by #376). Nickname id is optional.
        The LAW tag (engine fixed-law rows) is removed (MN-REQ-16).
      */
      attribute requirementId : String = "MN-REQ-04";

      requirement def MN_REQ_04_1_AnchoredPinMap {
        doc /*
          SHALL return a bounded live pin map for a cued request -- a shaped
          neighbourhood digest of pins -- not the full session or a raw
          search dump. Goldfish seeds from a cue or pattern (find); pin_map
          walks a shape. RelativeSeed MATCH_L yields walk-root elements Q;
          ShapeWalk walks from Q. A dark session with empty q is outline
          (MN-REQ-04.9), not this neighbourhood and not view=shell grain.
          Nickname id as pin_map anchor is optional when a nickname exists.
          SHALL NOT require --anchor as law. 0.9 leftover require_anchor /
          by_id is engine as-is, not TARGET.
        */
        attribute requirementId : String = "MN-REQ-04.1";
      }

      requirement def MN_REQ_04_2_RecycleHiddenFromPinMap {
        doc /*
          SHALL hide rows marked for settle or expire recycle from the live
          pin map.
        */
        attribute requirementId : String = "MN-REQ-04.2";
      }

      requirement def MN_REQ_04_3_PinMapDepthAndRowCaps {
        doc /*
          SHALL cap live pin map depth and row count. Non-positive
          --max-rows (<= 0) and negative --depth (< 0) SHALL be refused
          with limit_out_of_range (realised by PR fix/cli-bounds-and-utf8).
        */
        attribute requirementId : String = "MN-REQ-04.3";
      }

      requirement def MN_REQ_04_4_EngineLawPrepend {
        doc /*
          Removed (owner 2026-12-22, drop LAW): the LAW tag is removed
          (MN-REQ-16), so no part satisfies this requirement. Kept as a
          record. Was: SHALL prepend session engine-law rows to the live
          pin map when those rows are present in the store.
        */
        attribute requirementId : String = "MN-REQ-04.4";
      }

      requirement def MN_REQ_04_5_AnchoredWalk {
        doc /*
          Anchored walk hop lines over the NODE and EDGE graph SHOULD be
          available for relation enumeration without loading the whole graph.
          Hop lines SHALL emit display labels (never hidden _elN handles)
          and SHALL emit ## Truncation (reason=max_rows) when clipped at
          max_rows (realised by PR fix/walk-handles-and-truncation).
        */
        attribute requirementId : String = "MN-REQ-04.5";
      }

      requirement def MN_REQ_04_6_BoundedMatchFind {
        doc /*
          When no nickname id is known, or when pin_map caps dropped a
          needed row, the agent surface SHOULD offer a bounded MATCH find:
          label and/or property/locator predicates with a hard LIMIT; emit
          the same shaped subgraph family as pin_map / mutate (MN-REQ-08.9).
          Since 1.0 this is the pin-map cue list (find folded in, #376):
          pin_map with a kind / locator / keyword cue lists the matching
          seeds as CueConflict when |Q| > 1 (max_rows hits a page, the true
          count shown, opt-in paging by MN-REQ-14.13), and depth 0 gives
          the seed node(s) with no neighbourhood. query find / MCP find
          are removed (unused in the 2026-12-16 usage audit).
          SHALL NOT: binding-table RETURN as primary emit; missing LIMIT;
          unbounded MATCH; variable-length path as default; teach full
          openCypher (WITH / UNWIND / CALL / subqueries / ORDER BY).
          Distinct from mutate MATCH … SET. Shipped as BoundedMatchFind
          (implemented=true; #73) — realizes RelativeSeed MATCH_L, not
          pin_map k-hop, not copy-id then --anchor.
          Limit refusals (#350, one naming on every verb): a missing limit
          SHALL refuse no_limit and a limit value outside its range SHALL
          refuse limit_out_of_range, on the cue list (BoundedMatchFind),
          Peak_L and session set-limits (MN-REQ-05.6, MN-REQ-14.5).
          bad_limit is retired, not aliased: one refusal line carries one
          code.
        */
        attribute requirementId : String = "MN-REQ-04.6";
      }

      requirement def MN_REQ_04_7_RelativeSeedThenShapeWalk {
        doc /*
          Goldfish query SHALL be discrete codebook tokens (kind / primary
          label, properties including locators, keyword; optional nickname
          id only if already set) — not a store-key id, not elementId, not
          a prose/embedding sentence, not rag_query / cosine / ANN, not
          free MATCH RETURN. Recall SHALL seed by RelativeSeed MATCH_L on
          those tokens (hard LIMIT L) yielding seed set Q of graph elements
          (relative nodes). Empty token / empty q SHALL be session outline
          (MN-REQ-04.9): Recall of S as a census — not skip, not invent a
          node, not MATCH a leftover id / --anchor as seed. leftover 0.10
          empty-seed skip remains leftover_* (productCommand=false; not
          TARGET). ShapeWalk SHALL walk k hops from Q under one M (not
          M×|Q|), hide recycled, and emit a shaped subgraph. SHALL NOT
          require a store-key anchor. Peak_L is a last-resort residual
          cue on codebook miss (MN-REQ-04.10), not this MATCH_L mechanism
          and not default goldfish. leftover 0.9 require_anchor / by_id /
          copied-id is leftover, not TARGET law. BoundedMatchFind (the
          pin-map cue list; CmdFind removed in 1.0, #376) realizes
          RelativeSeed; PinMapShapedRead / CmdPinMap realize
          ShapeWalk (and empty-q outline). Peak_L nests under RelativeSeed.
          Still ONE Recall operator (MN-REQ-13.1).
        */
        attribute requirementId : String = "MN-REQ-04.7";
      }

      requirement def MN_REQ_04_8_CueMultiRootHonest {
        doc /*
          Open hard part without a third operator: a codebook cue MAY hit
          several relative roots (|Q| > 1). RelativeSeed SHALL stay
          bounded (hard LIMIT L) and honest — emit Q as walk roots, do
          not invent a node, do not silently pick a store-key. ShapeWalk
          SHALL union k-hop under one M (not M×|Q|). SHALL NOT add a new
          verb, Peak_L default, or rag_query / ANN to resolve ambiguity.
          Re-cue with a tighter token is the product move. Same name (or
          any shared cue) is a candidate only — not a find hit that
          collapses, not silent MERGE-by-name, not an LLM merge inside
          Recall. RelativeSeed SHALL emit Q honestly when |Q| > 1
          and SHALL NOT absorb. The pin_map shaped emit
          SHALL point the conflict out: Q listed, cardinality visible,
          CueConflict mark (usual case: shared name property; any shared
          cue that yields several roots is the same signal). SHALL NOT
          silently pick one root. Two different world-things that share a
          name SHALL appear as conflict (two roots), not as one merged
          node. SHALL NOT add name_conflict / merge / absorb as a product
          command. SameThingAbsorb stays a Commit rule after the agent
          sees the conflict. Contrast nest CousinPointingContrast
          records this; Recall/Commit operatorCount stays 2.
        */
        attribute requirementId : String = "MN-REQ-04.8";
      }

      requirement def MN_REQ_04_9_SessionOutlineEmptyCue {
        doc /*
          Teach name = outline. A dark session SHALL join the handed
          session id and ask the session, not a node. Empty q SHALL be
          Recall of S: a census of kinds that exist plus a few real
          nodes of each, with their actual labels and properties, under
          one hard LIMIT (Neo4j Browser / db.labels / AGE ag_label style
          + LIMIT exemplars). SHALL NOT MATCH a node as the seed (no
          leftover id, no --anchor). SHALL NOT skip empty seed as TARGET
          (leftover_empty_seed_skip is leftover only). SHALL NOT dump
          edges, dump S, absorb on the outline, MATCH-all, RAG search,
          getAllPages, Pattern C precomputed tour, or
          Pattern D seeded RAG. view=shell SHALL NOT be the outline
          (that is grain on an already-seeded walk). Leftover ids are
          not the next law; after outline the agent picks one seen cue
          and pin_maps. Still ONE Recall operator. CueConflict applies
          if exemplars collide on a name cue (two roots stay two).
          SHALL NOT: third operator; required property id; elementId on
          the wire; invent a store key; SameThingAbsorb as this cut;
          revive Layer; restore the retired Neo4j cabinet.
        */
        attribute requirementId : String = "MN-REQ-04.9";
      }

      requirement def MN_REQ_04_10_PeakLLastResort {
        doc /*
          Peak_L is a cue under RelativeSeed, not a third operator.
          When seed MATCH_L is empty and q is a non-empty codebook token
          (kind / props / keyword present, no hit), Recall SHALL seed from
          the typed residual local max of ρ* inside one S (incident edges
          except hierarchical contains; hide recycled), then ShapeWalk as
          usual. Empty q SHALL remain session outline (MN-REQ-04.9) —
          Peak_L SHALL NOT hijack outline. Peak_L SHALL NOT be default
          goldfish (defaultGoldfish=false). SHALL NOT use raw contains-tree
          degree, density-peak cluster assignment, Leiden from peaks, or
          global top-k degree as goldfish. SHALL NOT be a nest fix.
          Two peaks / two roots SHALL CueConflict (MN-REQ-04.8); SHALL NOT
          absorb in Recall; SHALL NOT silent MERGE-by-name. Hidden handle
          stays off the wire. operatorCount stays 2.
        */
        attribute requirementId : String = "MN-REQ-04.10";
      }

      requirement def MN_REQ_04_11_PinMapOrderFromObservables {
        doc /*
          Gauge honesty (0.19.c; not a usage-method b, not 0.20, not 1.0).
          The emitted order of a live pin_map SHALL be a function of the
          Recall Shape's observables: kind (primary label) plus the
          remaining property payload. HiddenStoreHandle (Record.hid /
          _elN / elementId-style) SHALL NOT be a ranking key, SHALL NOT
          appear on the wire, and SHALL NOT decide BFS expansion, edge
          emit, MATCH_L seed order, outline exemplars, Peak_L tie-break,
          max_rows admission, fan-out clamp, or view=shell truncation.
          Optional NicknameIdProperty id SHALL NOT be a ranking key
          either — ranking by nickname is the same class of leak as
          ranking by hid. Name / slug / locators are cue tokens, not
          identity. CREATE order and physical write_order SHALL NOT
          decide pin_map sequence. Still ONE Recall operator
          (MN-REQ-13.1): Recall = pin_map, Commit = mutate. SHALL NOT
          add rag_query, leftover add as product, Layer dialect, a third
          operator, or raise M. Cue by codebook tokens (kind + locator
          slug), never leftover id as the rank key.
        */
        attribute requirementId : String = "MN-REQ-04.11";
      }

      requirement def MN_REQ_04_12_HousekeepEndpointIdentity {
        doc /*
          Housekeep orphan, dangling, and stale counts SHALL resolve
          each edge endpoint by hidden element id (_elN) and by the
          optional id nickname. A GQL edge stores _elN. Comparing that
          token only to the nickname SHALL NOT mark every node an
          orphan. A node is an orphan only when no edge names it.
          An edge is dangling only when an end does not resolve.
          prune dangling with --apply SHALL recompute with that rule
          and SHALL refuse prune_referenced, deleting nothing, when a
          candidate node is still an edge endpoint (prune_rows).
          Removed in 1.0 (#375): housekeep stale, orphans and
          recyclable and prune stale, orphans and recyclable are gone
          (unused in the 2026-12-16 usage audit; a data service engine
          carries no memory-policy prune). The recyclable and orphan
          counts stay plain numbers in housekeep stats and the stale
          warnings, which name no removed verb. No sweep, housekeep
          job, or MCP tool SHALL run prune --apply; only an explicit
          CLI --apply does.
        */
        attribute requirementId : String = "MN-REQ-04.12";
      }

      requirement def MN_REQ_04_13_PinMapRelationAndDirectionFilters {
        doc /*
          Status: implemented (#436, #437; the graph engine for product part
          graphs, owner decision 2026-12-21). pin_map (CLI query pin-map,
          MCP pin_map; the gateway forwards the same argv) SHALL take two
          optional walk filters:
          relations (CLI --relation, repeatable; MCP relations=[...]): only
          edges of those types, and the nodes reached through them, are
          walked and returned. Each name is checked and folded as on a
          write (invalid_relation for a bad name). A type that is neither in
          the session's relation set nor on any stored edge SHALL be refused
          unknown_relation, never read as an empty neighbourhood; a known
          type with no edges gives an empty neighbourhood.
          dir (CLI --dir, MCP dir) = out | in | both, default both: out
          walks edges whose src is the current node, in edges whose dist
          is, both either. Any other value SHALL be refused
          invalid_direction.
          Both filters SHALL apply during the walk, before the fan-out clamp
          (MN-REQ-05.2) and max_rows, so a page fills with matching rows;
          Truncation is still signalled. They read the store's adjacency
          index (MemStore.typed_edges) for typed edges. They do not change
          the seeds, CueConflict or the cue-list cursor (MN-REQ-14.13): on
          cue-list pages walk filters are intentionally not in the cursor
          fingerprint (and ignored on cue-list paging), whereas
          neighbourhood cursors include walk filters per MN-REQ-14.13 /
          PagedRead. Without
          either filter the reply bytes SHALL be unchanged. The typed walk
          that 1.0 removed (MN-REQ-14.3, #376) is not restored: pin_map stays
          the one read.
          Evidence: tests/test_pin_map_filters.py and
          tests/test_mcp_gateway_transport.py. Verify: MN-VER-04-S07.
        */
        attribute requirementId : String = "MN-REQ-04.13";
      }

      requirement def MN_REQ_04_14_PinMapShortestPath {
        doc /*
          Status: implemented (#439; replaces the query path read removed in
          1.0 without a second read verb: path is a pin_map mode). Given a
          start node (the pin_map cue) and an end node (CLI --to nickname,
          --to-kind, --to-locator, --to-keyword; MCP to, to_kind,
          to_locators, to_keyword), pin_map SHALL return one shortest path
          between them within depth hops, where depth is clipped to
          max_depth (MEMNET_MAX_DEPTH, Truncation reason=depth). Each end
          SHALL name exactly one node: none is refused not_found, more than
          one cue_conflict; depth below 1 is refused limit_out_of_range.
          The walk filters of MN-REQ-04.13 (relations, dir) apply. Reply:
          "## Path hops=N", then the path's nodes, then its edges, each in
          path order; or "## Path none within=D" when no path exists within
          the bound. The search expands at most PATH_MAX_EXAMINED nodes
          (200,000) with no fan-out clamp (a clamp would hide paths); when
          the budget runs out first the reply says "searched=partial" and
          carries Truncation reason=path_budget, so "none" is never claimed
          without a full search. Ties between equally short paths go by
          observable rank (MN-REQ-04.11), never hid or CREATE order. All
          simple paths are not offered: in a graph with hubs their number
          grows too fast to bound usefully. A path read is not paged.
          As-is: MemStore.shortest_path, PinMapComposer.compose_path.
          Evidence: tests/test_pin_map_path.py; verify case MN-VER-04-S08.
        */
        attribute requirementId : String = "MN-REQ-04.14";
      }

      requirement def MN_REQ_04_15_DeclaredLocatorIndex {
        doc /*
          Status: implemented (#444). A map SCHEMA line MAY declare locator
          index keys: "SCHEMA PART ; fields=id part_id name ; index=part_id".
          Each key SHALL be a field of the kind and not id (the nickname is
          always indexed, MN-REQ-14.4); at most 4 per kind; otherwise the
          map is refused invalid_schema. For a pin_map cue with a kind and a
          locator on a declared key, the cue match (BoundedMatchFind) SHALL
          read the matching rows from the index, O(hits), instead of every
          row of the kind; the other locators and the keyword still filter
          the hits, so the cue result, its rank order and CueConflict are
          the same as with a scan. The index SHALL be kept on every write
          (insert, change, delete, rollback) and rebuilt on load; like every
          index it is never written to a snapshot. The declaration is: the
          SCHEMA line carries "; index=..." (older builds read the line and
          ignore the key). A map with no index= emits byte-identical SCHEMA
          lines. Without a kind, or on an undeclared key, the cue scans as
          before. As-is: TagDef.index, tag_map.parse_schema_index,
          RecordTable value index (set_value_keys, value_hids),
          MemStore.match_value, pin_map_composer.bounded_match_find.
          Evidence and verify case: MN-VER-04-S09,
          tests/test_declared_locator_index.py (#444, #450).
        */
        attribute requirementId : String = "MN-REQ-04.15";
      }

      requirement def MN_REQ_04_16_PinMapMaxRowsCeiling {
        doc /*
          Status: specified, not implemented. pin_map (CLI query pin-map,
          MCP pin_map; the gateway forwards the same argv) SHALL accept a
          caller max_rows only in 1..500, the same bound as the gql_read
          LIMIT (MN-REQ-14.14). A max_rows above 500 SHALL be refused
          limit_out_of_range, never clamped; the lower bound stays
          MN-REQ-04.3 (max_rows <= 0 refused limit_out_of_range). A call
          that omits max_rows SHALL keep the default of 50
          (config.py::DEFAULT_QUERY_MAX_ROWS).
          Reason: in 0.25.0 the caller's max_rows has no upper limit, so
          only the 4 MiB serve frame bounds a pin_map reply; a ceiling of
          500 bounds it the same way as gql_read, and refusing rather than
          clamping tells the caller the bound, as gql_read does.
          Verify: MN-VER-04-S11.
        */
        attribute requirementId : String = "MN-REQ-04.16";
      }
    }

    // ----- Hard caps -----

    requirement def MN_REQ_05_HardCaps {
      doc /*
        Group: bounded resource use under misuse.
      */
      attribute requirementId : String = "MN-REQ-05";

      requirement def MN_REQ_05_1_StoreResourceCaps {
        doc /*
          SHALL enforce hard caps on rows, relations, tags, fields,
          and value/line/batch bytes so the store cannot grow unbounded.
        */
        attribute requirementId : String = "MN-REQ-05.1";
      }

      requirement def MN_REQ_05_2_QueryFanoutCaps {
        doc /*
          SHALL enforce hard caps on pin-map/walk depth and fanout so token
          cost stays bounded under misuse. The fan-out cap (MEMNET_MAX_FANOUT,
          default 256) SHALL apply to a node's incoming edges as well as its
          outgoing edges, each direction clamped on its own: a high in-degree
          hub SHALL return at most max_fanout incoming edges, warn
          fanout_clamped and mark Truncation reason=fanout (#441; until
          0.22.7 only outgoing edges were clamped). Verify: MN-VER-05-S11
          (tests/test_pin_map_filters.py).
        */
        attribute requirementId : String = "MN-REQ-05.2";
      }

      requirement def MN_REQ_05_3_ConsistentValueByteCap {
        doc /*
          The field-value byte cap SHALL be one hard cap on leftover
          pipe mutate, GQL mutate, and snapshot load, measured as the
          UTF-8 byte length of the decoded (raw) property value.
          Knob MEMNET_MAX_VALUE_BYTES, default 32768. Over-cap SHALL refuse
          limit_exceeded|value_bytes n/max and SHALL NOT accept the
          write. line_bytes is the UTF-8 byte length of the
          escaped/raw leftover-pipe or snapshot line (backslash and
          pipe count twice). Save verify and load SHALL use the same
          check (MEMNET_MAX_LINE_BYTES, default 135168 (4 x 32768 + 4096,
          worst-case escaping)). A single
          field under value_bytes still fits default line_bytes;
          many fields whose escaped form exceeds line_bytes SHALL
          fail closed at save (snapshot_unsaveable wrapping
          line_bytes) rather than write a file load will refuse.
        */
        attribute requirementId : String = "MN-REQ-05.3";
      }

      requirement def MN_REQ_05_4_ConsistentFieldCap {
        doc /*
          The fields-per-tag cap SHALL be one hard cap on SCHEMA
          register, GQL mutate, leftover pipe mutate, and snapshot
          save/load. The effective count is declared SCHEMA fields
          plus undeclared extras stored on any row of that tag,
          plus the id column snapshot save appends when the live
          SCHEMA omitted it. Default 64. Knob MEMNET_MAX_FIELDS.
          Over-cap mutate SHALL refuse limit_exceeded|fields n/max
          and SHALL NOT accept the write. Save SHALL use the same
          count (one shared helper) so anything mutate accepts can
          save and reload. Snapshot load SHALL refuse a SCHEMA over
          the cap with that same fields n/max code.
          snapshot_unsaveable remains the fail-closed save backstop
          when RAM still exceeds the cap (MN-REQ-01.9). Verify:
          MN-VER-05-S02 (tests/test_field_cap.py).
        */
        attribute requirementId : String = "MN-REQ-05.4";
      }

      requirement def MN_REQ_05_5_SessionCapEvictLru {
        doc /*
          Released in 0.19.26. Runtime checks:
          tests/test_session_evict.py (no xfail).

          State (checked at 0.19.25 source). Session-scoped CLI commands
          call _load_session, which calls ss.touch(). So the MCP reads
          pin_map, query_walk, read_list, export_pin_map,
          housekeep_stats and session_current already touch today, and so do
          the CLI-only reads. The
          in-process get_session() only extends the TTL and does NOT touch:
          a read through get_session() alone leaves modified_at unchanged
          today. That is the gap the touch rule below closes. session_list,
          serve_status and the admin commands do not touch. The saves
          session_save, expire-save, admin checkpoint and evict-save do not
          touch either (MAINTENANCE-SAVES below); a save is not a read surface.

          Cap. At session open or load, after purge_expired, when the count
          reaches MEMNET_MAX_SESSIONS (default 1024) the engine SHALL pick at
          most one victim. One cap lock SHALL cover the count, the victim pick
          and the slot reservation; the victim is marked evicting under that
          lock. The save then runs outside the cap lock, under the victim's
          session lock.

          Victim. The live, non-evicting session with the oldest last touch,
          ordered by (modified_at, touch_seq) and compared as parsed instants,
          not as strings. SessionMeta.modified_at is set by SessionStore.touch();
          touch_seq is the tie-break (see Tie order). Every non-admin caller
          read SHALL set SessionMeta.modified_at through SessionStore.touch().
          The caller read surfaces are the READ-SURFACES block below; the
          reads that are NOT touches are the NON-TOUCH-READS block below.
          Writes (mutate, add) are touches.
          Load (session_load) is a touch with a fresh TTL. Saves SHALL NOT
          touch: session_save, expire-save, admin checkpoint and evict-save
          (the MAINTENANCE-SAVES block below) SHALL leave modified_at and
          touch_seq unchanged. Open stamps the first touch (modified_at =
          created_at) and takes a touch_seq, so a never-read session has a
          defined last touch.

          Tie order. touch_seq is a process-wide monotonic counter held on the
          registry entry (SessionEntry) and advanced at every touch and open.
          Build option: touchSeqMonotonic=true, touchSeqInSnapshot=false. The
          counter is not persisted: a session loaded from a snapshot gets a
          fresh touch_seq, because the load is a touch. Order by name then id
          is the fallback only if a build cannot hold the counter; this build
          can, so the fallback is not used.

          The READ-SURFACES, NON-TOUCH-READS and MAINTENANCE-SAVES lists cover
          the MCP tools and the CLI-only surfaces. READ-SURFACES intentionally mixes MCP read tool names, CLI-only
          read identifiers, and in-process read helpers (parsed by
          tests/test_sysml_session_evict.py): MCP read tools, CLI-only reads
          (tagmap_show, relations_list,
          housekeep_dangling, query_follow (15); housekeep_stale,
          housekeep_orphans and housekeep_recyclable were removed in 1.0,
          #375) and the in-process
          get_session. find and typed walks were removed in 1.0 (#376);
          the bounded GQL read was removed in #376 and restored as a
          bounded lookup in #440 (#449, 0.22.8). pin_map is the
          shaped read. Every session-scoped CLI command in cli.py is a read,
          a non-touch read, a maintenance save, or a non-read; the sync test fails
          on any other.

          READ-SURFACES-BEGIN
          get_session
          pin_map
          gql_read
          query_walk
          read_list
          export_pin_map
          housekeep_stats
          session_limits
          session_current
          tagmap_show
          relations_list
          housekeep_dangling
          follow_proxy
          query_follow
          READ-SURFACES-END

          NON-TOUCH-READS-BEGIN
          serve_status
          serve_load_report
          session_list
          admin_usage_report
          admin_checkpoint_verify
          NON-TOUCH-READS-END

          MAINTENANCE-SAVES-BEGIN
          session_save
          expire_save
          admin_checkpoint
          evict_save
          MAINTENANCE-SAVES-END
          A fresh open cannot be its own victim: its session is not in the
          registry until its slot is reserved under the cap lock, so the pick
          never sees it. A load of an evicted id is excluded from its own pick
          the same way. Only an open bind or live writes (its session lock held
          by an in-flight mutate or commit) exempt any other session. Exempt
          sessions are never auto-dropped.

          Save first. The victim's session lock SHALL be held from pick
          through save, RAM drop and registry removal, then released. The
          victim keeps its slot until it is dropped: the open that picked it
          waits for that save and takes the slot only after the drop. Under
          that lock the victim SHALL be written to MEMNET_EXPIRE_SNAPSHOT_DIR
          (reused; written whether or not MEMNET_SAVE_ON_EXPIRE is on) as an
          atomic write: temp file in the same directory, fsync the file,
          rename over the final name, fsync the directory; mode 0600; @SNAP
          version 2 with the ACL. Only after a complete save SHALL the engine
          drop the victim from RAM, then remove its registry entry. A failed
          save keeps the victim live (EvError: evictSaving to active); the
          engine then tries the next-oldest candidate, or refuses with
          limit_exceeded if none is left.

          Crash safety. A crash after the fsync and before the drop SHALL
          leave a complete snapshot. On restart the session is restored from
          that snapshot or is absent; never torn. Crash safety holds only where
          the filesystem supports directory fsync: EINVAL, ENOTSUP and
          EOPNOTSUPP from that fsync are tolerated, so there the rename is not
          guaranteed durable.

          No snapshot dir. MEMNET_EXPIRE_SNAPSHOT_DIR has no default while
          MEMNET_SAVE_ON_EXPIRE is off; with save-on-expire on it defaults to
          <MEMNET_STATE_DIR>/expire-snapshots (#314), so an expiring session is
          never dropped for want of a dir. Without a dir the cap refuses and
          nothing is evicted. With it set, a full cap
          evicts. An optional neutral alias MEMNET_SNAPSHOT_DIR MAY name the
          same directory. If both are set to different paths, serve SHALL
          refuse to start: Caps construction fails with config_conflict and
          neither path is printed. The same path under both names is accepted.
          Dropping a separate eviction knob is deliberate: one dir, one meaning.

          Reload on use (#314). With MEMNET_RELOAD_EXPIRED on (default off), a
          read or write on an id whose {dir}/{sid}.snap exists SHALL load it
          under the same id (keep_id, fresh TTL, @WRN: session_reloaded|
          expire_snap) before serving the call, one reload at a time, instead
          of refusing session_expired|snap_available; session close SHALL
          remove that file so a closed id is not brought back. The sid and the
          path are not echoed.

          Folder bound (#322). After each expire-save and evict-save the engine
          SHALL delete the oldest {sid}.snap files in the snapshot dir, by
          mtime, until it holds at most MEMNET_EXPIRE_SNAPSHOT_MAX_FILES files
          and MEMNET_EXPIRE_SNAPSHOT_MAX_BYTES bytes (0 = no bound). Unset, the
          fallback <MEMNET_STATE_DIR>/expire-snapshots gets 100000 files and
          10 GiB, and a dir the operator named gets no bound. The file just
          written and any snapshot a reload or session load by id is reading
          SHALL NOT be deleted, whether that load runs in the engine's process
          or another one (#326: a shared flock on POSIX, which the prune must
          take exclusively before it deletes); only regular files named
          {sid}.snap are counted or deleted. Windows exception: there only a
          load in the engine's own process pins its snapshot; the cross-process
          pin is a POSIX flock and is absent. The prune also usually skips a
          file a newer save replaced after the listing (an inode check, best
          effort): the race is narrowed, not closed, since a rename onto the
          same name between that check and the unlink can still lose the new file.
          Each prune warns @WRN: expire_snap_pruned|{n} files {bytes} bytes,
          naming no sid and no path. A negative or non-integer bound refuses
          config_conflict.

          Expiry never blocks reads; CLI and MCP reads of a session another thread holds wait for that holder; in-process get_session takes no lock and does not wait.

          Unsaveable. An unsaveable candidate (snapshot_unsaveable, over cap,
          or write error) SHALL stay live and the engine SHALL try the
          next-oldest candidate. No auto-drop of unsaveable sessions. The
          count of sessions held unsaveable SHALL be reported as
          sessions_unsaveable_held on serve_status and surfaced to admin.

          Refusal. If no session is evictable, the engine SHALL refuse with
          code limit_exceeded and the plain message "all sessions are in use".
          Nothing SHALL be dropped and no snapshot written.

          Restore. session_load of an evicted id from its snapshot SHALL give
          the same ACL. A load is a touch and starts a fresh TTL. The reopened
          session returns restored=true and emits no alerts.

          Lost lease: removed in 1.0 (#375). Neighbourhood reserves are gone,
          so mutate takes no rid or llm_id and there is no lease_lost refusal.

          Caller. The caller result carries no cap and no eviction field: the
          caller is not told that a cap or an eviction exists. The open and
          load success results (CLI and MCP) carry no key matching cap, limit,
          max_sessions, sessions_count or evict. The evicted session's name or
          tag (never an mn_ id) and the sessions_evicted counter are reported
          on admin serve_status only. Accepted: the limit_exceeded refusal
          itself reveals that a cap exists. That refusal is the one
          caller-visible signal and is not hidden.

          Settled (not open): a load is a touch with a fresh TTL; non-touch reads and saves are not
          touches; no default snapshot dir (no dir means the cap refuses;
          MEMNET_EXPIRE_SNAPSHOT_DIR is reused, with MEMNET_SNAPSHOT_DIR as an
          alias that must agree); one cap lock for count, pick and slot
          reservation; save outside the cap lock, under the victim lock; the
          victim keeps its slot until dropped and the picking open waits for
          its save; no auto-drop of unsaveable sessions, counted and surfaced.

          Ship (one commit, PR-facing). The commit that ships the engine SHALL
          in one change: (1) flip the module pytestmark in
          tests/test_session_evict.py to strict=True or drop the xfail, and drop
          the get_session and test_open_stamps_first_touch xfail marks in
          tests/test_read_touch_regression.py; (2) set
          deploy CapsPolicy evictShipped=true;
          (3) add the deploy satisfy link
          MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_5_SessionCapEvictLru;
          (4) flip the status guards caps.evictShipped == true in
          MN-VER-05-S03..S09. tests/test_sysml_session_evict.py::test_ship_flags_flip_together
          enforces (1) to (4): it fails unless evictShipped, the satisfy link
          and the xfail marks all agree, and every guard matches.

          LATER (not dropped, not modelled): a "touched within the last N
          minutes" exemption. Do not add it until a measured run shows
          reload-thrash at cap=3: cycle opens over 4 or more live sessions and
          count evict-then-reload inside a short interval.

          Open items (doc only, not rules yet): (a) a distinct session_evicted
          refusal for a caller who holds an evicted id; (b) whether
          session_load of an evicted id returns the same id.

          Verify: runtime tests in tests/test_session_evict.py, cited by
          MN-VER-05-S03 to MN-VER-05-S09.
        */
        attribute requirementId : String = "MN-REQ-05.5";
      }

      requirement def MN_REQ_05_6_LiveSessionLimits {
        doc /*
          A live session's TTL and size caps SHALL be changeable without a
          reopen: CLI session set-limits (WRITE) and session limits (READ),
          MCP session_set_limits / session_limits. Existing verbs, tools and
          outputs SHALL stay unchanged for old callers.

          Caps. Per-session overrides max_rows and max_session_bytes. The cap
          in force SHALL be min(override, process cap) (MEMNET_MAX_ROWS,
          MEMNET_MAX_SESSION_BYTES): an override only tightens, or loosens
          back up to the process cap (default clears it). A request above the
          process cap SHALL refuse limit_out_of_range, except that a session opted in
          to the raised row cap (MN-REQ-14.5; --raise-rows / raise_rows) is
          checked against MEMNET_MAX_ROWS_RAISED instead, and the opt-in
          while that ceiling is off refuses limit_out_of_range. A cap below current usage (rows, or escaped snapshot bytes) SHALL refuse limit_below_usage and
          SHALL NOT drop rows; a cap equal to usage is allowed. The row cap
          and the byte budget SHALL be enforced at the same points as the
          process caps (MN-REQ-05.1, MN-REQ-14.10).

          TTL. 1..1440 minutes (bad_ttl otherwise). The call is a touch: the
          clock SHALL restart at the call (expires_at = now + ttl), so the
          call never makes a session overdue; later sliding renews use the
          new TTL. The (ttl, expires_at) pair SHALL be updated atomically
          with respect to a concurrent sliding renew.

          All or nothing. Every argument SHALL be validated before anything
          changes (no_limit, bad_ttl, limit_out_of_range, limit_below_usage); any
          refusal leaves the session untouched. set-limits holds the session
          lock exclusively. Who: ACL off, whoever holds the sid; ACL on,
          the mutate grant for set-limits and pin_map for limits.

          Persistence. TTL is @SNAP field 4. Overrides SHALL persist in one
          optional #@LIM: JSON header line, written only when an override is
          set, so other snapshot files stay byte-identical and SNAPSHOT_FORMAT
          stays 2. A malformed line SHALL fail the load bad_snapshot; unknown
          keys are ignored; a value above the loading process cap is clamped
          with @WRN limit_clamped. The opt-in is the key rows_raised (true,
          written only when set); the row cap in force is applied before the
          rows load, and a rows_raised on a process whose ceiling is off is
          dropped with @WRN limit_clamped, so the load then refuses
          rows|n/max rather than loosen the cap. The line survives session save / load,
          checkpoint restore, upgrade-prepare / restore, and expire and evict
          snapshots. Rollback: 0.20.8 skips the # line and loads with the
          process caps; no row is lost.

          Verify: MN-VER-05-S10 (tests/test_session_live_limits.py).
        */
        attribute requirementId : String = "MN-REQ-05.6";
      }
    }

    // ----- Process / transport boundary -----

    requirement def MN_REQ_06_ProcessBoundary {
      doc /*
        Group: how clients bind to GraphStore and the session registry.
        Locked preference: in-process primary, TCP serve for multi-process
        share (local IPC retired, MN-REQ-06.2), TCP localhost only as migration / fallback (not the core).
      */
      attribute requirementId : String = "MN-REQ-06";

      requirement def MN_REQ_06_1_InProcessPrimary {
        doc /*
          SHALL provide in-process GraphStore and session APIs as the primary
          binding for MCP and library users (lowest latency; no network hop).
        */
        attribute requirementId : String = "MN-REQ-06.1";
      }

      requirement def MN_REQ_06_2_LocalIpcShare {
        doc /*
          RETIRED (owner decision 2026-12-14). The AF_UNIX local IPC
          door (memnet serve --ipc, MEMNET_IPC_SOCKET) is deleted: no
          host started it and it duplicated TCP serve. Processes that
          must share one session registry SHALL use TCP serve or the
          front desk (MN-REQ-06.22). The id stays so derive and
          original links keep resolving.
        */
        attribute requirementId : String = "MN-REQ-06.2";
        attribute traceMode : String = "doc-only: retired (owner decision 2026-12-14); no part satisfies it";
      }

      requirement def MN_REQ_06_3_TcpServeMigration {
        doc /*
          MAY expose TCP localhost length-prefixed serve as a migration or
          multi-process fallback; it SHALL NOT be treated as the conceptual
          core binding.
        */
        attribute requirementId : String = "MN-REQ-06.3";
      }

      requirement def MN_REQ_06_4_DurableStoreBehindMemNet {
        doc /*
          When a durable online GQL store is present, MemNet SHALL
          remain the sole agent-facing shared memory and the store SHALL
          sit behind MemNet. LLM ↔ store direct (Bolt / driver) SHALL NOT
          be the default teach path. No such store ships: the durable
          cabinet client (memnet.durable: Fake and AgensGraph adapters,
          one sync owner) had no runtime caller and is removed, and
          serve and MCP bind nothing at startup
          (MemNetSystem.durableCabinetShipped=false). The file snapshot is
          the durable copy. A store server SHALL NOT be vendored in-repo.
          Neo4jAdapter, Neo4jLibraryPort, and
          liveNeo4jClaimed are retired on MemNetArchive (#187). When
          MEMNET_NEO4J_URL or any other MEMNET_NEO4J_* variable is set,
          the engine SHALL ignore it and start (no code reads it). SHALL
          NOT crash. SHALL NOT bind a Neo4j adapter.
          Hid SHALL stay off the wire. SHALL NOT fuse retrieve rankers
          (RRF / PPR / Leiden / ANN) into Recall / pin_map. Host search
          SHALL remain outside MemNetSystem; MemNet ships no host-search
          hook (memnet.rag_host_hook removed; skip is valid); SHALL NOT
          nest a hook under MemNetSystem; SHALL NOT add rag_query MCP. SHALL NOT read a Neo4j library.
        */
        attribute requirementId : String = "MN-REQ-06.4";
      }

      requirement def MN_REQ_06_5_HumanUsageLook {
        doc /*
          SHALL provide a read-only human look at live serve usage:
          serve_status (up / host / port), session census
          (@STAT sessions|n/max plus listed ids), housekeep_stats
          (caps / row counts). (The optional ImportGuard armed display
          went with import-slice in 1.0, #375.) The look SHALL observe the serve
          registry / MultitaskSharedStoreBinding and SHALL NOT own
          SessionLifecycle. SHALL NOT expose session_close, mutate,
          ImportGuard key entry, enable toggles that write, or
          reproject. SHALL NOT be agent wire, a second GQL
          API, or a Foam product MCP face (tip is not face). Manage of
          serve / MCP / roll / housekeep remains
          Memnetor + Devicor (CLI/MCP). HTTP/UI MAY stay parked
          (implemented=false) until Core GO. SemVer c only if later
          shipped without teaching agents the page as wire.
        */
        attribute requirementId : String = "MN-REQ-06.5";
      }

      requirement def MN_REQ_06_6_DeviceServicesOneDropletMcp {
        doc /*
          A gateway-host-centred ops fleet SHALL run MemNet engine/serve
          (MemNetCoreLibrary) on one or more serve nodes (device hosts:
          Pi, workstation, SBC) as separate services, each with its own
          session registry. The fleet SHALL instantiate at most one
          MemNet MCP (MemNetMcpServer) as the MemNet tip/ops engine
          face, and that MemNet MCP SHALL sit on the gateway host
          (role; the element names DropletHost and the value "droplet"
          are historical labels of that role).
          That MemNet MCP is NOT the product invent face (tip≠face;
          tipIsFace=false). The product LLM face is the cousin
          SysMLEdge (`sysmledge` MCP on the droplet). MUST NOT invent
          upload/bind (mustNotInventUploadBind). Device hosts SHALL
          NOT nest a second product MCP and SHALL NOT nest
          SysMLEdge-as-product on the device. A tip MemNet MCP on a
          Pi for engine ops (memnet-mcp) is allowed and remains
          tip≠face (not sold as product). mcpNested=false means no
          product MCP nested, not a ban on ops tip. Product questions
          SHALL bind sysmledge only; MemNet tip/ops SHALL bind the
          droplet MemNet MCP and/or the Pi tip. MUST NOT answer
          product questions on the MemNet tip path. Each service
          keeps its own session handles (two handles stay two
          handles). This SHALL NOT be N-server federation (#47): no
          Cypher MERGE of live servers, no requirement that hosts
          share a cabinet, no mashed session ids. Handoff remains
          session id (Path-B import, ImportAbsorb, was removed in 1.0,
          #375; there is no new pipe). Shared Multitask on
          one host still uses one serve (TCP / streamable-http)
          per MN-REQ-12.2.
        */
        attribute requirementId : String = "MN-REQ-06.6";
      }

      requirement def MN_REQ_06_7_SsotToCodeAllocate {
        doc /*
          SHALL allocate shipped logical SSOT parts (MemNetCoreLibrary,
          MemNetMcpServer, transport, session, RecallCommit, MCP, durable,
          pin-map, host-search) to live Python modules in this checkout
          via SoftwareAllocate (logical → code). One Hatch wheel
          (memnet-llm) SHALL instantiate on many hosts (droplet +
          devices); hosts are not extra packages (oneWheelManyHosts).
          The MemNet MCP module remains tip/ops (tipIsFace=false).
          Cousin SysMLEdge SHALL NOT be allocated here
          (sysmlEdgeInWheel=false; inThisRepo=false;
          mustNotInventUploadBind). The allocate package SHALL be
          the implementation tracker: each SoftwareAllocate row is a
          live path record (track=true; implemented=true iff the path
          exists in this checkout). Maintainers SHALL update the row
          when a module ships or moves; a missing path SHALL fail
          honesty tests. The derived map
          (docs/case-studies/ssot-to-code-allocate-map.md) SHALL
          list every row. Cousin sysmledge SHALL remain listed as
          not in this repo (sysmlEdgeTracked=false). MUST NOT invent
          upload/bind. MUST NOT be N-server federation (#47).
          Engine/MCP behaviour code SHALL NOT change solely to
          satisfy this allocate. Hatch stays 0.19.11 honesty c.
        */
        attribute requirementId : String = "MN-REQ-06.7";
      }

      requirement def MN_REQ_06_8_TipMemNetAccessPortal {
        doc /*
          RETIRED (owner decision 2026-12-30): the online MemNet has no fences
          between accounts; users reach it only through a SysteMirage product.
          The ops-portal tip Bearer key is retired. The ops portal SHALL NOT
          issue a tip key, and the online MemNet SHALL NOT accept one.
          Retirement status: specified, not implemented; the current code
          still serves this path. The id stays so derive and original links
          keep resolving. Former text:
          SHALL provide an ops access portal for gated tip MemNet MCP
          keys. This portal is tip/ops access control (tip≠face). It
          SHALL NOT be the SysMLEdge product, a sysmledge key page, or
          an openProject gate. Admin SHALL be Szu-Wei and SHALL mint
          invite links for new users. An invited user SHALL redeem the
          invite onto an allowlist, then sign in with Google OAuth.
          After that login the portal SHALL issue and show that user's
          Bearer key for the tip MCP. Admin SHALL be able to revoke a
          key or an invite. The public tip endpoint
          https://memnet.139-59-255-181.nip.io/mcp SHALL require that
          Bearer (Authorization header) and SHALL forward only after
          auth to the Pi tip MemNet MCP. Unauthenticated MemNet MCP on
          that WWW URL SHALL be refused. Keyed tip MemNet on droplet
          WWW SHALL stay. This portal SHALL NOT grant open MemNet to
          strangers. Free use for strangers remains the SysMLEdge free
          tier or a self-hosted memnet-llm, not this portal. SHALL NOT
          change pin_map or engine operators. The portal web SHALL be
          the ops sidecar (portalWebImplemented=true; inventOnly=false).
          Google client secrets SHALL stay in the environment. nginx
          auth_request SHALL refuse unauthenticated /mcp. SHALL NOT
          sell this as invent_2_green (sellsInvent2Green=false).
          The portal web SHALL look at configured MemNet listeners
          and Bearer client last-used/use-count (statusLookOnly;
          serviceLookImplemented; clientLookImplemented). That look
          SHALL NOT unpark MemNetUsageDashboard HTTP
          (unparksUsageDashboard=false; dashboard httpImplemented
          stays false) and SHALL NOT restart, mutate, or
          session_close from the page.
        */
        attribute requirementId : String = "MN-REQ-06.8";
        attribute traceMode : String = "doc-only: retired (owner decision 2026-12-30); no part satisfies it";
      }

      requirement def MN_REQ_06_9_LanMcpFrontSeveralServes {
        doc /*
          OPTIONAL Later invent (#191): named move ClusterRoute —
          where the session lives. One MemNet MCP front MAY
          catalogue sessions across several LAN memnet serve
          backends. Realised by MemNetLanMcpFront. This is
          engine/tip topology (tip≠face). SHALL NOT be the
          SysMLEdge product face, an AccountFace UI, or
          InvenTree. SHALL NOT nest under MemNetSystem.
          Distinct from MN-REQ-06.6 (one droplet MCP bound to that
          host's serve; device registries stay independent) and
          from MN-REQ-06.10 / #47 (SliceHandCarry: explicit copy
          of a bounded WorkingMemorySlice into another session;
          no shared catalogue; not a live hop).
          Placement: SessionOwnerRegistry entry SHALL be the owner
          of a session. Explicit pin of a new session to a live
          backend SHALL be allowed. Silent hash of sid SHALL NOT
          be the sole routing policy (hash MAY hint placement;
          owner is the registry row). session_open SHALL pin or
          pick a live backend, write the registry, and forward
          open to that serve. session_list SHALL union reachable
          backend catalogues, each row tagged with owner
          backendId, and SHALL NOT look complete if any backend
          clipped or was unreachable. session_current SHALL bind
          one sid owned by exactly one backend.
          One owner: each session lives on exactly one serve.
          SHALL NOT merge graphs across backends. Commit / mutate
          SHALL stay the owning serve's one gate.
          Recall: pin_map SHALL NOT span sessions on
          different backends in one call. Relocating where the
          SAME session lives MAY use SnapshotHandCarry
          (session_save then load, then update the registry).
          Copying atoms into a DIFFERENT session is SliceHandCarry
          (MN-REQ-06.10), not this cluster move.
          SHALL NOT invent shipped import_slice(from_url).
          Caps: hard max_rows / hops and truncation flags SHALL
          survive routing. A multi-backend answer SHALL NOT look
          complete if any backend clipped or was unreachable.
          Failure: serve_status SHALL be per-backend. Owner
          backend down SHALL fail loudly. Session relocate SHALL
          be optional save then load via snapshot dir, not silent
          migrate.
          TTL / expire-save: snapshot dir SHALL be per-backend by
          default. Shared NFS is an optional ops choice, not
          required by this model. Neo4j shared graph DB is
          retired (#189) and SHALL NOT be the cluster store.
          Auth: session ACL SHALL follow the session to its
          backend. LAN front↔backend SHALL require its own auth
          (not an open port). Unauthenticated MemNet MCP on the
          public internet SHALL stay refused (SysteMirage CEO lock).
          Rate cap SHALL remain per-session; a per-backend cap
          MAY be an optional ops overlay.
          One serve already hosts many sessions. This invent
          SHALL make the complexity-versus-capacity trade-off
          visible. inventOnly; implemented=false; codeApproved=
          false; no SemVer bump.
          #191 is closed: the product gateway (MN-REQ-06.12,
          memnet-mcp --transport gateway, 0.19.20) is the shipped
          cut. Agent MCP tools that route by session and
          SnapshotHandCarry relocate stay inventOnly here.
        */
        attribute requirementId : String = "MN-REQ-06.9";
      }

      requirement def MN_REQ_06_10_SliceHandCarryAcrossServes {
        doc /*
          OPTIONAL Later invent (#47 cousin; contrast to #191):
          named move SliceHandCarry — a bounded WorkingMemorySlice
          MAY leave one memnet serve and be absorbed into a
          session on another serve (or into a different session
          on the same serve). This is an explicit copy, not
          ClusterRoute, not a live hop, and not import_slice
          (removed in 1.0, #375). Engine/tip topology (tip≠face). SHALL
          NOT be the SysMLEdge product face, an AccountFace UI,
          or InvenTree. SHALL NOT nest under MemNetSystem.
          Path SHALL be export_pin_map or session_save, then
          operator file copy on the LAN, then mutate of the
          exported GQL or session_load on the destination. The
          SAME-serve import_slice path is removed in 1.0 (#375).
          SHALL NOT invent shipped
          import_slice(from_url). SHALL NOT teach dest-side
          absorb of a remote URL as import_slice.
          Source session SHALL stay on its owning serve. Dest
          SHALL be a different session (same host or other host).
          Caps and truncation flags SHALL survive the file.
          A clipped extract SHALL NOT look complete.
          Commit / mutate SHALL stay the dest session's owning
          serve gate after absorb. Neo4j shared graph DB is
          retired (#189) and SHALL NOT be the pipe. Distinct
          from MN-REQ-06.9 (ClusterRoute: where the session
          lives; pin_map SHALL NOT span backends).
          inventOnly; implemented=false; codeApproved=false;
          no SemVer bump. Public operator text: SysteMirage only.
        */
        attribute requirementId : String = "MN-REQ-06.10";
      }

      requirement def MN_REQ_06_11_AdminServeUsageReport {
        doc /*
          SHALL expose a read-only admin usage report on memnet-serve
          (TcpServeBridge argv proxy; optional
          envelope admin_usage entry). SysteMirage admin MCP / face
          MAY call it later; this repo SHALL NOT nest that admin
          MCP. Distinct from MN-REQ-06.5 (human dashboard may list
          live ids; HTTP parked). This report is admin-only.
          Credential: a serve-process env secret
          (MEMNET_ADMIN_TOKEN), not CapsPolicy agent ACL and not
          MEMNET_CALLER. When that env is unset or blank, the call
          SHALL refuse with named @ERR: admin_unconfigured and
          SHALL NOT emit a report body (empty or partial MUST NOT
          look complete). When configured, the caller SHALL present
          the matching token (--token or envelope admin_token);
          mismatch or missing token SHALL @ERR: admin_denied.
          Read-only: SHALL NOT session_open / close / load / save /
          mutate / purge / slide TTL / touch last-access. Peek the
          live registry only.
          Privacy: counts and caps only. SHALL NOT emit graph
          content, node text, locators, or a real session id
          (mn_…). Each session SHALL appear as a stable opaque
          alias (HMAC of the sid keyed by the admin token) plus
          optional product label. Alias rotation when the token
          rotates is accepted.
          Per serve: live registry occupancy against
          MEMNET_MAX_SESSIONS (default 1024). Per session: row
          count against MEMNET_MAX_ROWS, relation-type count
          against MEMNET_MAX_RELATIONS, last access, TTL left,
          and whether process save-on-expire is armed (process
          Caps flag repeated on each row; not a per-session
          arm today). Process: resident memory, uptime, version,
          configured caps. A field that cannot be computed SHALL
          be named in unavailable; the report SHALL still say
          which fields are present. SHALL NOT fill a missing
          field with zero as if measured.
          Cap pressure since serve start: counts of hard
          refusals by @ERR code (limit_exceeded by kind;
          ingest_budget; frame_too_large; acl_*;
          session_expired) and counts of
          signalled pin_map Truncation by reason. leftover
          silent clips SHALL NOT increment Truncation.
          Surface: CLI `memnet admin usage-report` proxied by
          serve, plus optional JSON envelope {admin_usage:true,
          admin_token}. SHALL NOT appear on the agent MCP tool
          list (onAgentMcp=false; MN-REQ-07.3). Not GQL agent
          wire. Stdout is one JSON object.
          Product label: CLI session open MAY take optional
          --product (gate-side hint; not required of agents).
          MCP session_open SHALL NOT grow this argument (would
          appear on the agent tool list). Open question
          (mcpProductLabelOpen): how an in-process MCP-only
          gate attaches a product label without changing the
          agent usage method — unbuilt; MUST NOT invent an MCP
          arg in this cut. No SemVer bump.
          Verbs block (MN-REQ-06.21): the report SHALL include a
          verbs object of per-verb usage counters since process
          start. It is counts only (calls, errors, rows touched, a
          server_ms histogram) keyed by verb; the privacy rules
          above still apply to it.
        */
        attribute requirementId : String = "MN-REQ-06.11";
      }

      requirement def MN_REQ_06_12_ProductGateway {
        doc /*
          SHALL provide MemNetProductGateway as a capability of
          memnet-mcp (MemNetLanMcpFront), not a separate droplet
          shim. Online products (Endleaf now; Atelier and
          SysMLEdge later) SHALL reach a memnet serve only
          through this gateway. tip≠face. SHALL NOT nest under
          MemNetSystem. SHALL NOT bump SemVer for this cut.
          Plain MCP on the product deployment is retired (2026-12-30): the
          online MemNet has no fences between accounts; users reach it only
          through a SysteMirage product (MN-REQ-06.22 (2)). The online gateway
          SHALL accept credentials only for SysteMirage products.
          When MEMNET_GATEWAY_CONFIG is unset (dev or single
          host), memnet-mcp SHALL keep a single backend:
          in-process, or one MEMNET_SERVE_HOST and
          MEMNET_SERVE_PORT when MEMNET_MCP_TRANSPORT=tcp.
          Those are dev modes, not the product path.
          Registry: a config file SHALL map each backend id to
          a tailnet host and port. No host literal in code.
          Route by product (the credential), optional house,
          and session. SessionOwnerRegistry row SHALL be the
          one owner. SHALL NOT move a live session onto another
          backend. Failover SHALL apply only when placing a
          new session (session open, or session load from a
          file) and the request names neither house nor
          backend. A named house or backend that is down SHALL
          refuse gateway_backend_unreachable. Owner down on a
          later call SHALL refuse the same way.
          Auth: one credential set per product, stored as sha256
          only, scoped to that product's backends, rotatable by
          adding a hash and revocable by flag. SHALL NOT accept
          mn_tip_ portal keys or MEMNET_MCP_HTTP_TOKEN as this
          credential (the MN-REQ-06.8 tip key is retired, 2026-12-30).
          Pass-through: args and stdin SHALL be forwarded
          unchanged. Engine @ERR, @WRN, @STAT and exit_code
          SHALL return as the backend wrote them, except the
          session-list membership filter (filtered n in
          @STAT: sessions|n/max). The gateway SHALL NOT enforce
          MAX_ROWS, mutate batch lines, or value bytes below
          the backend. The only gateway size cap is the
          request-body ceiling (default 4 MiB, contract).
          Each product SHALL pin a backend version. Mismatch
          SHALL refuse gateway_backend_version_mismatch and
          SHALL NOT forward.
          Session open, load, save, close and list SHALL stay
          inside the product namespace. List SHALL omit another
          product's sessions. A foreign or unknown session
          SHALL refuse gateway_forbidden_session.
          Listener SHALL bind loopback or tailnet (100.64.0.0/10
          or Tailscale IPv6) by default. A public bind SHALL
          be refused unless MEMNET_GATEWAY_ALLOW_PUBLIC=1.
          Gateway refusals SHALL be @ERR: gateway_<code>|…
          distinct from engine @ERR. Admin counts SHALL be per
          product and SHALL omit graph content and session ids.
          The #191 catalogue (MCP tool union across backends,
          SnapshotHandCarry) stays inventOnly on
          MemNetLanMcpFront. This leaf is the shipped cut
          (implemented=true).
        */
        attribute requirementId : String = "MN-REQ-06.12";
      }

      requirement def MN_REQ_06_13_ServeRequestIsolation {
        doc /*
          Concurrent memnet serve commands (TCP and the product
          gateway, which forwards to that serve) SHALL isolate
          each request's stdout, stderr, and exit_code. One
          caller's records SHALL NOT appear in another caller's
          envelope. A failed write SHALL NOT come back with
          another call's success text or exit_code 0.
          Capture SHALL be per request (context-local streams).
          A process-wide swap of sys.stdout / sys.stderr is not
          sufficient on a threaded serve. Requests on different
          sessions MAY still run together; isolation SHALL NOT
          require a serve-wide lock.
        */
        attribute requirementId : String = "MN-REQ-06.13";
      }

      requirement def MN_REQ_06_14_SafeServeUpgrade {
        doc /*
          SHALL upgrade a live memnet-serve without silently
          dropping a loaded session. The procedure stays inside
          memnet serve: snapshot every loaded session, restart
          on the new version, reload every session. Same usage
          method (cue then pin_map, mutate). No SemVer bump.
          Patch-level c on 0.19. memnet-mcp and the product
          gateway are outside this procedure. During the restart
          they see serve_draining or a connection error; the
          client pause through it is MN-REQ-06.19. There is no
          helper that edits a systemd unit or a gateway version
          pin.
          Admin drain: credential MEMNET_ADMIN_TOKEN (same gate as
          MN-REQ-06.11; unset admin_unconfigured; mismatch
          admin_denied). Command `memnet admin upgrade-prepare`
          and envelope {upgrade_prepare:true, admin_token}. Not an
          agent MCP tool (onAgentMcp=false).
          Drain enters quiesce. It refuses a new command with
          @ERR: serve_draining|retry_after_s=<seconds>. It
          finishes commands already in flight, then snapshots
          every loaded session through the lossless snapshot path
          (MN-REQ-01.9). It writes a manifest in the state dir
          (MEMNET_STATE_DIR): session ids, row and edge counts,
          checksums, serve version, snapshot format version.
          A session that cannot be saved (snapshot_unsaveable and
          any other save failure) SHALL be named in the report.
          ready_to_stop SHALL stay false unless the operator passes
          the explicit allow-unsaved override. A session MUST NOT
          be lost silently.
          New serve startup reads that manifest, reloads every
          saved session, and checks counts and checksums. It
          reports @STAT: upgrade_restore|ok|n|failed|m. It keeps
          the snapshot files. A snapshot written by an older patch
          (format v1) SHALL load. If the format is unsupported or
          a snapshot is corrupt, startup SHALL fail loudly and
          SHALL NOT delete or rewrite the snapshot files.
          A clean restore (failed = 0) of the upgrade set SHALL
          retire the manifest inside that same startup, before the
          process accepts work. The operator does not run a
          separate retire command. Retire is an audit mark only
          ("retired": true and "retired_at"; the manifest keeps its
          mtime, upgrade.py::retire_manifest): a retired manifest SHALL stay
          a restore candidate, so a later restart restores again
          from the newest valid set under MN-REQ-06.17. A failed
          restore SHALL NOT retire. Start-up reads both the upgrade
          manifest and the checkpoint manifest (MN-REQ-06.17);
          upgrade-prepare stamps "timestamp" in the ready manifest
          and in the blocked report (upgrade.py::prepare_upgrade).
          Restored sessions keep the same session id, CapsPolicy
          ACL bindings, TTL expiry clock, and house (the session
          tag map). Product label is kept with the passport.
          Operator: install the new venv, run upgrade-prepare,
          check ready_to_stop, restart the unit on the new venv,
          read the restore stat. To roll back, point the unit at
          the old venv. No real session id in docs or tests.
        */
        attribute requirementId : String = "MN-REQ-06.14";
      }

      requirement def MN_REQ_06_15_ServeCheckpoint {
        doc /*
          SHALL checkpoint every loaded session to disk without
          draining the serve and without refusing traffic.
          Patch-level c on 0.19. Same usage method (cue then
          pin_map, mutate). No SemVer bump.
          Admin credential MEMNET_ADMIN_TOKEN (same gate as
          MN-REQ-06.11 and MN-REQ-06.14; unset
          admin_unconfigured; mismatch admin_denied).
          Command `memnet admin checkpoint` and envelope
          {checkpoint:true, admin_token}. Restore-test helper
          `memnet admin checkpoint-verify <dir>`. Neither is an
          agent MCP tool (onAgentMcp=false).
          For each loaded session, take that session's lock only
          long enough to serialise a consistent copy. Other
          sessions keep serving. A new session open SHALL NOT
          be refused (refusesNewSessionOpen=false). The serve
          SHALL NOT enter quiesce (drainsServe=false).
          Write the copy through the lossless snapshot path
          (MN-REQ-01.9), atomically (temp file, fsync, rename),
          to <MEMNET_STATE_DIR>/checkpoint/<session>.snap.
          Overwrite the previous checkpoint for that session.
          Remove checkpoint files for sessions that are no
          longer loaded. A skipped session SHALL NOT keep an
          older snap in that directory: the directory after a
          run holds one snap per session saved in that run.
          Write checkpoint-manifest.json in that directory.
          Reuse the upgrade manifest row (session, rows, edges,
          checksum) plus serve version, snapshot format version,
          and a timestamp.
          A session that cannot be saved (snapshot_unsaveable
          and the reason) SHALL be named and skipped. It SHALL
          NOT fail the other sessions. The exit code SHALL be
          non-zero when any session was skipped. Print
          @STAT: checkpoint|ok|n|skipped|m|bytes|b.
          SHALL NOT slide TTL or expiry clocks, and SHALL NOT
          change session ids, CapsPolicy ACL, or live state.
          A checkpoint SHALL NOT retire a manifest and SHALL
          NOT load a snapshot into the live registry: the
          checkpoint command still only writes. Serve start-up
          restore reads checkpoint-manifest.json as one of its
          two candidates and may load that set (MN-REQ-06.17);
          restore never writes the checkpoint manifest.
          checkpoint-verify loads every snapshot in the given
          directory into a throwaway in-process store and
          checks row counts, edge counts, and checksums against
          the manifest. It prints
          @STAT: checkpoint_verify|ok|n|failed|m.
          A corrupt or missing snapshot file SHALL fail that
          check. The weekly restore test runs this helper on a
          restic-restored copy. No real session id in docs or
          tests.
          Live persist (MN-REQ-06.20, stage 1): checkpoint is
          unchanged. The persist worker does not replace, source or
          trigger it, and oversize sessions are still covered only by
          checkpoint. Sourcing checkpoint from the worker is stage 2,
          planned and not approved.
        */
        attribute requirementId : String = "MN-REQ-06.15";
      }

      requirement def MN_REQ_06_16_SnapshotAcl {
        doc /*
          SHALL persist the session CapsPolicy ACL in every session
          snapshot written by session save, expire save, checkpoint,
          and safe upgrade: enabled flag, per-caller grants (pin_map,
          mutate, WorkerWriteScope), and optional bind. session_load
          SHALL restore it, including the keep_id reload path.
          The ACL SHALL be one comment line (#@ACL:) after @SNAP.
          @SNAP is version 2 for every snapshot this patch writes.
          A version 2 snapshot with no ACL line SHALL fail the load
          with bad_snapshot. Only a version 1 snapshot (written before
          the ACL was persisted) SHALL load with ACL off, and the load
          output SHALL say so (@ACL: absent|off). Loaders SHALL still
          accept version 1. A malformed ACL line SHALL fail the load;
          it SHALL NOT silently load with ACL off. The load output
          SHALL NOT print the bind lease. The bind SHALL store only the
          SHA-256 of the lease, and the caller re-presents the lease to
          mutate; the snapshot and the upgrade passport SHALL NOT hold
          the raw lease. Snapshot files and the upgrade and checkpoint
          manifests SHALL be written atomically (0600 temp file, fsync,
          rename) at mode 0600. The snapshot and the upgrade passport
          share one ACL serialiser. A save SHALL refuse when the ACL
          does not reload to the same grants. Malformed bind (no lease
          digest, not a dict, or no mission_id) SHALL fail bad_snapshot.
          The first format 2 write over a format 1 file SHALL first copy
          the v1 bytes once to <file>.v1.bak at mode 0600; an existing
          backup SHALL NOT be overwritten; no dual write. Rollback to
          0.19.23 restores the .v1.bak files; writes after the upgrade
          are lost, and an old build refuses v2 loudly. No SemVer bump.
          Live persist (MN-REQ-06.20, PR 3): every live base file
          <live>/<sid>/base.<G>.snap is a snapshot like any other and
          SHALL carry the #@ACL: line; live base, MANIFEST and STATE
          files SHALL be mode 0600 in 0700 dirs and written atomically
          (tmp, fsync, rename, fsync dir). snapshotFormatVersion stays
          2; no new # lines.
        */
        attribute requirementId : String = "MN-REQ-06.16";
      }

      requirement def MN_REQ_06_17_RestartRestoreNewestSet {
        doc /*
          Status: implemented. Restart restore from the newest valid
          snapshot set. Before this cut start-up read only the upgrade
          manifest and skipped it silently once retired, so a restart
          after a checkpoint came up with 0 sessions. Code refs at
          d64bedf, parts/common/memnet/memnet/upgrade.py; serve.py calls
          startup_restore_or_exit unchanged.
          (1) Candidates. With state root R (MEMNET_STATE_DIR, else the
          default state dir), every serve start SHALL consider two
          snapshot sets (upgrade.py::_candidate_paths): "checkpoint",
          R/checkpoint/checkpoint-manifest.json, whose row file SHALL be
          a single name under R/checkpoint (any other value makes the
          set invalid, upgrade_manifest; upgrade.py::_row_rel); and
          "upgrade", R/upgrade-manifest.json, whose row file is relative
          to R. upgrade-blocked.json is never a candidate.
          (2) Timestamp. A set's time SHALL be the manifest "timestamp"
          when it parses as ISO-8601 with a UTC offset or Z, else the
          manifest file mtime as UTC, recorded as timestamp_source
          "manifest" or "mtime" (upgrade.py::_check_candidate). Legacy
          upgrade manifests have no timestamp and fall back to mtime.
          (3) Order. Newest first; on an exact tie the upgrade set goes
          before the checkpoint set, because it was taken drained
          (upgrade.py::_ranked).
          (4) Retired. "retired" SHALL NOT remove a candidate. It means
          the upgrade set was restored cleanly at least once and is kept
          for audit with "retired_at". Every later restart restores
          again. Restore SHALL NOT write the checkpoint manifest.
          (5) Pre-flight. Before anything is loaded, with no registry
          change, each set SHALL be checked (upgrade.py::_preflight): the
          JSON loads and is an object, else upgrade_manifest; for
          "upgrade", ready_to_stop is true, else upgrade_not_ready; the
          snapshot format is supported, else upgrade_snapshot_format;
          sessions is a list of objects, else upgrade_manifest; for
          every row the file exists (snapshot_not_found), its sha256
          equals checksum_sha256 (upgrade_checksum) and its body after
          the passport starts with the snapshot magic (bad_snapshot).
          (6) Choice and fallback. The first set in that order that
          passes pre-flight SHALL be loaded. Every newer set that
          failed SHALL be reported loudly, one line per set on stdout
          and on stderr, @WARN: restore_fallback|<source>|<code>|<detail>,
          and one {source, code, detail} entry in the report's
          "rejected" (upgrade.py::restore_manifest). A corrupt newest set
          therefore falls back to the older intact one and says so on
          every start.
          (7) None. No candidate file at all SHALL be skipped (a fresh
          state dir; 0 sessions, no line). Candidates present but none
          valid SHALL raise the newest set's own code: start-up prints
          @ERR: <code>|<detail> and exits 3 (upgrade.py::restore_manifest,
          upgrade.py::startup_restore_or_exit). A manifest on disk SHALL never give a silent 0.
          (8) Load. The chosen set loads as before (keep_id,
          preserve_clocks; counts, house, session id and the
          mutated-file rollback; upgrade.py::_restore_one). Checkpoint rows
          have no passport: the ACL comes from the snapshot #@ACL line,
          the product from the row, and the clock check compares the
          row expires_at (upgrade_clock). A registry that is not empty
          is refused upgrade_restore_registry_busy. A failure while
          loading a set that passed pre-flight is a per-session failure:
          start-up exits 3 with no fallback (upgrade.py::startup_restore_or_exit).
          (9) Empty. A valid newest set with no sessions wins: it
          records that nothing was loaded, so older sessions are not
          brought back.
          (10) Report. upgrade-restore.json keeps every key and adds
          source, timestamp, timestamp_source, manifest (path relative
          to R) and rejected (upgrade.py::RestoreReport). Start-up prints
          @STAT: restore_source|<source>|<timestamp> and then the
          unchanged @STAT: upgrade_restore|ok|n|failed|m, each on stdout
          and stderr. Retire (MN-REQ-06.14) runs only when the source is
          upgrade and failed = 0 (upgrade.py::startup_restore_or_exit).
          (11) Interface. RestoreCandidate (source, manifest_path,
          snap_root, timestamp, timestamp_source, error_code,
          error_detail) and restore_candidates(directory=None), newest
          first, pre-flight done, read only (upgrade.py::RestoreCandidate,
          upgrade.py::restore_candidates); RestoreReport gains source, timestamp, rejected;
          restore_manifest, startup_restore_or_exit and retire_manifest
          keep their names and signatures.
          (12) Accepted risk. A restart replays the newest set, so a
          session closed after that set was written comes back until
          the next checkpoint. Operators run memnet admin checkpoint
          after closing sessions and before a planned restart; the
          hourly checkpoint bounds the rest. Both manifests are stamped
          by a running serve; on a host without a real-time clock,
          restart after the clock has synchronised.
          Same usage method; no SemVer bump. No real session id in docs
          or tests. Verify: MN-VER-06-S15. Behaviour:
          RestartRestoreChoice. Evidence: tests/test_restart_restore.py,
          tests/test_safe_upgrade.py::test_clean_restore_retires_and_a_later_start_still_restores.
          (13) Live candidate (implemented, PR 4; MN-REQ-06.20;
          upgrade.py _restore_with_live). Only when MEMNET_PERSIST=full; with off, start-up
          ignores the live dir and (1) to (12) are exactly today's
          behaviour. The live dir is AUTHORITATIVE when
          <live>/STATE.json parses, complete=true and its heartbeat is at
          or after the newest valid checkpoint or upgrade set timestamp
          (rule (2)). Then every <sid>/ with a valid MANIFEST (sha256
          matches; loads via load_snapshot_text with keep_id and
          preserve_clocks) is restored; sessions absent from live are NOT
          restored (closed or expired after the last set, which closes
          the accepted risk in (12)); a sid whose MANIFEST says skipped
          (oversize) is restored from its row in the newest valid set,
          if any. An invalid live sid dir is renamed
          <sid>.failed.<UTC stamp> (never deleted), that sid falls back
          to its row in the newest valid set if any, and start-up prints
          @WARN: restore_fallback|live|<code> (no sid). Not authoritative:
          the set-level restore of (1) to (10), then a per-session
          override: a live dir whose MANIFEST updated is at or after the
          chosen set timestamp replaces that sid's set row (or adds a
          live-only sid); an older live dir is renamed <sid>.stale.<stamp>.
          Report: @STAT: restore_source|live|<timestamp> when live is
          authoritative, the existing line otherwise, plus
          @STAT: restore_live|ok|n|fallback|m|stale|k. Restored sessions
          are then persisted by the worker as usual.
          (14) Implementation choices (PR 4). The live candidate is used
          only when the live dir holds STATE.json or a sid dir; otherwise
          (and with off, or an invalid MEMNET_PERSIST* value, which then
          stops the serve with config_conflict as before) start-up output
          and files are byte-identical to (1) to (12). No set on disk:
          the live dir is the source (restore_source|live). Sets on disk
          but none valid: live is used only when STATE is complete (the
          rejected sets are still warned); else rule (7), exit 3. The
          STATE heartbeat names the start of the last finished worker
          pass (or, when a session is still dirty after that pass, the
          older start of the pass that last saved it: MN-REQ-06.20 (16))
          and MANIFEST updated the capture time, both UTC with
          microseconds, so a heartbeat at or after a set means every
          session dirty at that instant was captured after the set. The
          MANIFEST carries the session product (a PR 3 MANIFEST without
          it takes the set row's). Live codes: persist_manifest,
          persist_checksum, snapshot_not_found, persist_counts,
          persist_session_id, persist_load or the loader's own code
          (bad_snapshot, ...); an oversize sid with no set row is lost
          and warned persist_oversize. Idempotent: a start that died
          after renaming <sid>.failed.<stamp> left no live dir for that
          sid; a .failed dir stamped at or after the heartbeat second
          still sends that sid to its set row (persist_failed_dir).
          Renames never overwrite (the next free second is used) and
          never delete. upgrade-restore.json adds a "live" object only
          when the live candidate ran. A session restored from its live
          base is adopted by the worker as current (no rewrite).
          .stale and .failed dirs are kept until an operator removes
          them. Verify: MN-VER-06-S22.
        */
        attribute requirementId : String = "MN-REQ-06.17";
      }

      requirement def MN_REQ_06_18_McpExtraFailFast {
        doc /*
          Status: implemented. memnet-mcp fails fast without the [mcp]
          extra. Before this cut a plain install crash-looped the unit
          with an ImportError traceback before main ran.
          (1) The memnet-mcp console entry SHALL be
          memnet_mcp.entry:main (pyproject.toml [project.scripts]);
          python -m memnet_mcp SHALL call the same main
          (memnet_mcp/__main__.py). Before it parses any argument, main
          SHALL import mcp.server.fastmcp and then uvicorn
          (parts/memnet-mcp/software/memnet_mcp/entry.py::require_mcp_extra).
          (2) On the first missing module it SHALL write exactly one
          line to stderr, nothing to stdout and no traceback, and exit
          2: @ERR: mcp_extra_missing|memnet-mcp needs the mcp extra
          (missing module: <mcp|uvicorn>); install with: pip install
          'memnet-llm[mcp]'. The hint is MCP_EXTRA_HINT.
          (3) Every transport (stdio, streamable-http, the product
          gateway) needs the extra, and --help without it gives the same
          one line: one install rule for every memnet-mcp unit.
          (4) The server module keeps its own import guard for direct
          imports, quoting the hint the same way. Install and upgrade
          docs SHALL say that any host running memnet-mcp installs
          memnet-llm[mcp] (README.md; docs/operations/safe-upgrade.md
          step 1; product-gateway-contract.md; memnet-lan-mcp-front.md).
          The memnet CLI and memnet serve do not need the extra. No
          SemVer bump. Verify: MN-VER-06-S16. Evidence:
          tests/test_mcp_extra_missing.py.
        */
        attribute requirementId : String = "MN-REQ-06.18";
      }

      requirement def MN_REQ_06_19_RestartSafeTransport {
        doc /*
          Status: implemented. Owner goal t1305u: an upgrade may
          pause callers, but sessions SHALL work after it. A restart
          or drain of memnet serve, memnet-mcp-http or the product
          gateway SHALL pause callers by bounded retry. It SHALL NOT
          drop an MCP session or fail a durable in-flight read. A
          write SHALL NOT be silently replayed.
          (1) memnet-mcp streamable-http is stateless: FastMCP
          stateless_http=true and json_response=true
          (memnet_mcp/server.py). No tool keeps per-MCP-session
          state; the MemNet session is a tool argument. After a
          restart, a tools/call with no Mcp-Session-Id header works.
          (2) ServePool.send (memnet/serve_pool.py) retries within
          MEMNET_SERVE_RETRY_S (default 30 s; 0 turns retry off)
          with exponential backoff and jitter (0.1 s doubling, cap
          2 s). Retry any request that was not delivered: connect
          refused or reset, or the frame not fully written (the
          serve acts only on a whole frame). Retry any request the
          serve refused with @ERR: serve_draining|retry_after_s=N,
          after at least N seconds. When the budget runs out, the
          last connect error or the draining envelope surfaces.
          (3) A reset after the whole frame was written is retried
          for READ requests only. A WRITE surfaces the error and is
          delivered once. One module classifies requests
          (memnet/serve_retry.py): a READ allowlist (version,
          guide, examples, map show and fields, relations list,
          session current, list and expire-status, read
          list, query pin-map, warm, walk,
          housekeep stats and dangling, export pin-map without
          --out, admin usage-report; session resume, query neighbors,
          path and context and housekeep stale, orphans and recyclable
          were removed in 1.0, #375). Every other request is a
          WRITE, so an unknown verb is never replayed.
          (4) The product gateway and the memnet-mcp tcp client
          inherit (2) and (3) through send_command. Neither gates on
          probe first. The gateway caches no failed version check.
          One retry loop only; the gateway adds no budget of its own.
          No SemVer bump. Verify: MN-VER-06-S17. Evidence:
          tests/test_serve_restart_retry.py,
          tests/test_mcp_http.py::test_tools_call_works_after_restart_without_session_header.
        */
        attribute requirementId : String = "MN-REQ-06.19";
      }

      requirement def MN_REQ_06_20_IncrementalLivePersist {
        doc /*
          Status: stage 1 worker implemented (PR 3, memnet/persist.py:
          config, memnet-persist thread and watchdog, live dir, STATE,
          removal, failure backoff, SIGTERM drain, @STAT lines). It uses
          the PR 1 seam snapshot.capture_view and snapshot_text_from_view.
          Restart restore from live (13 of MN-REQ-06.17) is implemented
          (PR 4, upgrade.py): with full, start-up reads the live dir before
          the worker starts. The opt-in durable ack of (17) is
          implemented (#314). Stage 2 (delta log, compaction child, lazy
          restore) is planned and not approved; nothing below claims it. Design note:
          docs/design/incremental-persist.md.
          (1) Config. Read once at serve start; an invalid value SHALL
          fail start with a config_conflict-style error, as Caps()
          does. MEMNET_PERSIST SHALL default to full (owner decision 2026-12-30):
          unset means full. It MAY be turned off explicitly with
          MEMNET_PERSIST=off; any other value, "delta" included, SHALL be
          refused at start. The default change is specified, not implemented:
          the current code still defaults to off.
          MEMNET_PERSIST_DIR defaults to R/live, R being
          MEMNET_STATE_DIR or the default state dir.
          MEMNET_PERSIST_INTERVAL_MS = 1000 (scan tick);
          MEMNET_PERSIST_META_S = 60 (meta-only changes persisted at
          most this often); MEMNET_PERSIST_FULL_MAX_ROWS = 20000;
          MEMNET_PERSIST_SAVE_GAP_FACTOR = 99 (save spacing, see (16);
          a non-negative integer, 0 valid; negative or non-integer is
          config_conflict at start).
          (2) Off. With MEMNET_PERSIST=off there SHALL be zero
          behaviour change: no thread, no files, no SIGTERM handler,
          and restart restore ignores the live dir.
          (3) Live dir. Engine-owned state, not a user file. Dirs mode
          0700, files mode 0600. Every write SHALL be tmp, fsync,
          rename, fsync(dir). Layout:
          <live>/STATE.json {state_format:1, serve_version, started,
          heartbeat, complete}, times UTC with Z;
          <live>/<sid>/MANIFEST.json {manifest_format:1, session_id,
          serve_version, gen, base {file "base.<G>.snap", sha256,
          rows, edges, bytes}, updated};
          <live>/<sid>/base.<G>.snap SHALL be byte-identical to
          write_snapshot of the session at capture time (format 2, no
          new # lines; the MN-REQ-01.9 contract is unchanged). The sid
          dir name follows the expire_snap_filename safety rule; an
          unsafe sid is not persisted and is counted. Sids SHALL NOT be
          logged.
          (4) Step order per save: base.<G>.snap.tmp, fsync, rename,
          fsync dir; then MANIFEST tmp, fsync, rename, fsync dir; then
          delete older base files and tmp files. Recovery reads
          MANIFEST; files it does not name are deleted. Every step is
          idempotent.
          (5) Worker. Only when full: one daemon thread
          "memnet-persist", started after start-up restore, in serve.
          It ticks every INTERVAL_MS and
          wakes on stop. A registered session is dirty when
          store.change_count or the header fingerprint (ACL line, LIM
          line, IDHW line, relations, tag_map lines, has_writes) differs
          from the last persisted values. A meta-only change
          (modified_at, expires_at, ttl) is dirty only when at least
          META_S has passed since the last persist. A session never
          persisted is dirty.
          (6) Capture. The worker SHALL take entry.lock by a
          non-blocking try-acquire (as _expire_drop_if_overdue does);
          after 5 consecutive misses, one blocking acquire with a 2 s
          timeout. Under the lock it takes only the copy-on-write
          FrozenSessionView and the fingerprints, then releases. Emit,
          the full verify guard, the budget check and all file IO run
          off the lock from the frozen view. The session lock SHALL
          NEVER be held during emit, verify or IO.
          (7) Ack. By default a reply means applied in RAM. RPO is about
          INTERVAL_MS plus the save time, plus up to k x the last save
          for a session that keeps changing (16). A durable mutate is
          the exception, see (17).
          (8) Oversize. A session with more than FULL_MAX_ROWS rows SHALL
          NOT be persisted, except a session opted in to the raised row cap
          (MN-REQ-14.5): its limit is max(FULL_MAX_ROWS, its row cap in
          force), so it is always persisted. It is counted as oversize, @WRN
          persist_oversize is written once per session in the serve log,
          and the worker writes <live>/<sid>/MANIFEST.json with
          "skipped":"oversize" and no base, so restart restore falls back
          to that sid's checkpoint or upgrade set row instead of
          dropping it. Checkpoint still covers it.
          (9) Removal. A session that left the registry (close, expire
          drop, evict) SHALL have <live>/<sid> deleted, only if the sid
          is still absent from the registry at delete time. Removal of a
          session SHALL never be blocked by the worker.
          (10) Failure. OSError (ENOSPC, EIO, ...) or snapshot_unsaveable
          SHALL keep the previous files, remove tmp, mark the session
          persist_failed=<code> and back off exponentially from 1 s to
          60 s. RAM stays authoritative and writes keep being accepted.
          Lag is now minus the first dirty time; over 10 s counts
          persist_lag (warn); over 60 s raises an alert line in status,
          still accepting. A dead worker thread SHALL be restarted by a
          watchdog and counted.
          (11) STATE.json is written at worker start with
          complete=false, its heartbeat on every tick at most every 5 s,
          and complete=true after a pass in which every registered
          session, except oversize or unsafe ones, has a current
          MANIFEST and no failing save; complete=false again after a
          pass in which one does not.
          (12) Graceful stop, only when full. A SIGTERM or SIGINT
          handler in the serve main process: a helper thread puts the
          drain gate into quiesce (new requests get
          serve_draining|retry_after_s, the upgrade envelope), waits for
          in-flight requests up to MEMNET_UPGRADE_DRAIN_WAIT_S, then
          worker flush_all (meta forced), writes the STATE heartbeat,
          then server.shutdown(); exit 0. A second signal exits at once.
          (13) serve_status (admin, no sids) SHALL add:
          @STAT: persist|mode|<off|full>|sessions|<n persisted>|dirty|<n>|lag_ms_max|<ms>|oversize|<n>
          @STAT: persist_flush|count|<n>|last_ms|<ms>|last_bytes|<b>|fail|<n>|last_fail|<code|->
          @STAT: persist_health|failed_sessions|<n>|lag_alert|<n>|thread_restarts|<n>|complete|<0|1>
          (14) Verify guard. Every base passes the unchanged full verify
          guard of write_snapshot; a failure is snapshot_unsaveable and
          handled as (10). MN-REQ-01.4 (one durable blob per explicit
          save) and MN-REQ-01.9 (byte-exact round trip) are unchanged.
          MN-REQ-06.15 checkpoint is unchanged in stage 1: the worker
          does not replace or source it. Restart restore from live is
          MN-REQ-06.17 (13) (live candidate, implemented in PR 4). ACL and file modes:
          MN-REQ-06.16. No agent-wire change. No real session id in
          docs or tests.
          (15) Implementation choices (PR 3). The @STAT: persist lines
          are printed only while the worker runs (full); with off the
          status output is byte-identical to before. The persist line
          ends with |unsafe|<n> (registered sessions whose sid fails the
          dir-name rule) and persist_health ends with |schema_drop|<n>
          (snapshot_schema_drop warnings the worker could not print; the
          serve log gets @WRN: persist_schema_drop|<n>). At worker start
          a sid dir whose session is not registered is renamed
          <sid>.stale.<UTC stamp> when it holds a MANIFEST (never
          deleted; restart restore has already read the live dir) and deleted otherwise; a
          trusted dir of a registered session loses the files its
          MANIFEST does not name. A second signal during the drain exits
          at once with status 128 + signal number. A failure of the
          directory fsync after the MANIFEST rename counts as a failed
          save (the new generation is already named).
          (16) Save spacing. After a successful save of a session that
          took save_s seconds (emit plus file steps, measured as a float,
          never truncated to whole ms), the worker SHALL NOT save that
          session again until k x save_s has passed, k being
          MEMNET_PERSIST_SAVE_GAP_FACTOR (default 99). A session that
          stays dirty then costs the worker at most about 1/(1+k) of its
          time (1% at 99). The first save of a session is not delayed;
          k = 0 is every tick (the PR 3 cadence). A failed save keeps
          the (10) backoff and does not use k. flush_all and the (12)
          drain SHALL ignore the gap and save every dirty session. A
          session waiting for its gap stays dirty: its first dirty time
          is kept, so lag, persist_lag and lag_alert count the wait (a
          large session is expected to trip them; thresholds unchanged).
          While a session is still dirty after a pass (waiting for its
          gap, or its lock was busy), the STATE heartbeat SHALL NOT be
          later than the start of the pass that last saved it, so a
          checkpoint taken during the wait keeps the write on restart
          (MN-REQ-06.17 (13)).
          Durability cost: a session that keeps changing reaches disk up
          to k x its last save late (about 8 s at 80 ms, minutes on a
          raised-cap session of seconds per save).
          (17) Durable ack (#314). mutate --durable (MCP durable=true)
          SHALL reply only after a MANIFEST naming a base that holds the
          batch is committed (the (4) step order). The request thread
          applies the batch, releases the session lock, then saves that
          session under the worker's pass lock: capture as (6) with a
          blocking acquire, ignoring the (16) gap and the (10) backoff.
          Each capture takes a sequence number under the session lock;
          a waiter whose write was done before a committed capture's
          number was taken is confirmed by it without a new save (group
          commit). No write SHALL be confirmed before its base is on
          disk. With persist off: durable_unavailable|persist_off and
          nothing written. Not confirmed (oversize per (8), an errno,
          timeout after 30 s for the pass lock, session_gone, lock_busy,
          unsafe_sid): @ERR: durable_failed|<code>, ok=0 fail=1; the
          batch stays applied in RAM and the worker keeps trying as (10).
          Without --durable nothing changes.
          Verify: MN-VER-06-S18 (PR 1), S19, S20, S21 (PR 3), S22
          (PR 4), S24 (save spacing), S25 (durable ack). Parts:
          PersistWorker, PersistMod.
        */
        attribute requirementId : String = "MN-REQ-06.20";
      }

      requirement def MN_REQ_06_21_PerVerbUsageCounters {
        doc /*
          SHALL keep process-lifetime, aggregate-only usage counters
          for every MemNet command that runs, so an operator can see
          what is called without reading session content.
          (1) Count once per command, wherever it runs: memnet serve
          (TCP or AF_UNIX), in-process CLI (run_argv /
          InProcessEngine) and in-process MCP (run_memnet default
          transport). The serve records from request_log.finish
          (skip probes excluded); run_argv records only when no
          request trace is active, so nothing is counted twice. With
          MEMNET_MCP_TRANSPORT=tcp the serve process counts the
          request and the MCP client process does not.
          (2) Key: the op, the same string family as the request
          log (mutate, session save, query pin-map, admin
          usage-report, --version, leftover aliases); MCP tools
          count under the CLI argv they build (pin_map counts as
          query pin-map). An op that is not a known command name
          counts as other; envelope-only requests use their flag
          name (admin_usage). Never a session id, token, path or
          payload text.
          (3) Per op since process start: n (calls); errors (calls
          whose outcome is not ok, same outcome family as the
          request log: @ERR code, error, usage, peer_gone,
          response_too_large, incomplete_frame); rows_touched (sum
          over calls that measured it; null while none did; an
          unmeasured call SHALL NOT count as zero); and a server_ms
          histogram (work time, not queue wait) with counts only in
          fixed buckets le_1, le_5, le_10, le_25, le_50, le_100,
          le_250, le_500, le_1000, le_2500, le_5000, gt_5000 (the
          10000+ overflow). No raw samples. Totals n, errors and
          rows_touched (measured only) across ops.
          (4) Rows touched in one request: each MemStore upsert, each
          successful delete and each snapshot bulk-load row on the
          write path, each snapshot row written by a save; each
          record in a pin_map, read list, query walk or query
          follow reply on the read path (records, not
          bytes). The request value is max(writes, reads), so a
          record both written and emitted is not counted twice. A
          ContextVar integer per request; never parsed from stdin or
          stdout. A command with no such hook is unmeasured (null).
          The request log nodes_touched field carries this value.
          (5) Reset at process start; no durable file. Tests MAY call
          a reset helper. Bounded: one record per distinct op.
          (6) Surfaces: admin usage-report (MN-REQ-06.11) gains a
          verbs object, still admin-token gated and still not an
          agent MCP tool. MCP serve_status gains the same verbs
          object without the admin token, no session rows, no
          aliases; when TCP serve is up it SHALL show the serve
          process totals via the peek-only argv session verb-usage,
          else the in-process totals.
          (7) Privacy: no graph content, node text, locators, real
          mn_ ids, request or reply text, or file paths. No
          per-session breakdown.
          (8) Overhead: one lock and a few integer adds per request;
          one integer add per touched row; no logging or JSON on the
          hot path. Off-by-default request log unchanged except
          nodes_touched may be an integer. No SemVer bump.
          (9) The request log row gains an additive client field: the
          caller's peer "host:port" for a TCP connection, else the
          fixed marker "unix" (AF_UNIX) or "pipe" (no socket peer).
          Never a token, session id or payload text.
          Verify: MN-VER-06-S23. Part: VerbUsageTally; module
          memnet.verb_usage (VerbUsageMod).
        */
        attribute requirementId : String = "MN-REQ-06.21";
      }

      requirement def MN_REQ_06_22_OneFrontDesk {
        doc /*
          Status: front desk implemented (product_gateway.py);
          the gateway client transport shipped (PR 3). Plain MCP through the
          gateway: RETIRED (owner decision 2026-12-30): the online MemNet has no
          fences between accounts; users reach it only through a SysteMirage
          product. This replaces the earlier decision that plain MCP goes
          through the product gateway. Retirement status: specified, not
          implemented; the current code still serves plain MCP. The front desk
          remains for the SysteMirage products. Owner goal: one door.
          MemNetProductGateway (MN-REQ-06.12) SHALL be THE single
          front desk on the gateway host for every desk built on MemNet
          (SysMLEdge, Endleaf, Atelier, Datumleaf). A cluster of memnet serves (ServeBackend ids in the
          registry) SHALL sit behind it. No desk SHALL run its own
          gateway, and no desk SHALL reach a serve except through
          it.
          (1) Each desk is one products.<p> entry in the gateway
          config (credential, backends, houses, version pin).
          Adding a desk is config, not code and not a new part.
          Datumleaf is a product like the other three.
          (2) Plain MCP through the gateway is retired (2026-12-30): the online
          MemNet has no fences between accounts; users reach it only through a
          SysteMirage product. The online gateway SHALL NOT have a
          products.plain-mcp entry and SHALL refuse plain-MCP credentials. The
          gateway client transport in memnet-mcp (MEMNET_MCP_TRANSPORT=gateway)
          remains for SysteMirage products, with the same ownership, version
          pin, list filter and walls for every product.
          In-process
          and one-serve tcp (MN-REQ-06.12) remain dev modes only.
          Open gap: the code default of MEMNET_MCP_TRANSPORT is
          still in-process (client.py), so the gateway path comes
          from deployment env, not from a code default.
          Proxies (#398): the gateway client SHALL honour the
          standard proxy variables the way Python's urllib does:
          an http MEMNET_GATEWAY_URL goes through HTTP_PROXY, an
          https one is tunnelled with CONNECT through HTTPS_PROXY,
          credentials in the proxy URL are sent as Basic
          Proxy-Authorization, and a host matched by NO_PROXY is
          reached directly. With no proxy set it connects directly.
          A proxy variable that is set but cannot be used (a scheme
          other than http or https, such as socks5, or a URL with no
          host or a bad port) SHALL fail the call closed with
          gateway_unreachable naming the variable and the scheme,
          never the proxy's credentials; it SHALL NOT fall back to a
          direct connection (#407). ALL_PROXY is not read: only the
          gateway scheme's own variable applies, as in urllib (#407).
          The kept-alive connection (one per thread) is per gateway
          address and proxy, so a changed proxy opens a new one and
          closes the one kept under the old proxy (#407).
          serve_status (#383): with MEMNET_MCP_TRANSPORT=gateway the
          tool SHALL NOT probe or contact a serve directly and SHALL
          NOT read MEMNET_SERVE_HOST or MEMNET_SERVE_PORT. It asks
          the front desk for the session-less `session expire-status`
          (already a probe verb of the gateway) with each_backend set,
          and reports running, the expire-save flags and persist
          counts from that reply, with transport "gateway".
          Every backend (#391): with each_backend true on a probe verb
          (version, session expire-status, session load-report) the
          desk SHALL ask every backend of the product, in parallel and
          without the restart pause, and answer with one envelope per
          backend under `backends`, in the product's list order, each
          naming its backend id. A backend that is down or off the
          version pin SHALL be listed with its gateway error, never
          left out. The reply's exit_code is 0 when any backend
          answered, else 2 with gateway_backend_unreachable.
          each_backend with house or backend, or on any other verb, is
          gateway_bad_request. serve_status SHALL list each backend
          (backend id, running, the three expire-save flags, persist
          counts, error) under `backends`, and sum them at the top:
          running is true when any backend answered; save_on_expire
          and expire_snapshot_dir_set are false when any answering
          backend says false, null when any is unknown, else true;
          expire_snapshot_failed is the sum over answering backends,
          null when any is unknown. The top-level `persist` key
          (docs/operations/live-persist.md) SHALL stay: with one
          answering backend it is that backend's persist counts
          unchanged; with several it merges them (largest for *_max
          and last_* fields, smallest for complete, sum of other
          integers, "mixed" for unequal text), and it is absent when
          no answering backend has persist on. A desk without each_backend
          answers one envelope; serve_status then reports that one
          serve with `backends` null. A flag whose @STAT line the reply
          lacks (save_on_expire, expire_snapshot_dir_set,
          expire_snapshot_failed) SHALL be reported as null, never
          filled from the MCP process's own settings (#392); the tcp
          transport reads a running serve's reply the same way.
          Per-serve verb usage and the
          local eviction counters are not reachable through the
          desk and are reported as null, never as the local empty
          store. When the desk is unreachable or refuses, it reports
          running false with the gateway error code. Other
          transports behave as before.
          (3) The former permission to list the shared team serve as a backend
          of plain MCP is retired (2026-12-30) with plain MCP. The walls between
          desks stay:
          a session belongs to one product, and every other
          product is refused it (MN-REQ-06.12).
          (4) MemNetLanMcpFront (#191) stays inventOnly for the
          MCP tool union and SnapshotHandCarry. The shipped cut is
          the sibling part productGateway, so no shipped part sits
          under a parent marked inventOnly. No SemVer bump.
          (5) The online streamable-HTTP plain-MCP listener is retired
          (2026-12-30): the online MemNet has no fences between accounts; users
          reach it only through a SysteMirage product. It SHALL NOT forward
          plain-MCP tokens or MEMNET_MCP_HTTP_TOKEN to the online MemNet.
          (6) Hop latency (#394). The front desk's HTTP listener
          SHALL set TCP_NODELAY on each caller connection, so a
          caller that reuses its connection does not wait for a
          delayed ACK between the headers and the body. The
          gateway client transport SHALL keep one HTTP connection
          per thread and gateway address and reuse it. When the
          gateway has closed a reused connection, a write SHALL be
          sent again only if its send failed (it cannot have
          reached the gateway); a read MAY be retried once on a new
          connection; nothing else is retried (the rule of
          MN-REQ-06.19). ProductGateway stop SHALL close the
          kept-alive caller connections it holds, so a stop never
          waits on an idle caller. These are how (2) is met, not a
          change to routing, walls or pins.
          Verify: MN-VER-06-S26. Part: MemNetProductGateway
          (productGateway). Routing, walls and pins stay in
          MN-REQ-06.12.
        */
        attribute requirementId : String = "MN-REQ-06.22";
      }

      requirement def MN_REQ_06_23_ServeLoadReport {
        doc /*
          Status: implemented. The serve SHALL answer a read-only,
          session-less `session load-report` (CLI, serve TCP, MCP
          serve_load_report) with one JSON line of counts and caps:
          sessions, rows, bytes, rss_bytes, caps {max_sessions,
          max_rows, max_session_bytes} and headroom derived from
          them. No session id, alias or content. Output is bounded
          (fixed keys, no per-session list). A field the serve cannot
          compute SHALL be listed under unavailable, never zero
          (as MN-REQ-06.11). It SHALL NOT slide any TTL or purge.
          The engine only reports; it holds no placement policy.
          Headroom counts free session slots only (max_sessions
          minus live). Rows, bytes and rss are reported but not
          counted in the engine's headroom; the gateway may weigh
          rss against a memory budget when it places (MN-REQ-06.24,
          #388).
          On a shared serve the report shows whole-serve counts to
          any authenticated product bearer. It carries no session
          id and no owner data. Decided by the owner 2026-12-18
          (#388): the report stays a whole-serve count and is not
          narrowed per product.
          The report SHALL NOT take any session's lock and SHALL NOT
          run a byte-ledger sync or a row or byte recount (#387). It
          sums per-session row and byte counts that each session
          publishes under its own lock at the end of a write and on
          the release of its lock; a session in the middle of a write
          is counted as of its last finished write. A count a session
          could not publish is listed under unavailable.
          Measured 2026-12-16 (scripts/bench_load_report.py, 1024
          sessions of 20 rows, on a 4-core CI-class container,
          median of 7): a report took about 27 ms with every ledger
          synced and about 270 ms with every ledger due for a
          rebuild, and waited out a held session lock (2.0 s); it now
          takes under 0.3 ms in both cases and returns in under 1 ms
          while a session lock is held. A 20-row write stays at about
          1.2 ms.
          Verify: MN-VER-06-S27. Part: ServeLoadReport.
        */
        attribute requirementId : String = "MN-REQ-06.23";
      }

      requirement def MN_REQ_06_24_CapacityAwarePlacement {
        doc /*
          Status: implemented (product_gateway.py). A new session
          with no house and no backend pin SHALL go to the live,
          version-pin-matching backend of the product with the most
          headroom (from MN-REQ-06.23). A successful report is
          cached like version_cache_s. The gateway decides; the
          engine reports. A known session SHALL still go only to
          its owner. `session load-report` is allowed session-less
          through the gateway.
          Headroom here is free session slots (see 06.23), weighed
          by memory when a backend has a budget (#388): a backend
          MAY set memory_budget_bytes (a positive integer; unset by
          default). When it is set and the report gives rss_bytes,
          room is free slots times max(0, 1 - rss_bytes / budget),
          so a backend at or over its budget has zero room and
          ranks with the full ones. With no budget, or no rss in
          the report, room is free slots alone, as before. The
          budget only ranks backends; it SHALL NOT refuse a
          placement or evict.
          Ranking: backends that reported room above zero rank
          first, most room wins, ties keep list order; then
          backends whose report is unknown (verb missing, report
          failed or timed out), in list order; then backends that
          reported zero room (placing there evicts, MN-REQ-05.5),
          in list order. A backend is never skipped for its report
          alone; one unknown report SHALL NOT drop the others to
          list order.
          Probe cost: a load-report probe SHALL use its own timeout,
          load_probe_timeout_s (default min(1.0, backend_timeout_s)),
          never the forward or version timeout. The gateway SHALL
          probe the live backends' load reports in parallel, so a
          cold cache costs about one probe timeout per placement,
          not one per backend. Version probes stay serial: the
          last-candidate pause through a restart (MN-REQ-06.19)
          depends on list order. A single live backend is placed
          without a load probe.
          Negative cache: a failed or missing report SHALL be cached
          as unknown for min(load_fail_cache_s, version_cache_s)
          seconds (load_fail_cache_s default 5; 0 disables), so a
          backend that answers version but fails load-report is not
          probed again on every placement, and a recovered report
          is used again within a few seconds.
          Burst: whenever placement picks a backend that has a
          cached reported room, the gateway SHALL decrement that
          backend's cached free slots, so new sessions in one cache
          window spread by room instead of herding on one backend.
          The memory share read with the report stays as cached.
          The decrement lives in one gateway process: a second
          gateway or a restart starts from the next report.
          Verify: MN-VER-06-S28. Part: CapacityPlacement.
        */
        attribute requirementId : String = "MN-REQ-06.24";
      }

      requirement def MN_REQ_06_25_SessionRelocate {
        doc /*
          Status: LATER. Not approved, not built; inventOnly until
          the owner picks relocation. Move a session between serves
          keeping its id: one owner at all times, a fence state
          while moving, the owner row as commit record, each step
          idempotent. No verification yet.
        */
        attribute requirementId : String = "MN-REQ-06.25";
      }

      requirement def MN_REQ_06_26_McpWarningsList {
        doc /*
          Status: implemented (#19). Advisory @WRN lines (near_cap,
          ttl_expiring, stale_in_store and the rest) went only to
          stderr, and agents that read the parsed reply missed them.
          (1) Every memnet-mcp tool reply (the JSON envelope) SHALL
          carry warnings: a list of the @WRN lines on stderr, each
          stripped, in stderr order, empty when there are none,
          parsed the same way errors lists the @ERR lines.
          (2) stderr SHALL stay unchanged and SHALL still hold every
          line; warnings and errors are views of it, not a second wire.
          (3) A chained reply (session open then seed) SHALL list the
          warnings of both calls, as errors does.
          (4) The CLI wire is unchanged: @WRN stays on stderr, and
          stdout stays shaped GQL (ADR-001).
          (5) A near_cap or near_cap_critical hint SHALL NOT name a
          removed verb (#375): for rows it says to delete rows
          with mutate; for relations it says few relation types are left.
          Verify: MN-VER-06-S29. Evidence: tests/test_mcp_warnings.py.
        */
        attribute requirementId : String = "MN-REQ-06.26";
      }

      requirement def MN_REQ_06_27_SharedExpiredSessionStore {
        doc /*
          Status: implemented (#431, released in 0.22.7),
          with known gaps (owner t326u, t327u, t328u,
          2026-12-19). Before #431 each serve wrote its expire-save and
          evict-save files to its own MEMNET_EXPIRE_SNAPSHOT_DIR, so a
          session that expired on one node cannot be recalled on another.

          Requirement. Every MemNet deployment SHALL have exactly one
          expired-session store, and every expire-save and evict-save of
          every service node SHALL land in that one store. Any service
          node in the cluster SHALL be able to recall an expired session
          from it.

          Reason. An expired session is kept on disk so it can be
          recalled; a store that only its own node can read makes the
          recall depend on which node the caller reaches.

          Deployment value. The store node and its directory are chosen
          per deployment, not by this requirement; the path is
          configuration, not a code constant. One example is
          InkMirageExampleDeployment (deploy.sysml).

          Unchanged. The store keeps the snapshot rules as they are:
          @SNAP version 2 with the ACL, fail-closed on a missing or
          malformed ACL line (MN-REQ-06.16); files mode 0600; lossless
          round-trip (MN-REQ-01.9); a later load restores the same ACL
          (MN-REQ-05.5).

          Known gaps (PR #431 review, not implemented):
          (a) behind the gateway, a recall on a node other than the
          recorded owner needs the request pinned to that backend;
          MCP clients do not send that pin, so through MCP the recall
          runs on the recorded owner (06.27.2);
          (b) an evict-save that fails because the store is down is
          refused limit_exceeded, not expire_store_unreachable; it is
          still loud and writes nothing locally (06.27.3);
          (c) if the loading node dies mid-recall, a {sid}.snap.claim
          file stays on the store node until renamed back by hand.

          Subrequirements MN-REQ-06.27.1 to 06.27.6 carry the design.
          Verify: MN-VER-06-S30, MN-VER-06-S31. Runtime:
          tests/test_shared_expire_store.py.
        */
        attribute requirementId : String = "MN-REQ-06.27";

        requirement reachViaStoreNodeServe {
          doc /*
            MN-REQ-06.27.1 Status: implemented (#431, released in 0.22.7).
            MN-REQ-06.27.1 Design. A node that does not hold the store
            SHALL reach it only through the store node's serve over the
            tailnet (the store node's tailnet address and serve port), with the serve's
            existing authenticated TCP wire. Only the store node's serve
            SHALL read or write the store directory.
            Reason. It reuses the serve transport and auth already in
            the cluster and keeps one writer for the atomic-write and
            0600 rules.
            Rejected alternative: a network filesystem mount (NFS,
            sshfs) of the RAID on every node. It adds a mount and its
            credentials to every node, spreads file ownership and mode
            0600 across hosts, and a stale mount can hang or let a node
            write locally, which invites a silent fallback.
          */
          attribute requirementId : String = "MN-REQ-06.27.1";
        }

        requirement recallMovesOwnership {
          doc /*
            MN-REQ-06.27.2 Status: implemented (#431, released in 0.22.7).
            Gap (a) above: a gateway recall on a non-owner node needs a
            backend pin that MCP clients do not send.
            MN-REQ-06.27.2 Design. On recall, the node that loads the
            expired session SHALL become its single owner, and the
            ClusterRoute SessionOwnerRegistry SHALL record that node as
            the owner. oneOwnerPerSession and loudFailOwnerDown SHALL
            still hold. After the load the store copy SHALL be removed,
            so the session is not both live and expired.
          */
          attribute requirementId : String = "MN-REQ-06.27.2";
        }

        requirement storeDownFailsLoud {
          doc /*
            MN-REQ-06.27.3 Status: implemented (#431, released in 0.22.7).
            Gap (b) above: a store-down evict-save is refused
            limit_exceeded, not expire_store_unreachable.
            MN-REQ-06.27.3 Design. When the store node or the store is
            down or unreachable, an expire-save, evict-save or recall
            that needs the store SHALL fail loudly with an error. It
            SHALL NOT fall back to a per-node directory, and it SHALL
            NOT write both a local copy and the store (no dual write).
            An expire-save that cannot reach the store keeps the
            session in RAM, as expireSaveFailureKeepsRam does today.
          */
          attribute requirementId : String = "MN-REQ-06.27.3";
        }

        requirement deploymentDeclaresOneStore {
          doc /*
            MN-REQ-06.27.4 Status: implemented (#431, released in 0.22.7).
            MN-REQ-06.27.4 Deployment (owner t328u: "when someone
            deploys memnet, he must set up the shared store"). Every
            MemNet deployment SHALL declare exactly one expired-session
            store. A single-node deployment declares its own local
            directory, which is the trivial case and behaves as today.
            A cluster declares one store node and its directory.
          */
          attribute requirementId : String = "MN-REQ-06.27.4";
        }

        requirement undeclaredStoreRefusesStart {
          doc /*
            MN-REQ-06.27.5 Status: implemented (#431, released in 0.22.7).
            MN-REQ-06.27.5 Deployment. A cluster serve (MEMNET_EXPIRE_STORE_CLUSTER)
            or store-node serve (MEMNET_EXPIRE_STORE_NODE without dir) that
            has no expired-session store declared SHALL refuse to start with
            expire_store_undeclared, naming the missing setting without
            printing a path. Single-node deployment follows owner decision
            Q2 (2026-12-20) below: with MEMNET_SAVE_ON_EXPIRE explicitly turned off it starts with no
            expire-save store (MN-REQ-01.3); with MEMNET_SAVE_ON_EXPIRE
            on, <MEMNET_STATE_DIR>/expire-snapshots is its declared store.
            Choice: refuse at startup, as the existing config_conflict
            refusal does when MEMNET_EXPIRE_SNAPSHOT_DIR and
            MEMNET_SNAPSHOT_DIR name different paths (MN-REQ-05.5).
            serve_status "not ready" was not chosen: the node would
            still run and could drop or save sessions before anyone
            reads the status. Owner decision (Q2, 2026-12-20): keep the
            default as the single node's store. With
            MEMNET_SAVE_ON_EXPIRE on, the default
            <MEMNET_STATE_DIR>/expire-snapshots (#314) is the
            single-node deployment's declared store. A cluster node
            SHALL declare the shared store explicitly. A serve with
            save-on-expire on that has neither the default nor a
            declaration SHALL refuse to start.
          */
          attribute requirementId : String = "MN-REQ-06.27.5";
        }

        requirement deployDocsSetupSteps {
          doc /*
            MN-REQ-06.27.6 Status: implemented (#431, released in 0.22.7).
            MN-REQ-06.27.6 Deployment docs. The deploy docs (README
            configuration and the operations docs that name
            MEMNET_EXPIRE_SNAPSHOT_DIR) SHALL list the setup of the one
            expired-session store as a required deploy step:
            (1) single node: declare the node's own local directory as
            the store;
            (2) cluster: create the store directory on the store node,
            owned by the serve user, mode 0700;
            (3) cluster: point the store node's serve at that directory,
            and point every other node at the store node's serve over
            the tailnet, not at a mount;
            (4) start each node and check that it did not refuse for a
            missing store.
            The setting names are a code decision for the later PR.
          */
          attribute requirementId : String = "MN-REQ-06.27.6";
        }
      }
    }

    // ----- MCP agent boundary -----

    requirement def MN_REQ_07_McpAgentBoundary {
      doc /*
        Group: generic MCP/CLI tool surface for MemNet; TARGET is
        cue/pattern only (no store-key id); leftover id tools are not
        product commands; no domain-product tools.
      */
      attribute requirementId : String = "MN-REQ-07";

      requirement def MN_REQ_07_1_GenericToolSurface {
        doc /*
          SHALL expose a TARGET generic MCP/CLI tool surface (same two
          operators: Recall + Commit): session_open / current / save / load /
          list / close
          (session handle is not a graph store key); a pin_map cue list
          (bounded MATCH by kind / labels / properties / keyword, hard
          LIMIT — the cue when no nickname exists; find folded in, #376); pin_map as a shaped neighbourhood walk from
          a cue/pattern (labels+props; optional nickname id if the agent
          set one — SHALL NOT require a store-key anchor); mutate as one
          Commit of GQL (CREATE () legal; MERGE/SET/DELETE by
          labels+properties; edge = type + two end elements; no NEW; no
          AssignedIdMap); Path-B ingest (locators qname/path/refdes/… are
          properties, not PK; no client NEW; no allocate_from_locator as
          identity). Path-B import (import_slice) is removed in 1.0
          (#375). SHALL NOT nest leftover 0.9 read_get(id),
          NEW / [NEW], AssignedIdMap, add/update that fail without a
          ground store-key, pin_map(anchor=<required id>) as the only pin
          form, allocate_from_locator, or elementId/handle on
          the wire as product commands (those remain leftover_* engine
          honesty). Optional engine/status probe and housekeep stats MAY
          remain. In-process by default (MN-REQ-06.1).
        */
        attribute requirementId : String = "MN-REQ-07.1";
      }

      requirement def MN_REQ_07_2_StructuredToolEnvelope {
        doc /*
          SHALL return each MCP tool result in a structured envelope carrying
          exit status, stdout payload, and stderr/error lines.
        */
        attribute requirementId : String = "MN-REQ-07.2";
      }

      requirement def MN_REQ_07_3_NoDomainProductTools {
        doc /*
          Domain-product tools SHALL NOT be embedded in the generic MemNet MCP
          boundary.
        */
        attribute requirementId : String = "MN-REQ-07.3";
      }

      requirement def MN_REQ_07_4_McpLawSeedOnOpen {
        doc /*
          Removed (owner 2026-12-22, drop LAW): the LAW tag is removed
          (MN-REQ-16), so no part satisfies this requirement. Kept as a
          record. Was: MCP session_open SHALL auto-seed engine-law rows
          when they are missing from the session.
        */
        attribute requirementId : String = "MN-REQ-07.4";
      }

      requirement def MN_REQ_07_5_NoStoreKeyToolSurface {
        doc /*
          TARGET agent/CLI/MCP I/O SHALL NOT key tools on a store-key id.
          Optional NicknameIdProperty MAY seed pin_map/mutate when
          the agent set one — it is not identity (MN-REQ-02.8).
          HiddenStoreHandle / elementId SHALL NOT be taught on the wire.
          Leftover 0.9 read_get(id), NEW / IdAllocator as a product verb,
          AssignedIdMap as required emit, add/update that fail without a
          ground store-key, pin_map require_anchor as the only pin form,
          and ingest allocate_from_locator / MERGE-by-id SHALL remain
          leftover_* engine honesty (implemented leftover) — MUST NOT
          nest under McpFacade / CliFacade as product commands. TARGET
          implemented=false for those leftover commands. Path-B TARGET
          ingest/import is pattern match (labels+properties); leftover
          mint laws are not TARGET commands.
        */
        attribute requirementId : String = "MN-REQ-07.5";
      }
    }

    // ----- Agent I/O grammar (stdio + MCP) -----

    requirement def MN_REQ_08_AgentIoGrammar {
      doc /*
        Group: LLM-friendly grammar on agent-facing I/O. MemNet agent I/O
        (stdio pin-map emit; MCP tool args/results that carry memory language)
        is produced and consumed by an LLM, so presentation SHALL follow
        prompt rules. One agent dialect teach = openCypher-shaped GQL
        (ADR-001); Write = display = shaped pin_map subgraph both ways.
        Agent I/O SHALL NOT key commands on a store-key id (MN-REQ-07.5).
        Layer / Tier A are archived (not product accept); @TAG pipe remains
        import-once only.
      */
      attribute requirementId : String = "MN-REQ-08";

      requirement def MN_REQ_08_1_LlmFriendlyStdio {
        doc /*
          SHALL present an LLM-friendly grammar on CLI/stdio agent I/O:
          low-noise, learnable, and accurate when presenting facts.
        */
        attribute requirementId : String = "MN-REQ-08.1";
      }

      requirement def MN_REQ_08_2_LlmFriendlyMcp {
        doc /*
          SHALL present an LLM-friendly grammar on MCP tool payloads that
          agents read or write.
        */
        attribute requirementId : String = "MN-REQ-08.2";
      }

      requirement def MN_REQ_08_3_NoHostilePositionalDump {
        doc /*
          Agent-facing I/O SHALL NOT rely on hostile positional dumps that
          burn tokens or invite routine field-count and escape errors,
          contradicting MN-REQ-00 token economy and factual accuracy.
        */
        attribute requirementId : String = "MN-REQ-08.3";
      }

      requirement def MN_REQ_08_4_BoundaryFriendlyIfInternalDiffers {
        doc /*
          Store-internal representation MAY differ from the agent grammar only
          if every agent boundary still presents the friendly surface.
          Internal store records MAY differ; legacy pipe import-once is allowed. Pipe
          SHALL NOT appear as a standing agent-facing dialect on pin-map read
          or mutate/write.
        */
        attribute requirementId : String = "MN-REQ-08.4";
      }

      requirement def MN_REQ_08_5_IoActorIsLlm {
        doc /*
          Agent-facing MemNet I/O SHALL be designed as produced and consumed
          by an LLM (not primarily by hand-written UI forms).
        */
        attribute requirementId : String = "MN-REQ-08.5";
      }

      requirement def MN_REQ_08_6_FollowPromptRules {
        doc /*
          Agent-facing I/O grammar and presentation SHALL follow prompt rules:
          low-noise; accurate, precise, consistent, and coherent fact
          presentation; template-copyable shapes; write equals display.
          Named constraint family -- examples include WDC and novel-cut
          prompt-rule doctrines; not a novel-writer product dependency.
        */
        attribute requirementId : String = "MN-REQ-08.6";
      }

      requirement def MN_REQ_08_7_WriteApproxDisplay {
        doc /*
          Agent-facing emit and accept shapes SHALL be the same dialect:
          what the LLM writes is what it (and humans) read back -- Write =
          display -- so prompts need not teach a second grammar.
        */
        attribute requirementId : String = "MN-REQ-08.7";
      }

      requirement def MN_REQ_08_8_TemplateCopyableShapes {
        doc /*
          Agent-facing records SHALL use template-copyable shapes the LLM can
          imitate from few examples without inventing column order or escape
          tricks.
        */
        attribute requirementId : String = "MN-REQ-08.8";
      }

      requirement def MN_REQ_08_9_PinMapEmitSameAsMutate {
        doc /*
          Live pin map emit SHALL be a shaped subgraph in the same GQL /
          property-graph family as accepted mutate input (redefined Write =
          display). SHALL NOT present raw tabular RETURN as primary read, nor
          a second peer dialect on read vs GQL on write.
        */
        attribute requirementId : String = "MN-REQ-08.9";
      }

      requirement def MN_REQ_08_10_PinMapEdgeProperties {
        doc /*
          Status: implemented (#478, released in 0.23.1; MN-VER-08-S01).
          A pin_map edge line
          SHALL show the edge's stored properties (the EDG attrs field: the
          key=value pairs and the bare note) in the write dialect, as one
          note property holding attrs as stored, for example
          -[:equivalent {note: 'citation=sha256:9f2c;state=checked'}]->,
          next to the port keys and carries the line already shows. An edge
          with empty attrs SHALL keep its line unchanged. The edge id SHALL
          NOT appear (wire profile 2). The line SHALL be accepted by mutate
          as written and store the same attrs, so an agent reads the
          properties pin_map shows and writes them back unchanged.
          Reason: MN-REQ-08.9 and MN-REQ-08.7 (Write = display). Today
          pin_map drops attrs, while read list returns them (#475).
          The note form is chosen because mutate accepts {note: '...'} and
          stores it as attrs unchanged, a bare note has no key of its own
          so separate properties cannot show it, and the shaped wire
          profile and docs/LLM-GUIDE.md already write edge properties as
          note. Verify: MN-VER-08-S01.
        */
        attribute requirementId : String = "MN-REQ-08.10";
      }
    }

    // ----- Human inspection (canonical parser) -----

    requirement def MN_REQ_09_HumanInspect {
      doc /*
        Group: humans and tools recover structure from the grammar via one
        canonical parser (grammar = language; parser = structure recovery).
      */
      attribute requirementId : String = "MN-REQ-09";

      requirement def MN_REQ_09_1_CanonicalParserSsot {
        doc /*
          SHALL provide a single canonical parser (one SSOT parse path) that
          recovers NODE and EDGE structure (kind, optional nickname id,
          fields, endpoints) from the agent-facing grammar, including
          lawful escape rules. SHALL NOT require property id to parse.
          Grammar parse front is GraphGlot; leftover lowering to store
          records remains after the product gate. SHALL NOT require a
          store key or invent a replacement for leftover by_id /
          id_first / NEW.
        */
        attribute requirementId : String = "MN-REQ-09.1";
      }

      requirement def MN_REQ_09_2_RejectInvalidWire {
        doc /*
          The canonical parser SHALL reject invalid wire rather than silently
          mis-split fields. A bare $name parameter (openCypher parameter
          syntax) in a property map, SET, or honoured WHERE value, including
          a mutate MATCH ... WHERE, SHALL refuse parameter_unsupported
          ("parameter $name is not supported; write the value as a
          literal") and SHALL apply nothing. There is no parameter binding.
          A quoted '$name' is a string. Existing rows that already hold the
          literal text $name SHALL still load, match when quoted, patch,
          and round-trip. A range RHS $param stays unsupported_predicate
          (MN-REQ-14.1 rule 2). Evidence: tests/test_gql_codec.py,
          tests/test_gql_codec.py::test_parameters_are_refused (its WHERE
          case). Verify: MN-VER-09-S02.
        */
        attribute requirementId : String = "MN-REQ-09.2";
      }

      requirement def MN_REQ_09_3_ParseFaithfulInspect {
        doc /*
          Humans and tools SHALL be able to inspect what MemNet knows via a
          parse-faithful render or read path that uses the canonical parser.
        */
        attribute requirementId : String = "MN-REQ-09.3";
      }

      requirement def MN_REQ_09_4_NoAdHocConsumerSplits {
        doc /*
          Ad-hoc consumer splits (e.g. naive delimiter split) SHALL NOT be the
          supported inspection or ingest path.
        */
        attribute requirementId : String = "MN-REQ-09.4";
      }

      requirement def MN_REQ_09_5_GraphGlotParseThenProductGate {
        doc /*
          Accept SHALL parse agent GQL with GraphGlot (PyPI graphglot; official
          grammar front), then run a separate MemNet product gate that rejects
          Layer / Tier A and free WITH / UNWIND / CALL / unbounded MATCH…RETURN
          even when GraphGlot parses them. Goldfish bounds stay (pin_map +
          mutate / bounded pin-map cue). SHALL NOT claim TCK compliance. SHALL NOT
          vendor GraphGlot source. implemented=true only when Python actually
          calls graphglot on the accept path.
        */
        attribute requirementId : String = "MN-REQ-09.5";
      }
    }

    // ----- LLM properties (assumptions) and MemNet limitations -----

    requirement def MN_REQ_10_LlmPropertiesAndLimits {
      doc /*
        Group: assumed properties of the LLM agents MemNet serves, and the
        MemNet limitations that follow. Attribute values document assumed
        properties (true = property is assumed to hold for design). Nested
        leaves are atomic SHALLs/SHOULDs MemNet must respect or compensate for.
        These underpin MN-REQ-00 token economy and factual accuracy.
      */
      attribute requirementId : String = "MN-REQ-10";

      // Assumed LLM properties (design assumptions -- not product SHALLs)
      attribute unreliableCrossTurnMemory : Boolean = true;
      attribute finiteContextWindow : Boolean = true;
      attribute costlyTokensAndToolRoundTrips : Boolean = true;
      attribute inventsIdsWithoutGroundTruth : Boolean = true;
      attribute weakAtBrittlePositionalFormalism : Boolean = true;
      attribute strongAtEnglishAndLowNoiseTemplates : Boolean = true;

      // Goldfish caller assumption (#378): an assumption, not a requirement
      // def, not a SHALL and not a caller policy. The engine requirements
      // that answer it trace to it through the goldfishTrace_* dependencies
      // at the end of this package.
      constraint def MN_ASM_01_GoldfishCaller {
        doc /*
          Assumption MN-ASM-01 (goldfish caller). The caller, an LLM loop,
          forgets between turns and drifts: it may repeat itself or
          contradict what it said or wrote earlier, and its chat context
          is lost or cut at any turn. Nothing in the engine relies on the
          caller remembering: not a session's content, not an element's
          identity, not what an earlier read returned. This is the
          unreliableCrossTurnMemory property of MN-REQ-10 stated as an
          assumption about the caller. It is not a requirement, not a
          SHALL and not a caller policy; it does not tell the caller how
          to behave, and the GoldfishLoop behaviour describes caller usage,
          not an engine rule. Engine requirements that trace to it
          (dependency goldfishTrace_<leaf>, requirement to assumption):
          memory lives in the session, not in chat: MN-REQ-10.1;
          bounded reads: MN-REQ-10.2, MN-REQ-04.3, MN-REQ-04.6,
          MN-REQ-05.2;
          stable identity: MN-REQ-02.8, MN-REQ-14.4;
          disk-backed sessions: MN-REQ-01.4, MN-REQ-01.9, MN-REQ-06.17,
          MN-REQ-06.20.
        */
        attribute assumptionId : String = "MN-ASM-01";
        attribute callerForgetsBetweenTurns : Boolean = true;
        attribute callerDrifts : Boolean = true;
        attribute engineReliesOnCallerMemory : Boolean = false;
      }

      requirement def MN_REQ_10_1_NoChatAsDurableStore {
        doc /*
          SHALL NOT treat chat context as the durable store of pipeline facts
          (LLMs have unreliable cross-turn working memory).
        */
        attribute requirementId : String = "MN-REQ-10.1";
      }

      requirement def MN_REQ_10_2_PinMapMustFitContext {
        doc /*
          Re-injected live pin maps SHALL be sized to fit a finite context
          window.
          window and token budget.
        */
        attribute requirementId : String = "MN-REQ-10.2";
      }

      requirement def MN_REQ_10_3_MinimiseTokenRoundTrips {
        doc /*
          Agent-facing I/O SHALL minimise unnecessary token burn and tool
          round-trips when re-presenting the same facts.
        */
        attribute requirementId : String = "MN-REQ-10.3";
      }

      requirement def MN_REQ_10_4_ExternalGroundTruthRequired {
        doc /*
          Facts that must stay accurate SHALL be grounded in MemNet (or via
          MemNet from search), not invented ids or claims in chat alone.
        */
        attribute requirementId : String = "MN-REQ-10.4";
      }

      requirement def MN_REQ_10_5_GrammarMustBeLlmLearnable {
        doc /*
          Agent-facing grammar SHALL be LLM-learnable: low noise, not a brittle
          positional or escape-heavy formalism that invites routine errors.
        */
        attribute requirementId : String = "MN-REQ-10.5";
      }

      requirement def MN_REQ_10_6_PreferTemplateFriendlyPins {
        doc /*
          Agent-facing presentation SHOULD favour English or structured
          low-noise pins with clear templates where the LLM is strong.
        */
        attribute requirementId : String = "MN-REQ-10.6";
      }

      requirement def MN_REQ_10_7_HumanVerifyViaParser {
        doc /*
          Humans SHALL be able to verify what MemNet knows via the canonical
          parser path, compensating for LLM invention without ground truth.
        */
        attribute requirementId : String = "MN-REQ-10.7";
      }
    }

    // ----- Snapshot / interoperability: map of pins -----
    // Distinct from MN-REQ-01.4--01.6 (session file save/load).

    requirement def MN_REQ_11_SnapshotInterop {
      doc /*
        Group: a map of pins -- short accurate anchors and locators into
        SysML v2, codebase, PCBA schematics (Atopile .ato), and agent
        skills/rules, linked as NODE and EDGE so the LLM can navigate without
        swallowing the whole source. Selective projection means pin map, not
        a bulky corpus dump. Not session-file persistence (see MN-REQ-01.4
        through MN-REQ-01.6). The codebase, PCBA and skills/rules ingests
        were removed in 1.0 (#375), and the SysML ingest and catalog Snap
        in #377: MemNet keeps no SysML reader. A caller builds its own pins
        and writes them with mutate. MN-REQ-11.13 still holds for the
        pin-map export.
      */
      attribute requirementId : String = "MN-REQ-11";

      requirement def MN_REQ_11_13_MapOfPins {
        doc /*
          Every MN-REQ-11 snapshot or export SHALL be a map of pins: short
          accurate anchors and locators linked as NODE and EDGE, sufficient
          for LLM navigation. SHALL NOT be a complete copy of the source
          artefact or a bulky corpus dump (same spirit as pin-map economy).
        */
        attribute requirementId : String = "MN-REQ-11.13";
      }

      requirement def MN_REQ_11_1_ExportGraphToSysmlV2 {
        doc /*
          Allocated to SysMLEdge, not MemNet (#66, closed not planned).
          Exporting a pin map of NODE and EDGE facts into a SysML v2 model
          representation is SysMLEdge's job. MemNet SHALL NOT generate
          SysML v2 text; its pin-map export is shaped GQL (PinMapExport,
          MN-REQ-11.4, MN-REQ-11.13). No MemNet part SHALL satisfy this
          requirement.
        */
        attribute requirementId : String = "MN-REQ-11.1";
        attribute traceMode : String = "doc-only: allocated to SysMLEdge (#66); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_2_NodeMapsToSysmlStructure {
        doc /*
          Allocated to SysMLEdge, not MemNet (#66, closed not planned).
          Mapping each exported NODE to a SysML v2 structural element
          analogue (part, item, or attribute usage) belongs to SysMLEdge's
          SysML export. MemNet SHALL NOT claim it. No MemNet part SHALL
          satisfy this requirement.
        */
        attribute requirementId : String = "MN-REQ-11.2";
        attribute traceMode : String = "doc-only: allocated to SysMLEdge (#66); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_3_EdgeMapsToSysmlConnection {
        doc /*
          Allocated to SysMLEdge, not MemNet (#66, closed not planned).
          Mapping each exported EDGE to a SysML v2 connection or relationship
          analogue belongs to SysMLEdge's SysML export. MemNet SHALL NOT
          claim it. No MemNet part SHALL satisfy this requirement.
        */
        attribute requirementId : String = "MN-REQ-11.3";
        attribute traceMode : String = "doc-only: allocated to SysMLEdge (#66); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_4_DistinctFromSessionSnapshot {
        doc /*
          Pin maps (SysML export, codebase, PCBA schematics via Atopile .ato,
          skills/rules) SHALL be distinct from named-session file save and
          load (MN-REQ-01.4 through MN-REQ-01.6), which persist
          working-memory session state. Session save/load MUST NOT be taken
          as satisfying these projections, and these projections MUST NOT be
          taken as a full-fidelity session backup or corpus dump.
        */
        attribute requirementId : String = "MN-REQ-11.4";
      }

      requirement def MN_REQ_11_5_SysmlRoundTripShould {
        doc /*
          Allocated to SysMLEdge, not MemNet (#66, closed not planned).
          SysML round-trip (SysML text to pins and back) is SysMLEdge's job.
          MemNet keeps no SysML direction at all: Path-B ingest of .sysml
          (PinMapIngest_Sysml, MN-REQ-11.16) was removed in 1.0 (#377), so
          MemNet keeps no SysML reader. No MemNet part SHALL satisfy this
          requirement.
        */
        attribute requirementId : String = "MN-REQ-11.5";
        attribute traceMode : String = "doc-only: allocated to SysMLEdge (#66); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_6_SnapshotCodebaseIntoGraph {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the codebase ingest
          (ingest codebase; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          SHALL support ingesting a pin map of a codebase into the Net of
          Memory as NODE and EDGE locators so agents can fetch a pin map, walk, and
          navigate purpose-relevant structure without swallowing the tree.
          SHALL NOT require indexing every file, symbol, or line.
        */
        attribute requirementId : String = "MN-REQ-11.6";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_7_CodebaseNodesAreModulesSymbols {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the codebase ingest
          (ingest codebase; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          A codebase pin map SHALL represent selected files or modules and
          symbols (functions, variables, types, and similar) as NODE pins --
          short anchors, not free prose blobs or an exhaustive inventory.
        */
        attribute requirementId : String = "MN-REQ-11.7";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_8_CodebaseEdgesAreRelations {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the codebase ingest
          (ingest codebase; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          A codebase pin map SHALL represent selected relations among those
          pins (defines, calls, includes, owns, uses, and similar) as
          first-class EDGEs -- not every possible edge in the corpus.
        */
        attribute requirementId : String = "MN-REQ-11.8";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_9_SnapshotAtoIntoGraph {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the PCBA (.ato) ingest
          (ingest pcba; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          SHALL support ingesting a pin map of PCBA schematics from Atopile
          (.ato projects or files) into the Net of Memory as NODE and EDGE
          locators so agents can fetch a pin map, walk, and navigate purpose-relevant
          connectivity without swallowing the drawing. Atopile .ato is the
          PCBA schematic source for this pin map -- not a separate ingest
          pipeline. SHALL NOT require a complete schematic dump or a copy of
          every .ato artefact.
        */
        attribute requirementId : String = "MN-REQ-11.9";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_10_SnapshotSkillsAndRulesIntoGraph {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the skills/rules ingest
          (ingest skills; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          SHALL support ingesting a pin map of agent skills and rules
          (Cursor/agent SKILL.md packs, .mdc rules, and similar) into the Net
          of Memory as NODE and EDGE locators. SHALL NOT require copying
          every skill body or rule file verbatim into the graph.
        */
        attribute requirementId : String = "MN-REQ-11.10";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_11_SkillsAndRulesAreNodes {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the skills/rules ingest
          (ingest skills; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          A skills/rules pin map SHALL represent selected skill packs and
          rules as NODE pins -- short anchors, not free prose blobs or an
          exhaustive catalogue of every installed pack.
        */
        attribute requirementId : String = "MN-REQ-11.11";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_12_SkillsRulesEdgesAreRelations {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the skills/rules ingest
          (ingest skills; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          A skills/rules pin map SHALL represent selected relations among
          those pins (paired_with, triggers, governs, and similar) as
          first-class EDGEs.
        */
        attribute requirementId : String = "MN-REQ-11.12";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_14_PcbaAtoNodesAreNetsComponentsPins {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the PCBA (.ato) ingest
          (ingest pcba; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          A PCBA schematic (Atopile .ato) pin map SHALL represent selected
          nets, components, and pins as NODE pins -- short anchors into the
          schematic, not free prose blobs or an exhaustive inventory of every
          symbol and wire.
        */
        attribute requirementId : String = "MN-REQ-11.14";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_15_PcbaAtoEdgesAreConnectivity {
        doc /*
          Removed in 1.0 (#375): MemNet no longer ships the PCBA (.ato) ingest
          (ingest pcba; unused in the 2026-12-16 usage audit). No MemNet
          part satisfies this requirement; a caller that wants such pins
          builds them and sends mutate GQL. Kept as a record.
          A PCBA schematic (Atopile .ato) pin map SHALL represent selected
          connectivity among those pins (pin-to-net, component-owns-pin, and
          similar) as first-class EDGEs -- not every possible connection in
          the schematic.
        */
        attribute requirementId : String = "MN-REQ-11.15";
        attribute traceMode : String = "doc-only: removed in 1.0 (#375); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_16_PinIngestDeterministicIds {
        doc /*
          Removed in 1.0 (#377): MemNet no longer ships the SysML ingest
          (ingest sysml); SysMLEdge maps its models to nodes and edges itself
          and writes them with mutate. No MemNet part satisfies this
          requirement. Kept as a record.
          Pin-map ingest (SysML; the codebase, PCBA/.ato and skills ingests
          were removed in 1.0, #375) SHALL Commit create of GraphElement
          from the source. Locators (path, qname, requirementId, and
          similar) SHALL be properties on
          those elements -- not identity and not a store key. TARGET SHALL
          NOT require ground ids (leftover_by_id as PK). Optional nickname
          id MAY be emitted when present.           leftover_allocate_from_locator
          is leftover 0.9 invented store, not this TARGET and not a
          TARGET product command (MN-REQ-07.5). leftover_NEW_mint
          SHALL NOT be TARGET law for source elements. TARGET Path-B
          ingest is pattern match (labels+properties); leftover
          MERGE-by-id mint is leftover engine honesty.
          Path-B is a keyword and brace walk that Commits GQL pins; it is not a
          SysML v2 parser and has no grammar.
        */
        attribute requirementId : String = "MN-REQ-11.16";
        attribute traceMode : String = "doc-only: removed in 1.0 (#377); no MemNet part satisfies it";
      }

      requirement def MN_REQ_11_17_CatalogModelSnap {
        doc /*
          Removed in 1.0 (#377) with its children 11.17.1 to 11.17.5:
          MemNet no longer ships catalog Snap (snap model) and keeps no
          SysML reader. No MemNet part satisfies these requirements. Kept as
          a record.
          0.15 Catalog Snap + session strata + model Snap. SHALL Snap one
          SysML load tree into a catalog session plus package interiors
          (optional kind band or child package when an interior exceeds
          about 2M). Catalog pins SHALL carry session= and qname=
          locators (properties, not a store key). List = those session=
          ids. Look = pin_map of one named session. (Join by Path-B
          Absorb of a WorkingMemorySlice was removed in 1.0, #375.) SHALL NOT: rank sessions with ANN;
          Absorb a whole S; dump one model into one session or the
          mission; revive Layer / layer=; mint one session per TSK or
          per requirement def; invent a store key; put HiddenStoreHandle
          on the wire. SHALL NOT thicken Recall/Commit into a third
          operator (Snap is Commit of locators; Absorb stays Path-B).
          ingest_sysml 1-path-into-current-session was Path-B as-is
          (also removed, #377). Cross-cut satisfy: MN-REQ-11.17.1.
        */
        attribute requirementId : String = "MN-REQ-11.17";
        attribute traceMode : String = "doc-only: removed in 1.0 (#377); no MemNet part satisfies it";

        requirement def MN_REQ_11_17_1_CrossCutSatisfyLocators {
          doc /*
            When Snap drops a satisfy whose ends live in two interiors of
            the same model Snap, the catalog SHALL Commit locator stubs
            (session= + qname= / requirementId=) and a satisfies edge when
            unique ends fit goldfish M; otherwise a package-pair satisfies
            plus an honest cross_cut warning. Unresolved dest SHALL warn
            cross_cut_miss. Interiors SHALL NOT grow a dangling dest node.
            SHALL NOT merge interiors, Absorb a whole S, or treat a
            foreign product pin_map (SysMLEdge / other desk) as this
            MemNet catalog look. SysMLEdge graph is not MemNet SSOT.
            This engine checkout is repo-based: SSOT is git
            sysml-models/. modelbasedPrj-* is the same (MUST NOT use SysMLEdge as model SSOT).
            Downstream SysMLEdgePrj-* and bound: the desk graph is working model SSOT;
            MemNet stays mission working memory. Look remains one named session per
            generate; join remains Path-B slice.
          */
          attribute requirementId : String = "MN-REQ-11.17.1";
          attribute traceMode : String = "doc-only: removed in 1.0 (#377); no MemNet part satisfies it";
        }

        requirement def MN_REQ_11_17_2_SnapSessionGrain {
          doc /*
            Catalog Snap SHALL mint one catalog session plus a bounded
            number of interiors for one load tree. Grain SHALL be
            top-level package first; optional kind band (REQ / PRT / POR)
            when a package exceeds about 2M and each band has at least
            two non-package nodes; optional nested package (a SysML
            package def, not a two-segment element qname) when that
            nested package itself exceeds about 2M and is not a single
            leaf. SHALL NOT mint one session per part def, per
            requirement def, or per other leaf. SHALL NOT treat
            Package::Element qname as a child-package cut. A mid-size
            model (a few hundred parts and requirements in a handful of
            packages) SHALL stay a handful of sessions (catalog plus
            those packages, plus at most a few kind or nested cuts),
            never hundreds. Single-leaf interiors SHALL NOT be created
            by a split. Recursing a same-kind package until each
            interior fits 2M remains TARGET, not this leaf.
          */
          attribute requirementId : String = "MN-REQ-11.17.2";
          attribute traceMode : String = "doc-only: removed in 1.0 (#377); no MemNet part satisfies it";
        }

        requirement def MN_REQ_11_17_3_SnapBudgetPrecheck {
          doc /*
            Before Catalog Snap mints any session, it SHALL count the
            catalog plus planned interiors against remaining session
            capacity (MEMNET_MAX_SESSIONS unchanged) and SHALL check
            each planned interior against the ingest node and edge
            budgets (max_nodes / max_edges unchanged). If the plan
            does not fit, Snap SHALL refuse with a named @ERR
            (limit_exceeded sessions, or ingest_budget) and SHALL
            create nothing. A mid-way failure SHALL close every session
            this call minted and SHALL leave no partial Snap stack.
            Caps defaults SHALL NOT change.
          */
          attribute requirementId : String = "MN-REQ-11.17.3";
          attribute traceMode : String = "doc-only: removed in 1.0 (#377); no MemNet part satisfies it";
        }

        requirement def MN_REQ_11_17_4_SnapCallerGoneRollback {
          doc /*
            When the serve caller is gone before Snap finishes
            (client wait exceeded, or the peer socket closed), serve
            SHALL stop minting, roll back sessions this call created,
            and SHALL NOT keep creating strata unseen. The client
            envelope SHALL name the wait: serve_timeout. Serve-side
            stop SHALL name caller_gone. A model of a few hundred
            parts and requirements SHALL finish inside the existing
            client wait (default 30 s unchanged) once grain is bounded.
            SHALL NOT return an error while sessions keep appearing.
          */
          attribute requirementId : String = "MN-REQ-11.17.4";
          attribute traceMode : String = "doc-only: removed in 1.0 (#377); no MemNet part satisfies it";
        }

        requirement def MN_REQ_11_17_5_SnapReplaceByModelIdentity {
          doc /*
            A second Catalog Snap of the same load-tree identity
            (resolved root path) SHALL replace the live stack for that
            identity after the new stack commits, and SHALL NOT leave
            two catalogs for the same root. Identity is the resolved
            root, not a session id. SHALL NOT echo a session id on the
            wire error. Close of the previous stack happens only after
            the new mint succeeds so a failed retry does not destroy
            a complete prior Snap. Caller MAY session_close strata
            first; replace still holds when they do not.
          */
          attribute requirementId : String = "MN-REQ-11.17.5";
          attribute traceMode : String = "doc-only: removed in 1.0 (#377); no MemNet part satisfies it";
        }
      }
    }

    // ----- Multitask Mode (as-is 0.4.x agent operating model) -----
    // Enforceable parent/worker doctrine over a shared session.
    // CapsPolicy ACL is shipped when enabled per session. Neighbourhood
    // reserve is removed in 1.0 (#375). Path-B pin ingest is gone: the other
    // domains were removed in 1.0 (#375), SysML in #377. Full private/shared/open +
    // session_token modes remain design-only. Pin-map export (#66) is 0.19
    // cue GQL write-out; re-ingest not claimed.

    requirement def MN_REQ_12_MultitaskMode {
      doc /*
        Group: when Multitask Mode (or Task sub-agents) is active, MemNet
        SHALL be operated as a shared mission store with a parent coordinator
        and scoped workers. Chat is never mission SSOT. As-is product
        constraints for 0.4.x include the shipped, per-session CapsPolicy ACL
        cut; Path-B pin ingest removed (RSV and the other domains in 1.0,
        #375; SysML in #377); full
        private/shared/open + session_token modes deferred.
      */
      attribute requirementId : String = "MN-REQ-12";

      requirement def MN_REQ_12_1_SharedSessionMissionSsot {
        doc /*
          Under Multitask, SHALL use one shared named MemNet session id as the
          mission source of truth for ids, paths, and task state (session as
          SSOT handle for the MissionWorkingSet). Handoff SHALL be by session
          id (SessionHandoff); peers re-pin_map. Chat, tool transcripts, and
          sub-agent prose SHALL NOT be treated as durable mission SSOT
          (extends MN-REQ-10.1 / MN-REQ-01.7 / MN-REQ-01.8).
        */
        attribute requirementId : String = "MN-REQ-12.1";
      }

      requirement def MN_REQ_12_2_SharedStoreTransport {
        doc /*
          Under Multitask, parent and workers SHALL bind to the same shared
          GraphStore/session registry via TCP serve, or streamable-http MCP.
          Default isolated in-process MCP (one
          graph per host process) SHALL NOT be used for shared Multitask
          missions. Single-agent goldfish MAY still use in-process (MN-REQ-06.1).
        */
        attribute requirementId : String = "MN-REQ-12.2";
      }

      requirement def MN_REQ_12_3_ParentOwnsTaskLifecycle {
        doc /*
          The parent coordinator SHALL mint and own house task and user-
          constraint lifecycle rows (TSK_* / USR_*): create, status=active,
          status=settled, and optional led_to_success edges. Workers SHALL NOT
          settle parent-owned TSK_* / USR_* unless the parent explicitly
          delegated that settle.
        */
        attribute requirementId : String = "MN-REQ-12.3";
      }

      requirement def MN_REQ_12_4_WorkerPinMapAndScopedWrite {
        doc /*
          Each worker turn SHALL begin with a live pin map on the shared
          session, copy assigned ids from that pin map, and mutate only under
          the parent-assigned subgraph (anchors and relation scope). Workers
          SHALL NOT invent ids the parent already minted, and SHALL NOT open a
          different session id unless the parent assigned a separate mission.
        */
        attribute requirementId : String = "MN-REQ-12.4";
      }

      requirement def MN_REQ_12_5_PreferOneWorkerOrDisjoint {
        doc /*
          Multitask missions SHOULD prefer one worker per coherent workstream.
          Asynchronous parallel workers SHALL use disjoint anchor subtrees on
          one shared session OR separate parent-assigned session ids.
          Two writers SHALL NOT mutate the same anchor slice without explicit
          serialisation (MUST NOT dual-write in parallel). CapsPolicy
          hard-rejects mutate outside WorkerWriteScope when session ACL is
          enabled. NeighbourhoodReserve (MN-REQ-12.13) is removed in 1.0
          (#375); there is no engine lease on overlap.
        */
        attribute requirementId : String = "MN-REQ-12.5";
      }

      requirement def MN_REQ_12_6_ParentEndTurnNoPoll {
        doc /*
          After AsyncTaskDispatch (spawning background workers via
          EvDelegateWorker), the parent SHALL EvEndCoordinatorTurn
          (Multitask gate). The parent SHALL NOT poll or await worker
          completion in the same turn, and SHALL NOT redo worker investigation
          from chat memory. On the next coordinator turn the parent SHALL
          pin_map first and act from the refreshed shared-session slice.
        */
        attribute requirementId : String = "MN-REQ-12.6";
      }

      requirement def MN_REQ_12_7_NoAssumeAclReserveIngest {
        doc /*
          As-is NOW: the CapsPolicy ACL cut IS shipped (engineAclShipped=true)
          when session ACL is enabled. Neighbourhood reserve (RSV,
          MN-REQ-12.13) is removed in 1.0 (#375); agents MUST NOT expect it.
          Path-B pin ingest is gone: the codebase, PCBA and skills domains
          were removed in 1.0 (#375) and ingest sysml and snap model in #377;
          agents write their own pins with mutate. Agents MUST NOT assume the full
          private/shared/open + session_token modes until those ship. Agents
          MUST NOT expect SysML v2 text export or round-trip from MemNet:
          MN-REQ-11.1–11.3 and 11.5 are allocated to SysMLEdge (#66), and
          MemNet's pin-map export is shaped GQL.
        */
        attribute requirementId : String = "MN-REQ-12.7";
      }

      requirement def MN_REQ_12_8_AppliesToRelevantTasks {
        doc /*
          Multitask Mode (MN-REQ-12.1 through 12.7) SHALL apply when mission
          work is multi-step, coordinator-delegated to workers, or
          parallelisable across disjoint workers. Trivial one-shot
          single-agent turns SHALL use the ordinary goldfish loop without
          Multitask shared-store or parent/worker obligations.
        */
        attribute requirementId : String = "MN-REQ-12.8";
      }

      requirement def MN_REQ_12_13_NeighbourhoodReserve {
        doc /*
          Removed in 1.0 (#375). Neighbourhood reserves (RSV: reserve /
          extend / release, mutate llm_id / rid, the pin-map ## Reserves
          section) were unused in the 2026-12-16 usage audit; MemNet is a
          data service engine and carries no product coordination logic.
          Overlapping writers are kept apart by the host (MN-REQ-12.5:
          one worker, disjoint anchors or separate sessions) and by
          WorkerWriteScope. Snapshots written by 0.22.x still load (they
          never held leases; tests/test_reserve_removed.py).
        */
        attribute requirementId : String = "MN-REQ-12.13";
      }

      requirement def MN_REQ_12_9_LeadOwnsSessionImport {
        doc /*
          Removed in 1.0 (#375): import-slice is gone (unused in the
          2026-12-16 usage audit; MemNet is a data service engine with no
          product or memory-policy logic). Kept as the record; no
          code implements it. Was:
          when a team lead imports a member's working memory
          (SessionImportReceive), the lead / parent SHALL own the import into
          the mission session. Path A (prefer shared mission sessionId):
          import is re-pin_map only — no WorkingMemorySlice, no ImportGuard,
          no ImportAbsorb. Path B (separate sessions): lead SHALL
          ImportAbsorb a bounded WorkingMemorySlice under owner-gated
          id_policy keep | reject | remint:
            keep = MERGE as a per-write lookup of labels+props / rel
              type+ends into lead SSOT (GraphElement; not append / not a
              second copy; leftover_MERGE_by_id is leftover, not this keep);
            reject = conflict, no lead mutate;
            remint = leftover_NEW_mint / leftover_by_id for conflicts;
              lead old rows stay; edges retarget -- not TARGET law.
          TARGET Path-B import is pattern match (labels+properties), not
          MERGE-by-id remint as a product command. leftover id_policy
          keep|reject|remint keyed on store-key SHALL remain leftover
          engine honesty — MUST NOT nest as an McpFacade / CliFacade
          command (MN-REQ-07.5).
          Edges after nodes; session-local vocabulary SHALL NOT import; lead settles parent
          TSK_*. Chat/transcripts SHALL NOT be the payload (MN-REQ-12.10).
          Members SHALL NOT settle parent-owned TSK_* unless delegated.
          Product verb = import (SessionImport* only — no SessionMerge*).
          Distinct from micro merge=true (in-session re-id).
        */
        attribute requirementId : String = "MN-REQ-12.9";
      }

      requirement def MN_REQ_12_10_NoChatOrWholeStoreImport {
        doc /*
          Removed in 1.0 (#375) with import-slice; kept as the record. Was:
          session import (SessionImportReceive) SHALL NOT use chat or tool
          transcripts as the import payload (EvImportFromChat forbidden).
          Engine SHALL require anchors on WorkingMemorySliceExport, enforce
          slice budget, and SHALL NOT import a whole-store dump. Dual-writer
          on the target slice during import SHALL NOT be assumed safe (0.4.x
          last-write-wins; MN-REQ-12.7).
        */
        attribute requirementId : String = "MN-REQ-12.10";
      }

      requirement def MN_REQ_12_11_CheapLlmImportGuardSoft {
        doc /*
          Removed in 1.0 (#375): CheapLlmImportGuard and the ImportGuard
          hook went with import-slice (unused in the 2026-12-16 usage
          audit; MemNet is a data service engine with no product or
          memory-policy logic). Kept as the record. Was: OPTIONAL soft
          policy (never mandatory LLM): Path B
          WorkingMemorySlice import SHOULD pass ImportGuard soft review
          before ImportAbsorb (allow / trim / reject + short reason; trim
          subtractive via keep_ids) when the host enables the guard.
          Nest under SessionImportReceive / ImportGuard (PinMapIngest-style):
          ImportGuardHook = host plug-in (set_import_guard / --no-guard /
          enable_guard; GuardPassthrough when skipped — skipping is valid);
          CheapLlmImportGuard = optional default adapter in memnet-llm (off
          unless MEMNET_IMPORT_GUARD_API_KEY set; does not vendor a model;
          shipped #63). Hook shipped ≠ cheap LLM alone. Path A SHALL
          re-pin_map without ImportGuard. LLM MAY: choose anchors, trim
          junk, advise keep vs remint. Soft guard SHALL NOT replace engine
          hard gates (schema, ACL, slice budget, anchors, session-local vocabulary exclude,
          id_policy). Guard chat SHALL NOT be SSOT — record
          ImportGuardDecision as structured atoms; lead session remains
          SSOT after import. costTier is a cost/latency class, not a
          vendor id. Host MAY skip/disable (GuardPassthrough / --no-guard).
          Satisfied by CheapLlmImportGuard part (not the hook alone).
        */
        attribute requirementId : String = "MN-REQ-12.11";
      }

      requirement def MN_REQ_12_12_HostDrivenAsyncParallel {
        doc /*
          Asynchronous parallel Multitask: parent opens/loads one mission
          session (or explicitly separate sessions), mints TSK_*, assigns
          WorkerWriteScope, emits SessionHandoff, spawns workers via
          AsyncTaskDispatch, then MUST end the turn (EvEndCoordinatorTurn).
          Worker completion SHALL be host-driven EvWorkerReturn / async
          revival on a later coordinator turn — NOT a blocking await on the
          spawn turn. Parallel waves SHALL obey MN-REQ-12.5 (disjoint
          anchors or separate sessions; MUST NOT overlapping dual-write).
          When session ACL is enabled, the shipped CapsPolicy ACL
          hard-rejects mutate outside WorkerWriteScope. RSV leases
          (MN-REQ-12.13) are removed in 1.0 (#375).
        */
        attribute requirementId : String = "MN-REQ-12.12";
      }
    }

    // ----- 0.5 Recall / Commit (math skeleton; engine cut not this PR) -----

    requirement def MN_REQ_13_RecallCommit {
      doc /*
        Group (thin 0.5): agent surface is two operators only — Recall(q)
        and Commit(Δ) — over session graph S with rate cap R. Grammar SSOT:
        docs/grammar/math-skeleton.md. Does not replace MN-REQ-02.4 / 04.*.
        Engine/MCP cut SHALL NOT be claimed from this group alone.
      */
      attribute requirementId : String = "MN-REQ-13";

      requirement def MN_REQ_13_1_TwoOperators {
        doc /*
          SHALL model exactly two product operators: Recall(q) (seed then
          bounded k-hop reconstruct; empty q ⇒ session outline census of
          S — leftover empty-seed skip is leftover, not TARGET) and Commit(Δ)
          (one gate; mutate / ingest / SameThingAbsorb are
          Commit rules — absorb is a rule family, not extra operators). RSV is
          removed in 1.0 (#375).
          Host search SHALL remain outside MemNetSystem. Layer / Tier A
          remain REJECTED on accept (retire-from-wheel leftover; hierarchical
          reconstruct is not Layer dialect). PinMapShapedRead implemented
          SHALL NOT be read as BoundedMatchFind shipped (#73).
          Goldfish SHALL be Shape: the LLM SHALL NOT receive raw session S
          (pin_map depth/row/fan-out caps; hide recycled). Goldfish SHALL
          interact only with relevant slices. Prefer one pin_map on the
          live TSK (HiAgent current subgoal).           Extra topics: at most one view=shell survey, then interior on
          the task — SHALL NOT default to N serial full maps (duplicate
          rows / overlap). view=shell is not session outline (MN-REQ-04.9). Seed set |Q|≤L
          SHALL union k-hop under one M (not Path-B M×anchors). Goldfish
          SHALL emit a sparse Δ (CREATE/SET; leftover NEW sugar allowed
          on 0.9; SHALL NOT echo the fetched slice); the session SHALL take
          it via Commit. SHALL NOT call that
          writeback Absorb (ImportAbsorb, removed in 1.0 with import-slice,
          #375, was never entity resolution). SameThingAbsorb
          is a distinct in-session Commit rule, not goldfish-writeback naming
          and not ImportAbsorb. Host Snap (corpus locators from host-side search) SHALL
          stay outside MemNetSystem and SHALL NOT ANN-index the session.
          In-session task already on S SHALL RelativeSeed MATCH_L then
          ShapeWalk (leftover read_list / copy-id --anchor named leftover)
          — not Snap-on-session. Switch-task SHALL
          settle the old TSK then Shape a new ego — not Peak_L as default.
          SHALL NOT: rag_query; embeddings; PPR; RRF; GST/Steiner; ANN on
          the session; free MATCH/RETURN as goldfish; host-search bridge
          leaves or HIT/RagDecision envelopes; dual-teach GraphQL /
          LangChain / HiGram as agent wire.
        */
        attribute requirementId : String = "MN-REQ-13.1";
      }

      requirement def MN_REQ_13_2_SameThingAbsorb {
        doc /*
          Second absorb case under Commit, distinct from ImportAbsorb.
          SameThingAbsorb SHALL collapse two live session elements only
          when the agent judges they are one world-thing. It is a Commit
          rule, not a product verb, not Recall, not RelativeSeed /
          ShapeWalk / pin_map. Pattern match is labels + properties (and
          relationship type + ends); SHALL NOT leftover MERGE-by-id /
          store-key / elementId. Same name (or any shared cue) is a
          candidate only. Two same-name nodes that are different
          world-things SHALL remain two (two "First National Bank"s stay
          two) and SHALL appear on Recall as CueConflict (two roots), not
          as one merged node. Collapse SHALL wait until the agent has
          seen that conflict on pin_map emit. Name is a handle, not the thing: a name-change SHALL NOT
          mint a second thing-node; optional aka (or name tokens pointing
          at one element) is enough; name-token history is optional.
          CHANGED between two thing-nodes only if the world actually split.
          (ImportAbsorb, removed in 1.0 with import-slice, #375, never did
          this entity resolution.) Goldfish
          writeback SHALL still not be called Absorb (MN-REQ-13.1).
          operatorCount stays 2.
        */
        attribute requirementId : String = "MN-REQ-13.2";
      }
    }

    // ----- Atelier-board asks (14.1, 14.3, 14.4, 14.9-14.15 implemented; 14.2 PARKED; 14.5-14.8 PROPOSAL, target only) -----

    requirement def MN_REQ_14_AtelierBoardAsks {
      doc /*
        Group (PROPOSAL, 2026-11-02, owner ask "Model the new feature";
        requests from Atelier Keeper). Source: platform-plan
        MODEL-AND-PERF.md and bench/memnet-engine.py (synthetic board of 61
        rows per symphony; measured in-process at origin/master bb4a4dc,
        0.20.2). Nine leaves, 14.1 to 14.9, plus a tenth, the per-session
        total-bytes cap (14.10), block MemNet as an Atelier board store.
        An eleventh (14.11) makes the write paths that bypass the mutate
        gate enforce the same caps. A twelfth (14.12) makes the byte-budget
        check incremental. A thirteenth (14.13) pages reads by an opaque
        cursor (pin-map cue lists since 1.0). A fourteenth (14.14) added a
        bounded tabular GQL read (issue #341). A fifteenth (14.15) bounds
        the size of a WHERE on every surface (issue #348). Leaves 14.3
        (typed walks) and 14.14 (bounded GQL read) were built and then
        removed in 1.0 (#376); 14.14 was restored by #440 as a lookup beside
        pin-map, which stays the memory read.
        Implemented with runtime tests: leaves 14.1, 14.4 and 14.9 to
        14.13 and 14.15 (test files named in each leaf's doc). The rest are target
        only: leaves 14.5 to 14.8 are PROPOSAL, and leaf 14.2 is PARKED
        until Elon reviews it (scope note r00002195). Leaf 14.3 was
        un-parked by owner issue #247 (items 1-3), built, and removed in
        1.0 (#376). A target-only
        leaf is never counted as verified. Defects found on the way are
        recorded in MN-VER-14-D01 and MN-VER-14-D02, not as requirements.
        Line refs in 14.1, 14.4 and 14.6 now name code by symbol (file::symbol), not by line.
      */
      attribute requirementId : String = "MN-REQ-14";

      requirement def MN_REQ_14_1_WhereRangeComparison {
        doc /*
          Status: implemented (owner's rules). Before this cut a WHERE with
          < > <= >= was refused unsupported_predicate (measured on ee36a95
          and bb4a4dc). Rules: (1) < > <= >= SHALL be honoured in a node
          WHERE (also inline, MATCH (n:T WHERE ...)) and in a relationship
          WHERE, for WHERE ... SET and WHERE ... DELETE (MN-REQ-03.4;
          gql.py::parse_where_clause). A node WHERE that matches no record is refused
          not_found, more than one cue_conflict; a relationship WHERE ...
          SET updates every match. A relationship WHERE ... DELETE is now
          honoured (RelDropRec, gql.py::RelDropRec; mutate_gate.py::MutateGate._resolve_edge_drop): if it
          matches no relationship it is refused not_found, if it matches
          more than one it is refused cue_conflict, and nothing is deleted;
          its WHERE takes predicates on the relationship only (a.* or b.*
          is refused unsupported_predicate). (2) The left side is a
          property; the right operand is a number literal or a quoted
          string; any other right operand (a property, a $param, a boolean
          or null, a bare word) or a literal on the left is refused
          unsupported_predicate. (3) Ids are opaque identity: no meaning
          comes from an id's value, order or sequence. A range comparison
          on the id property of a node or relationship (n.id, r.id) is
          refused unsupported_predicate at parse time, number or string
          operand, bare or under AND / OR / NOT, with nothing written
          (gql.py::_WhereParser._comparison). Equality on id keeps working through the
          nickname index (14.4). (4) A stored field counts as numeric iff
          it fully reads as a number (exponent allowed). Number compares
          with number, string with string by code point (for UTF-8 the same
          as byte order), with no locale collation. A non-finite numeric
          field (for example 1e999, which overflows to inf) never matches a
          number range (gql.py::_eval_range); NaN does not read as a number
          (gql.py::_RE_FIELD_NUM), so it is a non-numeric value under rule (5). (5) Type
          refusal (owner go 2026-11-04; replaces the #250 rule that a mixed
          pair silently does not match; code refs at d64bedf). A quoted
          operand whose text fully reads as a number ('123', '000123',
          '-2.5', '1e3') is refused at parse time, whatever the data, with
          @ERR: where_type_mismatch|WHERE <op> on <var>.<key>: quoted number
          '<lit>'; use a number literal (gql.py::_WhereParser._range_operand); the id check of
          rule (3) runs first, so n.id > '5' stays unsupported_predicate,
          and '' or ' 5' do not read as numbers and stay strings. A quoted
          (non-numeric) string operand against a stored value that reads as
          a number (rule (4), non-finite included, for example '5' or
          '1e999') is refused when evaluated with @ERR:
          where_type_mismatch|WHERE <op> on <var>.<key>: stored number vs
          quoted string; use a number literal (gql.py::_eval_range); <op> is the
          operator as written. AND and OR evaluate every child before
          combining (gql.py::_eval3), so the refusal does not depend on
          sibling order, and one numeric row refuses the whole statement.
          The refusal is exit 1 like other WHERE refusals and covers node
          and relationship WHERE, SET and DELETE and inline WHERE (an
          inline WHERE refusal is not retried as a relationship MATCH,
          gql.py::_parse_match; query typed-walk --where was removed in 1.0, #376). Kept as no match, not an
          error: a missing property or an empty value; a number literal
          against a non-numeric value ('abc', '-', 'NaN', ' 5'); a
          non-finite numeric field against a number literal. Equality is
          unchanged: = <> != are exact text, so n.rowRev = 124 does not
          match '000124'. (6) WHERE is three-valued
          (gql.py::_eval3): a comparison on a missing or empty property, a
          number literal against a non-numeric value or a non-finite
          numeric field is UNKNOWN (so a non-finite field still matches
          through a true OR sibling, and never under AND), AND / OR / NOT
          carry UNKNOWN, and UNKNOWN is no match, so NOT over a no-match
          stays no match; a where_type_mismatch refusal is not UNKNOWN, it
          refuses the statement, under NOT too. (7) On any refusal nothing is written, so there
          is no partial write. (8) Agent MATCH ... RETURN stays
          product-gated (gql_parse_front.py::_FORBIDDEN; paged reads are 14.2), so
          the board wake read is not opened by this leaf. rowRev: a stored
          rowRev such as '000124' fully reads as a number, so it is numeric
          under rule (4); compare it with a number literal (n.rowRev > 123).
          A quoted operand (n.rowRev > '000123') is refused
          where_type_mismatch under rule (5). Evidence: tests/test_range_where.py,
          tests/test_id_opaque_range.py, tests/test_range_where_nonfinite_or.py,
          tests/test_range_type_refusal.py.
          Verify: MN-VER-14-S01. Behaviour: BoardWakeRead, RangeWhereCompare.
        */
        attribute requirementId : String = "MN-REQ-14.1";
      }

      requirement def MN_REQ_14_2_PagedReadsPastCap {
        doc /*
          Status: PROPOSAL, PARKED for Elon's review (scope note r00002195);
          not accepted. Today a read returns at most 50 rows (config.py::DEFAULT_QUERY_MAX_ROWS)
          and agent RETURN is forbidden (gql_parse_front.py::_FORBIDDEN, product
          gate). Proposed: a read past the cap SHALL be reachable by a
          cursor (opaque, session-bound) or by a since-filter (14.1) so the
          caller resumes without a gap or repeat while the session is
          unchanged. The cap itself stays; the page size never exceeds it.
          Paging is preferred over opening agent RETURN. Open questions in
          the PR body.
          NOTE (Elon CTO review, not a rewrite of this leaf): his call is a
          since-filter, keyset paging on 14.1, and no opaque cursor for now.
          It keeps no server state, has no cursor lifetime, and survives
          evict and restore (MN-REQ-05.5). It needs two things only: the
          engine orders by the filter key, and each reply carries a
          more-rows flag when it hit the cap. The key must be unique and
          only increase: rowRev unique per board must be stated; real ids
          cannot break ties because agents never see them (14.7). If this
          leaf is unparked, 14.2 and S02 are rewritten to that shape.
          Verify: MN-VER-14-S02 (shape only until accepted). Behaviour:
          BoardWakeRead.
        */
        attribute requirementId : String = "MN-REQ-14.2";
      }

      requirement def MN_REQ_14_3_TypedDirectedWalks {
        doc /*
          Status: removed in 1.0 (#376). The typed directed walk (memnet
          query typed-walk, MCP typed_walk: one edge type, out / in / both,
          1..10 hops, BFS, handle-only MCP reply) was built for owner issue
          #247 items 1-3 and is gone: it was unused in the 2026-12-16 usage
          audit, and MemNet is a data service engine whose one read is
          pin-map (product and memory-policy logic stays in the caller).
          Callers send pin_map with a cue (and depth) instead. Kept: the
          store's adjacency index (MemStore.typed_edges; tests/test_walk_index.py)
          and the node handle helpers PROXY follow takes (memnet/handles.py;
          tests/test_handles.py).
        */
        attribute requirementId : String = "MN-REQ-14.3";
      }

      requirement def MN_REQ_14_4_IdIndexAndLinearLoad {
        doc /*
          Status: implemented. Before this cut id lookup scanned every
          record (match_nickname; no nickname index) at 1.2-1.7 ms for 31k
          records, and session load built a hid set per edge end
          (load_records), quadratic: 31k records took 34.9 s snapshot load
          (both measured on bb4a4dc). The "id" looked up is the nickname
          fields['id'] (match_nickname), not the store key (hid). MemStore
          SHALL keep a nickname index (nickname -> hids, so duplicate
          nicknames stay allowed); as built it is RecordTable
          (mem_store.py::RecordTable), the store's hid -> record dict, which updates
          the index on every write, rollback included, and is never stored
          in the snapshot. Lookups through the index (match_nickname,
          resolve_one, match_nodes by id, the pin-map id locator;
          mem_store.py::MemStore.match_nickname, mem_store.py::MemStore.resolve_one,
          mem_store.py::MemStore.match_nodes, pin_map_composer.py::bounded_match_find) SHALL
          return the same rows in the same order as the scan did. A
          snapshot SHALL load in time linear in records (load_records,
          mem_store.py::MemStore.load_records). Bounds (tests/test_id_index_perf.py): a
          nickname lookup or resolve_one takes at most 0.02 ms at 5,000
          rows; loading 8,000 rows takes at most 8 x the 2,000-row time.
          The index serves equality lookup only; no range or order is
          read from an id (14.1 rule 3). Index and load SHALL NOT change what a read
          returns and SHALL survive evict and restore (MN-REQ-05.5). The
          real-id key of MN-REQ-14.6 stays target only. 14.4 lands before
          14.5. Evidence: tests/test_id_index.py, tests/test_id_index_perf.py.
          Verify: MN-VER-14-S04. Behaviour: SessionLoadLinear.
        */
        attribute requirementId : String = "MN-REQ-14.4";
      }

      requirement def MN_REQ_14_5_RaisableSessionRecordCap {
        doc /*
          Status: amended to an opt-in per-session raise (Atelier ask,
          MemNet#337; owner ceiling 50,000, Atelier card t566s3077); code
          follows this model commit. 14.4 (linear snapshot load) is
          implemented (tests/test_id_index_perf.py::test_snapshot_load_is_linear),
          so the blocker is gone. A session holds at most 5,000 records,
          nodes plus edges (MEMNET_MAX_ROWS, config.py::Caps.max_rows), unless it opts in.
          (1) Ceiling. A second process setting MEMNET_MAX_ROWS_RAISED
          (Caps.max_rows_raised) is off when unset (0), and unset behaviour
          SHALL be exactly as before this requirement. The operator sets it,
          for example 50,000. A value at or below MEMNET_MAX_ROWS counts as
          off. (2) Opt-in. A session opts in through the live-limits path
          (MN-REQ-05.6): CLI session set-limits --raise-rows (or
          --no-raise-rows), MCP session_set_limits raise_rows true or false.
          An opt-in while the ceiling is off SHALL refuse limit_out_of_range and change
          nothing. (3) Cap. The cap in force is min(override, ceiling) for an
          opted-in session (the ceiling when no override is set) and
          min(override, MEMNET_MAX_ROWS) for every other session. (4) One
          helper, effective_max_rows, SHALL serve mutate, import, snapshot
          load, the near-cap warnings and the usage report (as MN-REQ-05.3 /
          05.4). A batch that would cross the cap is refused whole, with the
          row count unchanged. Opting out, or lowering the cap, below usage
          refuses limit_below_usage and never drops a row. (5) Durable. The
          opt-in persists in the #@LIM: line (MN-REQ-05.6), so a restored
          session has the same cap. A raised session SHALL NOT be skipped by
          the full-snapshot oversize guard (MN-REQ-06.20 (8)): the guard
          limit for it is max(MEMNET_PERSIST_FULL_MAX_ROWS, its cap in force).
          (6) Memory. Tombstones (14.6) do not count against this cap.
          Raising the cap multiplies the memory bound of 14.9 per raised
          session; the per-session total-bytes cap (MN-REQ-14.10,
          MEMNET_MAX_SESSION_BYTES) still bounds it and its default is
          unchanged, so the operator SHALL raise MEMNET_MAX_SESSION_BYTES in
          proportion to the ceiling or a raised session meets the byte cap
          first (session_bytes refusal). Verify: MN-VER-14-S05. Behaviour:
          SessionLoadLinear.
        */
        attribute requirementId : String = "MN-REQ-14.5";
      }

      requirement def MN_REQ_14_6_IdDesign {
        doc /*
          Status: PROPOSAL, target only; traced to MN-REQ-14.4 (the id index
          enforces it) and to MN-REQ-02.8 (id not required on the wire) and
          MN-REQ-02.9 (no cousin store key). Note gql-wire-profile.md:58:
          CREATE / MERGE have no store-key production; a real id is minted
          by the engine and is never written by the caller, so it is not a
          store-key production. (1) The engine mints an id at write time as
          a UUIDv7 (RFC 9562), with no saved counter and no pool. A UUIDv7
          is unique with high probability through its random bits; it is
          not unique by construction, and the clock can go backwards after
          a crash or restore. The real guarantee is (4). Elements a
          caller writes with locators (path=, qname=) get a minted UUIDv7
          like any write; their locators stay properties, not identity and
          not a store key.
          (2) Ids are never reused or changed: a deleted id is retired
          forever (tombstoned), because outside references (rows, links,
          logs, other products) may still hold it. A lookup of a deleted id
          SHALL return a clear "deleted" result, never not_found and never
          a different record. Tombstones are id-only entries (the id and a
          deleted marker) in the id index and in the snapshot, not full
          records. They do NOT count against the record cap (14.5); once they
          exist they SHALL count toward the per-session total-bytes cap
          (14.10; no tombstones exist today). A legacy
          snapshot loads with an empty tombstone set. (3) Save, load and
          restore SHALL NOT mint or rewrite ids (existing owner rule);
          id-less legacy links stay id-less. (4) The id index SHALL refuse
          a write whose id is a duplicate of an existing or tombstoned id.
          INTERIM NOTE (as built, not this target): an id is opaque
          identity only; no meaning comes from its value, order or
          sequence, and none is promised. The engine guarantees only that
          an engine-minted nickname id is unique among live rows and is
          never minted again, even after a delete or a refused batch (a
          refused batch's ids are burnt), across snapshot save / load and
          checkpoint restore. For that alone the store keeps a per-prefix
          high-water that is never lowered, clear() included
          (mem_store.py::RecordTable._hw, persisted as a snapshot "#@IDHW:" line
          (snapshot.py::_idhw_line); #@IDHW serves never-reuse only. Evidence:
          tests/test_id_index.py (test_mint_* cases). UUIDv7 and
          tombstones stay target only.
          Verify: MN-VER-14-S06. Behaviour: IdMintAndRetire, IdLifecycle.

          Desk sessions and revival: MN-REQ-21.12 overrides this requirement for
          stable-id desk sessions, where the caller supplies each element's id
          and the engine mints none. In every stable-id session, an explicit,
          logged revival under MN-REQ-21.12 may bring a deleted element back
          under its own id; this is the only exception to refusing a write of a
          tombstoned id, and no id is ever given to another element.
        */
        attribute requirementId : String = "MN-REQ-14.6";
      }

      requirement def MN_REQ_14_7_AgentHandlesNotIds {
        doc /*
          Status: PROPOSAL, target only; traced to MN-REQ-14.6 and to the
          owner decision of 2026-11-02 (handles only for the LLM MCP
          surface; real ids on a developer surface, 14.8). On the MCP
          surface agents get handles only; the engine maps each handle back
          to the real id. No reply of any MCP tool SHALL carry a real id:
          read, walk, error text, and also pin_map, export_pin_map,
          session_save and session_load. Handle
          lifetime: a handle is process-unique (never reused within the
          process) or carries its session, and is persisted in its session's
          snapshot; it stays valid across evict, restore, save and load. A
          handle from another session is foreign and SHALL be refused
          (stale/foreign), never resolved. A handle that does not match (bad, stale or of
          a deleted record) SHALL be refused with a clear error, never a
          different record. Real ids stay internal to the engine and its
          snapshots. Migration note: this changes MCP reply contracts;
          existing MCP reply verify cases, for example MN-VER-07-S01, are
          re-read against it before a cut. Verify: MN-VER-14-S07.
          Behaviour: HandleResolve.
        */
        attribute requirementId : String = "MN-REQ-14.7";
      }

      requirement def MN_REQ_14_8_DeveloperSurfaceRealIds {
        doc /*
          Status: PROPOSAL, target only; traced to MN-REQ-14.6. Owner
          refinement: a separate developer / tool-integration interface,
          for other tools and products built on MemNet, SHALL return real
          ids. They are stable (never reused or changed, MN-REQ-14.6) and
          usable as outside references. A lookup of a deleted real id
          returns "deleted" on this surface too. The surface is a separate
          listener or transport with its own credential, never a flag on the
          MCP endpoint (an agent can set a flag). A caller without the
          developer credential is refused. Whether it is enabled by default
          is open. Verify: MN-VER-14-S08. Behaviour: DeveloperIdLookup.
        */
        attribute requirementId : String = "MN-REQ-14.8";
      }

      requirement def MN_REQ_14_9_ValueCap32k {
        doc /*
          Status: implemented (tests/test_value_cap_32k.py,
          tests/test_line_cap_whole_line.py, tests/test_line_cap_edge_schema.py);
          FLAGGED FOR ELON. The per-value cap
          (MEMNET_MAX_VALUE_BYTES, config.py::Caps.max_value_bytes) rises from 4,096 to
          32,768 bytes, one global value, no chunking, still overridable by
          env, because Atelier rows hold up to 8,000 characters, which is up
          to 32,000 bytes in UTF-8 (4 bytes per character). That is 768
          bytes under the cap, and holds only if the stored value is the
          raw row text, with no envelope and no JSON escaping. Values up to
          32,768 bytes SHALL be accepted; larger values SHALL be refused
          with a clear error; the cap is counted in bytes. Snapshots written
          under the old cap SHALL still load. LINE CAP: a 32,768-byte value
          could not fit the old 32,768-byte line cap (MEMNET_MAX_LINE_BYTES,
          config.py::Caps.max_line_bytes; the cap is now 135,168), because backslash and pipe are written twice
          (docs/cap-contract.md:153-158 says a single value always fits a
          line, and caps a product raise at 16,384). 14.9 SHALL therefore
          also raise the default line cap (fixed interface, owner
          t1443s8385) to 4 x 32,768 + 4,096 = 135,168 bytes. Arithmetic:
          the worst-case wire escape is 4x, not 2x: \x1c, \x1d and \x1e
          each become 4 bytes (wire.py _SPLITLINES_ESC), while pipe and
          backslash double; so a 32,768-byte value escapes to at most
          4 x 32,768 = 131,072 bytes, plus 4,096 bytes for tag, field names,
          separators and the other fields of the line = 135,168; still
          overridable by env. Mutate-time refusal: before storing, mutate SHALL
          compute the escaped wire size of the whole record line as it
          would be saved (all fields: tag, field names, separators and every
          value, after the write) and, if it exceeds the line cap, refuse
          limit_exceeded, message line_bytes|{n}/{max}, with nothing
          stored. The real cap applies to the whole physical line
          (tag_map.py::check_value_bytes), so checking one value is not enough: a
          record whose fields each fit can still exceed the cap in total.
          With the whole-line check no accepted write makes a snapshot
          unsaveable, and a later change to the escape table cannot break
          saving. The check SHALL also cover rows the write did not touch
          whose line grows because the write changed the columns their tag
          emits (an undeclared key adds a column to every row of its tag,
          MN-REQ-01.9); that refusal names the row: line_bytes|{n}/{max}
          {TAG} nick={row}. The value-cap message stays value_bytes|{n}/{max}. The
          cap-contract.md lines 153-158 change in the code PR (code PR
          fix/line-cap-whole-line for the whole-line check). IMPACT: at one
          capped value per record, values grow from 5,000 x 4,096 bytes
          (19.53 MiB) to 5,000 x 32,768 = 163,840,000 bytes (156.25 MiB),
          8 times as much. The per-record bound is the line cap: a record is
          at most 135,168 bytes on the wire, whatever its field count, so
          records x line cap is 5,000 x 135,168 = 675,840,000 bytes
          (644.53 MiB), and the per-session total-bytes cap (MN-REQ-14.10)
          is the bound that counts, and a raised row cap (14.5) multiplies it per raised session. Snapshot size, save and load time, and pin_map read size
          all grow with value size. Verify: MN-VER-14-S09. Behaviour:
          ValueLineCapEnforce.
        */
        attribute requirementId : String = "MN-REQ-14.9";
      }

      requirement def MN_REQ_14_10_SessionTotalBytesCap {
        doc /*
          Status: implemented (mutate gate, snapshot load and save, snapshot
          import; ingest through the mutate gate; tests
          tests/test_session_bytes_budget.py and
          tests/test_bypass_paths_caps.py). Without a total
          the record cap (14.5) and the value cap (14.9) multiply each
          other, and the session-count cap (MN-REQ-05.5) multiplies that
          again across the process. SHALL cap the total bytes held by one
          session, counted as escaped snapshot line bytes (UTF-8) of every
          SCHEMA, record and edge line. A write that
          would go over it is refused with a named code, limit_exceeded|
          session_bytes {n}/{max}, and writes nothing. The same check runs
          on snapshot load, snapshot save and ingest (via
          the mutate gate); a delete never trips it. The
          setting is the env var MEMNET_MAX_SESSION_BYTES. Its default is
          163,840,000 bytes (5,000 x 32,768 = 163,840,000; 156.25 MiB; owner-set; one
          named constant, DEFAULT_MAX_SESSION_BYTES in config.py). It is a
          deliberate cap, not a floor: 5,000 records at the 135,168-byte
          line cap would be 675,840,000 bytes, so the default can refuse a
          write that the value and line caps allow, and a lower setting can
          refuse to load a session that is over it (the setting to
          raise is named in the error). A session opted in to the raised
          row cap (14.5) holds up to MEMNET_MAX_ROWS_RAISED records, so the
          operator SHALL raise this setting in proportion (the default is
          sized for 5,000 records and is not changed). Linked from 14.5 and
          14.9. The total is kept incrementally (MN-REQ-14.12).
          Verify: MN-VER-14-S10; incremental total: MN-VER-14-S12. Behaviour: ValueLineCapEnforce, SessionByteBudgetStates, BypassPathCapEnforce.
        */
        attribute requirementId : String = "MN-REQ-14.10";
      }

      requirement def MN_REQ_14_11_BypassPathCaps {
        doc /*
          Status: implemented (tests/test_bypass_paths_caps.py). A write
          path that does not go through the mutate gate SHALL enforce the
          same caps as mutate, with the same limit_exceeded codes
          (value_bytes|{n}/{max}, line_bytes|{n}/{max},
          session_bytes|{n}/{max}) and SHALL be atomic: a refused call
          leaves the session exactly as it was. Path: housekeep prune
          (CLI delete and snapshot import were removed in 1.0, #375; mutate
          MATCH ... DETACH DELETE goes through the mutate gate). A prune
          shrinks the session, so the byte budget never refuses it, but the
          SCHEMA lines it rewrites must still pass the line cap, else the
          prune is refused and nothing is removed. Snapshot load keeps its loader refusal of an
          over-cap value or line and also refuses a session over budget;
          save refuses an over-budget session and writes no file. The
          field cap (MN-REQ-05.4) also applies on these paths: the bypass
          guard runs it before the line cap, and a record over the field
          cap (MEMNET_MAX_FIELDS, default 64) is refused limit_exceeded
          fields|{n}/{max} with nothing written.
          Verify: MN-VER-14-S11. Behaviour: BypassPathCapEnforce.
        */
        attribute requirementId : String = "MN-REQ-14.11";
      }

      requirement def MN_REQ_14_12_IncrementalByteBudget {
        doc /*
          Status: implemented (#243, released in 0.20.3). The budget check is incremental:
          it re-encodes only what changed, total equal to a full recount.
          The session total of 14.10 SHALL be kept as a per-session running
          sum of escaped UTF-8 line bytes, updated on create, update,
          delete, import and load. The rows re-encoded per write
          SHALL be the changed nodes plus the incident edges of changed
          nodes. A snapshot load builds the ledger once while it loads, so
          the first check after a load is incremental too; only a store swap
          (MemStore replaced), a SCHEMA change, a bypass_guard rollback, a
          row-count tripwire or a leftover-nick collision pays one full
          rebuild. The ledger is dropped on expire and on save-on-expire
          (it lives on the registry entry) and is built again on the next load.
          The
          running total SHALL equal a full recount of the SCHEMA and record
          lines at every point; the debug flag MEMNET_DEBUG_SESSION_BYTES=1
          makes every check also recount and assert equality. Widening a
          tag's SCHEMA by an undeclared key, renaming a node (edge lines
          carry the endpoint nicks) and relation folding are accounted
          exactly. A bypass_guard rollback invalidates the ledger, so the
          next check rebuilds it from the restored store and the total again
          equals a full recount; a failure inside the sync also invalidates
          it. The refusal text stays session_bytes|{total}/{budget}, where
          {total} is the partial sum in write order (the refusal path
          recomputes with the full walk). wire.join_payload escaping is
          table based (str.translate) and byte-identical to the former
          per-character loop; no complexity bound is claimed for
          join_payload. Semantics of 14.10 and 14.11 (default
          163,840,000 bytes, codes, atomicity) are unchanged.
          Verify: MN-VER-14-S12. Behaviour: SessionByteBudgetStates.
        */
        attribute requirementId : String = "MN-REQ-14.12";
      }

      requirement def MN_REQ_14_13_PagingCursor {
        doc /*
          Status: implemented (owner issue #247 item 4; pin-map since 1.0,
          #376). Cursor paging for the pin-map cue list (query pin-map, MCP
          pin_map); serve proxies the same argv. find and the typed walk,
          which it paged before, were removed in 1.0 (#376). It does not
          open agent RETURN and does not un-park 14.2, the general read past
          the 50-row cap (see the Elon NOTE on 14.2: his call for that leaf
          is a since-filter).
          Request: --paged (MCP paged=true) or a cursor, beside the usual
          cue; max_rows is the page size. Reply: the last line is
          "@STAT: pin_map_cursor|<token>|-", the token is the next cursor
          while hits remain and "-" when none (the CLI stat, also in the MCP
          pin_map stdout). What pages: the CueConflict seed list of a kind /
          locator / keyword cue (BoundedMatchFind with an offset); the true
          count |Q| shows on every page. A codebook miss (Peak_L) and the
          empty-cue outline always give "-"; a one-node hit or a nickname cue
          pages its neighbourhood (below).
          Token. Opaque: "c_" plus base32 of a payload and a MAC. The payload
          holds a format version, the query kind, the resume position (a row
          count into the result, never an id or id order), the store
          change_count (mem_store.py change_count) and a fingerprint of the
          cue (kind, locators, keyword, nickname cues); the MAC is
          HMAC-SHA256 under the session id. Callers never compare tokens;
          none is built or read by hand.
          Refusals, in this order: bad_cursor (not a token, forged, issued
          by another session or for another query kind); cursor_mismatch
          (the cue changed; max_rows, depth and view are not part of it and
          may change between pages); stale_cursor (change_count differs:
          any write since the page; reads never bump it). The cursor
          resumes by re-running the cue and skipping the hits already
          given, so pages join without a gap or repeat while the session is
          unchanged. Ranks are the observable rank; no id value or hid sets
          any order. The MCP pin_map tool has no next_cursor field: the
          token rides in the stat line.
          Neighbourhood pages (#438). A cue that reaches a neighbourhood
          (one node, or nickname cues) is paged too when paging is on:
          max_rows rows of the one ranked neighbourhood (seeds, other nodes,
          edges; MN-REQ-04.11 order) from the token's offset; a page cut is not a Truncation (fan-out and depth
          clips still are). Query kind "pin_map_walk": its fingerprint holds
          the cue and depth, view and the walk filters (MN-REQ-04.13), so any
          of them changing is cursor_mismatch; max_rows may change. Pages
          joined give the rows of one unpaged read with a large enough
          max_rows while change_count is unchanged; rows tied on observables
          emit identical lines, so a tie never shows as a duplicate or a gap.
          A view with soft shell caps is not paged. Each page re-walks the
          neighbourhood (no server state). Evidence:
          tests/test_pin_map_neighbourhood_paging.py.
          Back-compat. Paging is opt-in: --paged or a cursor. A request that
          asks for neither gets the reply bytes it got before (tests pin
          them). With --paged, a one-node hit now ends with a token when more
          rows remain, where it used to end "-" and clip at max_rows.
          Evidence: tests/test_paging_cursor.py.
          Verify: MN-VER-14-S13. Behaviour: PagedRead.
        */
        attribute requirementId : String = "MN-REQ-14.13";
      }

      requirement def MN_REQ_14_14_BoundedGqlRead {
        doc /*
          Status: implemented (owner issue #341; Datumleaf gate MN-GQL-READ).
          Removed in 1.0 (#376) and restored by #440 (owner decision
          2026-12-21: MemNet is the graph engine for product part graphs),
          with the same grammar, bounds and refusals.
          A separate lookup verb, query gql-read (MCP gql_read; serve proxies
          the same argv), answers one bounded tabular read such as "spec
          records for parameter X under condition Y, ordered by value"
          without the caller pulling the session and joining by hand.
          pin_map stays the primary goldfish read, and agent RETURN on the
          mutate path stays product_gate: this leaf opens neither.
          Statement: MATCH, optional WHERE, RETURN [DISTINCT], optional
          ORDER BY, LIMIT n (1..500, required: no_limit,
          limit_out_of_range), in that order, one statement. Pattern:
          comma-separated chains of node patterns (one label, inline
          property map) and typed one-hop relationships (->, <-, undirected),
          at most 5 node patterns and 4 relationships (read_too_wide); a
          repeated variable joins chains. WHERE: the mutate WHERE rules plus
          a property on the right (a.lo < a.hi, a.k = b.k); unknown (no
          match) when a side is missing, numbers compared as numbers only
          when both sides are numbers, text as text only when neither is.
          RETURN: v.key [AS a], count(*), count(v), count(v.key),
          count(DISTINCT v.key); with a count the other items group. ORDER
          BY: up to 4 keys, ASC / DESC, numbers before text (reversed under DESC), missing values last
          ascending and first descending;
          never on id (unsupported_order), since ids are opaque. Refused
          with a named code: SKIP, WITH, UNWIND, CALL and every write clause
          (unsupported_clause), variable length or several types
          (unsupported_pattern), RETURN of a whole node or of hid, src,
          dist or attrs (unsupported_return), an unknown label (unknown_tag)
          or relationship type (unknown_relation), parameters
          (parameter_unsupported).
          Bounds: at most 20,000 candidate reads per call (nodes scanned,
          adjacency edges read, join probes); over that the read is refused
          read_budget, never a partial count or order. An equality between
          two unrelated node sets is a hash join, not a cross product. A
          lookup without ORDER BY, DISTINCT or a count stops once its page
          is full. Reply bytes capped at 1,048,576 (truncated=bytes, with a
          cursor at the first dropped row). Without ORDER BY rows come in
          the base order: candidates in observable rank order, then
          first-insert edge order; no id value or hid sets any order.
          Paging: the 14.13 cursor (opt-in by --paged or a cursor;
          bad_cursor / cursor_mismatch / stale_cursor). Read only: nothing
          written, change_count unchanged; ACL as pin_map.
          Property-on-the-right stays refused on mutate.
          Evidence: tests/test_gql_read.py.
          Verify: MN-VER-14-S14. Behaviour: BoundedGqlReadAction.
        */
        attribute requirementId : String = "MN-REQ-14.14";
      }

      requirement def MN_REQ_14_15_WhereSizeBound {
        doc /*
          Status: implemented (owner issue #348, follow-up from the #346
          review). Before this cut a WHERE with about 3000 nested
          parentheses or a 3000-term OR chain was answered @ERR:
          internal|RecursionError (exit 1, nothing written): the WHERE
          parser and its evaluator recurse, and so does GraphGlot on the
          mutate accept path. Rules: (1) Every WHERE surface SHALL take a
          WHERE of at most WHERE_MAX_DEPTH = 32 nested brackets and at most
          WHERE_MAX_TERMS = 256 boolean operators. The surfaces are mutate
          (MATCH ... WHERE ... SET / DELETE, inline MATCH (n:T WHERE ...)
          and relationship WHERE) and query gql-read (14.14, restored by
          #440, whose WHERE goes through parse_where_clause); query
          typed-walk --where (14.3) was one too until it was removed in 1.0
          (#376). (2) Depth is the
          deepest nesting of round, square and curly brackets inside the
          WHERE, counted from the WHERE keyword (an inline WHERE does not
          count the node pattern's own parenthesis); brackets inside a quoted string or a
          backtick-quoted name do not count. (3) Terms are the bare words
          AND, OR, NOT and XOR, any case, outside quotes, not part of a
          longer name and not a property or label name (n.or, :Or). (4)
          Over either bound the whole statement is refused before any
          parse that recurses (before GraphGlot on mutate) with @ERR:
          where_too_complex|WHERE nesting depth <d> > 32 or @ERR:
          where_too_complex|WHERE has <t> AND/OR/NOT/XOR > 256; exit 1,
          nothing written, nothing read. At the bounds the WHERE is parsed
          and evaluated as before. (5) The bound is fixed, not an
          environment setting; it holds whatever the record count or the
          other caps. (6) Out of scope: nesting outside a WHERE (a property
          map or list literal) keeps its present behaviour. (7) The
          GraphGlot accept parse never sees a WHERE body (owner decision,
          15 Dec 2026): it gets the statement with each WHERE body replaced
          by true, because GraphGlot 0.14.3 backtracks without memo (each
          bracket level about 2.5 times slower, 8 s at 7 levels; about 8 ms
          per AND / OR term). The WHERE is honoured or refused by MemNet's
          own WHERE parser (MN-REQ-03.4); the product gate still sees every
          clause after the WHERE (RETURN, WITH, UNWIND, CALL). (8) The size
          scan skips a // comment (to the end of the line) and a slash-star
          block comment the way it skips a quoted string (issue #353): a quote,
          bracket or AND / OR word inside a comment neither moves a WHERE
          span nor counts. This does not accept comments: MemNet's own
          WHERE parser still refuses a comment inside a WHERE
          unsupported_predicate.
          Evidence: tests/test_where_size_bound.py.
          Verify: MN-VER-14-S15.
        */
        attribute requirementId : String = "MN-REQ-14.15";
      }
    }

    // ----- One-hop PROXY nodes (implemented) -----

    requirement def MN_REQ_15_ProxyNodes {
      doc /*
        Status: implemented (owner approval t51s1; additive for houses that
        never defined a user PROXY tag). A PROXY node points from this
        session at one node in a session, which may be another session.
        Shape: PROXY is a fixed node tag (merged like EDG, never
        user-defined: a map or 0.20.8 snapshot with SCHEMA PROXY is refused
        user_proxy_tag, nothing loaded or remapped; not a reserved tag, so
        it is written)
        with fields id, target_session, target, target_backend. id is the
        optional nickname. target_session and target are opaque ids: they
        SHALL be non-empty and match ID_PATTERN, are never rewritten and
        never need an mn_ prefix. target_backend is optional, a label only
        (the gateway backend id when known); nothing routes by it.
        Write: every write path (mutate GQL, including SET / MERGE merges,
        leftover add, snapshot load and restore)
        refuses proxy_shape and writes nothing when target_session or
        target is blank. A write does not require the target to exist and
        does not look it up. A PROXY is a normal node for edges inside its
        own session; it cannot be an edge.
        Existing reads (pin_map, walk and the others) stay
        inside one session and show a PROXY as a plain node with its target
        fields; they do not auto-follow.
        Follow: one new read verb, CLI query follow (MCP follow_proxy),
        follows one hop only. ok returns the target node; a target that is
        itself a PROXY is returned and not followed again. dangling
        (reason target_missing) when the target session is in this process
        and the node is not; not_reachable (target not reachable from here,
        with an @FOLLOW pointer line) when the target session is not in this
        process, which is never read as a confirmed delete. Not a PROXY:
        not_proxy. ACL: pin_map on the source session and on the target
        session (same --caller / MEMNET_CALLER); a denial is the existing
        acl_* error and does not say whether the target exists.
        Gateway: on not_reachable the product gateway looks up the target
        session in its owners map only. Same product: one second hop,
        query follow --resolved-id to the owning backend. No owners row or
        another product: the same not_reachable reply (no
        forbidden_session leak). The stored target_backend is never a route.
        Housekeep: housekeep dangling lists dangling PROXY rows with a
        reason (target_missing or not_reachable) after the dangling edges;
        housekeep stats adds dangling_proxies; the dangling count and prune
        dangling stay edges-only. PROXY is in ORPHAN_EXEMPT_TAGS, so the
        orphans count in housekeep stats does not count an edgeless PROXY
        (prune orphans and prune stale removed in 1.0, #375; prune dangling
        does not delete a PROXY either). The dangling-proxy scan uses the
        same pin_map ACL as follow: an ACL-protected target is not_reachable
        and does not say whether the node exists. Housekeep does not touch
        another session to inspect it, and follow checks the target ACL
        before it renews that session's TTL.
        Upgrade safety: snapshot format stays 2. A snapshot carries no PROXY
        SCHEMA line, so a session with no PROXY row saves byte-identical to
        0.20.8; a session with PROXY rows survives save / load and admin
        checkpoint / restore. A 0.20.8 user tag named PROXY (2-field or
        4-field) is refused user_proxy_tag on session load and upgrade
        restore; the file is left intact and a failed restore leaves no
        half-live session. An older build refuses a PROXY write or a PROXY
        row unknown_tag and writes nothing corrupt; that whole session is
        then unavailable on 0.20.8 until it is opened on this build again.
        Out of scope: multi-hop follow, auto-follow in pin_map / walk,
        follow-result caching, session roots, a general cross-session join.
        An opt-in, bounded pin_map walk across sessions is MN-REQ-15.1.
        Evidence: tests/test_proxy_nodes.py, tests/test_proxy_mcp.py,
        tests/test_product_gateway.py, tests/test_mixed_version_clients.py.
        Verify: MN-VER-15-S01 to MN-VER-15-S04. Behaviour: WriteProxy,
        FollowProxy. Parts: ProxyNode, FollowProxy.
      */
      attribute requirementId : String = "MN-REQ-15";

      requirement def MN_REQ_15_1_CrossSessionWalk {
        doc /*
          Status: implemented (#442; owner priority 2026-12-21: MemNet,
          through the gateway, is the graph engine for Datumleaf's part
          graph, which may be sharded across sessions). Opt-in: pin_map
          --cross-hops N (MCP cross_hops), N from 0 to CROSS_HOPS_MAX (3),
          else limit_out_of_range. Without it the reply SHALL be unchanged.
          After the usual read, pin_map SHALL follow the cross-session links
          among the neighbourhood's nodes, breadth first, up to N session
          hops. A link is a PROXY node (target in target_session, resolved
          as query follow resolves it) or a catalog locator (a node with a
          session field and a qname or requirementId field, #168; the target
          is the one node of that session with the same value). A session
          field alone names a whole session and SHALL NOT be followed
          (reason no_target): the strata read for it stays a pin_map on that
          session. Each followed link adds a section "## CrossSession hop=H
          kind=K session=S target=T" with the target node's neighbourhood
          (same depth, relations, dir; no LAW rows; view only on the first
          read). Every link not followed SHALL be listed "@FRONTIER:
          kind|session|target|reason", reason hop_bound, no_target,
          not_reachable, dangling, cue_conflict, fanout (CROSS_FOLLOW_MAX =
          16 links followed per read), rows or bytes (CROSS_MAX_BYTES = 256
          KiB of sections), so the caller knows the result is incomplete.
          The reply SHALL end "@STAT: cross_session|followed=N|frontier=M|
          hops=H|rows=R" and the whole reply SHALL stay within max_rows
          (LAW rows not counted). not_reachable covers a session not in
          this process, one the caller may not read (pin_map ACL, checked
          before any touch, as follow does) and, through the gateway, one
          this product does not own: it never confirms that a session or
          node exists or is gone. A serve reached directly follows into
          sessions of its own process. Through the product gateway, the
          source serve SHALL be asked with --cross-hops 0 and the gateway
          SHALL make every hop itself, as a hop read (query pin-map
          --cross-seed KIND=VALUE --cross-hops 0) on the backend its owners
          map names for the target session, for the same product only, with
          the same --caller; target_backend never routes. Not paged
          (bad_cursor) and not with path mode (cross_session_mode). One
          session lock at a time. As-is: memnet.cross_session (links_of,
          read_seed, local_reader, walk), PinMapComposer.walk_rows, cli.py
          query pin-map, memnet_mcp.server pin_map(cross_hops),
          memnet_mcp.product_gateway _cross_pin_map / _cross_hop.
          Evidence: tests/test_cross_session_walk.py; verify MN-VER-15-S05.
        */
        attribute requirementId : String = "MN-REQ-15.1";
      }
    }

    requirement def MN_REQ_16_LawTagRemoved {
      doc /*
        Group: the built-in LAW tag (Layer-era rule rows
        id|name|cycle|mechanism|constraint) is removed (owner 2026-12-22,
        "drop LAW"). LAW rows are rules, not graph memory, and no product
        reads them. Breaking change.
      */
      attribute requirementId : String = "MN-REQ-16";

      requirement def MN_REQ_16_1_NoBuiltInLawTag {
        doc /*
          The engine SHALL NOT define LAW as a built-in tag, SHALL NOT seed
          LAW rows on MCP session_open, and SHALL have no LAW cap
          (MEMNET_MAX_LAW).
        */
        attribute requirementId : String = "MN-REQ-16.1";
      }

      requirement def MN_REQ_16_2_OldLawRowsDroppedOnLoad {
        doc /*
          Loading an old snapshot or map that holds LAW rows (SCHEMA LAW,
          @LAW: lines, or CREATE (:LAW ...)) SHALL succeed: the LAW rows and
          their SCHEMA LAW line are dropped, and the edges that touch a
          dropped LAW row are dropped with them.
        */
        attribute requirementId : String = "MN-REQ-16.2";
      }

      requirement def MN_REQ_16_3_OneCountedDropNotice {
        doc /*
          When a load drops LAW rows, the engine SHALL report it once per
          load as one counted notice (for example @WRN law_dropped|<n> or a
          stat), never one notice per row.
        */
        attribute requirementId : String = "MN-REQ-16.3";
      }

      requirement def MN_REQ_16_4_NewLawWriteRefused {
        doc /*
          A new write of a LAW row (mutate CREATE or MERGE of (:LAW ...),
          a leftover @LAW: add, or a SCHEMA LAW declaration) SHALL be
          refused with the named error law_removed, and SHALL write
          nothing.
        */
        attribute requirementId : String = "MN-REQ-16.4";
      }

      requirement def MN_REQ_16_5_NoLawSpecialCase {
        doc /*
          pin_map, walk, outline, the row caps, the row counts and
          housekeeping SHALL NOT special-case LAW rows: every stored row
          counts toward the row cap and the counts.
        */
        attribute requirementId : String = "MN-REQ-16.5";
      }
    }

    // ----- User lessons (platform step SM-R-6) -----

    requirement def MN_REQ_17_UserLessonsInOwnGraph {
      doc /*
        Group: MemNet's requirements derived from the SysteMirage
        platform step SM-R-6 (inkmirage-platform@426cfa56 SM-R-6): let the user keep what each
        pass validated and taught them in their own graph, so every
        step of the next pass starts from it and the system grows.
        Development is a loop of passes, not a one-way flow. Covers
        both deployments: the local MemNet on the user's PC, and the
        online MemNet used by the other products. Existing requirements
        that already state the mechanisms are reused and traced by
        dependency (platformTrace_*), not restated. Status: specified.

        The online MemNet has no fences between accounts. Separating one
        user's graph from another user's graph on the online MemNet is the job
        of the calling SysteMirage product, not of MemNet. MemNet does not
        promise per-account isolation online. The local MemNet on the user's
        PC belongs to that user, who reaches it directly.

        Lessons move between the local graph and the online graph in both
        directions through systemiragian and the SysteMirage products, never
        as direct access to the online MemNet. The three retired direct paths
        (ops-portal tip key, plain MCP through the gateway, SysMLEdge's direct
        serve link) were retired on 2026-12-30: the online MemNet has no
        fences between accounts; users reach it only through a SysteMirage
        product.
      */
      attribute requirementId : String = "MN-REQ-17";

      requirement def MN_REQ_17_1_KeepPassLessonsInOwnGraph {
        doc /*
          MemNet shall let the user keep what a pass of their project
          validated and taught them in their own graph.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6.
          Pass: facts written to the user's named session during a pass,
          including what that pass validated, are returned unchanged by a
          later read of that same session in the same process, after the
          pass has ended.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-01.1, MN-REQ-02.2, MN-REQ-10.1. Status: specified.

        The user's graph is delivered to them only through systemiragian,
        using the local MemNet on their PC, or through the online SysteMirage
        products, never straight from the online MemNet.
        */
        attribute requirementId : String = "MN-REQ-17.1";
      }

      requirement def MN_REQ_17_2_NextPassStartsFromKeptGraph {
        doc /*
          MemNet shall let the user start every step of the next pass
          from what earlier passes kept in their own graph.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6.
          Pass: at each step of the next pass, a bounded recall of the
          user's graph by a cue from an earlier pass returns the facts
          that earlier pass kept, within the pin_map caps.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-04.1, MN-REQ-04.6, MN-REQ-13.1, MN-REQ-15,
          MN-REQ-15.1. Status: specified.
        */
        attribute requirementId : String = "MN-REQ-17.2";
      }

      requirement def MN_REQ_17_3_GraphGrowsAcrossPasses {
        doc /*
          MemNet shall let the user add what each new pass validated and
          taught them to their own graph, so that the graph grows across
          passes.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6 ("the system grows").
          Pass: after a later pass writes new facts to the user's graph,
          a read returns both the facts kept by earlier passes and the
          new facts, unless the user changed or deleted an earlier fact;
          within the session caps.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-03.1, MN-REQ-03.3, MN-REQ-03.5. Status: specified.
        */
        attribute requirementId : String = "MN-REQ-17.3";
      }

      requirement def MN_REQ_17_4_KeptGraphSurvivesRestart {
        doc /*
          MemNet shall let the user find what earlier passes validated and
          taught them in their own graph still there for the next pass after
          the MemNet process restarts.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6. Durable
          save is on by default (owner decision 2026-12-30); it can be turned
          off explicitly with MEMNET_PERSIST=off. Pass: with no persistence
          setting, a fact written before a restart is returned by a read of
          the same session after the restart. Loss on restart is allowed only
          when durable save was explicitly turned off. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-01.4,
          MN-REQ-01.5, MN-REQ-06.17, MN-REQ-06.20. Status: specified, not
          implemented: the current code still defaults to off.
        */
        attribute requirementId : String = "MN-REQ-17.4";
      }

      requirement def MN_REQ_17_5_RecallExpiredGraphForNextPass {
        doc /*
          MemNet shall let the user recall their own graph after its session
          expires, so every step of the next pass can start from what earlier
          passes validated and taught them.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6. Expire-save
          is on by default (owner decision 2026-12-30); it can be turned off
          explicitly with MEMNET_SAVE_ON_EXPIRE. Pass: with no expire-save
          setting, a fact written before the session expired is returned by a
          read after the session is recalled from the expired-session store.
          Loss at expiry is allowed only when expire-save was explicitly
          turned off. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-01.3, MN-REQ-01.5, MN-REQ-06.27. Status:
          specified, not implemented: the current code still defaults to off.
        */
        attribute requirementId : String = "MN-REQ-17.5";
      }

      requirement def MN_REQ_17_6_OwnGraphApartFromOtherProducts {
        doc /*
          MemNet shall let the user keep what each pass validated and taught
          them on the online MemNet in sessions that the product gateway
          reserves for the product that opened them.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6 ("their own
          graph"). Pass: through the product gateway, a call with one
          product's credential cannot list, read or change another product's
          session (gateway_forbidden_session), the session list omits it, and
          a new session is placed only on a backend configured for that
          product. This separates products, not users: every caller holding
          the same product's credential reaches that product's sessions.
          Separating one user's graph from another user's graph on the online
          MemNet is the job of the calling SysteMirage product. MemNet does
          not promise per-account isolation online. Applies to calls through
          the product gateway; the backend serve itself does not check a
          product key. Deployment: online MemNet. Reuses MN-REQ-06.12. Status:
          specified.
        */
        attribute requirementId : String = "MN-REQ-17.6";
      }

      requirement def MN_REQ_17_7_OwnGraphKeptFromUngrantedCallers {
        doc /*
          MemNet shall let the user reach their own graph on the online MemNet
          through the calling SysteMirage product, which keeps that graph
          apart from every other user's graph.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6 ("their own
          graph"). The online MemNet has no fences between accounts. The
          calling SysteMirage product SHALL keep each user's graph apart from
          every other user's graph; MemNet does not. Pass: with two different
          users of one product, each using a separate session chosen by that
          product, each user's request through the product reads and writes
          only that user's graph. MemNet's optional session access control
          checks the caller name that the calling client supplies and is off
          by default; it is not per-account isolation. Deployment: online
          MemNet. Reuses MN-REQ-06.12. Status: specified.
        */
        attribute requirementId : String = "MN-REQ-17.7";
      }

      requirement def MN_REQ_17_8_SameKeepAndStartOnBothDeployments {
        doc /*
          MemNet shall let the user keep what a pass validated and taught
          them, and start every step of the next pass from it, in the
          same way on the local MemNet on their PC and on the online
          MemNet.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6.
          Pass: the same write of what a pass validated and taught, and
          the same later recall by session, run once against a local
          MemNet and once against the online MemNet, both return the
          same kept facts.
          Deployments: both. Status: specified.
        */
        attribute requirementId : String = "MN-REQ-17.8";
      }

      requirement def MN_REQ_17_9_OnlineAccessThroughProductGateway {
        doc /*
          MemNet shall let the user reach their graph on the online MemNet
          only through a SysteMirage product using the product gateway with a
          valid product credential, and shall refuse every other online
          caller.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6. The online
          MemNet must not be accessed directly by users or agents: the online
          MemNet has no fences between accounts; users reach it only through a
          SysteMirage product. Pass: a gateway request with a valid, unrevoked
          credential of a SysteMirage product is forwarded within that
          product's scope; a gateway request with a missing, unknown or
          revoked credential, a retired ops-portal tip key or a retired
          plain-MCP token is refused (gateway_auth, HTTP 401) and is not
          forwarded; no product, SysMLEdge included, and no user or agent has
          a direct network path to a backend serve of the online deployment.
          The three retired paths (2026-12-30) are MN-REQ-06.8, the plain-MCP
          part of MN-REQ-06.22, and SysMLEdge's direct serve link in the
          2026-12-28 usage view. The backend TCP serve itself does not check a
          product key, so keeping it private is a deployment condition.
          Deployment: online MemNet. Reuses MN-REQ-06.12, MN-REQ-06.22.
          Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-17.9";
      }

      requirement def MN_REQ_17_10_LocalGraphDirectAccess {
        doc /*
          MemNet shall let the user reach their own graph on the local MemNet
          on their PC directly, without a product gateway or a product
          credential.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6. Pass: on
          the user's PC, with no product gateway configured, the user writes a
          fact to a local session and reads it back directly; the write and
          the read succeed without a product credential. Deployment: local
          MemNet on the user's PC. Reuses MN-REQ-06.1. Status: specified.
        */
        attribute requirementId : String = "MN-REQ-17.10";
      }

      requirement def MN_REQ_17_11_GraphDeliveryToUser {
        doc /*
          MemNet shall let the user receive their graph only through
          systemiragian on the local MemNet or through a SysteMirage product
          on the online MemNet, never directly from the online MemNet.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6. Pass: the
          user receives their graph through systemiragian from the local
          MemNet on their PC, and through a SysteMirage product from the
          online MemNet; a user's or agent's direct read from the online
          MemNet is refused or has no reachable path and returns no graph
          content. The product gateway refuses a caller without a valid
          gateway credential; keeping the backend serve private, and
          restricting which gateway credentials are configured, are deployment
          conditions (MN-REQ-17.9). Deployments: local MemNet on the user's PC
          and online MemNet. Reuses MN-REQ-06.1, MN-REQ-06.12. Status:
          specified.
          Never delivered through the ops-portal tip key, plain MCP through
          the gateway, or a direct serve link; all three were retired on
          2026-12-30.
        */
        attribute requirementId : String = "MN-REQ-17.11";
      }

      requirement def MN_REQ_17_12_MoveLessonsBetweenLocalAndOnline {
        doc /*
          MemNet shall let the user move lessons between their local graph and
          their online graph through systemiragian and the SysteMirage
          products.

          Reason. Derived from inkmirage-platform@426cfa56 SM-R-6. Owner
          decision 2026-12-30. Pass: a lesson from the local graph, sent by
          systemiragian to an online SysteMirage product, is read back from
          the user's online graph through that product; a lesson from the
          online graph, read through a SysteMirage product and carried to
          systemiragian, is read back from the user's local graph; the
          transferred lessons keep their values. A transfer that tries to
          reach the online MemNet directly is refused or has no reachable path
          and transfers nothing. Deployments: local MemNet on the user's PC
          and online MemNet. Reuses MN-REQ-01.4, MN-REQ-02.3, MN-REQ-06.12.
          Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-17.12";
      }
    }

    requirement def MN_REQ_18_PerformWell {
      doc /*
        Group: MemNet's requirements derived from the SysteMirage
        platform requirement
        inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
        performWell: "The platform shall give the user good performance, from
        a
        good model with appropriate algorithms, realised in good code:
        changes that match the model, pass their checks and stay simple
        to read." Deployments: local MemNet on the
        user's PC and online MemNet.

        MemNet's part is twofold. It gives good performance on the graph
        that the user's agents read and write. The good-code clause
        concerns MemNet's own codebase, not the data MemNet stores:
        traversal and search stay bounded in cost by their limits,
        MemNet's code changes match the saved MemNet model, and they
        pass their checks and stay simple to read. MemNet keeps generic
        nodes and edges and embeds no domain-product tool (MN-REQ-07.3),
        so no requirement here checks the user's code.

        Existing requirements that already state the mechanisms are
        reused and traced by dependency (platformTrace_*), not restated.
        Every target number is TBD. Status: specified.
      */
      attribute requirementId : String = "MN-REQ-18";

      requirement def MN_REQ_18_1_BoundedReadLatency {
        doc /*
          MemNet shall let the user receive the reply to a bounded read
          within TBD ms at the 95th percentile on a session of TBD
          records.

          Reason. Derived from
          inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
          performWell. A read is timed from request to complete reply: at
          the binding on the local MemNet, at the product gateway on the
          online MemNet. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-04.1, MN-REQ-04.6, MN-REQ-04.15,
          MN-REQ-14.4. Status: specified; target not set and not
          measured.
        */
        attribute requirementId : String = "MN-REQ-18.1";
      }

      requirement def MN_REQ_18_2_WriteLatency {
        doc /*
          MemNet shall let the user receive the reply to a write batch
          of TBD records within TBD ms at the 95th percentile.

          Reason. Derived from
          inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
          performWell. Timed as the bounded read is. The reply means the
          batch is applied to the live graph. Deployments: local MemNet
          on the user's PC and online MemNet. Reuses MN-REQ-14.12,
          MN-REQ-06.20. Status: specified; target not set and not
          measured.
        */
        attribute requirementId : String = "MN-REQ-18.2";
      }

      requirement def MN_REQ_18_3_ThroughputUnderLoad {
        doc /*
          MemNet shall let the user's agents complete at least TBD
          bounded reads per second on one serve with TBD sessions in use
          at once.

          Reason. Derived from
          inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
          performWell. Several agents work on the user's project at the
          same time, so one slow queue delays every pass. Deployments:
          local MemNet on the user's PC and online MemNet. Reuses
          MN-REQ-06.13, MN-REQ-06.23, MN-REQ-06.24. Status: specified;
          target not set and not measured.
        */
        attribute requirementId : String = "MN-REQ-18.3";
      }

      requirement def MN_REQ_18_4_KeptGraphLoadTime {
        doc /*
          MemNet shall let the user read a kept graph of TBD records
          within TBD s of asking for it to be loaded.

          Reason. Derived from
          inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
          performWell. The next pass starts from the kept graph, so load
          time is waiting time for the user. MN-REQ-14.4 bounds how load
          time grows, not how long it takes. Deployments: local MemNet
          on the user's PC and online MemNet. Reuses MN-REQ-01.5,
          MN-REQ-14.4. Status: specified; target not set and not
          measured.
        */
        attribute requirementId : String = "MN-REQ-18.4";
      }

      requirement def MN_REQ_18_5_BoundedCostReads {
        doc /*
          MemNet shall keep the cost of each traversal or search read
          bounded by its depth and row limits, not by the total size of
          the session, so that adding TBD records outside the read's
          reach raises its time by at most TBD percent.

          Reason. Derived from
          inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
          performWell. Appropriate algorithms keep a read fast as the
          session grows. A search has no depth, so its row limit bounds
          it. Gap: a pin_map cue without a kind, or on a locator key
          with no declared index, still scans (MN-REQ-04.15), and the
          bounded tabular read is bounded by a candidate-read budget
          (MN-REQ-14.14). The other traversal and search reads have not
          been checked. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-04.3, MN-REQ-04.15, MN-REQ-05.2,
          MN-REQ-14.4, MN-REQ-14.14. Status: specified; not implemented
          as a whole.
        */
        attribute requirementId : String = "MN-REQ-18.5";
      }

      requirement def MN_REQ_18_6_ChangesMatchModel {
        doc /*
          Every change to MemNet's own code shall match the saved MemNet
          model at the model revision the change names, as the stamp
          verify check shows with no mismatch.

          Reason. Derived from
          inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
          performWell. Code that drifts from the model makes the model
          useless for the next change. The allocate map of MN-REQ-06.7
          records where each modelled part lives. Concerns MemNet's own
          codebase, not the data MemNet stores. Reuses MN-REQ-06.7.
          Status: specified; not implemented as a whole.
        */
        attribute requirementId : String = "MN-REQ-18.6";
      }

      requirement def MN_REQ_18_7_CheckedSimpleChanges {
        doc /*
          Every change to MemNet's own code shall pass all the
          repository's required checks before review is asked, serve one
          stated purpose, and leave each function it touches at most TBD
          lines long with a cyclomatic complexity of at most TBD.

          Reason. Derived from
          inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8
          performWell. A checked, single-purpose and short change can be
          read and reviewed with little effort. No existing requirement
          states this rule. Concerns MemNet's own codebase, not the data
          MemNet stores. Status: specified; not implemented as a whole.
        */
        attribute requirementId : String = "MN-REQ-18.7";
      }
    }

    requirement def MN_REQ_19_TokenEfficientContext {
      doc /*
        Group: MemNet's requirements derived from the SysteMirage
        platform requirement inkmirage-platform@d909f319 SM-R-9
        (tokenEfficient): "The platform shall let agents work on the
        user's project with few AI tokens, by taking the context they
        need from the knowledge graph instead of reading whole files or
        histories." For MemNet this means graph queries that return just
        the context needed. Deployments: local MemNet on the user's PC
        and online MemNet.

        Existing requirements that already state the mechanisms are
        reused and traced by dependency (platformTrace_*), not restated.
        Every token or size target is TBD. Status: specified.
      */
      attribute requirementId : String = "MN-REQ-19";

      requirement def MN_REQ_19_1_NeededSubgraphOnly {
        doc /*
          MemNet shall let agents take the context for a task as a
          subgraph bounded by depth and row count around a cue, without
          reading the rest of the session.

          Reason. Derived from inkmirage-platform@d909f319 SM-R-9.
          Reading the whole session spends tokens on facts the task does
          not need. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-04.1, MN-REQ-04.3, MN-REQ-04.13,
          MN-REQ-04.14, MN-REQ-05.2, MN-REQ-14.14. Status: specified;
          the reused mechanisms carry their own status.
        */
        attribute requirementId : String = "MN-REQ-19.1";
      }

      requirement def MN_REQ_19_2_ContinueCutRead {
        doc /*
          MemNet shall let agents fetch the rows left out of a
          row-capped cue list, neighbourhood or bounded tabular read in
          later pages that do not repeat rows already received.

          Reason. Derived from inkmirage-platform@d909f319 SM-R-9.
          Without paging an agent raises the cap and pays again for rows
          it already has. Path and cross-session reads are not paged and
          are outside this requirement. Deployments: local MemNet on the
          user's PC and online MemNet. Reuses MN-REQ-14.13. Status:
          specified; the reused mechanism carries its own status.
        */
        attribute requirementId : String = "MN-REQ-19.2";
      }

      requirement def MN_REQ_19_3_ReplySizeBudget {
        doc /*
          MemNet shall let agents set a size limit on a read reply that
          the reply does not exceed.

          Reason. Derived from inkmirage-platform@d909f319 SM-R-9. A row
          cap does not bound tokens, because one row can hold a long
          value. The unit of the limit (bytes, characters or estimated
          tokens) and its default (at most TBD) are not decided. Gap:
          today the row, depth and fan-out caps bound a reply, and the
          bounded tabular read (MN-REQ-14.14) and cross-session sections
          (MN-REQ-15.1) also have fixed byte caps; a pin_map
          neighbourhood has no byte cap and no caller can set a size
          limit. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-04.3, MN-REQ-10.2, MN-REQ-14.14,
          MN-REQ-15.1. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-19.3";
      }

      requirement def MN_REQ_19_4_ReplySizeReported {
        doc /*
          MemNet shall let agents see the size of each read reply in the
          reply itself.

          Reason. Derived from inkmirage-platform@d909f319 SM-R-9. An
          agent can budget its tokens only from a size it is told. The
          unit is the unit of the size limit of MN-REQ-19.3.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-10.2. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-19.4";
      }

      requirement def MN_REQ_19_5_ContextByElementOrDecision {
        doc /*
          MemNet shall let agents retrieve the context of a named
          element or recorded decision from the graph alone, given only
          the session and its name or locator.

          Reason. Derived from inkmirage-platform@d909f319 SM-R-9. An
          agent starting a task should not have to read files or chat
          history to learn what an element is or why a decision was
          made. A decision is a node the writer recorded with its links.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-04.6, MN-REQ-04.8, MN-REQ-04.15, MN-REQ-15.1,
          MN-REQ-10.1. Status: specified; the reused mechanisms carry
          their own status.
        */
        attribute requirementId : String = "MN-REQ-19.5";
      }

      requirement def MN_REQ_19_6_CompactTextForm {
        doc /*
          MemNet shall let agents receive the reference subgraph in a
          text reply of at most TBD tokens.

          Reason. Derived from inkmirage-platform@d909f319 SM-R-9. The
          reply form itself costs tokens on every read. The reference
          subgraph and the tokenizer used to count are fixed with the
          target. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-08.2, MN-REQ-08.9, MN-REQ-08.10,
          MN-REQ-10.3. Status: specified; target not set and not
          measured.
        */
        attribute requirementId : String = "MN-REQ-19.6";
      }
    }

    requirement def MN_REQ_20_GraphRecordEngine {
      doc /*
        Group: MemNet's engine requirements derived from the SysMLEdge
        graph-as-record decision, 2026-12-31: a product desk keeps its
        whole model in the MemNet graph engine as the single record,
        including docs, staged op batches, claims, revisions and op
        history; SQLite holds only rebuildable helpers; SysML text is
        generated only on export; access stays through the product
        gateway with the product credential. The group covers durable
        acknowledgement, as-of-revision reads, a durable operation log,
        cursors that survive store changes, the row-cap plan (splitting
        a large desk across linked sessions as the primary path, with a
        modest raised cap), durable typed edges between sessions with
        their expiry, saving and as-of reads, and the restore drill and
        rollback readability of a rollout. Existing requirements that
        already state the mechanisms are reused and traced by dependency
        (graphRecordTrace_*), not restated. The raised row ceiling of
        MN-REQ-20.6 is 10000 rows. Status: specified.
      */
      attribute requirementId : String = "MN-REQ-20";

      requirement def MN_REQ_20_1_DurableWriteAcknowledgement {
        doc /*
          MemNet shall let the user receive the reply to every write
          only after that write is stored durably, by default, in every
          session.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31.  Durable acknowledgement is the default for every
          write; it does not depend on a per-call flag or a per-session
          choice. This includes creating, changing and deleting nodes
          and edges, and edges between sessions. A refused write or a
          dry run changes nothing and needs no acknowledgement. If the
          engine cannot make the write durable, it reports an error and
          does not acknowledge success. Today a reply means the write is
          applied in RAM, unless the call asks for a durable
          acknowledgement (mutate --durable), which needs live persist
          on. Merged here: the former per-session choice of MN-REQ-20.2.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-06.20, MN-REQ-17.4. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-20.1";
      }

      requirement def MN_REQ_20_2_PerSessionDurability {
        doc /*
          RETIRED (owner decision 2026-12-31): merged into MN-REQ-20.1.
          The former per-session choice of durable acknowledgement no
          longer applies: every write is acknowledged only once it is
          durable, by default. This element states no further
          requirement.
        */
        attribute requirementId : String = "MN-REQ-20.2";
      }

      requirement def MN_REQ_20_3_AsOfRevisionRead {
        doc /*
          MemNet shall let a product read a session's graph as it stood
          at a named revision kept by the MemNet engine.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31.  The MemNet engine itself assigns and keeps each
          session's revisions and serves the as-of-revision read from
          its own operation log (MN-REQ-20.4); the product does not keep
          or replay its own copy of the operations to answer this read.
          Each revision has a per-session sequence number and names one
          committed mutation. History, undo and export at a past
          revision use this read. Today the engine keeps no revision
          history and capture_view freezes only the current state.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-01.11. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.3";
      }

      requirement def MN_REQ_20_4_DurableOperationLog {
        doc /*
          MemNet shall let a product use the durable, append-only log of
          every committed mutation of a session that the MemNet engine
          keeps and replays.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31.  The MemNet engine, not SysMLEdge, keeps the
          revisions and the operation log. Each committed mutation adds
          one entry with its revision, and the engine rebuilds a session
          or a past revision from a base snapshot and that log. Refused
          mutations add no entry. Incremental persist stage 2 (an
          append-only delta log) describes this log as a future engine
          change. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-06.20, MN-REQ-01.4. Status: specified,
          not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.4";
      }

      requirement def MN_REQ_20_5_StablePagingCursor {
        doc /*
          MemNet shall let a product continue a paged read with a cursor
          issued earlier, after later writes, a restart and a restore,
          reading the revision at which the cursor was issued.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. A desk read that pages through many rows must not
          restart when another writer saves. Today a cursor carries the
          store change counter and is refused stale_cursor after any
          write, and the counter is not kept across a restart or
          restore. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-14.13, MN-REQ-19.2. Status: specified,
          not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.5";
      }

      requirement def MN_REQ_20_6_CanonicalDeskCapacity {
        doc /*
          MemNet shall let a product hold one canonical desk session
          with up to 10000 records, twice the default session row cap of
          5000, as a modest raised ceiling for a desk that is about to
          be split.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31.  Splitting a large desk into linked sessions
          (MN-REQ-20.7) is the primary path; this raised ceiling only
          absorbs temporary growth so that a session can stay whole
          during a split. 10000 is twice MEMNET_MAX_ROWS (5000) and a
          fifth of the 50000 given as an example for
          MEMNET_MAX_ROWS_RAISED (MN-REQ-14.5), which today is off (0)
          unless the operator sets it. The SysMLEdge deploy group alone
          holds 1865 rows, so two such groups with their docs and staged
          batches can pass 5000, while 10000 holds five such groups.
          MEMNET_MAX_SESSION_BYTES defaults to 163840000 bytes, sized as
          5000 rows at the 32768-byte value cap. That gives an average
          budget of 32768 bytes per row at 5000 rows and 16384 bytes per
          row at 10000 rows; at 20000 rows it would fall to 8192. The
          SysMLEdge ship text is 960202 bytes, and its deploy file is
          126107 bytes, about 68 bytes of source text per row for 1865
          rows; the encoded size of actual desk rows has not been
          measured. The default byte budget therefore stays, and a
          raised session holds half of MEMNET_PERSIST_FULL_MAX_ROWS
          (20000 in persist.py). Today each durable write saves a full
          snapshot, taking about 60 ms at 3500 rows and about 0.6 s at
          35000 rows, which also argues for keeping sessions small. The
          raised ceiling applies to opted-in canonical desk sessions;
          MEMNET_MAX_ROWS stays 5000. Deployments: local MemNet on the
          user's PC and online MemNet. Reuses MN-REQ-14.5, MN-REQ-05.1,
          MN-REQ-14.10. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.6";
      }

      requirement def MN_REQ_20_7_DeskSplitAcrossSessions {
        doc /*
          MemNet shall let a product keep a large desk as several linked
          sessions and read those sessions together as one desk, as the
          primary way to hold a desk that outgrows one session.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31.  Before a session reaches the row cap, the product
          splits the desk into linked sessions; the modest raised
          ceiling of MN-REQ-20.6 is only for temporary growth. Nodes and
          edges keep their identity across the split, the links between
          the sessions are durable typed edges (MN-REQ-20.8), and a read
          that stops at a hop or row bound marks what it did not follow.
          The MemNet engine keeps the revisions and the operation log of
          each session (MN-REQ-20.3, MN-REQ-20.4). Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-15.1,
          MN-REQ-15. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.7";
      }

      requirement def MN_REQ_20_8_DurableTypedCrossSessionEdges {
        doc /*
          MemNet shall let a product store a typed edge from a node in
          one session to a node in another session, and keep that edge
          through restart and restore.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. Cross-session edges are the main reason for the
          graph as the record: desks, libraries and platform models link
          to each other. Today a cross-session link is a PROXY node in
          the source session that points at a target session and node;
          its type, citation and state sit on the edge into the PROXY,
          and the target is checked for shape only. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-15,
          MN-REQ-02.3. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.8";
      }

      requirement def MN_REQ_20_9_CrossSessionEdgeTraversal {
        doc /*
          MemNet shall let a product traverse and query across typed
          edges between sessions, within the hop and row bounds of the
          read.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. A split desk or a linked model is read as one
          graph. Today the opt-in pin_map cross-session walk follows
          PROXY nodes and catalog locators for up to 3 hops; the bounded
          tabular read does not cross sessions. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-15.1,
          MN-REQ-15. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.9";
      }

      requirement def MN_REQ_20_10_CrossSessionFarEndChecks {
        doc /*
          MemNet shall let a product read an existing cross-session edge
          with a distinct flag when its far node has become retired or
          deleted, without revealing a far node the caller may not
          access.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31.  The existing edge is kept and flagged retired
          when the far node is retired, and flagged deleted when the far
          node is deleted; retired and deleted are two distinct states.
          A far session or node the caller may not access, or that
          belongs to another product, is reported not reachable without
          saying whether it exists or whether it is retired or deleted.
          New links to a missing or retired far node are refused
          (MN-REQ-20.12). Today follow reports ok, dangling or
          not_reachable, and a retired (recyclable) target is returned
          as ok. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-15, MN-REQ-15.1, MN-REQ-17.7,
          MN-REQ-17.9, MN-REQ-06.12. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.10";
      }

      requirement def MN_REQ_20_11_CrossSessionEdgeExpiry {
        doc /*
          MemNet shall let a product get a defined result for a cross-
          session edge when the session at either end expires, is
          expire-saved or is deleted.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. The defined results are: an edge whose target
          session has expired and can be recalled is reported not
          reachable and reads again once that session is recalled; an
          edge whose target session was closed or deleted is reported
          deleted; an edge stored in a session that expires is kept with
          that session's expire-save and returns with it on recall; an
          edge stored in a closed session goes with it. Today an
          expired, closed or deleted target session all read as
          not_reachable, and an edge is kept or dropped with the source
          session that stores it. Deployments: local MemNet on the
          user's PC and online MemNet. Reuses MN-REQ-01.3, MN-REQ-17.5,
          MN-REQ-06.27, MN-REQ-15. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.11";
      }

      requirement def MN_REQ_20_12_CrossSessionEdgeWriteCheck {
        doc /*
          MemNet shall let a product write a new cross-session edge only
          when both end nodes exist, the far node is not retired and the
          caller may write the session that stores the edge, applying
          the write whole or not at all.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31.  A new link to a far node that is missing or
          retired is refused and stores nothing. An existing link whose
          far node later becomes retired or deleted is kept and flagged
          as MN-REQ-20.10 states. Today a PROXY write checks the shape
          of the target session and node ids only, never that the target
          exists or is retired, and is all or nothing only within the
          source session. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-15, MN-REQ-17.9. Status:
          specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.12";
      }

      requirement def MN_REQ_20_13_CrossSessionEdgePersistence {
        doc /*
          MemNet shall let a product keep each cross-session edge in the
          durable snapshot of the session that stores it, so that
          checkpoint, live persist, expire-save and backup keep and
          restore it with that session.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. A cross-session edge is stored in its source
          session, the session that holds its outgoing end; the target
          session holds no record of it. Today a PROXY node is an
          ordinary row of its session and is saved and restored with it.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-01.4, MN-REQ-01.9, MN-REQ-06.15, MN-REQ-06.16,
          MN-REQ-06.17, MN-REQ-06.20. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-20.13";
      }

      requirement def MN_REQ_20_14_CrossSessionEdgesAsOfRevision {
        doc /*
          MemNet shall let a product read, at a named revision of a
          session, the cross-session edges that session held at that
          revision.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. Wanted behaviour: the edges returned are those
          stored at that revision of the source session, and each far
          end is reported as it stands at the revision the caller names
          for the target session, or, when none is named, as it stands
          now, marked with the state present, retired, deleted, expired
          or not reachable. Today there is no as-of read. Deployments:
          local MemNet on the user's PC and online MemNet. Reuses MN-
          REQ-15. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.14";
      }

      requirement def MN_REQ_20_15_RestoreDrillBeforeGoLive {
        doc /*
          MemNet shall let an operator restore a backup that holds
          product desk sessions, with their operation log and cross-
          session edges, and verify the restored copy before a release
          that changes stored data goes live.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. A desk kept only in the engine is lost if its
          backup cannot be restored. Today checkpoint-verify loads each
          restored snapshot into a throwaway store and checks counts and
          checksums. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-06.15, MN-REQ-06.17. Status:
          specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.15";
      }

      requirement def MN_REQ_20_16_RollbackReadability {
        doc /*
          MemNet shall let an operator return to the previous release
          with every session readable, or, when the new stored format
          cannot be read by that release, keep a backup in the previous
          format taken before the upgrade.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. A rollback after a failed rollout must not strand
          desk data. Today snapshot format 2 is read by format number,
          and an unsupported format is refused bad_snapshot.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-06.14, MN-REQ-06.16. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-20.16";
      }

      requirement def MN_REQ_20_17_SplitDeskAtomicCommit {
        doc /*
          MemNet shall let a product commit one change across all the
          linked sessions of a split desk as a single all-or-nothing
          write that yields one desk revision, readable as of that
          revision in every member session.

          Reason. Derived from SysMLEdge graph-as-record decision,
          2026-12-31. Scope: this applies only to the linked sessions
          that are members of one split desk (MN-REQ-20.7). Edges
          between separate desks do not need one atomic write or one
          shared revision. The MemNet engine records the desk revision
          in its operation log together with the changes of every member
          session, and the reply follows only once all of them are
          durable. If any member refuses its part, the engine changes no
          member and creates no desk revision. A read of any member as
          of a desk revision returns that member as it stood at that
          desk revision, including a member that the change did not
          modify. Constraint: all member sessions of one split desk
          SHALL be on the same backend. The product gateway SHALL place
          and recall every new, expired or restored member on that
          backend. If the members are on different backends, MemNet
          SHALL refuse the commit whole and write nothing. Today each
          mutate is all or nothing only within one session, the gateway
          may place unpinned sessions on different backends, and there
          is no commit protocol across backends. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-20.3,
          MN-REQ-20.4, MN-REQ-20.7, MN-REQ-20.12, and the all-or-nothing
          mutate of MN-REQ-03 (MutateGateMod; docs/cap-contract.md).
          Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-20.17";
      }
    }

    requirement def MN_REQ_21_GraphNativeDesks {
      doc /*
        Group: MemNet's engine requirements for graph-native desks,
        derived from inkmirage-platform@360b1e9d SM-R-10 to SM-R-17
        (owner rule of 2027-01-01, "All desks are graph native for ai
        agents"): every SysteMirage desk holds its record as a graph for
        AI agents in the MemNet graph engine. The group covers history
        that survives session close, expiry and reload, a permanent
        lifecycle, a semantic operation log readable as history, named
        revisions and compaction, retention, purge, redaction and
        per-account encryption, expected-revision writes, net changes
        since a revision, stable ids and unique keys, large values, a
        global revision and as-of reads on read list, a range index,
        signed events, named sessions with tenant and project access,
        scale at 35000 to 50000 rows and depth 32, incremental durable
        writes, and tombstones. Atomic commits across sessions and
        durable typed cross-session edges are reused from MN-REQ-20.7,
        MN-REQ-20.8 and MN-REQ-20.17, not restated. Each leaf names its
        release slice. Status: specified.

        Desk records and defaults: keeping history under a caller-supplied
        record id, permanent lifecycle, stable ids and unique keys are each
        opt-in for a session. A session that declares none of them keeps the
        previous session lifecycle and id behaviour. Every desk session declares
        all four: it attaches to a desk record, marks that record permanent,
        declares stable ids and declares its unique keys. Every logged write, in
        any session, carries the metadata of MN-REQ-21.3; the reason and the
        agent label are optional. Until MemNet 1.0.0, only an operator may
        delete a kept desk record; a product cannot delete it. Closing or
        expiring a session is not deleting its record.
      */
      attribute requirementId : String = "MN-REQ-21";

      requirement def MN_REQ_21_1_HistorySurvivesSessionEnd {
        doc /*
          MemNet shall let a product find every kept revision and operation log
          entry of a desk record under that record's one stable record id after
          the record's session has been closed, has expired or has been
          reloaded.

          The record id is a stable id supplied by the caller. It is distinct
          from every session id and outlives sessions. A session attaches to a
          desk record; a new session attached to the same record id continues
          that record's state, revisions and operation log, under the next
          revision number. The record id itself grants no access: only a caller
          allowed to use the record may attach to it or read it. Closing or
          expiring a session keeps the record. A restart does not reopen a
          closed session.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-16,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 the op
          log is keyed by session id; session close removes it, and
          expiry removes it unless an expire snapshot is kept, so a
          reload into a new session starts a new history at revision 0.
          Asked by Endleaf, Solidleaf and Atelier. Numeric targets are
          TBD unless stated. Deployments: local MemNet on the user's PC
          and online MemNet. Reuses MN-REQ-20.4, MN-REQ-20.3,
          MN-REQ-17.5, MN-REQ-01.3. Desk need 1. Release: NEW, proposed
          0.25.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.1";
      }

      requirement def MN_REQ_21_2_PermanentRecordLifecycle {
        doc /*
          MemNet shall let a product mark a desk record as permanent, so that
          its session, revisions and operation log are not removed by the
          session time-to-live.

          Permanence belongs to the desk record and applies to every session
          attached to it. Marking a record permanent also keeps its history;
          closing a permanent session keeps the record.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-16,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). Sessions expire
          after a time-to-live of at most 1440 minutes; a desk record
          kept only in the engine needs a lifecycle with no expiry.
          Asked by Endleaf, Solidleaf and Atelier. Numeric targets are
          TBD unless stated. Deployments: local MemNet on the user's PC
          and online MemNet. Reuses MN-REQ-01.3, MN-REQ-17.4. Desk need
          1. Release: NEW, proposed 0.25.0. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-21.2";
      }

      requirement def MN_REQ_21_3_SemanticOperationRecord {
        doc /*
          MemNet shall let a product have each committed write recorded in the
          operation log as a semantic operation batch that names the writer, the
          agent label, the reason, the operation kind and the ids of the nodes
          and edges it changed.

          Every logged write carries this metadata. The writer is the
          authenticated principal of the write, identified by its account or by
          the non-secret identifier of its key; the engine is the writer of its
          own reconciliation entries. The agent label and the reason are
          optional and may be empty. A caller cannot name a different writer,
          and no secret credential is recorded.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-16,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 an op
          log entry holds the revision, time, checksum and line-range
          replacements of snapshot lines, with no writer, reason,
          operation kind or node ids, and MCP mutate accepts an agent
          label that the log does not keep. Asked by Atelier, Endleaf
          and Copperleaf. Numeric targets are TBD unless stated.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-20.4. Desk need 2. Release: NEW, proposed
          0.25.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.3";
      }

      requirement def MN_REQ_21_4_ReadOperationHistory {
        doc /*
          MemNet shall let a product read the recorded operation batches of a
          desk record as history, in revision order, from a named revision.

          History is read by the record id and shows each batch's writer, which
          is the authenticated principal (account or key identifier), its
          optional agent label and reason, its operation kind and its changed
          ids, including batches written through earlier sessions attached to
          that record.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-16,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 no
          command or tool lists or reads the op log; only as-of
          snapshots can be read. Asked by Atelier, Endleaf and
          Copperleaf. Numeric targets are TBD unless stated.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-20.4, MN-REQ-19.1. Desk need 2. Release: NEW,
          proposed 0.25.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.4";
      }

      requirement def MN_REQ_21_5_NamedRevisionLabels {
        doc /*
          MemNet shall let a product give a revision of a desk record a
          name, such as a tag or an edition, and read the record as of
          that name.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-16,
          inkmirage-platform@360b1e9d SM-R-14,
          inkmirage-platform@360b1e9d SM-R-15,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0
          revisions are numbers only and no name can be pinned to one.
          Asked by Endleaf, Copperleaf, Datumleaf and Solidleaf. Numeric
          targets are TBD unless stated. Deployments: local MemNet on
          the user's PC and online MemNet. Reuses MN-REQ-20.3. Desk need
          3. Release: NEW, proposed 0.27.0. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-21.5";
      }

      requirement def MN_REQ_21_6_CompactionKeepsNamedRevisions {
        doc /*
          MemNet shall let an operator compact the operation log of a
          desk record while every revision that a name pins stays
          readable as of that revision.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-16,
          inkmirage-platform@360b1e9d SM-R-14,
          inkmirage-platform@360b1e9d SM-R-15,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 the op
          log is never compacted and only grows. Asked by Endleaf,
          Copperleaf, Datumleaf and Solidleaf. Numeric targets are TBD
          unless stated. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-20.4. Desk need 3. Release: NEW,
          proposed 0.27.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.6";
      }

      requirement def MN_REQ_21_7_HistoryRetentionAndPurge {
        doc /*
          MemNet shall let a product purge the history of a desk record
          older than a stated retention point, except revisions that a
          name pins, from the live store and from the operation log.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 deleted
          rows and old values stay readable by an as-of read for as long
          as the session's log lives. Removal of purged data from
          backups follows the backup retention of the deployment. Asked
          by Atelier. Numeric targets are TBD unless stated.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-20.3, MN-REQ-20.4. Desk need 4. Release: NEW,
          proposed 1.0.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.7";
      }

      requirement def MN_REQ_21_8_HistoryRedaction {
        doc /*
          MemNet shall let a product redact a named value from every
          kept revision and operation log entry of a desk record, so
          that no later read, including an as-of read, returns it.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 there
          is no way to remove one value from past revisions. Asked by
          Atelier. Numeric targets are TBD unless stated. Deployments:
          local MemNet on the user's PC and online MemNet. Reuses
          MN-REQ-20.3, MN-REQ-20.4. Desk need 4. Release: NEW, proposed
          1.0.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.8";
      }

      requirement def MN_REQ_21_9_PerAccountEncryptionAtRest {
        doc /*
          MemNet shall let a product have each account's stored graph,
          snapshots and operation log encrypted at rest under that
          account's own key.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 base
          snapshots and op logs are written as plain text. The product
          supplies or names the account key, consistent with
          MN-REQ-17.7. Asked by Atelier. Numeric targets are TBD unless
          stated. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-17.7, MN-REQ-06.16. Desk need 4.
          Release: NEW, proposed 1.0.0. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-21.9";
      }

      requirement def MN_REQ_21_10_ExpectedRevisionWrite {
        doc /*
          MemNet shall let a product commit a write only when the session is
          still at the revision the write names as expected, and otherwise
          refuse the write and change nothing.

          The expected revision is optional: a write without one remains allowed
          and commits as before. For a session attached to a desk record, the
          expected revision is the revision of that record, whichever session
          wrote it.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-13,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 mutate
          takes no expected-revision argument; a guarded MATCH ... WHERE
          on a revision property held in the graph works only when every
          writer follows that convention, and the engine revision is
          returned only after the write. Asked by Solidleaf and
          Copperleaf. Numeric targets are TBD unless stated.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-20.4, MN-REQ-03.5. Desk need 6. Release: NEW,
          proposed 0.25.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.10";
      }

      requirement def MN_REQ_21_11_NetChangesSinceRevision {
        doc /*
          MemNet shall let a product read the net changes to nodes and edges of
          a session between a named revision and a later revision, without
          reading the full history.

          For a session attached to a desk record, both revisions are revisions
          of that record, and the net changes may span sessions attached to it.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 a
          product can read two as-of snapshots and compare them itself.
          Asked by Solidleaf. Numeric targets are TBD unless stated.
          Deployments: local MemNet on the user's PC and online MemNet.
          Reuses MN-REQ-20.3, MN-REQ-19.1. Desk need 7. Release: NEW,
          proposed 0.25.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.11";
      }

      requirement def MN_REQ_21_12_StableIdNotRenamed {
        doc /*
          MemNet shall let a product declare a session's ids stable, and in such
          a session refuse a write that renames an id, merges two ids or gives a
          retired id to a different element.

          Every desk session declares stable ids and uses caller-supplied stable
          ids for its nodes and edges: the caller supplies the id when it
          creates an element, and the engine refuses a create without one and
          assigns none. A session that does not declare stable ids keeps the
          optional ids and engine-assigned ids of MN-REQ-02.8.

          Every id used in a stable-id session is reserved forever, including
          after deletion and across the sessions of the same desk record.
          Reloading may bring a deleted element back only under that same id, as
          an explicit revival that is written to the operation log; an explicit
          revival may also be made as a separate write. An ordinary create with
          a retired id is refused. An id is never reused for another element.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-13,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 SET
          n.id renames a nickname id and SET n.id with merge = true
          folds one id onto another. The nickname rule of MN-REQ-02.8
          stays for non-desk sessions that do not declare stable ids. Asked by
          Solidleaf and Copperleaf. Numeric targets are TBD unless
          stated. Deployments: local MemNet on the user's PC and online
          MemNet. Reuses MN-REQ-02.8, MN-REQ-14.6. Desk need 8. Release:
          NEW, proposed 0.25.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.12";
      }

      requirement def MN_REQ_21_13_EngineEnforcedUniqueKey {
        doc /*
          MemNet shall let a product declare a property of a node kind as a
          unique key, and refuse a write that would give two live nodes of that
          kind the same value of that key.

          Every desk session declares its unique keys. A node without the key,
          or with an empty value, is not constrained by that unique key.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-13,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 a
          declared locator index speeds exact lookup but does not
          enforce uniqueness; products emulate uniqueness with
          compare-and-set. Asked by Solidleaf and Copperleaf. Numeric
          targets are TBD unless stated. Deployments: local MemNet on
          the user's PC and online MemNet. Reuses MN-REQ-04.15,
          MN-REQ-14.4. Desk need 8. Release: NEW, proposed 0.25.0.
          Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.13";
      }

      requirement def MN_REQ_21_14_LargeValueStoredOrReferenced {
        doc /*
          MemNet shall let a product store a binary or large value
          larger than 32768 bytes, up to a TBD size limit, in the MemNet
          engine's own blob storage, attached to a node or edge of the
          desk record, and read back its exact bytes.

          The MemNet engine stores the bytes itself; there is no
          object-store or pointer path. The engine makes each blob
          durable with the write that stores it, through the operation
          log and the checkpoint, before acknowledging that write
          (MN-REQ-20.1, MN-REQ-20.4). A restart, a reload and a restore
          from backup return the same bytes. A read as of a kept
          revision returns the exact blob attached at that revision,
          including after the blob is replaced or deleted (MN-REQ-20.3).
          A blob above the size limit is refused and changes nothing.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-16,
          inkmirage-platform@360b1e9d SM-R-14,
          inkmirage-platform@360b1e9d SM-R-15 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). The owner decided
          on 2027-01-01 that binary and large values live in the MemNet
          engine as blob storage. In 0.24.0 one stored value is capped
          at 32768 bytes, and products split long text into chunk nodes.
          Asked by Endleaf, Copperleaf and Datumleaf. Numeric targets
          are TBD unless stated. Deployments: local MemNet on the user's
          PC and online MemNet. Reuses MN-REQ-14.9, MN-REQ-14.10,
          MN-REQ-20.1, MN-REQ-20.3, MN-REQ-20.4. Desk need 9. Release:
          NEW, proposed 1.0.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.14";
      }

      requirement def MN_REQ_21_15_GlobalRevision {
        doc /*
          MemNet shall let a product read one global revision that
          orders the committed writes of all sessions on one backend,
          and name it in an as-of read.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-15,
          inkmirage-platform@360b1e9d SM-R-16 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 each
          session has its own revision and there is no revision across
          sessions. For a split desk the desk revision of MN-REQ-20.17
          serves this purpose. Asked by Datumleaf and Endleaf. Numeric
          targets are TBD unless stated. Deployments: local MemNet on
          the user's PC and online MemNet. Reuses MN-REQ-20.3,
          MN-REQ-20.17. Desk need 10. Release: NEW, proposed 0.26.0.
          Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.15";
      }

      requirement def MN_REQ_21_16_AsOfOnReadList {
        doc /*
          MemNet shall let a product read a session as it stood at a
          named revision through read list, on the command line and on
          MCP.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-15,
          inkmirage-platform@360b1e9d SM-R-16 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 --as-of
          is on query pin-map, query walk and query gql-read, and MCP
          pin_map, query_walk and gql_read take as_of, so MCP gql_read
          already offers the as-of read; read list and MCP read_list do
          not. Asked by Datumleaf and Endleaf. Numeric targets are TBD
          unless stated. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-20.3. Desk need 10. Release: NEW,
          proposed 0.25.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.16";
      }

      requirement def MN_REQ_21_17_RangeIndex {
        doc /*
          MemNet shall let a product answer a query on a range of a
          property's values from an index, reading a number of rows
          bounded by the matches rather than every row of the kind.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-15 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 the
          declared locator index matches exact values only. The bound
          per matching value is TBD. Asked by Datumleaf. Numeric targets
          are TBD unless stated. Deployments: local MemNet on the user's
          PC and online MemNet. Reuses MN-REQ-04.15, MN-REQ-14.1. Desk
          need 11. Release: NEW, proposed 1.0.0. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-21.17";
      }

      requirement def MN_REQ_21_18_SignedEventKeptUnchanged {
        doc /*
          MemNet shall let a product store each signed event unchanged
          with its signature, as opaque data.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-15 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 an
          event can be stored as an ordinary node within the value cap,
          but nothing marks it as kept unchanged. The product verifies
          signatures before commit and on replay. Asked by Datumleaf.
          Numeric targets are TBD unless stated. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-20.1.
          Desk need 12. Release: NEW, proposed 1.0.0. Status: specified,
          not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.18";
      }

      requirement def MN_REQ_21_19_SignedEventChangeRefused {
        doc /*
          MemNet shall let a product refuse a write that changes the
          stored content or signature of a signed event.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-15 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 any
          stored node can be changed by SET. Deleting an event follows
          the retention rules of MN-REQ-21.7. Asked by Datumleaf.
          Numeric targets are TBD unless stated. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-20.4.
          Desk need 12. Release: NEW, proposed 1.0.0. Status: specified,
          not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.19";
      }

      requirement def MN_REQ_21_20_NamedDiscoverableSessions {
        doc /*
          MemNet shall let a product give a session a name and find that
          session by its name, including a session that has expired and
          been saved.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 session
          open takes no name and session list lists live session ids
          only, so a product keeps a pointer outside the graph.
          MN-REQ-01.1 names sessions only as working memory across
          turns. Asked by Atelier and Solidleaf. Numeric targets are TBD
          unless stated. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-01.1, MN-REQ-17.5. Desk need 13.
          Release: NEW, proposed 1.0.0. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-21.20";
      }

      requirement def MN_REQ_21_21_TenantAndProjectAccess {
        doc /*
          MemNet shall let a product have the engine refuse access to a
          session that the tenant and project grants the product passes
          with the call do not allow.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). Consistent with
          MN-REQ-17.7: the calling product separates users and decides
          the grants; the engine enforces what the product passes. In
          0.24.0 the optional session access control checks a caller
          name and is off by default. Asked by Atelier and Solidleaf.
          Numeric targets are TBD unless stated. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-17.7,
          MN-REQ-17.9, MN-REQ-06.12. Desk need 13. Release: NEW,
          proposed 1.0.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.21";
      }

      requirement def MN_REQ_21_22_ScaleAtLargeSessions {
        doc /*
          MemNet shall let a product write durably to, and read as of a
          revision, a session of 35000 to 50000 rows within a time bound
          of TBD.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-13,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0
          MemNet's own figures are about 60 ms at 3500 rows and about
          0.6 s at 35000 rows per durable write, and an as-of read
          replays the log from revision 0. A durable write above
          MEMNET_PERSIST_FULL_MAX_ROWS, default 20000, fails until that
          setting is raised. Asked by Atelier, Solidleaf and Copperleaf.
          Numeric targets are TBD unless stated. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-18.2,
          MN-REQ-20.6, MN-REQ-20.7. Desk need 14. Release: NEW, proposed
          0.27.0. Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.22";
      }

      requirement def MN_REQ_21_23_TraversalDepthThirtyTwo {
        doc /*
          MemNet shall let a product read a neighbourhood to a depth of
          32 within the row and reply bounds of the read.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-13 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 the
          depth is capped by MEMNET_MAX_DEPTH, default 4. Asked by
          Solidleaf, with Atelier and Copperleaf on scale. Numeric
          targets are TBD unless stated. Deployments: local MemNet on
          the user's PC and online MemNet. Reuses MN-REQ-04.13,
          MN-REQ-19.3. Desk need 14. Release: NEW, proposed 0.27.0.
          Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.23";
      }

      requirement def MN_REQ_21_24_IncrementalDurableWrite {
        doc /*
          MemNet shall let a product have each durable write made
          durable by writing the change and its operation log entry,
          without saving the whole session.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-12,
          inkmirage-platform@360b1e9d SM-R-13,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 each
          durable write takes the whole session's snapshot text, diffs
          it into the log and waits for a full base snapshot. Asked by
          Atelier, Solidleaf and Copperleaf. Numeric targets are TBD
          unless stated. Deployments: local MemNet on the user's PC and
          online MemNet. Reuses MN-REQ-06.20, MN-REQ-20.1. Desk need 14.
          Release: NEW, proposed 0.27.0. Status: specified, not
          implemented.
        */
        attribute requirementId : String = "MN-REQ-21.24";
      }

      requirement def MN_REQ_21_25_TombstoneSurvivesRestore {
        doc /*
          MemNet shall let a product read that a deleted node or edge is
          deleted, rather than unknown, after a restart and a restore.

          Reason. Derived from inkmirage-platform@360b1e9d SM-R-10,
          inkmirage-platform@360b1e9d SM-R-14 (owner rule of 2027-01-01,
          "All desks are graph native for ai agents"). In 0.24.0 there
          are no tombstones, so a deleted id reads as not found and a
          deletion is not visible after a restore. MN-REQ-14.6 names
          tombstones as a target of the id design. Asked by Copperleaf.
          Numeric targets are TBD unless stated. Deployments: local
          MemNet on the user's PC and online MemNet. Reuses MN-REQ-14.6,
          MN-REQ-20.10. Desk need 15. Release: NEW, proposed 0.27.0.
          Status: specified, not implemented.
        */
        attribute requirementId : String = "MN-REQ-21.25";
      }
    }

  }

  // --- Requirement usages + #derivation (SysML v2 deriveReqt) ---
  // Ends must be requirement *usages*; defs stay nested for structure.

  requirement missionReq : MN_REQ_00_MissionBridge;

  requirement sessionLifecycleReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle;
  requirement namedSessionsReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_1_NamedSessions;
  requirement sessionLifecycleOpsReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_2_SessionLifecycleOps;
  requirement sessionTtlAndCapsReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps;
  requirement saveSessionSnapshotReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot;
  requirement loadSessionSnapshotReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot;
  requirement optionalKeepSessionIdReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_6_OptionalKeepSessionId;
  requirement sessionAsSsotHandleReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_7_SessionAsSsotHandle;
  requirement noGraphDumpHandoffReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_8_NoGraphDumpHandoff;
  requirement snapshotLosslessRoundTripReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip;
  requirement sessionLifecycleAclWhoReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_10_SessionLifecycleAclWho;
  requirement sessionCopyReq
    : MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_11_SessionCopy;

  requirement memoryNetGraphReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph;
  requirement exactlyNodeAndEdgeReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_1_ExactlyNodeAndEdge;
  requirement nodesHoldAtomisedFactsReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_2_NodesHoldAtomisedFacts;
  requirement edgesAreFirstClassReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_3_EdgesAreFirstClass;
  requirement queryOverNodeEdgeGraphReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_4_QueryOverNodeEdgeGraph;
  requirement grammarExpressesNodeAndEdgeReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_5_GrammarExpressesNodeAndEdge;
  requirement parserRecoversNodeAndEdgeReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_6_ParserRecoversNodeAndEdge;
  requirement schemaValidatedIngestReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_7_SchemaValidatedIngest;
  requirement idNotRequiredOnWireReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire;
  requirement noCopyCousinStoreKeyReq
    : MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_9_MustNotCopyCousinStoreKey;

  requirement strictMutateReq
    : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate;
  requirement addFailsIfExistsReq
    : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_1_AddFailsIfExists;
  requirement updateFailsIfAbsentReq
    : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_2_UpdateFailsIfAbsent;
  requirement noSilentUpsertReq
    : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_3_NoSilentUpsert;
  requirement honourWherePredicateReq
    : MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_4_HonourWherePredicate;

  requirement sliceEconomyReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy;
  requirement anchoredPinMapReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_1_AnchoredPinMap;
  requirement recycleHiddenFromPinMapReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_2_RecycleHiddenFromPinMap;
  requirement pinMapDepthAndRowCapsReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps;
  requirement engineLawPrependReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_4_EngineLawPrepend;
  requirement anchoredWalkReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_5_AnchoredWalk;
  requirement boundedMatchFindReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind;
  requirement relativeSeedThenShapeWalkReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_7_RelativeSeedThenShapeWalk;
  requirement cueMultiRootHonestReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest;
  requirement sessionOutlineEmptyCueReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_9_SessionOutlineEmptyCue;
  requirement peakLLastResortReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_10_PeakLLastResort;
  requirement pinMapOrderFromObservablesReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_11_PinMapOrderFromObservables;
  requirement housekeepEndpointIdentityReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_12_HousekeepEndpointIdentity;
  requirement pinMapRelationDirectionFiltersReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_13_PinMapRelationAndDirectionFilters;
  requirement pinMapShortestPathReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_14_PinMapShortestPath;
  requirement declaredLocatorIndexReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_15_DeclaredLocatorIndex;
  requirement pinMapMaxRowsCeilingReq
    : MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_16_PinMapMaxRowsCeiling;

  requirement hardCapsReq
    : MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps;
  requirement storeResourceCapsReq
    : MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_1_StoreResourceCaps;
  requirement queryFanoutCapsReq
    : MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps;
  requirement consistentValueByteCapReq
    : MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_3_ConsistentValueByteCap;
  requirement consistentFieldCapReq
    : MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_4_ConsistentFieldCap;
  requirement sessionCapEvictLruReq
    : MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_5_SessionCapEvictLru;
  requirement liveSessionLimitsReq
    : MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_6_LiveSessionLimits;

  requirement processBoundaryReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary;
  requirement inProcessPrimaryReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_1_InProcessPrimary;
  requirement localIpcShareReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_2_LocalIpcShare;
  requirement tcpServeMigrationReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_3_TcpServeMigration;
  requirement durableStoreBehindMemNetReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_4_DurableStoreBehindMemNet;
  requirement humanUsageLookReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_5_HumanUsageLook;
  requirement deviceServicesOneDropletMcpReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_6_DeviceServicesOneDropletMcp;
  requirement ssotToCodeAllocateReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_7_SsotToCodeAllocate;
  requirement tipMemNetAccessPortalReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_8_TipMemNetAccessPortal;
  requirement lanMcpFrontSeveralServesReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_9_LanMcpFrontSeveralServes;
  requirement sliceHandCarryAcrossServesReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_10_SliceHandCarryAcrossServes;
  requirement adminServeUsageReportReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_11_AdminServeUsageReport;
  requirement productGatewayReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway;
  requirement serveRequestIsolationReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_13_ServeRequestIsolation;
  requirement safeServeUpgradeReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_14_SafeServeUpgrade;
  requirement serveCheckpointReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_15_ServeCheckpoint;
  requirement snapshotAclReq
    : MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_16_SnapshotAcl;

  requirement mcpAgentBoundaryReq
    : MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary;
  requirement genericToolSurfaceReq
    : MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_1_GenericToolSurface;
  requirement structuredToolEnvelopeReq
    : MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_2_StructuredToolEnvelope;
  requirement noDomainProductToolsReq
    : MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_3_NoDomainProductTools;
  requirement mcpLawSeedOnOpenReq
    : MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_4_McpLawSeedOnOpen;
  requirement noStoreKeyToolSurfaceReq
    : MN_REQ_00_MissionBridge::MN_REQ_07_McpAgentBoundary::MN_REQ_07_5_NoStoreKeyToolSurface;

  requirement agentIoGrammarReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar;
  requirement llmFriendlyStdioReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_1_LlmFriendlyStdio;
  requirement llmFriendlyMcpReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_2_LlmFriendlyMcp;
  requirement noHostilePositionalDumpReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_3_NoHostilePositionalDump;
  requirement boundaryFriendlyIfInternalDiffersReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_4_BoundaryFriendlyIfInternalDiffers;
  requirement ioActorIsLlmReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_5_IoActorIsLlm;
  requirement followPromptRulesReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_6_FollowPromptRules;
  requirement writeApproxDisplayReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_7_WriteApproxDisplay;
  requirement templateCopyableShapesReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_8_TemplateCopyableShapes;
  requirement pinMapEmitSameAsMutateReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_9_PinMapEmitSameAsMutate;
  requirement pinMapEdgePropertiesReq
    : MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_10_PinMapEdgeProperties;

  requirement humanInspectReq
    : MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect;
  requirement canonicalParserSsotReq
    : MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_1_CanonicalParserSsot;
  requirement rejectInvalidWireReq
    : MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_2_RejectInvalidWire;
  requirement parseFaithfulInspectReq
    : MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_3_ParseFaithfulInspect;
  requirement noAdHocConsumerSplitsReq
    : MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_4_NoAdHocConsumerSplits;
  requirement graphglotParseThenProductGateReq
    : MN_REQ_00_MissionBridge::MN_REQ_09_HumanInspect::MN_REQ_09_5_GraphGlotParseThenProductGate;

  requirement llmPropertiesAndLimitsReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits;
  requirement noChatAsDurableStoreReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_1_NoChatAsDurableStore;
  requirement pinMapMustFitContextReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_2_PinMapMustFitContext;
  requirement minimiseTokenRoundTripsReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_3_MinimiseTokenRoundTrips;
  requirement externalGroundTruthRequiredReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_4_ExternalGroundTruthRequired;
  requirement grammarMustBeLlmLearnableReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_5_GrammarMustBeLlmLearnable;
  requirement preferTemplateFriendlyPinsReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_6_PreferTemplateFriendlyPins;
  requirement humanVerifyViaParserReq
    : MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_7_HumanVerifyViaParser;

  requirement snapshotInteropReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop;
  requirement exportGraphToSysmlV2Req
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_1_ExportGraphToSysmlV2;
  requirement nodeMapsToSysmlStructureReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_2_NodeMapsToSysmlStructure;
  requirement edgeMapsToSysmlConnectionReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_3_EdgeMapsToSysmlConnection;
  requirement distinctFromSessionSnapshotReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_4_DistinctFromSessionSnapshot;
  requirement sysmlRoundTripShouldReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_5_SysmlRoundTripShould;
  requirement snapshotCodebaseIntoGraphReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_6_SnapshotCodebaseIntoGraph;
  requirement codebaseNodesAreModulesSymbolsReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_7_CodebaseNodesAreModulesSymbols;
  requirement codebaseEdgesAreRelationsReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_8_CodebaseEdgesAreRelations;
  requirement snapshotAtoIntoGraphReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_9_SnapshotAtoIntoGraph;
  requirement snapshotSkillsAndRulesIntoGraphReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_10_SnapshotSkillsAndRulesIntoGraph;
  requirement skillsAndRulesAreNodesReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_11_SkillsAndRulesAreNodes;
  requirement skillsRulesEdgesAreRelationsReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_12_SkillsRulesEdgesAreRelations;
  requirement mapOfPinsReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_13_MapOfPins;
  requirement pcbaAtoNodesAreNetsComponentsPinsReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_14_PcbaAtoNodesAreNetsComponentsPins;
  requirement pcbaAtoEdgesAreConnectivityReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_15_PcbaAtoEdgesAreConnectivity;
  requirement pinIngestDeterministicIdsReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_16_PinIngestDeterministicIds;
  requirement catalogModelSnapReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_17_CatalogModelSnap;
  requirement crossCutSatisfyLocatorsReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_17_CatalogModelSnap::MN_REQ_11_17_1_CrossCutSatisfyLocators;
  requirement snapSessionGrainReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_17_CatalogModelSnap::MN_REQ_11_17_2_SnapSessionGrain;
  requirement snapBudgetPrecheckReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_17_CatalogModelSnap::MN_REQ_11_17_3_SnapBudgetPrecheck;
  requirement snapCallerGoneRollbackReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_17_CatalogModelSnap::MN_REQ_11_17_4_SnapCallerGoneRollback;
  requirement snapReplaceByModelIdentityReq
    : MN_REQ_00_MissionBridge::MN_REQ_11_SnapshotInterop::MN_REQ_11_17_CatalogModelSnap::MN_REQ_11_17_5_SnapReplaceByModelIdentity;

  requirement multitaskModeReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode;
  requirement sharedSessionMissionSsotReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_1_SharedSessionMissionSsot;
  requirement sharedStoreTransportReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_2_SharedStoreTransport;
  requirement parentOwnsTaskLifecycleReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_3_ParentOwnsTaskLifecycle;
  requirement workerPinMapAndScopedWriteReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_4_WorkerPinMapAndScopedWrite;
  requirement preferOneWorkerOrDisjointReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_5_PreferOneWorkerOrDisjoint;
  requirement parentEndTurnNoPollReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_6_ParentEndTurnNoPoll;
  requirement noAssumeAclReserveIngestReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_7_NoAssumeAclReserveIngest;
  requirement appliesToRelevantTasksReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_8_AppliesToRelevantTasks;
  requirement leadOwnsSessionImportReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_9_LeadOwnsSessionImport;
  requirement noChatOrWholeStoreImportReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_10_NoChatOrWholeStoreImport;
  requirement cheapLlmImportGuardSoftReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_11_CheapLlmImportGuardSoft;
  requirement hostDrivenAsyncParallelReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_12_HostDrivenAsyncParallel;
  requirement neighbourhoodReserveReq
    : MN_REQ_00_MissionBridge::MN_REQ_12_MultitaskMode::MN_REQ_12_13_NeighbourhoodReserve;

  requirement recallCommitReq
    : MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit;
  requirement twoOperatorsReq
    : MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators;
  requirement sameThingAbsorbReq
    : MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_2_SameThingAbsorb;

  requirement atelierBoardAsksReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks;
  requirement whereRangeComparisonReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_1_WhereRangeComparison;
  requirement pagedReadsPastCapReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_2_PagedReadsPastCap;
  requirement typedDirectedWalksReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_3_TypedDirectedWalks;
  requirement idIndexAndLinearLoadReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_4_IdIndexAndLinearLoad;
  requirement raisableSessionRecordCapReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_5_RaisableSessionRecordCap;

  requirement idDesignReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_6_IdDesign;
  requirement agentHandlesNotIdsReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_7_AgentHandlesNotIds;
  requirement developerSurfaceRealIdsReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_8_DeveloperSurfaceRealIds;
  requirement valueCap32kReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_9_ValueCap32k;
  requirement sessionTotalBytesCapReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_10_SessionTotalBytesCap;
  requirement bypassPathCapsReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_11_BypassPathCaps;
  requirement incrementalByteBudgetReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_12_IncrementalByteBudget;
  requirement pagingCursorReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_13_PagingCursor;
  requirement boundedGqlReadReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_14_BoundedGqlRead;
  requirement whereSizeBoundReq
    : MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_15_WhereSizeBound;

  requirement proxyNodesReq
    : MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes;
  requirement crossSessionWalkReq
    : MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk;

  requirement lawTagRemovedReq
    : MN_REQ_00_MissionBridge::MN_REQ_16_LawTagRemoved;
  requirement noBuiltInLawTagReq
    : MN_REQ_00_MissionBridge::MN_REQ_16_LawTagRemoved::MN_REQ_16_1_NoBuiltInLawTag;
  requirement lawOldRowsDroppedOnLoadReq
    : MN_REQ_00_MissionBridge::MN_REQ_16_LawTagRemoved::MN_REQ_16_2_OldLawRowsDroppedOnLoad;
  requirement lawOneCountedDropNoticeReq
    : MN_REQ_00_MissionBridge::MN_REQ_16_LawTagRemoved::MN_REQ_16_3_OneCountedDropNotice;
  requirement newLawWriteRefusedReq
    : MN_REQ_00_MissionBridge::MN_REQ_16_LawTagRemoved::MN_REQ_16_4_NewLawWriteRefused;
  requirement noLawSpecialCaseReq
    : MN_REQ_00_MissionBridge::MN_REQ_16_LawTagRemoved::MN_REQ_16_5_NoLawSpecialCase;

  requirement userLessonsReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph;
  requirement keepPassLessonsReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_1_KeepPassLessonsInOwnGraph;
  requirement nextPassStartsFromKeptGraphReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_2_NextPassStartsFromKeptGraph;
  requirement graphGrowsAcrossPassesReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_3_GraphGrowsAcrossPasses;
  requirement keptGraphSurvivesRestartReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_4_KeptGraphSurvivesRestart;
  requirement recallExpiredGraphReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_5_RecallExpiredGraphForNextPass;
  requirement ownGraphApartFromOtherProductsReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_6_OwnGraphApartFromOtherProducts;
  requirement ownGraphKeptFromUngrantedCallersReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_7_OwnGraphKeptFromUngrantedCallers;
  requirement sameOnBothDeploymentsReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_8_SameKeepAndStartOnBothDeployments;
  requirement onlineAccessThroughGatewayReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_9_OnlineAccessThroughProductGateway;
  requirement localGraphDirectAccessReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_10_LocalGraphDirectAccess;
  requirement graphDeliveryToUserReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_11_GraphDeliveryToUser;
  requirement moveLessonsBetweenLocalAndOnlineReq
    : MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_12_MoveLessonsBetweenLocalAndOnline;

  requirement performWellReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell;
  requirement boundedReadLatencyReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_1_BoundedReadLatency;
  requirement writeLatencyReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_2_WriteLatency;
  requirement throughputUnderLoadReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_3_ThroughputUnderLoad;
  requirement keptGraphLoadTimeReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_4_KeptGraphLoadTime;
  requirement boundedCostReadsReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_5_BoundedCostReads;
  requirement changesMatchModelReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_6_ChangesMatchModel;
  requirement checkedSimpleChangesReq
    : MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_7_CheckedSimpleChanges;
  requirement tokenEfficientContextReq
    : MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext;
  requirement neededSubgraphOnlyReq
    : MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly;
  requirement continueCutReadReq
    : MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_2_ContinueCutRead;
  requirement replySizeBudgetReq
    : MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_3_ReplySizeBudget;
  requirement replySizeReportedReq
    : MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_4_ReplySizeReported;
  requirement contextByElementOrDecisionReq
    : MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_5_ContextByElementOrDecision;
  requirement compactTextFormReq
    : MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_6_CompactTextForm;
  requirement graphRecordEngineReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine;
  requirement durableWriteAckReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_1_DurableWriteAcknowledgement;
  requirement perSessionDurabilityReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_2_PerSessionDurability;
  requirement asOfRevisionReadReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead;
  requirement durableOperationLogReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog;
  requirement stablePagingCursorReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_5_StablePagingCursor;
  requirement canonicalDeskCapacityReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_6_CanonicalDeskCapacity;
  requirement deskSplitAcrossSessionsReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_7_DeskSplitAcrossSessions;
  requirement typedCrossSessionEdgeReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_8_DurableTypedCrossSessionEdges;
  requirement crossSessionEdgeTraversalReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_9_CrossSessionEdgeTraversal;
  requirement crossSessionFarEndChecksReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_10_CrossSessionFarEndChecks;
  requirement crossSessionEdgeExpiryReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_11_CrossSessionEdgeExpiry;
  requirement crossSessionEdgeWriteCheckReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_12_CrossSessionEdgeWriteCheck;
  requirement crossSessionEdgePersistenceReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_13_CrossSessionEdgePersistence;
  requirement crossSessionEdgesAsOfReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_14_CrossSessionEdgesAsOfRevision;
  requirement restoreDrillReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_15_RestoreDrillBeforeGoLive;
  requirement rollbackReadabilityReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_16_RollbackReadability;
  requirement splitDeskAtomicCommitReq
    : MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit;
  requirement graphNativeDesksReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks;
  requirement historySurvivesSessionEndReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_1_HistorySurvivesSessionEnd;
  requirement permanentRecordLifecycleReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_2_PermanentRecordLifecycle;
  requirement semanticOperationRecordReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_3_SemanticOperationRecord;
  requirement readOperationHistoryReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_4_ReadOperationHistory;
  requirement namedRevisionLabelsReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_5_NamedRevisionLabels;
  requirement compactionKeepsNamedRevisionsReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_6_CompactionKeepsNamedRevisions;
  requirement historyRetentionAndPurgeReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_7_HistoryRetentionAndPurge;
  requirement historyRedactionReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_8_HistoryRedaction;
  requirement perAccountEncryptionAtRestReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_9_PerAccountEncryptionAtRest;
  requirement expectedRevisionWriteReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_10_ExpectedRevisionWrite;
  requirement netChangesSinceRevisionReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_11_NetChangesSinceRevision;
  requirement stableIdNotRenamedReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_12_StableIdNotRenamed;
  requirement engineEnforcedUniqueKeyReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_13_EngineEnforcedUniqueKey;
  requirement largeValueStoredOrReferencedReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_14_LargeValueStoredOrReferenced;
  requirement globalRevisionReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_15_GlobalRevision;
  requirement asOfOnReadListReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_16_AsOfOnReadList;
  requirement rangeIndexReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_17_RangeIndex;
  requirement signedEventKeptUnchangedReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_18_SignedEventKeptUnchanged;
  requirement signedEventChangeRefusedReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_19_SignedEventChangeRefused;
  requirement namedDiscoverableSessionsReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_20_NamedDiscoverableSessions;
  requirement tenantAndProjectAccessReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_21_TenantAndProjectAccess;
  requirement scaleAtLargeSessionsReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_22_ScaleAtLargeSessions;
  requirement traversalDepthThirtyTwoReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_23_TraversalDepthThirtyTwo;
  requirement incrementalDurableWriteReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_24_IncrementalDurableWrite;
  requirement tombstoneSurvivesRestoreReq
    : MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_25_TombstoneSurvivesRestore;

  // Groups derive from mission (MN-REQ-00)
  #derivation connection deriveGroupsFromMission {
    end #original ::> missionReq;
    end #derive ::> sessionLifecycleReq;
    end #derive ::> memoryNetGraphReq;
    end #derive ::> strictMutateReq;
    end #derive ::> sliceEconomyReq;
    end #derive ::> hardCapsReq;
    end #derive ::> processBoundaryReq;
    end #derive ::> mcpAgentBoundaryReq;
    end #derive ::> agentIoGrammarReq;
    end #derive ::> humanInspectReq;
    end #derive ::> llmPropertiesAndLimitsReq;
    end #derive ::> snapshotInteropReq;
    end #derive ::> multitaskModeReq;
    end #derive ::> recallCommitReq;
  }

  // Leaves derive from their group
  #derivation connection deriveSessionLeaves {
    end #original ::> sessionLifecycleReq;
    end #derive ::> namedSessionsReq;
    end #derive ::> sessionLifecycleOpsReq;
    end #derive ::> sessionTtlAndCapsReq;
    end #derive ::> saveSessionSnapshotReq;
    end #derive ::> loadSessionSnapshotReq;
    end #derive ::> optionalKeepSessionIdReq;
    end #derive ::> sessionAsSsotHandleReq;
    end #derive ::> noGraphDumpHandoffReq;
    end #derive ::> snapshotLosslessRoundTripReq;
    end #derive ::> sessionLifecycleAclWhoReq;
    end #derive ::> sessionCopyReq;
  }

  #derivation connection deriveMemoryNetGraphLeaves {
    end #original ::> memoryNetGraphReq;
    end #derive ::> exactlyNodeAndEdgeReq;
    end #derive ::> nodesHoldAtomisedFactsReq;
    end #derive ::> edgesAreFirstClassReq;
    end #derive ::> queryOverNodeEdgeGraphReq;
    end #derive ::> grammarExpressesNodeAndEdgeReq;
    end #derive ::> parserRecoversNodeAndEdgeReq;
    end #derive ::> schemaValidatedIngestReq;
    end #derive ::> idNotRequiredOnWireReq;
    end #derive ::> noCopyCousinStoreKeyReq;
  }

  #derivation connection deriveStrictMutateLeaves {
    end #original ::> strictMutateReq;
    end #derive ::> addFailsIfExistsReq;
    end #derive ::> updateFailsIfAbsentReq;
    end #derive ::> noSilentUpsertReq;
    end #derive ::> honourWherePredicateReq;
  }

  #derivation connection deriveSliceEconomyLeaves {
    end #original ::> sliceEconomyReq;
    end #derive ::> anchoredPinMapReq;
    end #derive ::> recycleHiddenFromPinMapReq;
    end #derive ::> pinMapDepthAndRowCapsReq;
    end #derive ::> engineLawPrependReq;
    end #derive ::> anchoredWalkReq;
    end #derive ::> boundedMatchFindReq;
    end #derive ::> relativeSeedThenShapeWalkReq;
    end #derive ::> cueMultiRootHonestReq;
    end #derive ::> sessionOutlineEmptyCueReq;
    end #derive ::> peakLLastResortReq;
    end #derive ::> pinMapOrderFromObservablesReq;
    end #derive ::> pinMapRelationDirectionFiltersReq;
    end #derive ::> pinMapShortestPathReq;
    end #derive ::> declaredLocatorIndexReq;
    end #derive ::> pinMapMaxRowsCeilingReq;
  }

  #derivation connection deriveHardCapsLeaves {
    end #original ::> hardCapsReq;
    end #derive ::> storeResourceCapsReq;
    end #derive ::> queryFanoutCapsReq;
    end #derive ::> consistentValueByteCapReq;
    end #derive ::> consistentFieldCapReq;
    end #derive ::> sessionCapEvictLruReq;
    end #derive ::> liveSessionLimitsReq;
  }

  #derivation connection deriveSessionCapEvictFromCapsAndSnapshot {
    end #original ::> sessionTtlAndCapsReq;
    end #original ::> snapshotLosslessRoundTripReq;
    end #original ::> snapshotAclReq;
    end #derive ::> sessionCapEvictLruReq;
  }

  #derivation connection deriveProcessBoundaryLeaves {
    end #original ::> processBoundaryReq;
    end #derive ::> inProcessPrimaryReq;
    end #derive ::> localIpcShareReq;
    end #derive ::> tcpServeMigrationReq;
    end #derive ::> durableStoreBehindMemNetReq;
    end #derive ::> humanUsageLookReq;
    end #derive ::> deviceServicesOneDropletMcpReq;
    end #derive ::> ssotToCodeAllocateReq;
    end #derive ::> tipMemNetAccessPortalReq;
    end #derive ::> lanMcpFrontSeveralServesReq;
    end #derive ::> sliceHandCarryAcrossServesReq;
    end #derive ::> adminServeUsageReportReq;
    end #derive ::> productGatewayReq;
  }

  #derivation connection deriveMcpLeaves {
    end #original ::> mcpAgentBoundaryReq;
    end #derive ::> genericToolSurfaceReq;
    end #derive ::> structuredToolEnvelopeReq;
    end #derive ::> noDomainProductToolsReq;
    end #derive ::> mcpLawSeedOnOpenReq;
    end #derive ::> noStoreKeyToolSurfaceReq;
  }

  #derivation connection deriveAgentIoLeaves {
    end #original ::> agentIoGrammarReq;
    end #derive ::> llmFriendlyStdioReq;
    end #derive ::> llmFriendlyMcpReq;
    end #derive ::> noHostilePositionalDumpReq;
    end #derive ::> boundaryFriendlyIfInternalDiffersReq;
    end #derive ::> ioActorIsLlmReq;
    end #derive ::> followPromptRulesReq;
    end #derive ::> writeApproxDisplayReq;
    end #derive ::> templateCopyableShapesReq;
    end #derive ::> pinMapEmitSameAsMutateReq;
  }

  #derivation connection deriveHumanInspectLeaves {
    end #original ::> humanInspectReq;
    end #derive ::> canonicalParserSsotReq;
    end #derive ::> rejectInvalidWireReq;
    end #derive ::> parseFaithfulInspectReq;
    end #derive ::> noAdHocConsumerSplitsReq;
  }

  #derivation connection deriveLlmLimitLeaves {
    end #original ::> llmPropertiesAndLimitsReq;
    end #derive ::> noChatAsDurableStoreReq;
    end #derive ::> pinMapMustFitContextReq;
    end #derive ::> minimiseTokenRoundTripsReq;
    end #derive ::> externalGroundTruthRequiredReq;
    end #derive ::> grammarMustBeLlmLearnableReq;
    end #derive ::> preferTemplateFriendlyPinsReq;
    end #derive ::> humanVerifyViaParserReq;
  }

  #derivation connection deriveSnapshotInteropLeaves {
    end #original ::> snapshotInteropReq;
    end #derive ::> mapOfPinsReq;
    end #derive ::> exportGraphToSysmlV2Req;
    end #derive ::> nodeMapsToSysmlStructureReq;
    end #derive ::> edgeMapsToSysmlConnectionReq;
    end #derive ::> distinctFromSessionSnapshotReq;
    end #derive ::> sysmlRoundTripShouldReq;
    end #derive ::> snapshotCodebaseIntoGraphReq;
    end #derive ::> codebaseNodesAreModulesSymbolsReq;
    end #derive ::> codebaseEdgesAreRelationsReq;
    end #derive ::> snapshotAtoIntoGraphReq;
    end #derive ::> snapshotSkillsAndRulesIntoGraphReq;
    end #derive ::> skillsAndRulesAreNodesReq;
    end #derive ::> skillsRulesEdgesAreRelationsReq;
    end #derive ::> pcbaAtoNodesAreNetsComponentsPinsReq;
    end #derive ::> pcbaAtoEdgesAreConnectivityReq;
    end #derive ::> pinIngestDeterministicIdsReq;
    end #derive ::> catalogModelSnapReq;
    end #derive ::> crossCutSatisfyLocatorsReq;
    end #derive ::> snapSessionGrainReq;
    end #derive ::> snapBudgetPrecheckReq;
    end #derive ::> snapCallerGoneRollbackReq;
    end #derive ::> snapReplaceByModelIdentityReq;
  }

  #derivation connection deriveMultitaskLeaves {
    end #original ::> multitaskModeReq;
    end #derive ::> sharedSessionMissionSsotReq;
    end #derive ::> sharedStoreTransportReq;
    end #derive ::> parentOwnsTaskLifecycleReq;
    end #derive ::> workerPinMapAndScopedWriteReq;
    end #derive ::> preferOneWorkerOrDisjointReq;
    end #derive ::> parentEndTurnNoPollReq;
    end #derive ::> noAssumeAclReserveIngestReq;
    end #derive ::> appliesToRelevantTasksReq;
    end #derive ::> leadOwnsSessionImportReq;
    end #derive ::> noChatOrWholeStoreImportReq;
    end #derive ::> cheapLlmImportGuardSoftReq;
    end #derive ::> hostDrivenAsyncParallelReq;
    end #derive ::> neighbourhoodReserveReq;
  }

  #derivation connection deriveRecallCommitLeaves {
    end #original ::> recallCommitReq;
    end #derive ::> twoOperatorsReq;
    end #derive ::> sameThingAbsorbReq;
  }

  #derivation connection deriveSameThingFromCueHonesty {
    end #original ::> cueMultiRootHonestReq;
    end #original ::> twoOperatorsReq;
    end #derive ::> sameThingAbsorbReq;
  }

  #derivation connection deriveOutlineFromRecallHonesty {
    end #original ::> relativeSeedThenShapeWalkReq;
    end #original ::> twoOperatorsReq;
    end #derive ::> sessionOutlineEmptyCueReq;
  }

  #derivation connection derivePeakFromRecallHonesty {
    end #original ::> relativeSeedThenShapeWalkReq;
    end #original ::> twoOperatorsReq;
    end #derive ::> peakLLastResortReq;
  }

  #derivation connection deriveTargetsFromMapOfPins {
    end #original ::> mapOfPinsReq;
    end #derive ::> exportGraphToSysmlV2Req;
    end #derive ::> snapshotCodebaseIntoGraphReq;
    end #derive ::> snapshotAtoIntoGraphReq;
    end #derive ::> snapshotSkillsAndRulesIntoGraphReq;
  }

  // Cross-derive: LLM limitations -> AgentIO / inspect / session / slice
  #derivation connection deriveAgentIoFromLlmLimits {
    end #original ::> grammarMustBeLlmLearnableReq;
    end #original ::> preferTemplateFriendlyPinsReq;
    end #original ::> minimiseTokenRoundTripsReq;
    end #derive ::> followPromptRulesReq;
    end #derive ::> ioActorIsLlmReq;
    end #derive ::> writeApproxDisplayReq;
    end #derive ::> templateCopyableShapesReq;
    end #derive ::> pinMapEmitSameAsMutateReq;
    end #derive ::> noHostilePositionalDumpReq;
  }

  #derivation connection derivePromptSurfaceFromPromptRules {
    end #original ::> followPromptRulesReq;
    end #derive ::> llmFriendlyStdioReq;
    end #derive ::> llmFriendlyMcpReq;
    end #derive ::> writeApproxDisplayReq;
    end #derive ::> templateCopyableShapesReq;
    end #derive ::> pinMapEmitSameAsMutateReq;
  }

  #derivation connection deriveSessionFromNoChatStore {
    end #original ::> noChatAsDurableStoreReq;
    end #derive ::> sessionLifecycleReq;
  }

  #derivation connection deriveSaveLoadFromNoChatStore {
    end #original ::> noChatAsDurableStoreReq;
    end #derive ::> saveSessionSnapshotReq;
    end #derive ::> loadSessionSnapshotReq;
  }

  #derivation connection deriveKeepIdFromLoad {
    end #original ::> loadSessionSnapshotReq;
    end #derive ::> optionalKeepSessionIdReq;
  }

  #derivation connection deriveSliceFromContextLimit {
    end #original ::> pinMapMustFitContextReq;
    end #derive ::> sliceEconomyReq;
    end #derive ::> hardCapsReq;
  }

  #derivation connection deriveFactsFromGroundTruth {
    end #original ::> externalGroundTruthRequiredReq;
    end #derive ::> memoryNetGraphReq;
    end #derive ::> strictMutateReq;
  }

  #derivation connection deriveInspectFromHumanVerify {
    end #original ::> humanVerifyViaParserReq;
    end #derive ::> humanInspectReq;
    end #derive ::> parserRecoversNodeAndEdgeReq;
  }

  #derivation connection deriveIoFromNodeEdgeGrammar {
    end #original ::> grammarExpressesNodeAndEdgeReq;
    end #derive ::> agentIoGrammarReq;
    end #derive ::> followPromptRulesReq;
  }

  #derivation connection deriveSliceFromNodeEdgeQuery {
    end #original ::> queryOverNodeEdgeGraphReq;
    end #derive ::> sliceEconomyReq;
  }

  #derivation connection deriveRecallFromSlice {
    end #original ::> queryOverNodeEdgeGraphReq;
    end #original ::> sliceEconomyReq;
    end #derive ::> recallCommitReq;
    end #derive ::> twoOperatorsReq;
    end #derive ::> sameThingAbsorbReq;
    end #derive ::> sessionOutlineEmptyCueReq;
  }

  #derivation connection deriveSnapshotFromNodeEdge {
    end #original ::> exactlyNodeAndEdgeReq;
    end #original ::> edgesAreFirstClassReq;
    end #derive ::> snapshotInteropReq;
    end #derive ::> exportGraphToSysmlV2Req;
    end #derive ::> snapshotCodebaseIntoGraphReq;
    end #derive ::> snapshotAtoIntoGraphReq;
    end #derive ::> snapshotSkillsAndRulesIntoGraphReq;
  }

  #derivation connection deriveSysmlMappingFromNodeEdge {
    end #original ::> exactlyNodeAndEdgeReq;
    end #derive ::> nodeMapsToSysmlStructureReq;
    end #derive ::> edgeMapsToSysmlConnectionReq;
  }

  #derivation connection deriveCodebaseShapeFromNodeEdge {
    end #original ::> nodesHoldAtomisedFactsReq;
    end #original ::> edgesAreFirstClassReq;
    end #derive ::> codebaseNodesAreModulesSymbolsReq;
    end #derive ::> codebaseEdgesAreRelationsReq;
  }

  #derivation connection deriveSkillsRulesShapeFromNodeEdge {
    end #original ::> nodesHoldAtomisedFactsReq;
    end #original ::> edgesAreFirstClassReq;
    end #derive ::> skillsAndRulesAreNodesReq;
    end #derive ::> skillsRulesEdgesAreRelationsReq;
  }

  #derivation connection derivePcbaAtoShapeFromNodeEdge {
    end #original ::> nodesHoldAtomisedFactsReq;
    end #original ::> edgesAreFirstClassReq;
    end #derive ::> pcbaAtoNodesAreNetsComponentsPinsReq;
    end #derive ::> pcbaAtoEdgesAreConnectivityReq;
  }

  #derivation connection deriveDistinctFromSessionSave {
    end #original ::> saveSessionSnapshotReq;
    end #original ::> loadSessionSnapshotReq;
    end #derive ::> distinctFromSessionSnapshotReq;
  }

  // Cross-derive: Multitask from no-chat-store, process boundary, pin map
  #derivation connection deriveMultitaskFromNoChatStore {
    end #original ::> noChatAsDurableStoreReq;
    end #derive ::> multitaskModeReq;
    end #derive ::> sharedSessionMissionSsotReq;
    end #derive ::> sessionAsSsotHandleReq;
    end #derive ::> noGraphDumpHandoffReq;
    end #derive ::> leadOwnsSessionImportReq;
    end #derive ::> noChatOrWholeStoreImportReq;
    end #derive ::> cheapLlmImportGuardSoftReq;
  }

  #derivation connection deriveMultitaskFromProcessBoundary {
    end #original ::> processBoundaryReq;
    end #original ::> localIpcShareReq;
    end #original ::> tcpServeMigrationReq;
    end #derive ::> sharedStoreTransportReq;
  }

  #derivation connection deriveHumanUsageLookFromServeAndCaps {
    end #original ::> tcpServeMigrationReq;
    end #original ::> sessionTtlAndCapsReq;
    end #original ::> storeResourceCapsReq;
    end #original ::> genericToolSurfaceReq;
    end #derive ::> humanUsageLookReq;
  }

  #derivation connection deriveAdminServeUsageFromServeAndCaps {
    end #original ::> tcpServeMigrationReq;
    end #original ::> sessionTtlAndCapsReq;
    end #original ::> storeResourceCapsReq;
    end #original ::> noDomainProductToolsReq;
    end #derive ::> adminServeUsageReportReq;
  }

  #derivation connection deriveWorkerFromPinMap {
    end #original ::> anchoredPinMapReq;
    end #derive ::> workerPinMapAndScopedWriteReq;
  }

  #derivation connection deriveNoAssumeFromIngestRoadmap {
    end #original ::> pinIngestDeterministicIdsReq;
    end #derive ::> noAssumeAclReserveIngestReq;
  }

  // Atelier-board asks (PROPOSAL): groups derive from mission; leaves from existing rules
  #derivation connection deriveAtelierBoardAsksFromMission {
    end #original ::> missionReq;
    end #derive ::> atelierBoardAsksReq;
    end #derive ::> whereRangeComparisonReq;
    end #derive ::> pagedReadsPastCapReq;
    end #derive ::> typedDirectedWalksReq;
    end #derive ::> idIndexAndLinearLoadReq;
    end #derive ::> raisableSessionRecordCapReq;
    end #derive ::> idDesignReq;
    end #derive ::> agentHandlesNotIdsReq;
    end #derive ::> developerSurfaceRealIdsReq;
    end #derive ::> valueCap32kReq;
    end #derive ::> sessionTotalBytesCapReq;
  }

  #derivation connection deriveWhereRangeFromWhereHonest {
    end #original ::> honourWherePredicateReq;
    end #derive ::> whereRangeComparisonReq;
  }

  #derivation connection deriveRecordCapFromIndexAndCaps {
    end #original ::> storeResourceCapsReq;
    end #original ::> idIndexAndLinearLoadReq;
    end #derive ::> raisableSessionRecordCapReq;
  }

  #derivation connection deriveIdDesignFromIdIndex {
    end #original ::> idIndexAndLinearLoadReq;
    end #original ::> idNotRequiredOnWireReq;
    end #original ::> noCopyCousinStoreKeyReq;
    end #derive ::> idDesignReq;
  }

  // 14.7 also traces to the owner decision 2026-11-02 (handles only for the
  // LLM-facing MCP surface; real ids on the developer surface, 14.8).
  #derivation connection deriveAgentHandlesFromIdDesign {
    end #original ::> idDesignReq;
    end #derive ::> agentHandlesNotIdsReq;
  }

  #derivation connection deriveDeveloperSurfaceFromIdDesign {
    end #original ::> idDesignReq;
    end #derive ::> developerSurfaceRealIdsReq;
  }

  #derivation connection deriveValueCapFromStoreCaps {
    end #original ::> storeResourceCapsReq;
    end #derive ::> valueCap32kReq;
  }

  #derivation connection deriveTotalBytesCapFromCaps {
    end #original ::> storeResourceCapsReq;
    end #original ::> raisableSessionRecordCapReq;
    end #original ::> valueCap32kReq;
    end #derive ::> sessionTotalBytesCapReq;
  }

  #derivation connection deriveIncrementalBudgetFromTotalBytesCap {
    end #original ::> sessionTotalBytesCapReq;
    end #original ::> bypassPathCapsReq;
    end #derive ::> incrementalByteBudgetReq;
  }

  // PROXY nodes: from the mission, the node/edge graph and the session handle
  #derivation connection deriveProxyNodesFromMission {
    end #original ::> missionReq;
    end #original ::> memoryNetGraphReq;
    end #original ::> sessionAsSsotHandleReq;
    end #derive ::> proxyNodesReq;
  }

  #derivation connection deriveLawTagRemoved {
    end #original ::> lawTagRemovedReq;
    end #derive ::> noBuiltInLawTagReq;
    end #derive ::> lawOldRowsDroppedOnLoadReq;
    end #derive ::> lawOneCountedDropNoticeReq;
    end #derive ::> newLawWriteRefusedReq;
    end #derive ::> noLawSpecialCaseReq;
  }

  #derivation connection deriveUserLessonsFromMission {
    end #original ::> missionReq;
    end #derive ::> userLessonsReq;
  }

  #derivation connection deriveUserLessonsLeaves {
    end #original ::> userLessonsReq;
    end #derive ::> keepPassLessonsReq;
    end #derive ::> nextPassStartsFromKeptGraphReq;
    end #derive ::> graphGrowsAcrossPassesReq;
    end #derive ::> keptGraphSurvivesRestartReq;
    end #derive ::> recallExpiredGraphReq;
    end #derive ::> ownGraphApartFromOtherProductsReq;
    end #derive ::> ownGraphKeptFromUngrantedCallersReq;
    end #derive ::> sameOnBothDeploymentsReq;
    end #derive ::> onlineAccessThroughGatewayReq;
    end #derive ::> localGraphDirectAccessReq;
    end #derive ::> graphDeliveryToUserReq;
    end #derive ::> moveLessonsBetweenLocalAndOnlineReq;
  }

  #derivation connection derivePerformWellFromMission {
    end #original ::> missionReq;
    end #derive ::> performWellReq;
  }

  #derivation connection derivePerformWellLeaves {
    end #original ::> performWellReq;
    end #derive ::> boundedReadLatencyReq;
    end #derive ::> writeLatencyReq;
    end #derive ::> throughputUnderLoadReq;
    end #derive ::> keptGraphLoadTimeReq;
    end #derive ::> boundedCostReadsReq;
    end #derive ::> changesMatchModelReq;
    end #derive ::> checkedSimpleChangesReq;
  }

  #derivation connection deriveTokenEfficientContextFromMission {
    end #original ::> missionReq;
    end #derive ::> tokenEfficientContextReq;
  }

  #derivation connection deriveTokenEfficientContextLeaves {
    end #original ::> tokenEfficientContextReq;
    end #derive ::> neededSubgraphOnlyReq;
    end #derive ::> continueCutReadReq;
    end #derive ::> replySizeBudgetReq;
    end #derive ::> replySizeReportedReq;
    end #derive ::> contextByElementOrDecisionReq;
    end #derive ::> compactTextFormReq;
  }

  #derivation connection deriveGraphRecordEngineFromMission {
    end #original ::> missionReq;
    end #derive ::> graphRecordEngineReq;
  }

  #derivation connection deriveGraphRecordEngineLeaves {
    end #original ::> graphRecordEngineReq;
    end #derive ::> durableWriteAckReq;
    end #derive ::> perSessionDurabilityReq;
    end #derive ::> asOfRevisionReadReq;
    end #derive ::> durableOperationLogReq;
    end #derive ::> stablePagingCursorReq;
    end #derive ::> canonicalDeskCapacityReq;
    end #derive ::> deskSplitAcrossSessionsReq;
    end #derive ::> typedCrossSessionEdgeReq;
    end #derive ::> crossSessionEdgeTraversalReq;
    end #derive ::> crossSessionFarEndChecksReq;
    end #derive ::> crossSessionEdgeExpiryReq;
    end #derive ::> crossSessionEdgeWriteCheckReq;
    end #derive ::> crossSessionEdgePersistenceReq;
    end #derive ::> crossSessionEdgesAsOfReq;
    end #derive ::> restoreDrillReq;
    end #derive ::> rollbackReadabilityReq;
    end #derive ::> splitDeskAtomicCommitReq;
  }

  #derivation connection deriveGraphNativeDesksFromMission {
    end #original ::> missionReq;
    end #derive ::> graphNativeDesksReq;
  }

  #derivation connection deriveGraphNativeDesksLeaves {
    end #original ::> graphNativeDesksReq;
    end #derive ::> historySurvivesSessionEndReq;
    end #derive ::> permanentRecordLifecycleReq;
    end #derive ::> semanticOperationRecordReq;
    end #derive ::> readOperationHistoryReq;
    end #derive ::> namedRevisionLabelsReq;
    end #derive ::> compactionKeepsNamedRevisionsReq;
    end #derive ::> historyRetentionAndPurgeReq;
    end #derive ::> historyRedactionReq;
    end #derive ::> perAccountEncryptionAtRestReq;
    end #derive ::> expectedRevisionWriteReq;
    end #derive ::> netChangesSinceRevisionReq;
    end #derive ::> stableIdNotRenamedReq;
    end #derive ::> engineEnforcedUniqueKeyReq;
    end #derive ::> largeValueStoredOrReferencedReq;
    end #derive ::> globalRevisionReq;
    end #derive ::> asOfOnReadListReq;
    end #derive ::> rangeIndexReq;
    end #derive ::> signedEventKeptUnchangedReq;
    end #derive ::> signedEventChangeRefusedReq;
    end #derive ::> namedDiscoverableSessionsReq;
    end #derive ::> tenantAndProjectAccessReq;
    end #derive ::> scaleAtLargeSessionsReq;
    end #derive ::> traversalDepthThirtyTwoReq;
    end #derive ::> incrementalDurableWriteReq;
    end #derive ::> tombstoneSurvivesRestoreReq;
  }

  // --- Goldfish caller assumption traces (MN-ASM-01, #378) ---
  // Each engine requirement that answers the goldfish caller assumption
  // traces to it by a plain dependency goldfishTrace_<leaf>, from the
  // requirement to the assumption. A trace, not a satisfy and not a
  // derivation; the assumption is not a requirement.
  dependency goldfishTrace_10_1
    from MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_1_NoChatAsDurableStore
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): memory lives in the session, not in chat. */
  }
  dependency goldfishTrace_10_2
    from MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_2_PinMapMustFitContext
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): bounded read. */
  }
  dependency goldfishTrace_04_3
    from MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): bounded read. */
  }
  dependency goldfishTrace_04_6
    from MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): bounded read. */
  }
  dependency goldfishTrace_05_2
    from MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): bounded read. */
  }
  dependency goldfishTrace_02_8
    from MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): stable identity. */
  }
  dependency goldfishTrace_14_4
    from MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_4_IdIndexAndLinearLoad
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): stable identity. */
  }
  dependency goldfishTrace_01_4
    from MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): disk-backed session. */
  }
  dependency goldfishTrace_01_9
    from MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): disk-backed session. */
  }
  dependency goldfishTrace_06_17
    from MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_17_RestartRestoreNewestSet
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): disk-backed session. */
  }
  dependency goldfishTrace_06_20
    from MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_ASM_01_GoldfishCaller {
    doc /* Traces to MN-ASM-01 (goldfish caller): disk-backed session. */
  }

  // --- Platform step SM-R-6 reuse traces (inkmirage-platform@426cfa56 SM-R-6) ---
  // Each new MN-REQ-17 leaf traces to the existing requirements it
  // reuses by a plain dependency platformTrace_NN, from the new leaf to
  // the reused requirement. A trace, not a derivation.
  dependency platformTrace_01
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_1_KeepPassLessonsInOwnGraph
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_1_NamedSessions {
    doc /* Reuses MN-REQ-01.1 for inkmirage-platform@426cfa56 SM-R-6: named sessions keep state across turns. */
  }
  dependency platformTrace_02
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_1_KeepPassLessonsInOwnGraph
    to MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_2_NodesHoldAtomisedFacts {
    doc /* Reuses MN-REQ-02.2 for inkmirage-platform@426cfa56 SM-R-6: lessons kept as atomised facts. */
  }
  dependency platformTrace_03
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_1_KeepPassLessonsInOwnGraph
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_1_NoChatAsDurableStore {
    doc /* Reuses MN-REQ-10.1 for inkmirage-platform@426cfa56 SM-R-6: the kept lessons live in the graph, not in chat. */
  }
  dependency platformTrace_04
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_2_NextPassStartsFromKeptGraph
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_1_AnchoredPinMap {
    doc /* Reuses MN-REQ-04.1 for inkmirage-platform@426cfa56 SM-R-6: bounded pin map draws on the kept graph. */
  }
  dependency platformTrace_05
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_2_NextPassStartsFromKeptGraph
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind {
    doc /* Reuses MN-REQ-04.6 for inkmirage-platform@426cfa56 SM-R-6: cue list seeds the recall. */
  }
  dependency platformTrace_06
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_2_NextPassStartsFromKeptGraph
    to MN_REQ_00_MissionBridge::MN_REQ_13_RecallCommit::MN_REQ_13_1_TwoOperators {
    doc /* Reuses MN-REQ-13.1 for inkmirage-platform@426cfa56 SM-R-6: Recall(q) draws on the session graph. */
  }
  dependency platformTrace_07
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_2_NextPassStartsFromKeptGraph
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for inkmirage-platform@426cfa56 SM-R-6: a lesson linked in another session is followed one hop. */
  }
  dependency platformTrace_08
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_2_NextPassStartsFromKeptGraph
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk {
    doc /* Reuses MN-REQ-15.1 for inkmirage-platform@426cfa56 SM-R-6: bounded walk across the user's sessions. */
  }
  dependency platformTrace_09
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_3_GraphGrowsAcrossPasses
    to MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_1_AddFailsIfExists {
    doc /* Reuses MN-REQ-03.1 for inkmirage-platform@426cfa56 SM-R-6: a new fact is added as a new element. */
  }
  dependency platformTrace_10
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_3_GraphGrowsAcrossPasses
    to MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_3_NoSilentUpsert {
    doc /* Reuses MN-REQ-03.3 for inkmirage-platform@426cfa56 SM-R-6: a later write does not silently replace a kept fact. */
  }
  dependency platformTrace_11
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_3_GraphGrowsAcrossPasses
    to MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_5_SameBatchSetsKeepEarlierSets {
    doc /* Reuses MN-REQ-03.5 for inkmirage-platform@426cfa56 SM-R-6: later writes in a batch keep earlier writes. */
  }
  dependency platformTrace_12
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_4_KeptGraphSurvivesRestart
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot {
    doc /* Reuses MN-REQ-01.4 for inkmirage-platform@426cfa56 SM-R-6: durable snapshot. */
  }
  dependency platformTrace_13
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_4_KeptGraphSurvivesRestart
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot {
    doc /* Reuses MN-REQ-01.5 for inkmirage-platform@426cfa56 SM-R-6: restore from snapshot. */
  }
  dependency platformTrace_14
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_4_KeptGraphSurvivesRestart
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_17_RestartRestoreNewestSet {
    doc /* Reuses MN-REQ-06.17 for inkmirage-platform@426cfa56 SM-R-6: restart restores the newest saved set. */
  }
  dependency platformTrace_15
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_4_KeptGraphSurvivesRestart
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist {
    doc /* Reuses MN-REQ-06.20 for inkmirage-platform@426cfa56 SM-R-6: live persistence across restart. */
  }
  dependency platformTrace_16
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_5_RecallExpiredGraphForNextPass
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps {
    doc /* Reuses MN-REQ-01.3 for inkmirage-platform@426cfa56 SM-R-6: expire-save keeps an expired session on disk. */
  }
  dependency platformTrace_17
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_5_RecallExpiredGraphForNextPass
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot {
    doc /* Reuses MN-REQ-01.5 for inkmirage-platform@426cfa56 SM-R-6: restore from snapshot. */
  }
  dependency platformTrace_18
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_5_RecallExpiredGraphForNextPass
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore {
    doc /* Reuses MN-REQ-06.27 for inkmirage-platform@426cfa56 SM-R-6: recall of an expired session. */
  }
  dependency platformTrace_19
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_6_OwnGraphApartFromOtherProducts
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for inkmirage-platform@426cfa56 SM-R-6: product namespace keeps sessions apart. */
  }
  dependency platformTrace_20
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_7_OwnGraphKeptFromUngrantedCallers
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for inkmirage-platform@426cfa56 SM-R-6: the calling product reaches online sessions through the gateway; the product separates users. */
  }
  dependency platformTrace_21
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_8_SameKeepAndStartOnBothDeployments
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_1_InProcessPrimary {
    doc /* Reuses MN-REQ-06.1 for inkmirage-platform@426cfa56 SM-R-6: in-process binding on the user's PC. */
  }
  dependency platformTrace_22
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_8_SameKeepAndStartOnBothDeployments
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for inkmirage-platform@426cfa56 SM-R-6: online products reach serve through the gateway. */
  }
  dependency platformTrace_23
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_9_OnlineAccessThroughProductGateway
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for inkmirage-platform@426cfa56 SM-R-6: online products reach serve through the authenticated gateway. */
  }
  dependency platformTrace_24
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_9_OnlineAccessThroughProductGateway
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_22_OneFrontDesk {
    doc /* Reuses MN-REQ-06.22 for inkmirage-platform@426cfa56 SM-R-6: one front desk for online access. */
  }
  dependency platformTrace_25
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_10_LocalGraphDirectAccess
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_1_InProcessPrimary {
    doc /* Reuses MN-REQ-06.1 for inkmirage-platform@426cfa56 SM-R-6: direct in-process binding on the user's PC. */
  }
  dependency platformTrace_26
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_11_GraphDeliveryToUser
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for inkmirage-platform@426cfa56 SM-R-6: online products deliver the user's graph through the gateway. */
  }
  dependency platformTrace_27
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_11_GraphDeliveryToUser
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_1_InProcessPrimary {
    doc /* Reuses MN-REQ-06.1 for inkmirage-platform@426cfa56 SM-R-6: systemiragian delivers the user's graph from the local MemNet. */
  }
  dependency platformTrace_28
    from MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_12_MoveLessonsBetweenLocalAndOnline
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for inkmirage-platform@426cfa56 SM-R-6: lessons reach the online graph through a product and the gateway. */
  }
  dependency platformTrace_29
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_1_BoundedReadLatency
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_1_AnchoredPinMap {
    doc /* Reuses MN-REQ-04.1 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded read latency. */
  }
  dependency platformTrace_30
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_1_BoundedReadLatency
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind {
    doc /* Reuses MN-REQ-04.6 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded read latency. */
  }
  dependency platformTrace_31
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_1_BoundedReadLatency
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_15_DeclaredLocatorIndex {
    doc /* Reuses MN-REQ-04.15 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded read latency. */
  }
  dependency platformTrace_32
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_1_BoundedReadLatency
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_4_IdIndexAndLinearLoad {
    doc /* Reuses MN-REQ-14.4 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded read latency. */
  }
  dependency platformTrace_33
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_2_WriteLatency
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_12_IncrementalByteBudget {
    doc /* Reuses MN-REQ-14.12 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: write latency. */
  }
  dependency platformTrace_34
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_2_WriteLatency
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist {
    doc /* Reuses MN-REQ-06.20 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: write latency. */
  }
  dependency platformTrace_35
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_3_ThroughputUnderLoad
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_13_ServeRequestIsolation {
    doc /* Reuses MN-REQ-06.13 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: read throughput under load. */
  }
  dependency platformTrace_36
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_3_ThroughputUnderLoad
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_23_ServeLoadReport {
    doc /* Reuses MN-REQ-06.23 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: read throughput under load. */
  }
  dependency platformTrace_37
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_3_ThroughputUnderLoad
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_24_CapacityAwarePlacement {
    doc /* Reuses MN-REQ-06.24 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: read throughput under load. */
  }
  dependency platformTrace_38
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_4_KeptGraphLoadTime
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_5_LoadSessionSnapshot {
    doc /* Reuses MN-REQ-01.5 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: kept graph load time. */
  }
  dependency platformTrace_39
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_4_KeptGraphLoadTime
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_4_IdIndexAndLinearLoad {
    doc /* Reuses MN-REQ-14.4 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: kept graph load time. */
  }
  dependency platformTrace_40
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_1_AnchoredPinMap {
    doc /* Reuses MN-REQ-04.1 for inkmirage-platform@d909f319 SM-R-9: needed subgraph only. */
  }
  dependency platformTrace_41
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps {
    doc /* Reuses MN-REQ-04.3 for inkmirage-platform@d909f319 SM-R-9: needed subgraph only. */
  }
  dependency platformTrace_42
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_13_PinMapRelationAndDirectionFilters {
    doc /* Reuses MN-REQ-04.13 for inkmirage-platform@d909f319 SM-R-9: needed subgraph only. */
  }
  dependency platformTrace_43
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_14_PinMapShortestPath {
    doc /* Reuses MN-REQ-04.14 for inkmirage-platform@d909f319 SM-R-9: needed subgraph only. */
  }
  dependency platformTrace_44
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly
    to MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps {
    doc /* Reuses MN-REQ-05.2 for inkmirage-platform@d909f319 SM-R-9: needed subgraph only. */
  }
  dependency platformTrace_45
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_14_BoundedGqlRead {
    doc /* Reuses MN-REQ-14.14 for inkmirage-platform@d909f319 SM-R-9: needed subgraph only. */
  }
  dependency platformTrace_46
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_2_ContinueCutRead
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_13_PagingCursor {
    doc /* Reuses MN-REQ-14.13 for inkmirage-platform@d909f319 SM-R-9: continue a cut read. */
  }
  dependency platformTrace_47
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_3_ReplySizeBudget
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps {
    doc /* Reuses MN-REQ-04.3 for inkmirage-platform@d909f319 SM-R-9: reply size limit. */
  }
  dependency platformTrace_48
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_3_ReplySizeBudget
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_2_PinMapMustFitContext {
    doc /* Reuses MN-REQ-10.2 for inkmirage-platform@d909f319 SM-R-9: reply size limit. */
  }
  dependency platformTrace_49
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_3_ReplySizeBudget
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_14_BoundedGqlRead {
    doc /* Reuses MN-REQ-14.14 for inkmirage-platform@d909f319 SM-R-9: reply size limit. */
  }
  dependency platformTrace_50
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_3_ReplySizeBudget
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk {
    doc /* Reuses MN-REQ-15.1 for inkmirage-platform@d909f319 SM-R-9: reply size limit. */
  }
  dependency platformTrace_51
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_4_ReplySizeReported
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_2_PinMapMustFitContext {
    doc /* Reuses MN-REQ-10.2 for inkmirage-platform@d909f319 SM-R-9: reply size reported. */
  }
  dependency platformTrace_52
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_5_ContextByElementOrDecision
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_6_BoundedMatchFind {
    doc /* Reuses MN-REQ-04.6 for inkmirage-platform@d909f319 SM-R-9: context by element or decision. */
  }
  dependency platformTrace_53
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_5_ContextByElementOrDecision
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_8_CueMultiRootHonest {
    doc /* Reuses MN-REQ-04.8 for inkmirage-platform@d909f319 SM-R-9: context by element or decision. */
  }
  dependency platformTrace_54
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_5_ContextByElementOrDecision
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_15_DeclaredLocatorIndex {
    doc /* Reuses MN-REQ-04.15 for inkmirage-platform@d909f319 SM-R-9: context by element or decision. */
  }
  dependency platformTrace_55
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_5_ContextByElementOrDecision
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk {
    doc /* Reuses MN-REQ-15.1 for inkmirage-platform@d909f319 SM-R-9: context by element or decision. */
  }
  dependency platformTrace_56
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_5_ContextByElementOrDecision
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_1_NoChatAsDurableStore {
    doc /* Reuses MN-REQ-10.1 for inkmirage-platform@d909f319 SM-R-9: context by element or decision. */
  }
  dependency platformTrace_57
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_6_CompactTextForm
    to MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_2_LlmFriendlyMcp {
    doc /* Reuses MN-REQ-08.2 for inkmirage-platform@d909f319 SM-R-9: compact text form. */
  }
  dependency platformTrace_58
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_6_CompactTextForm
    to MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_9_PinMapEmitSameAsMutate {
    doc /* Reuses MN-REQ-08.9 for inkmirage-platform@d909f319 SM-R-9: compact text form. */
  }
  dependency platformTrace_59
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_6_CompactTextForm
    to MN_REQ_00_MissionBridge::MN_REQ_08_AgentIoGrammar::MN_REQ_08_10_PinMapEdgeProperties {
    doc /* Reuses MN-REQ-08.10 for inkmirage-platform@d909f319 SM-R-9: compact text form. */
  }
  dependency platformTrace_60
    from MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_6_CompactTextForm
    to MN_REQ_00_MissionBridge::MN_REQ_10_LlmPropertiesAndLimits::MN_REQ_10_3_MinimiseTokenRoundTrips {
    doc /* Reuses MN-REQ-10.3 for inkmirage-platform@d909f319 SM-R-9: compact text form. */
  }
  dependency platformTrace_61
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_5_BoundedCostReads
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_3_PinMapDepthAndRowCaps {
    doc /* Reuses MN-REQ-04.3 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded cost reads. */
  }
  dependency platformTrace_62
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_5_BoundedCostReads
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_15_DeclaredLocatorIndex {
    doc /* Reuses MN-REQ-04.15 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded cost reads. */
  }
  dependency platformTrace_63
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_5_BoundedCostReads
    to MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_2_QueryFanoutCaps {
    doc /* Reuses MN-REQ-05.2 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded cost reads. */
  }
  dependency platformTrace_64
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_5_BoundedCostReads
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_4_IdIndexAndLinearLoad {
    doc /* Reuses MN-REQ-14.4 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded cost reads. */
  }
  dependency platformTrace_65
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_5_BoundedCostReads
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_14_BoundedGqlRead {
    doc /* Reuses MN-REQ-14.14 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: bounded cost reads. */
  }
  dependency platformTrace_66
    from MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_6_ChangesMatchModel
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_7_SsotToCodeAllocate {
    doc /* Reuses MN-REQ-06.7 for inkmirage-platform@915953049ac9a1c95190e829846f5c24287cefaf SM-R-8 performWell: changes match the saved model. */
  }

  // --- Graph record engine reuse traces (SysMLEdge graph-as-record decision, 2026-12-31) ---
  // Each new MN-REQ-20 leaf traces to the existing requirements it
  // reuses by a plain dependency graphRecordTrace_NN, from the new leaf to
  // the reused requirement. A trace, not a derivation.
  dependency graphRecordTrace_01
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_1_DurableWriteAcknowledgement
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist {
    doc /* Reuses MN-REQ-06.20 for the SysMLEdge graph-as-record decision, 2026-12-31: write acknowledged only when durable. */
  }
  dependency graphRecordTrace_02
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_1_DurableWriteAcknowledgement
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_4_KeptGraphSurvivesRestart {
    doc /* Reuses MN-REQ-17.4 for the SysMLEdge graph-as-record decision, 2026-12-31: write acknowledged only when durable. */
  }
  dependency graphRecordTrace_05
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_11_SessionCopy {
    doc /* Reuses MN-REQ-01.11 for the SysMLEdge graph-as-record decision, 2026-12-31: read the graph as of a named revision. */
  }
  dependency graphRecordTrace_06
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist {
    doc /* Reuses MN-REQ-06.20 for the SysMLEdge graph-as-record decision, 2026-12-31: durable replayable log of mutations. */
  }
  dependency graphRecordTrace_07
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot {
    doc /* Reuses MN-REQ-01.4 for the SysMLEdge graph-as-record decision, 2026-12-31: durable replayable log of mutations. */
  }
  dependency graphRecordTrace_08
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_5_StablePagingCursor
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_13_PagingCursor {
    doc /* Reuses MN-REQ-14.13 for the SysMLEdge graph-as-record decision, 2026-12-31: cursor stays usable across writes, restart and restore. */
  }
  dependency graphRecordTrace_09
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_5_StablePagingCursor
    to MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_2_ContinueCutRead {
    doc /* Reuses MN-REQ-19.2 for the SysMLEdge graph-as-record decision, 2026-12-31: cursor stays usable across writes, restart and restore. */
  }
  dependency graphRecordTrace_10
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_6_CanonicalDeskCapacity
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_5_RaisableSessionRecordCap {
    doc /* Reuses MN-REQ-14.5 for the SysMLEdge graph-as-record decision, 2026-12-31: canonical desk above the default row cap. */
  }
  dependency graphRecordTrace_11
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_6_CanonicalDeskCapacity
    to MN_REQ_00_MissionBridge::MN_REQ_05_HardCaps::MN_REQ_05_1_StoreResourceCaps {
    doc /* Reuses MN-REQ-05.1 for the SysMLEdge graph-as-record decision, 2026-12-31: canonical desk above the default row cap. */
  }
  dependency graphRecordTrace_12
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_6_CanonicalDeskCapacity
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_10_SessionTotalBytesCap {
    doc /* Reuses MN-REQ-14.10 for the SysMLEdge graph-as-record decision, 2026-12-31: canonical desk above the default row cap. */
  }
  dependency graphRecordTrace_13
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_7_DeskSplitAcrossSessions
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk {
    doc /* Reuses MN-REQ-15.1 for the SysMLEdge graph-as-record decision, 2026-12-31: one desk split across linked sessions. */
  }
  dependency graphRecordTrace_14
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_7_DeskSplitAcrossSessions
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for the SysMLEdge graph-as-record decision, 2026-12-31: one desk split across linked sessions. */
  }
  dependency graphRecordTrace_15
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_8_DurableTypedCrossSessionEdges
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for the SysMLEdge graph-as-record decision, 2026-12-31: durable typed edges between sessions. */
  }
  dependency graphRecordTrace_16
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_8_DurableTypedCrossSessionEdges
    to MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_3_EdgesAreFirstClass {
    doc /* Reuses MN-REQ-02.3 for the SysMLEdge graph-as-record decision, 2026-12-31: durable typed edges between sessions. */
  }
  dependency graphRecordTrace_17
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_9_CrossSessionEdgeTraversal
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk {
    doc /* Reuses MN-REQ-15.1 for the SysMLEdge graph-as-record decision, 2026-12-31: traversal and queries across cross-session edges. */
  }
  dependency graphRecordTrace_18
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_9_CrossSessionEdgeTraversal
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for the SysMLEdge graph-as-record decision, 2026-12-31: traversal and queries across cross-session edges. */
  }
  dependency graphRecordTrace_19
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_10_CrossSessionFarEndChecks
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for the SysMLEdge graph-as-record decision, 2026-12-31: far-end access, retire and delete handled in a defined way. */
  }
  dependency graphRecordTrace_20
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_10_CrossSessionFarEndChecks
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes::MN_REQ_15_1_CrossSessionWalk {
    doc /* Reuses MN-REQ-15.1 for the SysMLEdge graph-as-record decision, 2026-12-31: far-end access, retire and delete handled in a defined way. */
  }
  dependency graphRecordTrace_21
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_10_CrossSessionFarEndChecks
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_7_OwnGraphKeptFromUngrantedCallers {
    doc /* Reuses MN-REQ-17.7 for the SysMLEdge graph-as-record decision, 2026-12-31: far-end access, retire and delete handled in a defined way. */
  }
  dependency graphRecordTrace_22
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_10_CrossSessionFarEndChecks
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_9_OnlineAccessThroughProductGateway {
    doc /* Reuses MN-REQ-17.9 for the SysMLEdge graph-as-record decision, 2026-12-31: far-end access, retire and delete handled in a defined way. */
  }
  dependency graphRecordTrace_23
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_10_CrossSessionFarEndChecks
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for the SysMLEdge graph-as-record decision, 2026-12-31: far-end access, retire and delete handled in a defined way. */
  }
  dependency graphRecordTrace_24
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_11_CrossSessionEdgeExpiry
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps {
    doc /* Reuses MN-REQ-01.3 for the SysMLEdge graph-as-record decision, 2026-12-31: edges when a session expires, is expire-saved or deleted. */
  }
  dependency graphRecordTrace_25
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_11_CrossSessionEdgeExpiry
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_5_RecallExpiredGraphForNextPass {
    doc /* Reuses MN-REQ-17.5 for the SysMLEdge graph-as-record decision, 2026-12-31: edges when a session expires, is expire-saved or deleted. */
  }
  dependency graphRecordTrace_26
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_11_CrossSessionEdgeExpiry
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_27_SharedExpiredSessionStore {
    doc /* Reuses MN-REQ-06.27 for the SysMLEdge graph-as-record decision, 2026-12-31: edges when a session expires, is expire-saved or deleted. */
  }
  dependency graphRecordTrace_27
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_11_CrossSessionEdgeExpiry
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for the SysMLEdge graph-as-record decision, 2026-12-31: edges when a session expires, is expire-saved or deleted. */
  }
  dependency graphRecordTrace_28
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_12_CrossSessionEdgeWriteCheck
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for the SysMLEdge graph-as-record decision, 2026-12-31: edge write checks both ends, all or nothing. */
  }
  dependency graphRecordTrace_29
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_12_CrossSessionEdgeWriteCheck
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_9_OnlineAccessThroughProductGateway {
    doc /* Reuses MN-REQ-17.9 for the SysMLEdge graph-as-record decision, 2026-12-31: edge write checks both ends, all or nothing. */
  }
  dependency graphRecordTrace_30
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_13_CrossSessionEdgePersistence
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_4_SaveSessionSnapshot {
    doc /* Reuses MN-REQ-01.4 for the SysMLEdge graph-as-record decision, 2026-12-31: edges kept in checkpoint, persist, expire-save and backup. */
  }
  dependency graphRecordTrace_31
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_13_CrossSessionEdgePersistence
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_9_SnapshotLosslessRoundTrip {
    doc /* Reuses MN-REQ-01.9 for the SysMLEdge graph-as-record decision, 2026-12-31: edges kept in checkpoint, persist, expire-save and backup. */
  }
  dependency graphRecordTrace_32
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_13_CrossSessionEdgePersistence
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_15_ServeCheckpoint {
    doc /* Reuses MN-REQ-06.15 for the SysMLEdge graph-as-record decision, 2026-12-31: edges kept in checkpoint, persist, expire-save and backup. */
  }
  dependency graphRecordTrace_33
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_13_CrossSessionEdgePersistence
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_16_SnapshotAcl {
    doc /* Reuses MN-REQ-06.16 for the SysMLEdge graph-as-record decision, 2026-12-31: edges kept in checkpoint, persist, expire-save and backup. */
  }
  dependency graphRecordTrace_34
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_13_CrossSessionEdgePersistence
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_17_RestartRestoreNewestSet {
    doc /* Reuses MN-REQ-06.17 for the SysMLEdge graph-as-record decision, 2026-12-31: edges kept in checkpoint, persist, expire-save and backup. */
  }
  dependency graphRecordTrace_35
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_13_CrossSessionEdgePersistence
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist {
    doc /* Reuses MN-REQ-06.20 for the SysMLEdge graph-as-record decision, 2026-12-31: edges kept in checkpoint, persist, expire-save and backup. */
  }
  dependency graphRecordTrace_36
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_14_CrossSessionEdgesAsOfRevision
    to MN_REQ_00_MissionBridge::MN_REQ_15_ProxyNodes {
    doc /* Reuses MN-REQ-15 for the SysMLEdge graph-as-record decision, 2026-12-31: cross-session edges in as-of-revision reads. */
  }
  dependency graphRecordTrace_37
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_15_RestoreDrillBeforeGoLive
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_15_ServeCheckpoint {
    doc /* Reuses MN-REQ-06.15 for the SysMLEdge graph-as-record decision, 2026-12-31: restore drill before go-live. */
  }
  dependency graphRecordTrace_38
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_15_RestoreDrillBeforeGoLive
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_17_RestartRestoreNewestSet {
    doc /* Reuses MN-REQ-06.17 for the SysMLEdge graph-as-record decision, 2026-12-31: restore drill before go-live. */
  }
  dependency graphRecordTrace_39
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_16_RollbackReadability
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_14_SafeServeUpgrade {
    doc /* Reuses MN-REQ-06.14 for the SysMLEdge graph-as-record decision, 2026-12-31: rollback keeps sessions readable. */
  }
  dependency graphRecordTrace_40
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_16_RollbackReadability
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_16_SnapshotAcl {
    doc /* Reuses MN-REQ-06.16 for the SysMLEdge graph-as-record decision, 2026-12-31: rollback keeps sessions readable. */
  }
  dependency graphRecordTrace_41
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for the SysMLEdge graph-as-record decision, 2026-12-31: one atomic commit and one revision for a split desk. */
  }
  dependency graphRecordTrace_42
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for the SysMLEdge graph-as-record decision, 2026-12-31: one atomic commit and one revision for a split desk. */
  }
  dependency graphRecordTrace_43
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_7_DeskSplitAcrossSessions {
    doc /* Reuses MN-REQ-20.7 for the SysMLEdge graph-as-record decision, 2026-12-31: one atomic commit and one revision for a split desk. */
  }
  dependency graphRecordTrace_44
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_12_CrossSessionEdgeWriteCheck {
    doc /* Reuses MN-REQ-20.12 for the SysMLEdge graph-as-record decision, 2026-12-31: one atomic commit and one revision for a split desk. */
  }
  dependency graphRecordTrace_45
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit
    to MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate {
    doc /* Reuses the all-or-nothing mutate of MN-REQ-03 for the SysMLEdge graph-as-record decision, 2026-12-31: one atomic commit and one revision for a split desk. */
  }
  dependency graphRecordTrace_46
    from MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit
    to MemNetImplementation::MutateGateMod {
    doc /* Reuses the all-or-nothing mutate of MutateGateMod for the SysMLEdge graph-as-record decision, 2026-12-31: one atomic commit and one revision for a split desk. */
  }

  // --- Graph-native desks reuse traces (inkmirage-platform@360b1e9d SM-R-10 to SM-R-17) ---
  // Each new MN-REQ-21 leaf traces to the existing requirements it
  // reuses by a plain dependency graphNativeTrace_NN, from the new leaf to
  // the reused requirement. A trace, not a derivation.
  dependency graphNativeTrace_01
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_1_HistorySurvivesSessionEnd
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 1. */
  }
  dependency graphNativeTrace_02
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_1_HistorySurvivesSessionEnd
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 1. */
  }
  dependency graphNativeTrace_03
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_1_HistorySurvivesSessionEnd
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_5_RecallExpiredGraphForNextPass {
    doc /* Reuses MN-REQ-17.5 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 1. */
  }
  dependency graphNativeTrace_04
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_1_HistorySurvivesSessionEnd
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps {
    doc /* Reuses MN-REQ-01.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 1. */
  }
  dependency graphNativeTrace_05
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_2_PermanentRecordLifecycle
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_3_SessionTtlAndCaps {
    doc /* Reuses MN-REQ-01.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 1. */
  }
  dependency graphNativeTrace_06
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_2_PermanentRecordLifecycle
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_4_KeptGraphSurvivesRestart {
    doc /* Reuses MN-REQ-17.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 1. */
  }
  dependency graphNativeTrace_07
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_3_SemanticOperationRecord
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 2. */
  }
  dependency graphNativeTrace_08
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_4_ReadOperationHistory
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 2. */
  }
  dependency graphNativeTrace_09
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_4_ReadOperationHistory
    to MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly {
    doc /* Reuses MN-REQ-19.1 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 2. */
  }
  dependency graphNativeTrace_10
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_5_NamedRevisionLabels
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 3. */
  }
  dependency graphNativeTrace_11
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_6_CompactionKeepsNamedRevisions
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 3. */
  }
  dependency graphNativeTrace_12
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_7_HistoryRetentionAndPurge
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 4. */
  }
  dependency graphNativeTrace_13
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_7_HistoryRetentionAndPurge
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 4. */
  }
  dependency graphNativeTrace_14
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_8_HistoryRedaction
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 4. */
  }
  dependency graphNativeTrace_15
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_8_HistoryRedaction
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 4. */
  }
  dependency graphNativeTrace_16
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_9_PerAccountEncryptionAtRest
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_7_OwnGraphKeptFromUngrantedCallers {
    doc /* Reuses MN-REQ-17.7 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 4. */
  }
  dependency graphNativeTrace_17
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_9_PerAccountEncryptionAtRest
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_16_SnapshotAcl {
    doc /* Reuses MN-REQ-06.16 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 4. */
  }
  dependency graphNativeTrace_18
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_10_ExpectedRevisionWrite
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 6. */
  }
  dependency graphNativeTrace_19
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_10_ExpectedRevisionWrite
    to MN_REQ_00_MissionBridge::MN_REQ_03_StrictMutate::MN_REQ_03_5_SameBatchSetsKeepEarlierSets {
    doc /* Reuses MN-REQ-03.5 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 6. */
  }
  dependency graphNativeTrace_20
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_11_NetChangesSinceRevision
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 7. */
  }
  dependency graphNativeTrace_21
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_11_NetChangesSinceRevision
    to MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_1_NeededSubgraphOnly {
    doc /* Reuses MN-REQ-19.1 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 7. */
  }
  dependency graphNativeTrace_22
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_12_StableIdNotRenamed
    to MN_REQ_00_MissionBridge::MN_REQ_02_MemoryNetGraph::MN_REQ_02_8_IdNotRequiredOnWire {
    doc /* Reuses MN-REQ-02.8 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 8. */
  }
  dependency graphNativeTrace_23
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_12_StableIdNotRenamed
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_6_IdDesign {
    doc /* Reuses MN-REQ-14.6 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 8. */
  }
  dependency graphNativeTrace_24
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_13_EngineEnforcedUniqueKey
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_15_DeclaredLocatorIndex {
    doc /* Reuses MN-REQ-04.15 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 8. */
  }
  dependency graphNativeTrace_25
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_13_EngineEnforcedUniqueKey
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_4_IdIndexAndLinearLoad {
    doc /* Reuses MN-REQ-14.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 8. */
  }
  dependency graphNativeTrace_26
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_14_LargeValueStoredOrReferenced
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_9_ValueCap32k {
    doc /* Reuses MN-REQ-14.9 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 9. */
  }
  dependency graphNativeTrace_27
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_14_LargeValueStoredOrReferenced
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_10_SessionTotalBytesCap {
    doc /* Reuses MN-REQ-14.10 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 9. */
  }
  dependency graphNativeTrace_28
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_15_GlobalRevision
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 10. */
  }
  dependency graphNativeTrace_29
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_15_GlobalRevision
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit {
    doc /* Reuses MN-REQ-20.17 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 10. */
  }
  dependency graphNativeTrace_30
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_16_AsOfOnReadList
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_3_AsOfRevisionRead {
    doc /* Reuses MN-REQ-20.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 10. */
  }
  dependency graphNativeTrace_31
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_17_RangeIndex
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_15_DeclaredLocatorIndex {
    doc /* Reuses MN-REQ-04.15 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 11. */
  }
  dependency graphNativeTrace_32
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_17_RangeIndex
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_1_WhereRangeComparison {
    doc /* Reuses MN-REQ-14.1 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 11. */
  }
  dependency graphNativeTrace_33
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_18_SignedEventKeptUnchanged
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_1_DurableWriteAcknowledgement {
    doc /* Reuses MN-REQ-20.1 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 12. */
  }
  dependency graphNativeTrace_34
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_19_SignedEventChangeRefused
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_4_DurableOperationLog {
    doc /* Reuses MN-REQ-20.4 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 12. */
  }
  dependency graphNativeTrace_35
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_20_NamedDiscoverableSessions
    to MN_REQ_00_MissionBridge::MN_REQ_01_SessionLifecycle::MN_REQ_01_1_NamedSessions {
    doc /* Reuses MN-REQ-01.1 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 13. */
  }
  dependency graphNativeTrace_36
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_20_NamedDiscoverableSessions
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_5_RecallExpiredGraphForNextPass {
    doc /* Reuses MN-REQ-17.5 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 13. */
  }
  dependency graphNativeTrace_37
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_21_TenantAndProjectAccess
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_7_OwnGraphKeptFromUngrantedCallers {
    doc /* Reuses MN-REQ-17.7 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 13. */
  }
  dependency graphNativeTrace_38
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_21_TenantAndProjectAccess
    to MN_REQ_00_MissionBridge::MN_REQ_17_UserLessonsInOwnGraph::MN_REQ_17_9_OnlineAccessThroughProductGateway {
    doc /* Reuses MN-REQ-17.9 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 13. */
  }
  dependency graphNativeTrace_39
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_21_TenantAndProjectAccess
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_12_ProductGateway {
    doc /* Reuses MN-REQ-06.12 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 13. */
  }
  dependency graphNativeTrace_40
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_22_ScaleAtLargeSessions
    to MN_REQ_00_MissionBridge::MN_REQ_18_PerformWell::MN_REQ_18_2_WriteLatency {
    doc /* Reuses MN-REQ-18.2 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 14. */
  }
  dependency graphNativeTrace_41
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_22_ScaleAtLargeSessions
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_6_CanonicalDeskCapacity {
    doc /* Reuses MN-REQ-20.6 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 14. */
  }
  dependency graphNativeTrace_42
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_22_ScaleAtLargeSessions
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_7_DeskSplitAcrossSessions {
    doc /* Reuses MN-REQ-20.7 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 14. */
  }
  dependency graphNativeTrace_43
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_23_TraversalDepthThirtyTwo
    to MN_REQ_00_MissionBridge::MN_REQ_04_SliceEconomy::MN_REQ_04_13_PinMapRelationAndDirectionFilters {
    doc /* Reuses MN-REQ-04.13 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 14. */
  }
  dependency graphNativeTrace_44
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_23_TraversalDepthThirtyTwo
    to MN_REQ_00_MissionBridge::MN_REQ_19_TokenEfficientContext::MN_REQ_19_3_ReplySizeBudget {
    doc /* Reuses MN-REQ-19.3 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 14. */
  }
  dependency graphNativeTrace_45
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_24_IncrementalDurableWrite
    to MN_REQ_00_MissionBridge::MN_REQ_06_ProcessBoundary::MN_REQ_06_20_IncrementalLivePersist {
    doc /* Reuses MN-REQ-06.20 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 14. */
  }
  dependency graphNativeTrace_46
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_24_IncrementalDurableWrite
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_1_DurableWriteAcknowledgement {
    doc /* Reuses MN-REQ-20.1 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 14. */
  }
  dependency graphNativeTrace_47
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_25_TombstoneSurvivesRestore
    to MN_REQ_00_MissionBridge::MN_REQ_14_AtelierBoardAsks::MN_REQ_14_6_IdDesign {
    doc /* Reuses MN-REQ-14.6 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 15. */
  }
  dependency graphNativeTrace_48
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks::MN_REQ_21_25_TombstoneSurvivesRestore
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_10_CrossSessionFarEndChecks {
    doc /* Reuses MN-REQ-20.10 for inkmirage-platform@360b1e9d SM-R-10: graph-native desks, need 15. */
  }
  dependency graphNativeTrace_49
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_7_DeskSplitAcrossSessions {
    doc /* Reuses MN-REQ-20.7 for inkmirage-platform@360b1e9d SM-R-10: atomic commits across sessions and durable typed cross-session edges, need 5. */
  }
  dependency graphNativeTrace_50
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_8_DurableTypedCrossSessionEdges {
    doc /* Reuses MN-REQ-20.8 for inkmirage-platform@360b1e9d SM-R-10: atomic commits across sessions and durable typed cross-session edges, need 5. */
  }
  dependency graphNativeTrace_51
    from MN_REQ_00_MissionBridge::MN_REQ_21_GraphNativeDesks
    to MN_REQ_00_MissionBridge::MN_REQ_20_GraphRecordEngine::MN_REQ_20_17_SplitDeskAtomicCommit {
    doc /* Reuses MN-REQ-20.17 for inkmirage-platform@360b1e9d SM-R-10: atomic commits across sessions and durable typed cross-session edges, need 5. */
  }
}
