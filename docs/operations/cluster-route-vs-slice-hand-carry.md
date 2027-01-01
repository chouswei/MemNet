# ClusterRoute vs SliceHandCarry

Agents keep conflating two moves. They are not the same invent. **tip≠face.** Invent-only: no engine code, no SemVer. Public operator: **SysteMirage**.

#191 is closed: for online products, ClusterRoute shipped as the product gateway, `memnet-mcp --transport gateway` ([`product-gateway-contract.md`](product-gateway-contract.md)). The gateway has no same-sid relocate, so the cross-host path in column A stays invent-only. SliceHandCarry is unchanged.

| | **ClusterRoute (A)** | **SliceHandCarry (B)** |
|---|---|---|
| **What** | Where the session **lives** | Explicit **copy** into another session |
| **Issue / req** | [#191](https://github.com/sysci-labs/MemNet/issues/191) / MN-REQ-06.9 | [#47](https://github.com/sysci-labs/MemNet/issues/47) cousin / MN-REQ-06.10 |
| **Nest** | `MemNetLanMcpFront.clusterRoute` | `SliceHandCarry` |
| **One diagram** | `MemNetTwoMoves` (both children) | same |
| **Live hop?** | No. MCP forwards to the **owning** serve | No. A **file** leaves one serve |
| **`pin_map`** | Owning serve only. MUST NOT span backends | After absorb, **dest** session only |
| **`import_slice`** | Not this move | Removed in 1.0 (#375); it once ran only when both sessions were on the **SAME** serve |
| **Cross-host path** | Optional same-sid relocate: `session_save` → copy → `session_load` → update registry | `export_pin_map` or `session_save` → LAN file copy → dest `mutate` / `session_load` |
| **`import_slice(from_url)`** | Not shipped | Not shipped |
| **Caps / truncation** | Survive routing. Loud incomplete if a backend is down or clipped | Survive the file. MUST NOT claim a complete extract when clipped |
| **Commit gate** | Owning serve | Dest session’s owning serve after absorb |
| **Shared graph DB** | No (Neo4j retired [#189](https://github.com/sysci-labs/MemNet/issues/189)) | No |
| **Result** | Same session, one owner | Dest session absorbs a copy; source still lives on source |

Model: `MemNetTwoMoves` outside `MemNetSystem` (`MN-VER-06-S08`). Cluster detail: [`memnet-lan-mcp-front.md`](memnet-lan-mcp-front.md). Case study: [`docs/case-studies/cluster-route-vs-slice-hand-carry-case-study.md`](../../docs/case-studies/cluster-route-vs-slice-hand-carry-case-study.md).

`inventOnly=true`; `implemented=false`; `codeApproved=false`.
