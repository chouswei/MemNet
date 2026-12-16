/*
  MemNet behaviours - target architecture.
  Session lifecycle; goldfish loop (RelativeSeed → ShapeWalk → Commit);
  TARGET mutate is pattern Commit (CREATE () legal; MERGE/SET/DELETE
  by labels+props); leftover_NEW_mint is leftover 0.9 only;
  pin-map ingest roadmap;
  SessionHandoffById (pass session id, not graph dump);
  SessionImportReceive (lead imports member working memory; ImportGuard);
  Multitask Mode for relevant tasks only (MN-REQ-12).
  Empty-q GoldfishLoop: SessionOutline census of S (0.11 TARGET);
  leftover EvEmptySeedSkip is leftover 0.10 only.
*/
package MemNetBehaviour {
  private import ScalarValues::*;

  // --- Events: session lifecycle ---

  attribute def EvOpenSession {
    doc /* session_open with SchemaSpec / TagMap lines. */
  }
  attribute def EvLoadSnapshot {
    doc /* session_load from SessionSnapshotBlob (MN-REQ-01). */
  }
  attribute def EvCue {
    doc /* Goldfish cue q: codebook tokens into RelativeSeed. */
  }
  attribute def EvSeedReady {
    doc /* RelativeSeed produced non-empty Q of graph elements. */
  }
  attribute def EvCueConflict {
    doc /*
      Recall shaped emit when |Q| > 1: Q listed, cardinality visible,
      CueConflict mark. SHALL NOT pick one root. Not a product command.
    */
  }
  attribute def EvEmptySeedSkip {
    doc /*
      leftover 0.10 empty Q skip ShapeWalk; do not invent a node.
      Not TARGET. TARGET empty q is EvSessionOutline. productCommand=false.
    */
  }
  attribute def EvEmptyCue {
    doc /*
      Empty codebook token q: dark session asks S, not a node.
      TARGET Recall branch = session outline (not skip, not ShapeWalk).
    */
  }
  attribute def EvSessionOutline {
    doc /*
      Teach name = outline. Recall of S with empty q: kinds that exist
      plus a few real nodes of each (actual labels and properties)
      under one hard LIMIT. Browser-shaped. SHALL NOT MATCH a seed
      node, dump edges, absorb, or treat view=shell as this census.
    */
  }
  attribute def EvPeakL {
    doc /*
      Last-resort residual Peak_L cue after a non-empty codebook miss.
      Not empty-q outline. Not default goldfish. Not a third operator.
    */
  }
  attribute def EvShapeWalk {
    doc /* ShapeWalk k-hop from Q under one M; emit shaped subgraph. */
  }
  attribute def EvPinMapRead {
    doc /*
      Fetch shaped pin_map (Recall = RelativeSeed then ShapeWalk, or
      empty-q SessionOutline, or Peak_L last-resort on codebook miss). SHALL NOT require a store-key --anchor
      (leftover_require_anchor is leftover engine). Goldfish IN: X̃ from
      Q, or outline census when q is empty. Same Recall operator as
      BoundedMatchFind MATCH_L.
    */
  }
  attribute def EvWalkRead {
    doc /* query_walk hop lines. */
  }
  attribute def EvMutateGraph {
    doc /*
      add/update become one Commit of GQL (TARGET). GraphElement identity;
      CREATE () legal. leftover_NEW_mint / AssignedIdMap is 0.9 leftover
      engine, not a TARGET product verb. Goldfish OUT: sparse Δ (MUST NOT echo
      the fetched slice; not ImportAbsorb). SameThingAbsorb MAY run as a
      Commit rule after the agent sees CueConflict on find / pin_map emit
      — not inside Recall. Ingest locators are
      properties, not leftover_ingestIsIdRule TARGET. Layer / Tier A
      accept retired (ADR-001 M2).
    */
  }
  attribute def EvSaveSnapshot {
    doc /* session_save to SessionSnapshotBlob. */
  }
  attribute def EvExpireTtl {
    doc /*
      Sliding TTL elapsed. RAM drop unless expire-save is on and the
      snapshot cannot be written: then RAM stays, counts against the
      session cap, and retries warn expire_snapshot_failed until an
      explicit successful save or close. Optional SnapshotStore file
      only when saveOnExpire is configured (MEMNET_SAVE_ON_EXPIRE).
      File stays until the user deletes it. Not Neo4j.
    */
  }
  attribute def EvEvictForCap {
    doc /*
      MN-REQ-05.5 (shipped, unreleased): session cap full on open or
      load, after purge_expired; this live session is the oldest-touched
      evictable victim. The victim lock is taken at pick and held through
      save, drop and registry removal. Save first, then drop from RAM.
    */
  }
  attribute def EvEvictSaved {
    doc /*
      MN-REQ-05.5 (shipped, unreleased): the victim's snapshot is complete
      (temp file, fsync, rename, fsync dir). Only this event drops the victim
      from RAM. Runtime check: tests/test_session_evict.py.
    */
  }
  attribute def EvSetLimits {
    doc /*
      MN-REQ-05.6: session set-limits on a live session, under its exclusive
      lock. All arguments validated first; a refusal changes nothing. On
      success the TTL clock restarts (expires_at = now + ttl) and the cap
      overrides take effect for the next write. The session stays live.
    */
  }
  attribute def EvCloseOrExpire {
    doc /* session_close or TTL purge after optional expire save. */
  }
  attribute def EvSettleRecycle {
    doc /* housekeep settle / mark recyclable / prune. */
  }
  attribute def EvPersistTick {
    doc /*
      MN-REQ-06.20 (PR 3): a persist worker tick finds the session
      dirty (change_count or header fingerprint moved; meta-only after
      META_S; never persisted) and takes the session lock.
    */
  }
  attribute def EvPersistSaved {
    doc /* MN-REQ-06.20 (PR 3): base and MANIFEST renamed and dir fsynced. */
  }
  attribute def EvPersistFailed {
    doc /* MN-REQ-06.20 (PR 3): OSError or snapshot_unsaveable; previous files kept. */
  }
  attribute def EvPersistOversize {
    doc /* MN-REQ-06.20 (PR 3): rows over MEMNET_PERSIST_FULL_MAX_ROWS; a session opted in to the raised row cap (MN-REQ-14.5) is judged against its own cap in force. */
  }
  attribute def EvError {
    doc /* Hard @ERR; command aborts without necessarily closing session. */
  }
  attribute def EvIdsAssigned {
    doc /* leftover_NEW_mint finished (0.9 leftover; not TARGET identity). */
  }
  attribute def EvParseOk {
    doc /* GqlCodec accepted batch (target). */
  }
  attribute def EvCommitOk {
    doc /* GraphStore create/replace succeeded. */
  }
  attribute def EvSameThingAbsorb {
    doc /*
      Agent-gated Commit collapse of two live elements judged the same
      world-thing. Pattern match labels+properties. Not Recall. Distinct
      from ImportAbsorb. Same name is a candidate only.
    */
  }
  attribute def EvPinMapSelect {
    doc /* Begin selective pin projection (MN-REQ-11). */
  }
  attribute def EvPinMapCommit {
    doc /* Commit projected NODE|EDGE pins into GraphStore. */
  }
  attribute def EvPinMapDone {
    doc /* Pin-map ingest/export finished or cancelled. */
  }
  attribute def EvCatalogSnap {
    doc /*
      0.15 Snap(model): mint catalog + package interiors; Commit locators.
      Look remains pin_map. Join remains Path-B Absorb slice. Not Layer.
      Pre-check session and ingest budgets before mint (MN-REQ-11.17.3).
      Grain is package / kind-band / nested package (MN-REQ-11.17.2).
      Same root replaces after commit (MN-REQ-11.17.5).
    */
  }
  attribute def EvCallerGone {
    doc /*
      Serve peer closed, or client wait exceeded, while Catalog
      Snap is still minting. Stop; roll back sessions this call created
      (MN-REQ-11.17.4). Named refuse: caller_gone on serve, serve_timeout
      on the client envelope.
    */
  }
  attribute def EvHandoffSessionId {
    doc /*
      Parent delivers SessionHandoff (SessionCapability sessionId + CallerId;
      optional anchors / writeScope) to a peer. Pass-by-reference for
      MissionWorkingSet SSOT. sessionId MUST NOT dump in chat/queue.
    */
  }
  attribute def EvDumpGraphInChat {
    doc /*
      FORBIDDEN anti-pattern: hand off a full graph dump (or mission SSOT)
      via chat / tool prose instead of session id + re-pin_map.
    */
  }
  attribute def EvImportFromChat {
    doc /*
      FORBIDDEN anti-pattern: import member working memory from chat or tool
      transcripts instead of shared pin_map or WorkingMemorySlice.
    */
  }
  attribute def EvRequestSessionImport {
    doc /*
      Lead issues SessionImportRequest (path B separate sessions). Product
      verb = import — not micro merge=true, not SessionMerge*.
    */
  }
  attribute def EvExportWorkingMemorySlice {
    doc /*
      Member WorkingMemorySliceExport: bounded slice (anchors required,
      budget, LAW excluded). MUST NOT be a whole-store dump. LLM MAY choose
      anchors.
    */
  }
  attribute def EvGuardReviewSlice {
    doc /*
      ImportGuard soft-reviews WorkingMemorySlice before ImportAbsorb:
      scope fit, junk trim (subtractive), invented ids, size/settle noise,
      optional keep-vs-remint advice.
    */
  }
  attribute def EvGuardAllow {
    doc /* ImportGuardDecision outcome=allow; proceed to ImportAbsorb. */
  }
  attribute def EvGuardTrim {
    doc /*
      ImportGuardDecision outcome=trim (subtractive keep_ids); ImportAbsorb
      imports reduced slice. Decision atoms — not guard chat as SSOT.
    */
  }
  attribute def EvGuardReject {
    doc /* ImportGuardDecision outcome=reject; no lead mutate. */
  }
  attribute def EvGuardSkip {
    doc /*
      Host disables ImportGuard (GuardPassthrough); slice proceeds to
      ImportAbsorb without ImportGuardDecision. Path A never uses this.
    */
  }
  attribute def EvImportWorkingMemorySlice {
    doc /*
      Lead ImportAbsorb under id_policy keep|reject|remint (TARGET keep =
      labels+props / type+ends MERGE; leftover_MERGE_by_id leftover;
      reject = labels+props match conflict, no mutate; leftover 0.9
      store-key id_conflict named leftover only; remint = leftover_NEW_mint,
      lead old stay, edges retarget); nodes then edges.
      After ImportGuard allow/trim or EvGuardSkip.
    */
  }
  attribute def EvSharedSessionRepin {
    doc /*
      Path A: shared mission sessionId; lead receives member WM by
      pin_map only — no WorkingMemorySlice, no ImportGuard, no ImportAbsorb.
    */
  }
  attribute def EvHostSearchCue {
    doc /*
      Cue the host's own search (corpus Snap, outside MemNetSystem; MemNet
      ships no hook). SHALL NOT pass session S. SHALL NOT ANN-index S.
    */
  }
  attribute def EvHostSearchSkip {
    doc /*
      No host search, host miss, timeout, or parse — skip is
      valid. Goldfish continues with pin_map / grep / existing pins.
    */
  }
  attribute def EvHostSearchLocators {
    doc /*
      Locators only. Commit via existing MutateGate /
      PinMapIngest. MUST NOT absorb. MUST NOT emit chunk bodies.
    */
  }
  attribute def EvMintParentTask {
    doc /*
      Parent creates MissionTaskPin (TSK_*) / USR_* in the shared session
      (status=active). Relevant Multitask tasks only (MN-REQ-12.8).
    */
  }
  attribute def EvAssignWorkerScope {
    doc /*
      Parent binds WorkerWriteScope (anchors + relation types) for a worker
      on a parent-owned MissionTaskPin (MN-REQ-12.4 / 12.5).
    */
  }
  attribute def EvDelegateWorker {
    doc /*
      Parent spawns one background worker with SessionHandoff (shared
      session id or separate assigned session, anchors, write scope)
      (MN-REQ-12). May fire once per worker in a parallel wave. Parent
      MUST follow with EvEndCoordinatorTurn (MN-REQ-12.6 / 12.12) — no
      same-turn poll. Uses SessionHandoffById — not EvDumpGraphInChat.
    */
  }
  attribute def EvEndCoordinatorTurn {
    doc /*
      Parent ends the Multitask coordinator turn after AsyncTaskDispatch
      (MN-REQ-12.6 / 12.12). MUST NOT poll or await EvWorkerReturn in the
      same turn. Next coordinator turn: pin_map first.
    */
  }
  attribute def EvOverlapScopeForbidden {
    doc /*
      Two workers would mutate overlapping WorkerWriteScope anchors on one
      shared session without serialisation (MN-REQ-12.5 / 12.12). MUST NOT
      dual-write in parallel; prefer one worker, disjoint anchors, separate
      session ids, or serial dispatch. The shipped CapsPolicy ACL
      hard-rejects an individual out-of-scope mutate when session ACL is
      enabled. Overlapping writers either serialise or take a shipped
      NeighbourhoodReserve lease first (RSV, llm_id + TTL; MN-REQ-12.13):
      an overlapping reserve is refused (reserve_conflict) and a mutate on
      another holder's reserved ids is refused (reserved / no_llm_id).
      Reserve is optional; without it, overlap is last-write-wins.
    */
  }
  attribute def EvWorkerReturn {
    doc /*
      Host-driven asynchronous completion: worker durable facts are visible
      in the shared (or exportable) session; the agent host may revive the
      parent on a later turn. NOT a blocking await on the spawn turn
      (MN-REQ-12.12). Parent then pin_map / optional SessionImportReceive.
    */
  }
  attribute def EvSettleMissionTask {
    doc /*
      Parent settles owned MissionTaskPin (TSK_*) / USR_* from shared-session
      pin-map facts (MN-REQ-12.3); not from worker chat prose.
    */
  }
  attribute def EvTrivialSingleAgent {
    doc /*
      Work is a trivial one-shot; Multitask Mode does not apply
      (MN-REQ-12.8). Use GoldfishLoop only; shared TCP not required.
    */
  }

  // --- 1. Session lifecycle ---

  state def SessionLifecycleStates {
    doc /*
      Logical lifecycle of one named session in SessionLifecycle /
      InProcessEngine (primary) or via TcpServeBridge.
      Hosted by SessionLifecycle part. Aligns MN-REQ-01.
    */
    entry;
    then closed;

    state closed {
      doc /*
        No session id; open or load required. An evicted session (MN-REQ-05.5)
        returns here; closed_to_loading via EvLoadSnapshot restores it from
        its snapshot: same ACL, no lease carried over.
      */
    }
    transition closed_to_opening
      first closed
      accept EvOpenSession
      then opening;
    transition closed_to_loading
      first closed
      accept EvLoadSnapshot
      then loading;

    state opening {
      doc /* SchemaRegistry merge, GraphStore create, optional LAW seed. */
    }
    transition opening_to_active
      first opening
      accept EvPinMapRead
      then active;
    transition opening_to_active_after_seed
      first opening
      accept EvMutateGraph
      then active;
    transition opening_to_closed_fail
      first opening
      accept EvError
      then closed;

    state loading {
      doc /* Restore SessionSnapshotBlob into schema + records. */
    }
    transition loading_to_active
      first loading
      accept EvPinMapRead
      then active;
    transition loading_to_closed_fail
      first loading
      accept EvError
      then closed;

    state active {
      doc /* Session usable: pin map/walk, mutate, housekeep, save. */
    }
    transition active_pin_map
      first active
      accept EvPinMapRead
      then active;
    transition active_walk
      first active
      accept EvWalkRead
      then active;
    transition active_mutate
      first active
      accept EvMutateGraph
      then active;
    transition active_settle
      first active
      accept EvSettleRecycle
      then active;
    transition active_to_saving
      first active
      accept EvSaveSnapshot
      then saving;
    transition active_to_closed
      first active
      accept EvCloseOrExpire
      then closed;
    transition active_to_expire_save
      first active
      accept EvExpireTtl
      then expireSaving;
    transition active_expire_drop
      first active
      accept EvExpireTtl
      then closed;
    transition active_error_stay
      first active
      accept EvError
      then active;

    state saving {
      doc /* Write SessionSnapshotBlob; session remains open. */
    }
    transition saving_to_active
      first saving
      accept EvPinMapRead
      then active;
    transition saving_to_active_done
      first saving
      accept EvMutateGraph
      then active;
    transition saving_to_closed
      first saving
      accept EvCloseOrExpire
      then closed;

    state expireSaving {
      doc /*
        Configurable expire session_save. RAM then closed. File remains
        until user drop. Load from closed via EvLoadSnapshot.
      */
    }
    transition expire_save_to_closed
      first expireSaving
      accept EvCloseOrExpire
      then closed;

    state evictSaving {
      doc /*
        MN-REQ-05.5 (shipped): cap eviction of the oldest-touched saveable
        session. Write its snapshot first (fsync, atomic 0600, @SNAP v2);
        save ok drops RAM to closed, save failure keeps the session active.
        Never entered for the session being opened or loaded, or for a
        session holding an active write lock or an open bind. The victim is
        marked evicting under the cap lock; its victim lock is held from pick
        through save, drop and registry removal. Save runs outside the cap lock;
        the victim keeps its slot until dropped, and the open that picked it
        waits for this save.
        Atomic write: temp file in the same dir, fsync file, rename, fsync dir.
      */
    }
    transition active_to_evict_saving
      first active
      accept EvEvictForCap
      then evictSaving;
    transition evict_saving_to_closed
      first evictSaving
      accept EvEvictSaved
      then closed;
    transition evict_saving_to_active
      first evictSaving
      accept EvError
      then active;
  }

  // --- 2. Goldfish loop (engine side of turn) ---

  state def GoldfishLoop {
    doc /*
      TARGET goldfish: cue q → RelativeSeed → ShapeWalk → LLM sees X̃ →
      sparse Commit Δ (CREATE () legal; MERGE by labels+props; no NEW
      as TARGET). Empty q → SessionOutline census of S, then the agent
      picks a seen cue and pin_maps. Codebook miss → Peak_L last-resort
      then ShapeWalk (never default goldfish). leftover MutateWithNew is leftover
      0.9 only. leftover EvEmptySeedSkip is leftover 0.10 only.
      Note (#378): goldfish is the caller assumption MN-ASM-01 (the caller
      forgets between turns and drifts; MemNetRequirements), not an engine
      rule. This loop describes how a goldfish caller uses the engine; the
      engine does not require or enforce it.
    */
    entry;
    then awaitingCue;

    state awaitingCue {
      doc /* Idle between turns; next action is cue q into RelativeSeed. */
    }
    transition cue_to_seed
      first awaitingCue
      accept EvCue
      then seeding;
    transition cue_empty_outline
      first awaitingCue
      accept EvEmptyCue
      then outlining;
    transition leftover_pin_as_cue
      first awaitingCue
      accept EvPinMapRead
      then seeding;

    state seeding {
      doc /*
        RelativeSeed MATCH_L → Q of graph elements (not store-key ids).
        SHALL emit Q honestly when |Q| > 1. SHALL NOT absorb.
      */
    }
    transition seed_to_walk
      first seeding
      accept EvSeedReady
      then walking;
    transition leftover_seed_empty_skip
      first seeding
      accept EvEmptySeedSkip
      then awaitingCue;
    transition seed_miss_to_peak
      first seeding
      accept EvPeakL
      then peaking;
    transition seed_empty_to_outline
      first seeding
      accept EvEmptyCue
      then outlining;
    transition seed_error
      first seeding
      accept EvError
      then awaitingCue;

    state peaking {
      doc /*
        Peak_L typed residual local max of ρ* inside one S after MATCH_L
        miss. Not outline. Not default goldfish. Two peaks → CueConflict.
      */
    }
    transition peak_to_walk
      first peaking
      accept EvSeedReady
      then walking;
    transition peak_cue_conflict
      first peaking
      accept EvCueConflict
      then presenting;
    transition peak_empty_skip
      first peaking
      accept EvEmptySeedSkip
      then awaitingCue;
    transition peak_error
      first peaking
      accept EvError
      then awaitingCue;

    state walking {
      doc /*
        ShapeWalk k-hop from Q under one M; leftover require_anchor not TARGET.
        |Q| > 1 carries CueConflict on the emit.
      */
    }
    transition walk_to_present
      first walking
      accept EvShapeWalk
      then presenting;
    transition walk_cue_conflict
      first walking
      accept EvCueConflict
      then presenting;
    transition walk_via_pin_map
      first walking
      accept EvPinMapRead
      then presenting;
    transition walk_error
      first walking
      accept EvError
      then awaitingCue;

    state outlining {
      doc /*
        TARGET empty-q Recall of S: kinds catalog + LIMIT exemplars.
        Ask the session, not a node. SHALL NOT MATCH a seed, dump
        edges, absorb, or treat view=shell as this census.
      */
    }
    transition outline_to_present
      first outlining
      accept EvSessionOutline
      then presenting;
    transition outline_cue_conflict
      first outlining
      accept EvCueConflict
      then presenting;
    transition outline_error
      first outlining
      accept EvError
      then awaitingCue;

    state presenting {
      doc /*
        LLM sees X̃ (shaped subgraph) or the session outline census;
        may reason. After outline, pick one seen cue and pin_map.
        Same-name hits are candidates pointed out as CueConflict (two
        roots, not one merged node); agent MAY later Commit SameThingAbsorb.
      */
    }
    transition present_to_commit
      first presenting
      accept EvMutateGraph
      then applyingMutate;
    transition present_to_same_thing
      first presenting
      accept EvSameThingAbsorb
      then applyingMutate;
    transition present_to_settle_only
      first presenting
      accept EvSettleRecycle
      then settling;
    transition present_repeat_cue
      first presenting
      accept EvCue
      then seeding;
    transition present_error
      first presenting
      accept EvError
      then awaitingCue;

    state applyingMutate {
      doc /*
        TARGET Commit (no NEW). leftover MutateWithNew is leftover 0.9.
        SameThingAbsorb is a Commit rule here, not Recall.
      */
    }
    transition mutate_to_settle
      first applyingMutate
      accept EvSettleRecycle
      then settling;
    transition mutate_to_await_cue
      first applyingMutate
      accept EvCommitOk
      then awaitingCue;
    transition mutate_error
      first applyingMutate
      accept EvError
      then awaitingCue;

    state settling {
      doc /* HousekeepSettle recycle/prune; recyclable hidden on next ShapeWalk. */
    }
    transition settle_done
      first settling
      accept EvCue
      then seeding;
    transition settle_idle
      first settling
      accept EvCommitOk
      then awaitingCue;
  }

  // --- 3. leftover_NEW_mint (0.9 leftover; not TARGET GraphElement) ---

  state def MutateWithNew {
    doc /*
      Leftover 0.9 invented store path: GraphGlot parse -> product gate ->
      leftover lower -> leftover_NEW_mint (if any) -> schema check ->
      strict commit -> emit AssignedIdMap. TARGET create is CREATE () /
      CREATE (:Label {props}) with no mint law. Aligns leftover MN-REQ-03 /
      10.4 as-is engine. When the batch has no NEW / [NEW], minting is a
      no-op. TierA / Layer line codec parse is RETIRED on product path
      (M2 done).
    */
    entry;
    then idle;

    state idle {
      doc /* Waiting for mutate batch. */
    }
    transition idle_to_parsing
      first idle
      accept EvMutateGraph
      then parsing;

    state parsing {
      doc /* GraphGlot parse then MemNet product gate; reject invalid wire. */
    }
    transition parsing_to_minting
      first parsing
      accept EvParseOk
      then minting;
    transition parsing_fail
      first parsing
      accept EvError
      then idle;

    state minting {
      doc /*
        leftover_NEW_mint / leftover_by_id: IdAllocator replaces NEW /
        [NEW] with engine ids. TARGET has no this mint law. If the batch
        has no NEW tokens, skip allocation and emit an empty AssignedIdMap
        (EvIdsAssigned) then commit GraphElement only.
      */
    }
    transition minting_to_committing
      first minting
      accept EvIdsAssigned
      then committing;
    transition minting_fail
      first minting
      accept EvError
      then idle;

    state committing {
      doc /* GraphStore add fails if exists; update fails if absent. */
    }
    transition committing_ok
      first committing
      accept EvCommitOk
      then idle;
    transition committing_fail
      first committing
      accept EvError
      then idle;
  }

  // --- 4. Pin-map ingest (as-is domains) ---

  state def PinMapIngestCycle {
    doc /*
      Path-B MN-REQ-11 selective pin ingest. As-is: Sysml / Codebase /
      Path-B MN-REQ-11 selective pin ingest. As-is: Sysml / Codebase /
      PcbaAto / SkillsRules (#31 / #64). Catalog Snap (0.15) is a sibling
      transition from pinIdle (EvCatalogSnap → projecting); it SHALL NOT
      replace EvPinMapSelect → selectingPins. Not SnapshotStore. Pin-map
      export (0.19 / #66) is a separate cue GQL write-out — not this ingest
      cycle. SysML v2 text export and round-trip (MN-REQ-11.1–11.3, 11.5)
      are allocated to SysMLEdge, not MemNet (#66).
    */
    entry;
    then pinIdle;

    state pinIdle {
      doc /* No pin-map job running. */
    }
    transition pin_start
      first pinIdle
      accept EvPinMapSelect
      then selectingPins;
    transition pin_catalog
      first pinIdle
      accept EvCatalogSnap
      then projecting;

    state selectingPins {
      doc /* Choose short anchors/locators - not corpus dump. */
    }
    transition pins_to_project
      first selectingPins
      accept EvPinMapCommit
      then projecting;
    transition pins_cancel
      first selectingPins
      accept EvPinMapDone
      then pinIdle;
    transition pins_error
      first selectingPins
      accept EvError
      then pinIdle;

    state projecting {
      doc /*
        TARGET Path-B: Commit create of GraphElement; locators (refdes, net,
        pin, path, qname, skill_id) are properties, not PK. Pattern match
        by labels+properties. leftover_allocate_from_locator / MERGE-by-id
        is leftover 0.9 engine, not a TARGET command (MN-REQ-07.5 / 11.16).
        Reject client NEW / [NEW] for source elements.
        Catalog Snap: plan interiors, pre-check budgets, then mint;
        on EvError or EvCallerGone close every session this call minted.
      */
    }
    transition project_commit
      first projecting
      accept EvCommitOk
      then pinIdle;
    transition project_done
      first projecting
      accept EvPinMapDone
      then pinIdle;
    transition project_error
      first projecting
      accept EvError
      then pinIdle;
    transition project_caller_gone
      first projecting
      accept EvCallerGone
      then pinIdle;
  }

  // --- 5. Parent-owned MissionTaskPin lifecycle (TSK_*; MN-REQ-12.3) ---

  state def ParentTaskLifecycle {
    doc /*
      Lifecycle of one parent-owned MissionTaskPin (TSK_*) under Multitask.
      Applies only to relevant tasks (MN-REQ-12.8). Parent settles from
      shared-session pin map; workers do not own settle. Hosted by
      MultitaskCoordinator. As-is: CapsPolicy ACL who / pin_map-vs-mutate /
      WorkerWriteScope hard reject / optional SessionBind is shipped when
      session ACL is enabled (CapsPolicy.engineAclShipped=true; MN-REQ-12.7
      ACL cut). NeighbourhoodReserve is shipped (RSV, llm_id + TTL;
      MN-REQ-12.13; reserve / extend / release): optional, not a third
      operator.
    */
    entry;
    then taskAbsent;

    state taskAbsent {
      doc /* No MissionTaskPin yet; trivial work stays here via EvTrivialSingleAgent. */
    }
    transition absent_trivial
      first taskAbsent
      accept EvTrivialSingleAgent
      then taskAbsent;
    transition absent_to_minting
      first taskAbsent
      accept EvMintParentTask
      then taskMinted;

    state taskMinted {
      doc /* TSK_* created (status=active) in shared session; not yet delegated. */
    }
    transition minted_pin_map
      first taskMinted
      accept EvPinMapRead
      then taskMinted;
    transition minted_assign_scope
      first taskMinted
      accept EvAssignWorkerScope
      then taskScoped;
    transition minted_settle_early
      first taskMinted
      accept EvSettleMissionTask
      then taskSettled;

    state taskScoped {
      doc /* WorkerWriteScope assigned; ready to EvDelegateWorker. */
    }
    transition scoped_to_delegated
      first taskScoped
      accept EvDelegateWorker
      then taskDelegated;
    transition scoped_reassign
      first taskScoped
      accept EvAssignWorkerScope
      then taskScoped;

    state taskDelegated {
      doc /*
        Worker(s) running under assigned scope after EvEndCoordinatorTurn
        (MN-REQ-12.6 / 12.12). Parallel only if disjoint scopes or separate
        sessions (MN-REQ-12.5). EvWorkerReturn is host-driven async revival.
      */
    }
    transition delegated_end_turn
      first taskDelegated
      accept EvEndCoordinatorTurn
      then taskDelegated;
    transition delegated_worker_return
      first taskDelegated
      accept EvWorkerReturn
      then taskReconciling;
    transition delegated_parent_repin
      first taskDelegated
      accept EvPinMapRead
      then taskReconciling;

    state taskReconciling {
      doc /*
        Parent next turn: pin_map first; act from shared slice; settle or
        re-delegate. Chat is never SSOT (MN-REQ-12.1).
      */
    }
    transition parent_reconcile_pin_map
      first taskReconciling
      accept EvPinMapRead
      then taskReconciling;
    transition parent_reconcile_mutate
      first taskReconciling
      accept EvMutateGraph
      then taskReconciling;
    transition parent_reconcile_settle
      first taskReconciling
      accept EvSettleMissionTask
      then taskSettled;
    transition parent_reconcile_redelegate
      first taskReconciling
      accept EvDelegateWorker
      then taskDelegated;

    state taskSettled {
      doc /* status=settled; optional led_to_success edges; recyclable. */
    }
    transition settled_to_absent
      first taskSettled
      accept EvSettleRecycle
      then taskAbsent;
    transition settled_new_task
      first taskSettled
      accept EvMintParentTask
      then taskMinted;
  }

  // --- 6. Worker scoped turn (assigned MissionTaskPin subgraph) ---

  state def WorkerScopedTurn {
    doc /*
      One MultitaskWorker turn on a parent-assigned WorkerWriteScope.
      MUST pin_map first; mutate only under scope; durable facts in session
      not chat (MN-REQ-12.4). Reuses engine GoldfishLoop / MutateWithNew
      under the shared store (MN-REQ-12.2). Hosted by MultitaskWorker.
    */
    entry;
    then workerAwaitingPinMap;

    state workerAwaitingPinMap {
      doc /* Idle; next action MUST be live pin map on shared session. */
    }
    transition worker_pin_map_start
      first workerAwaitingPinMap
      accept EvPinMapRead
      then workerPresentingPinMap;
    transition worker_wrong_session
      first workerAwaitingPinMap
      accept EvError
      then workerAwaitingPinMap;

    state workerPresentingPinMap {
      doc /* Copy assigned ids from pin map; reason outside MemNet. */
    }
    transition worker_to_mutate
      first workerPresentingPinMap
      accept EvMutateGraph
      then workerApplyingScopedMutate;
    transition worker_pin_map_repeat
      first workerPresentingPinMap
      accept EvPinMapRead
      then workerPresentingPinMap;
    transition worker_return_readonly
      first workerPresentingPinMap
      accept EvWorkerReturn
      then workerTurnDone;

    state workerApplyingScopedMutate {
      doc /*
        Mutate under WorkerWriteScope only. MUST NOT invent parent-minted
        ids; MUST NOT settle parent TSK_* / USR_* unless delegated.
        CapsPolicy hard-rejects out-of-scope mutate when session ACL is
        enabled. When the scope is reserved, mutate passes the holder
        llm_id (shipped NeighbourhoodReserve, MN-REQ-12.13); a mutate on
        ids another llm_id holds is refused. Taking a reserve is optional
        host doctrine (MN-REQ-12.7).
      */
    }
    transition worker_mutate_ok
      first workerApplyingScopedMutate
      accept EvCommitOk
      then workerTurnDone;
    transition worker_mutate_to_return
      first workerApplyingScopedMutate
      accept EvWorkerReturn
      then workerTurnDone;
    transition worker_mutate_error
      first workerApplyingScopedMutate
      accept EvError
      then workerAwaitingPinMap;

    state workerTurnDone {
      doc /*
        Facts in session; concise return. EvWorkerReturn is raised by the
        agent host when the worker finishes (async), not by parent poll.
      */
    }
    transition worker_next_turn
      first workerTurnDone
      accept EvPinMapRead
      then workerPresentingPinMap;
  }

  // --- 7. Multitask mission cycle (relevant tasks; MN-REQ-12) ---

  state def MultitaskMissionCycle {
    doc /*
      Coordinator mission over one shared session (or explicitly separate
      sessions) for relevant tasks only (MN-REQ-12.8): multi-step,
      delegated, or asynchronous parallel work. Composes
      ParentTaskLifecycle + WorkerScopedTurn + AsyncTaskDispatch.
      Hosted by MultitaskOperatingModel. The shipped CapsPolicy ACL enforces
      who/permission/scope/bind when session ACL is enabled; RSV and
      all Path-B PinMapIngest_* domains shipped. Full ACL modes deferred.
      Trivial one-shots take
      EvTrivialSingleAgent and stay on GoldfishLoop.
    */
    entry;
    then missionIdle;

    state missionIdle {
      doc /* No Multitask mission; single-agent GoldfishLoop may still run. */
    }
    transition idle_trivial
      first missionIdle
      accept EvTrivialSingleAgent
      then missionIdle;
    transition idle_to_opening_mission
      first missionIdle
      accept EvOpenSession
      then parentPreparing;
    transition idle_to_loading_mission
      first missionIdle
      accept EvLoadSnapshot
      then parentPreparing;

    state parentPreparing {
      doc /*
        Shared store transport (MN-REQ-12.2); pin_map; mint MissionTaskPin /
        USR_* (EvMintParentTask); assign WorkerWriteScope; SessionHandoffEmit;
        self-contained worker prompts. Aligns ParentTaskLifecycle
        taskMinted/taskScoped. Overlapping scopes → EvOverlapScopeForbidden.
      */
    }
    transition prepare_pin_map
      first parentPreparing
      accept EvPinMapRead
      then parentPreparing;
    transition prepare_mint_task
      first parentPreparing
      accept EvMintParentTask
      then parentPreparing;
    transition prepare_assign_scope
      first parentPreparing
      accept EvAssignWorkerScope
      then parentPreparing;
    transition prepare_handoff
      first parentPreparing
      accept EvHandoffSessionId
      then parentPreparing;
    transition prepare_mutate
      first parentPreparing
      accept EvMutateGraph
      then parentPreparing;
    transition prepare_overlap_forbidden
      first parentPreparing
      accept EvOverlapScopeForbidden
      then parentPreparing;
    transition prepare_to_delegated
      first parentPreparing
      accept EvDelegateWorker
      then workersDelegated;
    transition prepare_abort
      first parentPreparing
      accept EvError
      then missionIdle;

    state workersDelegated {
      doc /*
        AsyncTaskDispatch: parent spawned one or more background workers
        then EvEndCoordinatorTurn (MN-REQ-12.6 / 12.12). Each member runs
        WorkerScopedTurn asynchronously. Prefer one worker; parallel only
        if disjoint scopes or separate session ids (MN-REQ-12.5). No
        same-turn poll/await of EvWorkerReturn.
      */
    }
    transition delegated_end_turn
      first workersDelegated
      accept EvEndCoordinatorTurn
      then workersDelegated;
    transition delegated_spawn_more
      first workersDelegated
      accept EvDelegateWorker
      then workersDelegated;
    transition delegated_worker_facts
      first workersDelegated
      accept EvWorkerReturn
      then parentReconciling;
    transition delegated_parent_next_turn
      first workersDelegated
      accept EvPinMapRead
      then parentReconciling;
    transition delegated_error
      first workersDelegated
      accept EvError
      then parentReconciling;

    state parentReconciling {
      doc /*
        Next coordinator turn (host revival after async workers): pin_map
        first; optional SessionImportReceive if separate sessions; act from
        shared-session slice; EvSettleMissionTask on parent-owned TSK_*
        (MN-REQ-12.3); do not redo worker investigation from chat.
      */
    }
    transition mission_reconcile_pin_map
      first parentReconciling
      accept EvPinMapRead
      then parentReconciling;
    transition mission_reconcile_shared_repin
      first parentReconciling
      accept EvSharedSessionRepin
      then parentReconciling;
    transition mission_reconcile_import
      first parentReconciling
      accept EvRequestSessionImport
      then parentReconciling;
    transition mission_reconcile_mutate
      first parentReconciling
      accept EvMutateGraph
      then parentReconciling;
    transition mission_reconcile_settle
      first parentReconciling
      accept EvSettleMissionTask
      then missionComplete;
    transition mission_reconcile_redelegate
      first parentReconciling
      accept EvDelegateWorker
      then workersDelegated;
    transition mission_reconcile_error
      first parentReconciling
      accept EvError
      then parentReconciling;

    state missionComplete {
      doc /* Parent tasks settled; session may remain open for further work. */
    }
    transition complete_to_idle
      first missionComplete
      accept EvCloseOrExpire
      then missionIdle;
    transition complete_new_wave
      first missionComplete
      accept EvMintParentTask
      then parentPreparing;
  }

  // --- 8. Session handoff by id (pass-by-reference; MN-REQ-01 / 12) ---

  state def SessionHandoffById {
    doc /*
      Explicit handoff of a MissionWorkingSet whose SSOT is the session
      (inter-module A → B pipe as well as parent → worker): source emits
      SessionHandoff (SessionCapability sessionId + CallerId; optional
      missionId / lease / anchors / writeScope) → sink pin_map → mutate
      still hits the shipped CapsPolicy ACL when session ACL is enabled
      (who / pin_map-vs-mutate / scope / optional bind; engineAclShipped=true).
      Shared session = same id; else worker session → lead import_slice.
      sessionId MUST NOT dump in
      chat/queue. Contrasts forbidden EvDumpGraphInChat. Composes with
      EvDelegateWorker / MultitaskMissionCycle. Hosted by MultitaskOperatingModel.
    */
    entry;
    then handoffIdle;

    state handoffIdle {
      doc /* No handoff in flight. */
    }
    transition idle_to_delivering
      first handoffIdle
      accept EvHandoffSessionId
      then deliveringSessionId;
    transition idle_via_delegate
      first handoffIdle
      accept EvDelegateWorker
      then deliveringSessionId;
    transition idle_reject_dump
      first handoffIdle
      accept EvDumpGraphInChat
      then handoffRejected;

    state deliveringSessionId {
      doc /*
        Source delivers SessionHandoff only — SessionCapability sessionId +
        CallerId (optional missionId / lease / anchors / writeScope).
        MUST NOT attach a graph dump; MUST NOT dump sessionId in chat/queue,
        MissionDock, or HTTP body.
      */
    }
    transition deliver_to_worker_open
      first deliveringSessionId
      accept EvOpenSession
      then workerOpeningSession;
    transition deliver_reuse_session
      first deliveringSessionId
      accept EvPinMapRead
      then workerPinMapping;
    transition deliver_reject_dump
      first deliveringSessionId
      accept EvDumpGraphInChat
      then handoffRejected;

    state workerOpeningSession {
      doc /* Worker binds to the same shared session id (MN-REQ-12.2 / 12.4). */
    }
    transition open_to_pin_map
      first workerOpeningSession
      accept EvPinMapRead
      then workerPinMapping;
    transition open_fail
      first workerOpeningSession
      accept EvError
      then handoffIdle;

    state workerPinMapping {
      doc /* Worker goldfish: pin_map first on shared session; copy ids. */
    }
    transition pin_to_scoped_mutate
      first workerPinMapping
      accept EvMutateGraph
      then workerScopedMutate;
    transition pin_repeat
      first workerPinMapping
      accept EvPinMapRead
      then workerPinMapping;
    transition pin_return_readonly
      first workerPinMapping
      accept EvWorkerReturn
      then handoffComplete;

    state workerScopedMutate {
      doc /* Mutate under WorkerWriteScope; facts stay in session. */
    }
    transition mutate_ok
      first workerScopedMutate
      accept EvCommitOk
      then handoffComplete;
    transition mutate_return
      first workerScopedMutate
      accept EvWorkerReturn
      then handoffComplete;
    transition mutate_fail
      first workerScopedMutate
      accept EvError
      then workerPinMapping;

    state handoffComplete {
      doc /* Handoff done; parent may re-pin_map on next coordinator turn. */
    }
    transition complete_to_idle
      first handoffComplete
      accept EvSettleMissionTask
      then handoffIdle;
    transition complete_rehandoff
      first handoffComplete
      accept EvHandoffSessionId
      then deliveringSessionId;

    state handoffRejected {
      doc /*
        EvDumpGraphInChat (or equivalent graph-dump chat handoff) rejected.
        Recover by delivering session id only.
      */
    }
    transition rejected_retry_id
      first handoffRejected
      accept EvHandoffSessionId
      then deliveringSessionId;
    transition rejected_to_idle
      first handoffRejected
      accept EvError
      then handoffIdle;
  }

  // --- 9. Session import receive (team lead imports member WM) ---

  state def SessionImportReceive {
    doc /*
      Path B: lead ImportAbsorb of member WorkingMemorySlice (optional
      ImportGuard nest: ImportGuardHook shipped; CheapLlmImportGuard shipped
      #63 → engine hard). Path A: EvSharedSessionRepin only — this import
      nest skipped. Product verb = import (SessionImport*). Chat never
      payload; whole-store dump forbidden. Hosted by MultitaskOperatingModel.
      Case study: outputs/session-import-case-study.md.
    */
    entry;
    then importIdle;

    state importIdle {
      doc /* No import in flight; Multitask or single-agent goldfish may run. */
    }
    transition idle_path_a_repin
      first importIdle
      accept EvSharedSessionRepin
      then pathASharedRepin;
    transition idle_path_b_request
      first importIdle
      accept EvRequestSessionImport
      then pathBRequesting;
    transition idle_reject_chat_import
      first importIdle
      accept EvImportFromChat
      then importRejected;

    state pathASharedRepin {
      doc /*
        Path A: shared mission sessionId. Lead pin_map only; member facts
        already in SSOT. No SessionImportRequest, no ImportGuard, no
        ImportAbsorb.
      */
    }
    transition path_a_pin_map
      first pathASharedRepin
      accept EvPinMapRead
      then pathASharedRepin;
    transition path_a_settle
      first pathASharedRepin
      accept EvSettleMissionTask
      then importComplete;
    transition path_a_done
      first pathASharedRepin
      accept EvCommitOk
      then importComplete;

    state pathBRequesting {
      doc /* Lead SessionImportRequest; freeze dual-writer on target slice. */
    }
    transition path_b_to_export
      first pathBRequesting
      accept EvExportWorkingMemorySlice
      then pathBExporting;
    transition path_b_reject_dump
      first pathBRequesting
      accept EvDumpGraphInChat
      then importRejected;
    transition path_b_reject_chat
      first pathBRequesting
      accept EvImportFromChat
      then importRejected;

    state pathBExporting {
      doc /*
        WorkingMemorySliceExport (engine hard): anchors required, slice
        budget, LAW/vocab excluded — not whole store. LLM MAY choose anchors.
      */
    }
    transition export_to_guard
      first pathBExporting
      accept EvGuardReviewSlice
      then pathBGuarding;
    transition export_to_absorb_skip_guard
      first pathBExporting
      accept EvGuardSkip
      then pathBImporting;
    transition export_fail
      first pathBExporting
      accept EvError
      then importIdle;

    state pathBGuarding {
      doc /*
        ImportGuard nest soft: ImportGuardHook (shipped) and/or optional
        CheapLlmImportGuard (shipped #63; env-gated). SoftScopeFit /
        SoftJunkTrim (subtractive) / SoftInventedId / SoftSizeNoise /
        SoftIdPolicyAdvice → SoftDecisionEmit. MUST NOT replace engine
        hard gates. Decision = structured atoms. EvGuardSkip →
        GuardPassthrough (skipping is valid).
      */
    }
    transition guard_allow
      first pathBGuarding
      accept EvGuardAllow
      then pathBImporting;
    transition guard_trim
      first pathBGuarding
      accept EvGuardTrim
      then pathBImporting;
    transition guard_reject
      first pathBGuarding
      accept EvGuardReject
      then importRejected;
    transition guard_fail
      first pathBGuarding
      accept EvError
      then importIdle;

    state pathBImporting {
      doc /*
        ImportAbsorb engine hard: DistinctSessionGate → AclConsultAbsorb →
        SchemaValidateImport → IdPolicyApply (keep|reject|remint) →
        NodesThenEdgesCommit; optional GuardDecisionAtomRecord.
        TARGET keep = labels+props / type+ends MERGE (pattern match);
        leftover_MERGE_by_id leftover, not a TARGET command; reject =
        labels+props match conflict, no mutate (leftover store-key
        id_conflict named leftover only); remint = leftover_NEW_mint, lead
        old stay, edges retarget — leftover engine, not TARGET command
        (MN-REQ-07.5 / 12.9).
      */
    }
    transition import_ok
      first pathBImporting
      accept EvCommitOk
      then pathBSettling;
    transition import_via_event
      first pathBImporting
      accept EvImportWorkingMemorySlice
      then pathBSettling;
    transition import_fail
      first pathBImporting
      accept EvError
      then importIdle;

    state pathBSettling {
      doc /* Lead settles parent-owned TSK_* from mission session pin map. */
    }
    transition path_b_settle
      first pathBSettling
      accept EvSettleMissionTask
      then importComplete;
    transition path_b_repin
      first pathBSettling
      accept EvPinMapRead
      then pathBSettling;

    state importComplete {
      doc /* Lead session holds imported durable pins; chat was never SSOT. */
    }
    transition complete_to_idle
      first importComplete
      accept EvSettleRecycle
      then importIdle;
    transition complete_path_a_again
      first importComplete
      accept EvSharedSessionRepin
      then pathASharedRepin;
    transition complete_path_b_again
      first importComplete
      accept EvRequestSessionImport
      then pathBRequesting;

    state importRejected {
      doc /*
        EvImportFromChat / graph-dump / ImportGuard reject / labels+props
        match conflict (leftover store-key id_conflict named leftover only).
        Recover via path A repin or path B bounded slice + allow/trim/skip.
      */
    }
    transition rejected_to_path_a
      first importRejected
      accept EvSharedSessionRepin
      then pathASharedRepin;
    transition rejected_to_path_b
      first importRejected
      accept EvRequestSessionImport
      then pathBRequesting;
    transition rejected_to_idle
      first importRejected
      accept EvError
      then importIdle;
  }

  // Neo4jLibraryLocatorRoadmap: models/archive.sysml (#187).

  // --- Host Snap locators (outside MemNetSystem) ---

  state def HostSearchLocatorRoadmap {
    doc /*
      Host-side search outside MemNetSystem (MemNet ships no hook).
      Cue → locators or skip.
      Commit via existing MutateGate / ingest. MUST NOT absorb.
      MUST NOT rag_query. MUST NOT Snap-on-session.
    */
    entry;
    then hostIdle;

    state hostIdle {
      doc /* Host search waiting; skip is the default when unset. */
    }
    transition idle_skip
      first hostIdle
      accept EvHostSearchSkip
      then hostIdle;
    transition idle_to_cue
      first hostIdle
      accept EvHostSearchCue
      then proposingLocators;

    state proposingLocators {
      doc /* Locator-only Snap of the library. Not pin_map. */
    }
    transition propose_skip
      first proposingLocators
      accept EvHostSearchSkip
      then hostIdle;
    transition propose_locators
      first proposingLocators
      accept EvHostSearchLocators
      then committingLocators;

    state committingLocators {
      doc /* Existing MutateGate / PinMapIngest. Not ImportAbsorb. */
    }
    transition commit_ok
      first committingLocators
      accept EvCommitOk
      then hostIdle;
    transition commit_fail
      first committingLocators
      accept EvError
      then hostIdle;
  }

  // ----- Atelier-board asks (MN-REQ-14; 14.1, 14.3, 14.4, 14.9, 14.10, 14.11, 14.12, 14.13, 14.14, 14.15 implemented; 14.2 PARKED; others PROPOSAL) -----

  action def BoardWakeRead {
    doc /*
      PROPOSAL (MN-REQ-14.1 / 14.2 / 14.3 / 14.4; verify MN-VER-14-S01, S02, S03). Board wake: MATCH rows WHERE
      toBot = $me AND rowRev > $since, ordered by rowRev, one page of at
      most the read cap (50, config.py:71). The range predicate itself is
      now honoured on WHERE ... SET / DELETE (14.1, RangeWhereCompare), but
      this read stays refused: agent MATCH ... RETURN is product-gated
      (gql_parse_front.py:34; tests/test_range_where.py::test_range_return_refused_product_gate)
      and paging is PARKED (14.2); the caller code path over internal
      indexes is outside the GQL contract. Steps: (1) parse range predicate
      (14.1, built for SET / DELETE only); (2) resolve rows through an index,
      not a full scan (14.4 indexes the nickname id only; there is no
      property index for rowRev); (3) emit one page and, if more remain, a resume point
      (cursor or last rowRev; PARKED, 14.2); (4) caller repeats with the
      resume point until none. (5) Optional, not needed for the wake: the
      typed directed walk to the ask (14.3, askWalk : TypedWalk) is now
      built: memnet query typed-walk --from <ask> --type PART_OF --dir in --where
      "n.toBot = 'x' AND n.rowRev > 123" (TypedWalk; compare rowRev with a
      number literal). It returns at most one page (limit 1..500) and
      paging past it is still 14.2 (walk_cursor is reserved, always -);
      agent MATCH ... RETURN stays product-gated.
    */
    in item since : String;
    in item page : String;
    out item rows : String;
    out item resume : String;
    action askWalk : TypedWalk;
  }

  action def PagedRead {
    doc /*
      Implemented (MN-REQ-14.13; verify MN-VER-14-S13; tests
      tests/test_paging_cursor.py). Entry: memnet query find / query
      typed-walk with --cursor, and --paged (find) or an explicit --limit
      (walk); MCP find and typed_walk; serve proxies the same argv. Steps:
      (1) paging is asked only by a cursor, --paged (find) or an explicit
      limit (walk); otherwise run the read unchanged. (2) Fingerprint the
      query parameters (paging.fingerprint; limit excluded). (3) With a
      cursor, paging.decode_cursor checks in order: shape and MAC under the
      session id (bad_cursor), verb and fingerprint (bad_cursor,
      cursor_mismatch), MemStore.change_count (stale_cursor); it returns the
      row offset. (4) Run the read and skip offset rows (find:
      bounded_match_find offset; walk: typed_walk skip, counted after the
      WHERE and min-hops filters). (5) If rows remain, paging.encode_cursor
      at offset + rows given with the current change_count: find
      find_cursor stat; walk walk_cursor stat or stats.cursor (a byte cut
      moves it to the first dropped row; a budget cut gives none); MCP
      typed_walk repeats it as next_cursor. No id value or hid sets any
      position.
    */
  }

  action def BoundedGqlReadAction {
    doc /*
      Implemented (MN-REQ-14.14; verify MN-VER-14-S14; tests
      tests/test_gql_read.py). Entry: memnet query gql-read --query; MCP
      gql_read; serve proxies the same argv. Steps: (1) ACL as pin_map.
      (2) Split the statement into MATCH, WHERE, RETURN, ORDER BY, LIMIT
      (refuse other clauses, a missing LIMIT, a LIMIT outside 1..500).
      (3) Parse the pattern (labels to tags, relationship types to the
      stored camelCase), WHERE (property on the right allowed), RETURN
      items and ORDER BY keys; refuse with named codes. (4) With a cursor,
      paging.decode_cursor (kind "read"; statement without LIMIT is the
      fingerprint). (5) Plan: start from the smallest candidate set
      (match_nodes, filtered by inline props and pushed-down WHERE
      conjuncts); expand one-hop by typed_edges from bound variables; join
      two unrelated sets on an equality conjunct by a hash join. Count
      every candidate read; over 20,000 refuse read_budget. (6) Group and
      count when RETURN has a count; sort when ORDER BY is given;
      otherwise stop once skip + limit + 1 rows are found. (7) Emit
      @READ, @ROW lines and read_rows / read_truncated / read_cursor stats
      (MCP: columns, rows, stats, next_cursor); cut at 1,048,576 reply
      bytes with a cursor at the first dropped row. Nothing is written.
    */
  }

  action def WriteProxy {
    doc /*
      Implemented (MN-REQ-15; verify MN-VER-15-S01; tests/test_proxy_nodes.py).
      Entry: any write of a PROXY row: mutate GQL (CREATE, SET, MERGE,
      absorb, rename), leftover add / update pipe, import-slice, snapshot load
      or restore. Steps: (1) the tag map always holds the fixed PROXY tag
      (fields id, target_session, target, target_backend); a SCHEMA PROXY in
      a user map or a 0.20.8 snapshot is refused user_proxy_tag (nothing
      loaded or remapped). (2) memnet.proxy check_proxy_fields:
      target_session and target non-empty and ID_PATTERN, target_backend
      empty or ID_PATTERN; else proxy_shape and the batch writes nothing (a
      refused SET leaves the row as it was). (3) The target is not looked up:
      it need not exist. (4) Snapshot save writes PROXY rows but no SCHEMA
      PROXY line (fixed_tags.SNAPSHOT_OMIT_SCHEMA); the loader merges the
      fixed tag back in, an older build refuses the row unknown_tag.
    */
    in item proxyRow : String;
    out item written : Boolean;
  }

  action def FollowProxy {
    doc /*
      Implemented (MN-REQ-15; verify MN-VER-15-S02 to S04; tests
      tests/test_proxy_nodes.py, tests/test_proxy_mcp.py,
      tests/test_product_gateway.py). Entry: memnet query follow --id (MCP
      follow_proxy). pin_map, find and walks never run it. Steps: (1) ACL
      pin_map on the source session. (2) Resolve --id (nickname, handle or
      hid) in the source session: missing not_found, not a PROXY not_proxy;
      copy the pointer and release the source lock (never two session locks
      at once). (3) Target session: this session, or a live session of this
      process (opened with a touch); otherwise not_reachable with an
      @FOLLOW: target_session|target|target_backend line. (4) ACL pin_map on
      the target session before any TTL renew; a denial is acl_* and
      nothing about the target is said. (5) Target node present: follow|ok
      and the node as pin_map emits it; absent: follow|dangling|reason=
      target_missing. One hop: a target PROXY is returned, not followed.
      (6) Through the product gateway, a not_reachable reply is hopped once
      by the owners map (same product, another backend) with query follow
      --resolved-id and the same --caller; no owners row or another product
      returns not_reachable unchanged; target_backend never routes.
      (7) housekeep dangling / stats list and count the PROXY rows whose
      follow would be dangling or not_reachable (no touch of other
      sessions); an ACL-protected target is not_reachable, never
      target_missing; prune dangling, prune orphans and prune stale never
      delete them.
    */
    in item proxyId : String;
    out item result : String;
  }

  action def TypedWalk {
    doc /*
      Implemented (MN-REQ-14.3; verify MN-VER-14-S03; tests
      tests/test_typed_walk.py, tests/test_typed_walk_where.py,
      tests/test_walk_index.py, tests/test_typed_walk_perf.py). Line refs
      at the typed-walks head, parts/common/memnet/memnet/. Entry: memnet
      query typed-walk (cli.py:1948-2000) or typed_walk.typed_walk
      (typed_walk.py:103-196); no MCP tool until the 14.7 handles; agent
      MATCH ... RETURN stays product-gated (gql_parse_front.py:34).
      Steps: (1) check arguments, first refusal wins
      (typed_walk.py:115-127): empty --from no_anchor; direction not out,
      in or both invalid_direction; not 1 <= min <= max <= 10
      hops_out_of_range; limit not 1..500 limit_out_of_range. (2) Fold
      the type with config.normalize_relation (invalid_relation, then
      PART_OF -> partOf). (3) Parse --where on n (gql.parse_where_clause;
      range on n.id or a variable other than n refused
      unsupported_predicate). (4) Resolve the start by the id index
      (match_nickname, EDG excluded): 0 hits not_found, more than 1
      cue_conflict; never a hid. (5) BFS: dequeue a node; read its type-T
      edges from the adjacency index (MemStore.typed_edges,
      mem_store.py:609-617) in edge first-insert order, out and in merged
      for both; count each read as examined and stop with truncated budget
      at 20,000; skip a reached node, the start and an unstored far end;
      record the first shortest path; expand up to max hops. (6) Emit a
      row for each node at min <= hop <= max whose end node passes WHERE
      (gql.eval_where, three-valued, UNKNOWN is no match); a full page
      with one more qualifying row stops with truncated limit. Order is
      hop, then parents' BFS order, then edge first-insert order, never by
      id value, id order, hid or property value. (7) Reply (emit_walk,
      typed_walk.py:240-263): @WALK header, one @PATH per row (END node
      with its properties, others kind + id), @STAT walk_rows,
      walk_truncated (none, limit, budget or bytes) and walk_cursor (-,
      reserved for paging, 14.2); stop before the row that would pass
      1,048,576 reply bytes with flag bytes. The adjacency index is kept
      by every RecordTable mutator and by the order-exact rollback of a
      refused mutate batch (MutateGate._roll_back, mutate_gate.py:813-856), checked by
      verify_indexes(), never stored.
    */
    in item startId : String;
    in item relation : String;
    in item direction : String;
    in item whereText : String;
    out item paths : String;
    out item truncated : String;
  }

  action def SessionLoadLinear {
    doc /*
      Implemented (MN-REQ-14.4; verify MN-VER-14-S04; tests
      tests/test_id_index.py, tests/test_id_index_perf.py). Snapshot load
      and restore (MemStore.load_snapshot_rows, mem_store.py:489-658) keep
      one nickname -> hid map of the rows so far and resolve each edge end
      by dict lookup, then build every index in one pass, so time is
      linear in records: the same store as upsert per row, to which a
      refused row falls back (tests/test_snapshot_bulk_load.py). Before
      14.4: a hid set rebuilt per edge end, quadratic; 31k records 34.9 s
      on bb4a4dc. The nickname index lives
      in RecordTable (mem_store.py:34) and is rebuilt as rows are stored;
      it is never written to the snapshot. Reads return the same rows in
      the same order as a scan (match_nickname, mem_store.py:835). Pass
      bar: tests/test_id_index_perf.py::test_snapshot_load_is_linear
      (8,000 rows at most 8 x the 2,000-row time). The record cap (5,000
      default, MEMNET_MAX_ROWS, config.py:125) is raisable per session, opt in,
      up to MEMNET_MAX_ROWS_RAISED now that this action holds (14.5, amended).
    */
    in item snapshotText : String;
    out item session : String;
  }

  action def IdMintAndRetire {
    doc /*
      PROPOSAL (MN-REQ-14.6; verify MN-VER-14-S06; target only). Write:
      mint a UUIDv7 (RFC 9562; no saved counter or pool; unique with high
      probability, not by construction); the id index refuses an id that is
      existing or tombstoned. Delete: tombstone the id (id-only entry),
      never reuse it. Lookup of a
      tombstoned id returns "deleted". Save, load and restore never mint
      or rewrite ids; id-less legacy links stay id-less.
      INTERIM (as built, not this target): an id is opaque identity only;
      no meaning comes from its value, order or sequence. The engine
      guarantees only that a minted id is unique among live rows and is
      never minted again, even after a delete or a refused batch (its id
      is burnt). To keep never-reuse, RecordTable keeps a per-prefix
      high-water that is never lowered, clear() included
      (mem_store.py:127-133); snapshot save writes it as a "#@IDHW:" line
      only when it is above the live ids and load raises it back
      (snapshot.py:393, :408, :795). The mutate gate and import seed
      IdAllocator.from_high_water with MemStore.id_high_water plus the
      batch ids, never a scan of every id (mutate_gate.py
      _edge_id_allocator, import_absorb.py, id_allocator.py). #@IDHW serves never-reuse only. Tests:
      tests/test_id_index.py::test_mint_does_not_reuse_deleted_edge_id,
      ::test_mint_never_reuses_across_snapshot_save_load,
      ::test_mint_never_reuses_across_checkpoint_restore,
      ::test_mint_after_refused_bypass_and_gate_batches. UUIDv7 and
      tombstones stay target only.
    */
    in item record : String;
    out item id : String;
  }

  action def HandleResolve {
    doc /*
      PROPOSAL (MN-REQ-14.7; verify MN-VER-14-S07; target only). MCP-surface (LLM-facing) replies
      carry a handle, never the real id. Resolve maps handle to real id inside the
      engine; a bad, stale or deleted handle returns a clear error, never
      another record.
    */
    in item handle : String;
    out item record : String;
  }

  action def DeveloperIdLookup {
    doc /*
      PROPOSAL (MN-REQ-14.8; verify MN-VER-14-S08; target only). Developer / tool-integration
      surface, separate from the MCP surface: replies carry the stable real
      id, usable as an outside reference. Lookup of a retired id returns
      "deleted", never not_found and never another record.
    */
    in item id : String;
    out item record : String;
  }

  action def RangeWhereCompare {
    doc /*
      Implemented (MN-REQ-14.1; verify MN-VER-14-S01; tests
      tests/test_range_where.py, tests/test_id_opaque_range.py,
      tests/test_range_type_refusal.py). Parse
      (gql.py:282-319): p < | > | <= | >= on a node WHERE (also inline,
      MATCH (n:T WHERE ...)) or a
      relationship WHERE, for SET and DELETE. The left side is a property;
      the right operand is a number literal (-?digits[.digits]) or a
      quoted string; a property, $param, boolean, null or bare word, or a
      literal on the left, is refused unsupported_predicate. A range on
      the id property (n.id, r.id) is refused unsupported_predicate at
      parse time, number or string operand, bare or under AND / OR / NOT
      (gql.py:287-289): an id is opaque identity, no meaning from its
      value, order or sequence; equality on id keeps working through the
      index. Type refusal (code refs at d64bedf): after the id check, a
      quoted operand that fully reads as a number ('123', '000123', '-2.5',
      '1e3') is refused at parse, where_type_mismatch, "WHERE <op> on
      <var>.<key>: quoted number '<lit>'; use a number literal"
      (gql.py:306-319). Evaluate (gql.py:321-399): three-valued; AND and
      OR evaluate every child before combining (gql.py:347-356), so a
      refusal does not depend on sibling order. A quoted string against a
      stored value that reads as a number (non-finite included) is refused
      where_type_mismatch, "WHERE <op> on <var>.<key>: stored number vs
      quoted string; use a number literal" (gql.py:394-401), and nothing
      is written. A range on a missing or empty field, or a number literal
      against a non-numeric value ('abc', '-', 'NaN', ' 5'), is UNKNOWN,
      AND / OR / NOT carry UNKNOWN, and UNKNOWN is no match (so NOT over a
      no-match stays no match). A stored field is numeric iff it fully
      reads as a number (exponent allowed); number compares with number,
      string with string by code point. A non-finite numeric field (for
      example 1e999) never matches a number range (gql.py:388 at the #250
      head); a number range on a non-finite field is UNKNOWN, so it still
      matches through a true OR sibling and never under AND
      (tests/test_range_where_nonfinite_or.py). NaN does not read as a
      number (gql.py:145), so it is a non-numeric value. Equality (= <>
      !=) stays exact text: n.rowRev = 124 does not match '000124'.
      Cardinality: a node WHERE ...
      SET / DELETE that matches none is refused not_found, more than one
      cue_conflict; a relationship WHERE ... SET updates every match; a
      relationship WHERE ... DELETE (RelDropRec, gql.py:132; resolved in
      MutateGate._resolve_edge_drop, mutate_gate.py:996-1050, over the
      attrs view) refuses none not_found and more than one cue_conflict,
      and takes predicates on r only (a.* / b.* refused
      unsupported_predicate). Nothing is written on a refusal. Agent
      MATCH ... RETURN stays product-gated (gql_parse_front.py:34). rowRev:
      a stored '000124' fully reads as a number, so compare it with a
      number literal (n.rowRev > 123); a quoted operand (n.rowRev >
      '000123') is refused where_type_mismatch.
    */
    in item predicate : String;
    in item param : String;
    out item matched : String;
  }

  action def ServeRetryChoice {
    doc /*
      Implemented (MN-REQ-06.19; verify MN-VER-06-S17; tests
      tests/test_serve_restart_retry.py). One serve request, client
      side (ServePool.send, serve_pool.py; classes in serve_retry.py).
      (1) Not delivered (connect refused or reset, frame not fully
      written): wait backoff (0.1 s doubling, cap 2 s, jitter), retry
      any request. (2) Reply @ERR: serve_draining|retry_after_s=N:
      wait at least N, retry any request. (3) Reset after the frame
      was written: READ waits backoff and retries; WRITE surfaces the
      error, delivered once. (4) Each wait is clamped to what is left
      of MEMNET_SERVE_RETRY_S (default 30 s); when none is left, the
      last connect error or the draining envelope surfaces.
    */
    in item request : String;
    out item reply : String;
  }

  action def RestartRestoreChoice {
    doc /*
      Implemented (MN-REQ-06.17; verify MN-VER-06-S15; tests
      tests/test_restart_restore.py). Every serve start
      (startup_restore_or_exit, upgrade.py:725-742; code refs at d64bedf).
      (1) Candidates: checkpoint/checkpoint-manifest.json (rows a single
      file name under checkpoint/) and upgrade-manifest.json under the
      state root; upgrade-blocked.json never. A retired upgrade manifest
      stays a candidate. (2) Pre-flight each set, loading nothing:
      upgrade_manifest, upgrade_not_ready (upgrade set only),
      upgrade_snapshot_format, snapshot_not_found, upgrade_checksum,
      bad_snapshot. (3) Order newest first by manifest timestamp, else
      manifest mtime; an exact tie goes to upgrade. (4) Fall back: take the
      first set that passed; print @WARN:
      restore_fallback|<source>|<code>|<detail> on stdout and stderr for
      each newer set that failed and list it in rejected. No file at all:
      skipped. None valid: @ERR: <newest code>|<detail>, exit 3. (5) Load
      the chosen set with keep_id and preserve_clocks; a per-session
      failure exits 3 with no fallback. An empty newest set wins. (6)
      Report: upgrade-restore.json with source, timestamp,
      timestamp_source, manifest, rejected; @STAT:
      restore_source|<source>|<timestamp> then @STAT:
      upgrade_restore|ok|n|failed|m; retire the upgrade manifest (audit
      mark) only when the source is upgrade and failed = 0.
    */
    in item stateRoot : String;
    out item report : String;

    action candidates {
      doc /* Read both manifests; checkpoint and upgrade; blocked report never. */
    }
    action preflight {
      doc /* Check JSON, ready_to_stop, format, files, sha256, magic; load nothing. */
    }
    action order {
      doc /* Newest first by timestamp, else mtime; tie to upgrade. */
    }
    action fallback {
      doc /* First valid set wins; @WARN: restore_fallback per newer rejected set; none valid exits 3. */
    }
    action liveCandidate {
      doc /*
        Implemented (MN-REQ-06.17 (13), MN-REQ-06.20; PR 4,
        upgrade.py _restore_with_live; verify MN-VER-06-S22). Skipped
        when MEMNET_PERSIST=off or no live dir is on disk. Live
        authoritative (STATE.json complete=true, heartbeat at or after
        the newest valid set): restore each valid <sid> MANIFEST, never
        a sid absent from live; oversize from its set row. Else per
        session: live updated at or after the set timestamp overrides
        that sid's row; older dirs renamed <sid>.stale.<stamp>. Invalid
        dir renamed <sid>.failed.<stamp>, @WARN: restore_fallback|live|<code>.
        Then @STAT: restore_live|ok|n|fallback|m|stale|k.
      */
    }
    action load {
      doc /* keep_id, preserve_clocks; per-session failure exits 3, no fallback. */
    }
    action reportRestore {
      doc /* @STAT: restore_source, then @STAT: upgrade_restore; retire only for a clean upgrade set. */
    }
    first candidates then preflight;
    first preflight then order;
    first order then fallback;
    first fallback then liveCandidate;
    first liveCandidate then load;
    first load then reportRestore;
  }

  // Serve start-up performs this choice once per start (SafeUpgradeMod).
  action serveStartRestore : RestartRestoreChoice;

  state def SessionPersistState {
    doc /*
      MN-REQ-06.20, stage 1; implemented by PersistMod (PR 3).
      One registered session as seen by the PersistWorker when
      MEMNET_PERSIST=full. With off there is no worker and no state.
      A reply never waits on this machine (ack = applied in RAM). The
      session lock is held in capturing only; saving runs off the lock.
    */
    entry;
    then dirty;

    state clean {
      doc /* MANIFEST names a base equal to the last captured view. */
    }
    transition clean_to_dirty
      first clean
      accept EvMutateGraph
      then dirty;
    transition clean_to_dirty_limits
      first clean
      accept EvSetLimits
      then dirty;
    transition clean_to_removed
      first clean
      accept EvCloseOrExpire
      then removed;

    state dirty {
      doc /*
        change_count or header fingerprint differs from the last persist,
        a meta-only change is at least META_S old, or never persisted.
      */
    }
    transition dirty_to_capturing
      first dirty
      accept EvPersistTick
      then capturing;
    transition dirty_to_removed
      first dirty
      accept EvCloseOrExpire
      then removed;

    state capturing {
      doc /*
        Under entry.lock only: copy-on-write FrozenSessionView and
        fingerprints (try-acquire; after 5 misses one blocking acquire,
        2 s timeout). Then the lock is released.
      */
    }
    transition capturing_to_saving
      first capturing
      then saving;
    transition capturing_to_oversize
      first capturing
      accept EvPersistOversize
      then oversize;

    state saving {
      doc /*
        Off the lock: emit, full verify guard, budget check, then
        base.<G>.snap and MANIFEST.json by tmp, fsync, rename, fsync dir.
      */
    }
    transition saving_to_clean
      first saving
      accept EvPersistSaved
      then clean;
    transition saving_to_failed
      first saving
      accept EvPersistFailed
      then failed;
    transition saving_to_removed
      first saving
      accept EvCloseOrExpire
      then removed;

    state failed {
      doc /*
        persist_failed=<code>; previous files kept, tmp removed; backoff
        1 s to 60 s; RAM authoritative and writes still accepted.
      */
    }
    transition failed_to_capturing
      first failed
      accept EvPersistTick
      then capturing;
    transition failed_to_removed
      first failed
      accept EvCloseOrExpire
      then removed;

    state oversize {
      doc /*
        Rows over FULL_MAX_ROWS: MANIFEST "skipped":"oversize", no base;
        @WRN persist_oversize once; checkpoint still covers it.
      */
    }
    transition oversize_to_dirty
      first oversize
      accept EvMutateGraph
      then dirty;
    transition oversize_to_removed
      first oversize
      accept EvCloseOrExpire
      then removed;

    state removed {
      doc /*
        Close, expire drop or evict: <live>/<sid> deleted once the sid is
        still absent from the registry. Removal is never blocked by the
        worker.
      */
    }
  }

  action def ValueLineCapEnforce {
    doc /*
      Implemented for the mutate gate (MN-REQ-14.9 / 14.10; verify
      MN-VER-14-S09, S10; tests tests/test_session_bytes_budget.py).
      Bypass paths: BypassPathCapEnforce. Fixed interface (owner t1443s8385). Caps: value cap
      MEMNET_MAX_VALUE_BYTES default 32,768 bytes; line cap
      MEMNET_MAX_LINE_BYTES default 4 x 32,768 + 4,096 = 135,168 bytes,
      because the worst-case wire escape is 4x (\x1c, \x1d, \x1e each
      become 4 bytes, wire.py _SPLITLINES_ESC) plus 4,096 bytes of
      framing. On write (mutate time), before storing: (1) a value over
      the value cap is refused limit_exceeded, message
      value_bytes|{n}/{max} (unchanged); (2) the escaped wire size
      (wire.py escape rules) of the whole record line as it would be saved,
      all fields (tag, field names, separators and every value after the
      write), is checked against the line cap, and over it the write is
      refused limit_exceeded, message line_bytes|{n}/{max}; a record whose
      fields each fit can still be refused here (tag_map.py:291-298 caps
      the whole physical line); the per-record bound is the line cap; (3) a write
      over the per-session byte budget (14.10) is refused
      limit_exceeded|session_bytes (event EvSessionBytesRefused). A refused write stores nothing, so no
      accepted write makes a snapshot unsaveable. On load: a snapshot with
      a value over the configured value cap is refused clearly (value_bytes);
      an older host (default 4,096) must raise MEMNET_MAX_VALUE_BYTES and
      MEMNET_MAX_LINE_BYTES before loading a newer snapshot.
    */
    in item record : String;
    out item accepted : String;
  }

  action def BypassPathCapEnforce {
    doc /*
      Implemented (MN-REQ-14.11; verify MN-VER-14-S11; tests
      tests/test_bypass_paths_caps.py). A write path that bypasses the
      mutate gate runs the same caps as ValueLineCapEnforce, with the same
      limit_exceeded codes, and is atomic. Paths and order:
      (1) snapshot import (import_absorb): value cap on the incoming
      records first, then the write under a checkpoint, then field cap,
      whole-line cap (record, edge and SCHEMA lines) and session byte
      budget on the result; the error names the setting to raise; (2) CLI
      delete and housekeep prune: no byte-budget check (a delete shrinks the
      session, as mutate deletes always go through), but every rewritten
      edge and SCHEMA line must pass the line cap, else the whole delete or
      prune is refused and nothing is removed; (3) snapshot load keeps the
      loader refusal of an over-cap value or line and refuses a snapshot
      over budget; snapshot save refuses an over-budget session and writes
      no file; ingest commits through the mutate gate. On any refusal the
      store, relations and indexes are restored to the entry state.
    */
    in item records : String;
    out item accepted : String;
  }

  action def WhereSetRefusalFix {
    doc /*
      Implemented (defect D02 fixed; verify MN-VER-14-D02; per MN-REQ-03.4
      honour-or-refuse). A WHERE on a relationship pattern combined with
      SET is honoured: the WHERE takes the same predicates as a node WHERE
      (=, AND, OR, NOT, parentheses and, since MN-REQ-14.1, < > <= >=;
      RangeWhereCompare) and the SET applies to exactly the
      relationships that match the pattern and the WHERE; nothing is
      deleted and non-matching relationships are unchanged. A shape that
      stays unsupported (for example a range comparison whose right
      operand is a property or a $param, or a range on r.id) is refused
      unsupported_predicate with a message naming the clause used (SET /
      WHERE, never DELETE), with no partial write. A relationship WHERE+SET
      that matches nothing, or whose end id does not resolve, is refused
      not_found with no write. SET on a protected relationship field (id,
      merge, src, dist, relation) is refused invalid_field with no write.
      A relationship SET with no WHERE and no id pattern is refused
      unsupported_predicate naming SET / WHERE, with no write; a SET whose
      relationship pattern carries an id ([r {id:…}]) needs no WHERE; an
      end-node id alone does not exempt it (refused unsupported_predicate).
      Quoted literals in WHERE or SET are never scanned as SET targets. Evidence:
      tests/test_d02_where_set_refusal.py, tests/test_d02_followups.py.
    */
    in item statement : String;
    out item reply : String;
  }

  attribute def EvIdMinted {
    doc /* A UUIDv7 id accepted by the id index (MN-REQ-14.6). */
  }
  attribute def EvIdDeleted {
    doc /* Record deleted; its id becomes an id-only tombstone. */
  }
  attribute def EvIdRetired {
    doc /* Tombstone sealed in a saved snapshot; id retired forever. */
  }
  attribute def EvBytesWrite {
    doc /*
      An accepted write that changes the session's escaped snapshot line
      bytes: any write whose new total, after the whole mutate, is at or
      under the budget (newTotal <= budget; the code refuses only
      newTotal > budget). A refused write stores nothing and raises no
      EvBytesWrite. The guards on the state def pick the target state.
    */
    attribute newTotal : Integer;
  }
  attribute def EvBytesReachBudget {
    doc /*
      The total reaches the budget without a write. A load over the
      budget is refused, so this event fires only when a load lands
      exactly at the budget, or when MEMNET_MAX_SESSION_BYTES is
      lowered under a loaded total. EvBytesWrite and EvBytesReachBudget are
      disjoint by cause: a write is always EvBytesWrite, never this event.
    */
    attribute newTotal : Integer;
  }
  attribute def EvBytesFree {
    doc /* Bytes released (value shrunk or record deleted). */
    attribute newTotal : Integer;
  }
  attribute def EvSessionBytesRefused {
    doc /*
      A refusal limit_exceeded|session_bytes (MN-REQ-14.10). It is an
      observation only: atBudget is a function of the byte total, not of
      this event. Other refusals (type_mismatch, line_bytes, value_bytes;
      generic EvError) say nothing about the total.
    */
  }

  state def IdLifecycle {
    doc /*
      PROPOSAL (MN-REQ-14.6 / 14.4; verify MN-VER-14-S06; target only).
      Life of one real id: live -> tombstoned (deleted) -> retired. Ids
      are never reused: no transition leads back to live, and the id index
      refuses a write that names an existing or tombstoned id. Lookup of a
      tombstoned or retired id returns "deleted", never not_found and
      never another record. Save, load and restore never mint or rewrite
      ids.
    */
    entry;
    then live;

    state live {
      doc /* Record present; id in the id index. */
    }
    transition delete_to_tombstone
      first live
      accept EvIdDeleted
      then tombstoned;

    state tombstoned {
      doc /*
        Deleted: id-only tombstone (id + deleted marker) in the index and
        snapshot. Not counted against the record cap (14.5); counted toward
        the per-session byte budget (14.10).
      */
    }
    transition tombstone_to_retired
      first tombstoned
      accept EvIdRetired
      then retired;

    state retired {
      doc /* Terminal. The id is never reused or changed. */
    }
  }

  state def SessionByteBudgetStates {
    doc /*
      Implemented (MN-REQ-14.10, 14.11; verify MN-VER-14-S10, S11; tests
      tests/test_session_bytes_budget.py, tests/test_bypass_paths_caps.py).
      Per-session byte budget over escaped snapshot line bytes. Default
      163,840,000 bytes (DEFAULT_MAX_SESSION_BYTES). Setting:
      MEMNET_MAX_SESSION_BYTES. A write, load, import or save that
      would put the total over the budget is refused
      limit_exceeded|session_bytes {n}/{max} and changes nothing. atBudget
      means the total is at or over the budget (a lowered setting can leave
      a loaded session over it); it does not mean that a refusal happened.
      One rule in every state: a delete skips only the budget check; the
      field and line caps still run. A write is accepted only if the new
      total ends at or under the budget (newTotal <= budget), otherwise it
      is refused session_bytes and nothing is stored. So a write passes only
      if its new total ends at or under the budget, even while the total is
      at or over the budget. A mutate that both deletes and writes is
      checked once, on the total after both: it is accepted if that
      total is at or under the budget, else the whole mutate is refused
      and neither the delete nor the write is stored. A write that lands
      exactly on the budget is accepted and leaves the session atBudget.
      newTotal is the total after the event; budget is the setting.
      The total is maintained incrementally (MN-REQ-14.12; verify
      MN-VER-14-S12).
    */
    attribute newTotal : Integer;
    attribute budget : Integer;

    entry;
    then underBudget;

    state underBudget {
      doc /* Total bytes < budget. */
    }
    transition write_within
      first underBudget
      accept EvBytesWrite
      if newTotal < budget
      then underBudget;
    transition write_lands_on_budget
      first underBudget
      accept EvBytesWrite
      if newTotal >= budget
      then atBudget;
    transition free_within
      first underBudget
      accept EvBytesFree
      then underBudget;
    transition write_reaches_budget
      first underBudget
      accept EvBytesReachBudget
      then atBudget;

    state atBudget {
      doc /*
        Total bytes >= budget. A delete skips only the budget check; the
        field and line caps still run. A write is accepted only if the new
        total ends at or under the budget, else it is
        refused session_bytes and stores nothing. The state returns to
        underBudget only when the new total is below the budget; a free or
        write that leaves the total at or over it stays atBudget.
      */
    }
    transition free_bytes
      first atBudget
      accept EvBytesFree
      if newTotal < budget
      then underBudget;
    transition write_fits
      first atBudget
      accept EvBytesWrite
      if newTotal < budget
      then underBudget;
    transition stay_at_budget
      first atBudget
      accept EvBytesFree
      if newTotal >= budget
      then atBudget;
    transition write_stays_at_budget
      first atBudget
      accept EvBytesWrite
      if newTotal >= budget
      then atBudget;
  }
}
