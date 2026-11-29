# SSOT → code allocate map (implementation tracker)

**SSOT:** `sysml-models/models/implementation.sysml` (`SoftwareAllocate`).  
**Verify:** MN-REQ-06.7 / MN-VER-06-S04 (`ImplementationTracker`).  
**Use:** this table is the ledger. Cue `TSK_model_alloc` / `qname=MemNetImplementation`. When a module ships or moves, edit the allocate row, sync this file, run `pytest tests/test_sysml_ssot_to_code.py`. A missing path fails CI (`missingPathFailsCi`). Hatch stays **0.19.11**. Not #47.

**Wheel:** one `memnet-llm` package, many hosts (`oneWheelManyHosts=true`). MemNet MCP = tip/ops (`tipIsFace=false`). Cousin `sysmledge` is **not** a row (`sysmlEdgeTracked=false`).

| Allocate | Logical (SSOT) | Code | path | pyName | track |
|----------|----------------|------|------|--------|-------|
| coreToWheel | `memNetSystem.core` | `wheel.core` | `parts/common/memnet/memnet` | `memnet` | true |
| mcpToWheel | `memNetSystem.mcp` | `wheel.mcp` | `parts/memnet-mcp/software/memnet_mcp/server.py` | `memnet_mcp.server` | true |
| fleetToWheel | `opsFleet` | `wheel` | Hatch `memnet-llm` | `memnet-llm` | true |
| dropletServiceToCore | `opsFleet.droplet.memnet.core` | `wheel.core` | `parts/common/memnet/memnet` | `memnet` | true |
| dropletMcpToTip | `opsFleet.droplet.memnet.mcp` | `wheel.mcp` | `parts/memnet-mcp/software/memnet_mcp/server.py` | `memnet_mcp.server` | true |
| deviceServiceToCore | `opsFleet.devices.service` | `wheel.core` | `parts/common/memnet/memnet` | `memnet` | true |
| inProcessToMod | `…transport.inProcess` | `inProcessMod` | `parts/common/memnet/memnet/in_process_engine.py` | `memnet.in_process_engine` | true |
| ipcToMod | `…transport.ipc` | `ipcMod` | `parts/common/memnet/memnet/local_ipc_gateway.py` | `memnet.local_ipc_gateway` | true |
| tcpToMod | `…transport.tcp` | `tcpMod` | `parts/common/memnet/memnet/serve.py` | `memnet.serve` | true |
| tcpDaemonToMod | `…transport.tcp` | `serveDaemonMod` | `parts/common/memnet/memnet/serve.py` | `memnet.serve` | true |
| adminUsageToMod | `…transport.tcp.adminUsage` | `adminUsageMod` | `parts/common/memnet/memnet/admin_usage.py` | `memnet.admin_usage` | true |
| verbUsageToMod | `…transport.inProcess.verbUsage` | `verbUsageMod` | `parts/common/memnet/memnet/verb_usage.py` | `memnet.verb_usage` | true |
| safeUpgradeToMod | `…transport.tcp.safeUpgrade` | `safeUpgradeMod` | `parts/common/memnet/memnet/upgrade.py` | `memnet.upgrade` | true |
| serveRetryToMod | `…transport.tcp.clientRetry` | `serveRetryMod` | `parts/common/memnet/memnet/serve_retry.py` | `memnet.serve_retry` | true |
| serveCheckpointToMod | `…transport.tcp.serveCheckpoint` | `serveCheckpointMod` | `parts/common/memnet/memnet/checkpoint.py` | `memnet.checkpoint` | true |
| persistWorkerToMod | `…transport.tcp.persistWorker` | `persistMod` | `parts/common/memnet/memnet/persist.py` | `memnet.persist` | true |
| cliToMod | `memNetSystem.core.cli` | `cliMod` | `parts/common/memnet/memnet/cli.py` | `memnet.cli` | true |
| sessionsToMod | `…sessions` | `sessionsMod` | `parts/common/memnet/memnet/session.py` | `memnet.session` | true |
| storeToMod | `…sessions.store` | `storeMod` | `parts/common/memnet/memnet/mem_store.py` | `memnet.mem_store` | true |
| memStoreToMod | `…sessions.store` | `memStoreMod` | `parts/common/memnet/memnet/mem_store.py` | `memnet.mem_store` | true |
| capsToMod | `…sessions.caps` | `capsMod` | `parts/common/memnet/memnet/config.py` | `memnet.config` | true |
| capsAclToMod | `…sessions.caps` | `capsAclMod` | `parts/common/memnet/memnet/acl.py` | `memnet.acl` | true |
| gqlToMod | `…sessions.gqlWire` | `gqlMod` | `parts/common/memnet/memnet/gql_codec.py` | `memnet.gql_codec` | true |
| parseFrontToMod | `…gqlWire.parseFront` | `parseFrontMod` | `parts/common/memnet/memnet/gql_parse_front.py` | `memnet.gql_parse_front` | true |
| productGateToMod | `…gqlWire.productGate` | `gqlPyMod` | `parts/common/memnet/memnet/gql.py` | `memnet.gql` | true |
| schemaToMod | `…sessions.schema` | `schemaMod` | `parts/common/memnet/memnet/tag_map.py` | `memnet.tag_map` | true |
| snapToMod | `…sessions.snap` | `snapMod` | `parts/common/memnet/memnet/snapshot.py` | `memnet.snapshot` | true |
| snapshotAclToMod | `…sessions.snap` | `snapAclMod` | `parts/common/memnet/memnet/snapshot.py` | `memnet.snapshot` | true |
| housekeepToMod | `…sessions.housekeep` | `housekeepMod` | `parts/common/memnet/memnet/housekeep.py` | `memnet.housekeep` | true |
| mutateToMod | `…commit.mutate` | `mutateMod` | `parts/common/memnet/memnet/mutate_gate.py` | `memnet.mutate_gate` | true |
| rsvToMod | `…commit.reserve` | `rsvMod` | `parts/common/memnet/memnet/neighbourhood_reserve.py` | `memnet.neighbourhood_reserve` | true |
| sameThingToMod | `…commit.sameThing` | `sameThingMod` | `parts/common/memnet/memnet/same_thing_absorb.py` | `memnet.same_thing_absorb` | true |
| pinMapToMod | `…shapedRead.pinMap` | `pinMapMod` | `parts/common/memnet/memnet/pin_map_composer.py` | `memnet.pin_map_composer` | true |
| findToMod | `…shapedRead.find` | `pinMapMod` | `parts/common/memnet/memnet/pin_map_composer.py` | `memnet.pin_map_composer` | true |
| peakLToMod | `…recall.seed.peak` | `peakLMod` | `parts/common/memnet/memnet/peak_l.py` | `memnet.peak_l` | true |
| absorbToMod | `…importReceive.absorb` | `absorbMod` | `parts/common/memnet/memnet/import_absorb.py` | `memnet.import_absorb` | true |
| cheapLlmToMod | `…guard.cheapLlm` | `cheapLlmMod` | `parts/common/memnet/memnet/cheap_llm_import_guard.py` | `memnet.cheap_llm_import_guard` | true |
| ingestToMod | `memNetSystem.pinMaps` | `ingestMod` | `parts/common/memnet/memnet/pin_map_ingest.py` | `memnet.pin_map_ingest` | true |
| exportToMod | `memNetSystem.pinMaps.export` | `exportMod` | `parts/common/memnet/memnet/pin_map_export.py` | `memnet.pin_map_export` | true |
| catalogToMod | `memNetSystem.pinMaps.catalog` | `catalogMod` | `parts/common/memnet/memnet/catalog_snap.py` | `memnet.catalog_snap` | true |
| mcpToolsToMod | `memNetSystem.mcp.tools` | `mcpFacadeMod` | `parts/memnet-mcp/software/memnet_mcp/server.py` | `memnet_mcp.server` | true |
| mcpToolsToServer | `memNetSystem.mcp.tools` | `wheel.mcp` | `parts/memnet-mcp/software/memnet_mcp/server.py` | `memnet_mcp.server` | true |
| mcpBridgeToMod | `memNetSystem.mcp.bridge` | `mcpBridgeMod` | `parts/memnet-mcp/software/memnet_mcp/client.py` | `memnet_mcp.client` | true |
| mcpHttpToMod | `memNetSystem.multitask.sharedStore` | `mcpHttpMod` | `parts/memnet-mcp/software/memnet_mcp/http_transport.py` | `memnet_mcp.http_transport` | true |
| lawSeedToMod | `memNetSystem.mcp.seed` | `lawSeedMod` | `parts/memnet-mcp/software/memnet_mcp/seed.py` | `memnet_mcp.seed` | true |
| productGatewayToMod | `lanMcpFront.productGateway` | `productGatewayMod` | `parts/memnet-mcp/software/memnet_mcp/product_gateway.py` | `memnet_mcp.product_gateway` | true |
| proxyNodeToMod | `…sessions.schema` | `proxyMod` | `parts/common/memnet/memnet/proxy.py` | `memnet.proxy` | true |
| followProxyToMod | `…recall.shapedRead` | `proxyMod` | `parts/common/memnet/memnet/proxy.py` | `memnet.proxy` | true |

Ellipsis `…` shortens `memNetSystem.core.transport.inProcess.memory.sessions` (and RecallCommit under that). Full qnames live on the `end logical` lines in `implementation.sysml`.

## Not tracked (MUST NOT invent)

| Name | Why |
|------|-----|
| `CousinSysMLEdgeNotInRepo` / `sysmledge` | Product invent face is cousin; `inThisRepo=false`; `track=false`; `sysmlEdgeTracked=false`; `mustNotInventUploadBind` |
| N-server federation (#47) | `nServerFederation=false`; not a code allocate |

## How to track

1. Open this map (or `pin_map` on `goal=TSK_model_alloc`).
2. Find the logical part. The `path` column is the live module.
3. `track=true` and `implemented=true` means the file or directory **must exist** (honesty test).
4. Ship or move a module → edit `implementation.sysml` first, then this map, then pytest.
5. MUST NOT add a `sysmledge` path row.
