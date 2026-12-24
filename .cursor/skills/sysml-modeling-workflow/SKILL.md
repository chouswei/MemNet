---
name: sysml-modeling-workflow
description: >-
  Primary SysML workflow in this MemNet repo: MemNet-first turn, model-first
  .sysml edits, validate, outputs sync. Triggers: modeling workflow, memnet sysml,
  6-step turn, sysml-models.
metadata:
  pattern: pipeline
  domain: sysml-v2
  version: "1.6"
  product: memnet-llm==0.23.1
  pairs_with: [sysml-memnet-cache, sysml-memnet-documentation, sysml-gql, sysml-modeling-session-checklist, mcp-memnet, memnet-nested-sessions, sysml-ssot-to-code]
token_guardrails: |
  - Follow the turn table. This checkout is desk-based: the SysMLEdge desk memnet is model truth; sysml-models/ is its export only (never hand-edit); MemNet is relatives.
  - modelbasedPrj-* is repo-based (MUST NOT use SysMLEdge as model SSOT).
  - SysMLEdgePrj-* bound: desk hosts the model graph (playbook host mode).
  - pin_map from a cue before edit; mutate after validate.
  - Nested interiors: memnet-nested-sessions (not N maps in one generate).
---

# SysML modeling workflow

This **MemNet product** checkout is **desk-based**: the SysMLEdge desk `memnet` is the model truth. **`sysml-models/`** is a **desk export only** (`models/*.sysml` + `.desk-rev`): never hand-edit it. Every desk Save is followed by an export PR that replaces `sysml-models/` and updates `.desk-rev`; between a Save and its export PR merge the repo lags the desk. A **`modelbasedPrj-*`** overlay is repo-based (git `sysml-models/`; **MUST NOT** use SysMLEdge as model SSOT). A **`SysMLEdgePrj-*`** overlay when bound uses the SysMLEdge desk as working model SSOT. MemNet stays campaign working memory.

## Turn sequence

| Step | Action | MemNet |
|------|--------|--------|
| **1** | In-process: skip serve probe. TCP: `serve_status`; if down → `.sysml` only | — |
| **2** | `pin_map(kind='TSK', locators=['goal=TSK_model_<short>'], …)` leftover `anchor=` / `id=` named leftover | READ |
| **3** | Narrow `Read` at `SYM.line` of the export; stage the edit on the desk (`stageDelta`), never in `sysml-models/models/*.sysml` | — |
| **4** | Validate on the desk (`validateModel`, once per proposal) | — |
| **5** | After the owner's Save: export PR replaces `sysml-models/` and `.desk-rev`; update `docs/case-studies/` iff structure changed | — |
| **6** | `mutate` delta + `SYM.line` refresh; settle the turn | WRITE |

**Warm miss** → [sysml-memnet-snap.md](../sysml-memnet-documentation/references/sysml-memnet-snap.md), then step 3.

**Look loop** (catalog / interiors) is **not** a seventh table step: [memnet-nested-sessions](../memnet-nested-sessions/SKILL.md) and `docs/application-notes/system/llm-sysml-v2-modeling.md`.

Skip step 6: comment-only; MemNet down; question with no edit.

### Read budget

Pin map first. At most two `Read` windows at `SYM.line`. Do not re-read whole `deploy.sysml` on a warm hit. Policy: [sysml-memnet-read-policy.md](../sysml-memnet-documentation/references/sysml-memnet-read-policy.md).

### Model-first

1. Stage the edit on the desk (never hand-edit **`sysml-models/models/*.sysml`**).
2. Validate on the desk; after Save, export PR; sync **`docs/case-studies/`**.
3. Align engine/MCP code only when the model says so. Which file realises a part: [sysml-ssot-to-code](../sysml-ssot-to-code/SKILL.md) (allocate map; MUST NOT invent `sysmledge`).

## Routing (this checkout)

| Need | Path |
|------|------|
| Relatives cache | [sysml-memnet-cache](../sysml-memnet-cache/SKILL.md) |
| Snap / patterns | [sysml-memnet-documentation](../sysml-memnet-documentation/SKILL.md) |
| Thin GQL bridge | [sysml-gql](../sysml-gql/SKILL.md) |
| SSOT → code tracker | [sysml-ssot-to-code](../sysml-ssot-to-code/SKILL.md) |
| Preflight | [sysml-modeling-session-checklist](../sysml-modeling-session-checklist/SKILL.md) |
| MCP tools | [mcp-memnet](../mcp-memnet/SKILL.md) |

Hardware generators, Mermaid, `mcp-sysml-v2`, and pack-only `sysml-*` skills are **not** vendored here. Do not invent those paths.

## See also

- [AGENTS.md](../../../AGENTS.md)
- `docs/application-notes/system/llm-sysml-v2-modeling.md`
