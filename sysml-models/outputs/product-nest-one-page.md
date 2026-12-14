# Product nest (one page)

Mission working memory: hand off by **session id**; GQL ask/commit; no graph dump in chat.

```text
MemNetSystem                          // SharedLlmMemory product
├── Core
│   ├── Session                       // session id = SSOT handle
│   ├── GQL                           // GqlCodec + ProductGqlGate (reject Layer)
│   └── RecallCommit                  // TWO operators only
│       ├── Recall                    // cue → pin_map (outline / Peak_L honesty)
│       └── Commit                    // mutate (+ RSV lease)
├── Multitask
│   ├── Path A                        // shared session → re-pin (no import nest)
│   └── Path B                        // slice → ImportGuard (optional soft)
│                                     //        → ImportAbsorb (hard)
                                      // no durable cabinet (durableCabinetShipped=false);
                                      // file snapshot is the durable copy

APPLICATION LOOK   CousinPointingContrast (eight cousins; SysMLEdge
                   is a distinct pin_map / not MemNet SSOT; overlay family
                   SysMLEdgePrj-*; this engine repo is repo-based git SSOT;
                   downstream bound desk is working model SSOT),
                   HostSearchBridge, …
ARCHIVE LOOK       MemNetArchive (models/archive.sysml) — leftover_* /
                   TierACodec / retired Neo4j cabinet (#187); LegacyPipe* live, deprecated, kept;
                   ProjectMemNet MUST NOT import
OPS LOOK           MemNetUsageDashboard — human look only; not agent wire
SERVE ADMIN LOOK   AdminUsageReport on TcpServeBridge — admin JSON; opaque alias; not agent MCP (MN-REQ-06.11)
SERVE UPGRADE      SafeServeUpgrade on TcpServeBridge — drain, manifest, restore, retire (MN-REQ-06.14)
SERVE CHECKPOINT   ServeCheckpoint on TcpServeBridge — loaded sessions to disk, no drain (MN-REQ-06.15)
OPS FLEET          MemNetOpsFleet — device MemNet services; one MemNet MCP at droplet (tip/ops; tip≠face; product face is sysmledge)
OPS ACCESS         TipMemNetAccessPortal — Szu-Wei invite, Google login, Bearer for keyed tip MCP at droplet WWW (tip≠face; not sysmledge; portal sidecar; look-only service/client status)
OPS LAN FRONT      MemNetLanMcpFront — ClusterRoute: one MCP catalogue over N LAN serves (#191 closed; tool union and SnapshotHandCarry inventOnly; tip≠face)
OPS FRONT DESK MemNetProductGateway — THE one front desk for SysMLEdge, Endleaf, Atelier, Copperleaf and plain MCP; serve cluster behind it (MN-REQ-06.12, 06.22; implemented; tip≠face; not mn_tip_). Plain MCP through it: not yet implemented
OPS TWO MOVES      MemNetTwoMoves — ClusterRoute vs SliceHandCarry (inventOnly #191 / #47 cousin; explicit copy ≠ live hop; not shipped)
IMPLEMENTATION     MemNetImplementation — SoftwareAllocate SSOT → live modules; tracker ledger; one Hatch wheel many hosts; sysmledge not in wheel
```

## Soft-pass kills (this cut)

- Leftovers nested under Schema / GraphStore on the product path
- Dashboard as manage / agent web API (`agentWire=false`, `httpImplemented=false`)
- Admin usage report on the agent MCP tool list (`onAgentMcp=false`; `adminUsageToolNested=false`)
- Admin usage report emitting `mn_*` session ids or graph content (`emitsRealSessionId=false`)
- Unconfigured admin token returning an empty report as complete (`admin_unconfigured`)
- Tip as face (`tipIsFace=false`)
- Unparking HTTP dashboard code
- A second product MCP on a device (`mcpCount=1`, `mcpNested=false` = no product MCP nested; `tipMcpLegal=true`)
- Teaching droplet MemNet MCP as the product invent face (product face is `sysmledge`; `mustNotInventUploadBind`; tip≠face)
- Teaching “device must never run any MCP” as a ban on ops tip
- Tip path answering a product question (product agents → `sysmledge` only)
- Tip access portal as a sysmledge / `openProject` key page (`isSysmlEdgeProduct=false`)
- Unauthenticated MemNet MCP on droplet WWW (`unauthenticatedWwwMcp=false`; keyed tip stays)
- This portal granting open MemNet to strangers (free path is SysMLEdge free tier or `memnet-llm` self-host)
- Selling invent_2_green (`sellsInvent2Green=false`; `portalWebImplemented=true`; `inventOnly=false`)
- Unparking engine usage-dashboard HTTP from the portal status look (`unparksUsageDashboard=false`; dashboard `httpImplemented=false`)
- N-server federation (`nServerFederation=false`; #47)
- LAN MCP front as shipped code (`MemNetLanMcpFront.inventOnly=true`; `implemented=false`; `codeApproved=false`; #191)
- Treating the nested product gateway as the #191 catalogue (`MemNetProductGateway` is the shipped memnet-mcp cut and a sibling of the inventOnly front)
- SliceHandCarry as a live hop or cross-host `import_slice` (`SliceHandCarry.isLiveHop=false`; `importSliceAcrossHosts=false`; `importSliceFromUrl=false`; #47 cousin)
- Silent hash as sole session routing (`silentHashRouting=false`; registry entry preferred)
- `pin_map` / `find` spanning backends (`pinMapSpansBackends=false`)
- Silent session migrate / shipped `import_slice(from_url)` (`silentMigrate=false`; `importSliceFromUrl=false`)
- SemVer `b` (honesty `c` only; goldfish loop unchanged)
- SysMLEdge product face nested in the Hatch wheel (`sysmlEdgeInWheel=false`; `CousinSysMLEdgeNotInRepo`)
- One Python package per host (`oneWheelManyHosts=true`)

Honesty that leftovers exist lives on the **ARCHIVE** shelf, not on `ProjectMemNet` load (`sysml-models/config.yaml` omits `archive.sysml`; `root.sysml` does not import `MemNetArchive`).

## Review (TTL file + nest)

Session TTL drops **RAM**. Explicit `session_save` and expire-save write **one** file blob. Expire-save is **off** unless `MEMNET_SAVE_ON_EXPIRE`. Disk file stays until the user deletes it; `session_load` restores RAM (`session_load(session=<sid>)` resolves the expire-dir snap when the caller already holds the sid; `loadByKnownSid`). This file is the only durable copy; the cabinet is removed (`durableCabinetShipped=false`; `MN-VER-01-S03`, `MN-VER-06-S06`). Neo4j is archived (#187).

ARCHIVE leftover fog remains **off** `ProjectMemNet` load (`leftoverFogNested=false`, `leftoverArchiveOffLoad=true`). OPS `MemNetUsageDashboard` remains look-only (`httpImplemented=false`, `tipIsFace=false`, `agentWire=false`). SERVE `AdminUsageReport` remains on `TcpServeBridge` (`onAgentMcp=false`, `emitsRealSessionId=false`, `peekOnly=true`, `mcpProductLabelOpen=true`). OPS `MemNetOpsFleet` remains outside `MemNetSystem` (`mcpCount=1` = one MemNet MCP at droplet, `nServerFederation=false`, `productInventFace=sysmledge`, `tipIsFace=false`). OPS `TipMemNetAccessPortal` remains outside `MemNetSystem` (`tipIsFace=false`, `keyedWwwMcp=true`, `unauthenticatedWwwMcp=false`, `isSysmlEdgeProduct=false`, `inventOnly=false`, `portalWebImplemented=true`, `sellsInvent2Green=false`, `statusLookOnly=true`, `unparksUsageDashboard=false`). OPS `MemNetLanMcpFront` remains outside `MemNetSystem` (`inventOnly=true`, `implemented=false`, `codeApproved=false`, `nServerPeerHandoff=false`, `pinMapSpansBackends=false`, `worthBuildingVisible=true`; #191). `MemNetProductGateway` is the shipped memnet-mcp cut and the one front desk, a sibling of the front (`implemented=true`, `reusesTipBearer=false`, `isFrontDesk=true`, `plainMcpRoutedThroughDesk=true`, opt-in; MN-REQ-06.12, 06.22) while the catalogue stays inventOnly. OPS `MemNetTwoMoves` remains outside `MemNetSystem` (`inventOnly=true`, `implemented=false`, `clusterIsWhereSessionLives=true`, `sliceIsExplicitCopy=true`, `liveHop=false`, `importSliceAcrossHosts=false`; #191 / #47 cousin). IMPLEMENTATION `MemNetLlmWheel` remains one Hatch package for many hosts (`oneWheelManyHosts=true`, `sysmlEdgeInWheel=false`). IMPLEMENTATION tracker (`ImplementationTracker`) watches allocate rows (`missingPathFailsCi`; `sysmlEdgeTracked=false`).
