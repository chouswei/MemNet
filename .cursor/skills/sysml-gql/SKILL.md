---
name: sysml-gql
description: >-
  Thin SysML v2 × MemNet GQL bridge: campaign TSK, cue pin_map, narrow .sysml
  edit, then mutate deltas. Triggers: sysml gql, modeling pin_map, TSK_model GQL,
  hasPort satisfies allocates.
metadata:
  pattern: pipeline
  domain: sysml,memnet
  version: "1.3"
  product: memnet-llm==0.23.1
  pairs_with: [mcp-memnet, memnet-format, sysml-memnet-cache, sysml-memnet-documentation, sysml-modeling-workflow, memnet-nested-sessions, sysml-ssot-to-code]
token_guardrails: |
  - GQL only. No Layer / pipe @TAG. leftover NEW / leftover anchor= named leftover.
  - This checkout: .sysml is structure; MemNet is relatives. Kind map: sysml-memnet-patterns.md.
  - SysMLEdge-based overlays: bound desk is model SSOT; MemNet stays campaign memory.
---

# SysML × MemNet GQL

**Stores:** in this engine checkout the SysMLEdge desk memnet is the model truth and `sysml-models/*.sysml` (structure and satisfy) is its export only. MemNet = atomised relatives for the next turn (campaign working memory). Downstream **SysMLEdge-based** bound overlays: the desk graph is working model SSOT; do not substitute product `pin_map` for MemNet `pin_map`.

## Turn loop

| Step | Action |
|------|--------|
| 1 | Cue `TSK_model_<short>` (`pin_map` `depth=0` if unknown). Warm miss → mint via `mutate` |
| 2 | `pin_map(kind='TSK', locators=['goal=TSK_model_<short>'], depth=2, max_rows=50)` |
| 3 | `Read` at `SYM.line`; edit `sysml-models/models/*.sysml` (or the live root) |
| 4 | Validate until pass |
| 5 | `mutate` deltas + refresh `SYM.line` |

Six-step snap: [sysml-memnet-snap.md](../sysml-memnet-documentation/references/sysml-memnet-snap.md). Nest cuts: [memnet-nested-sessions](../memnet-nested-sessions/SKILL.md).

## Construct map (abbrev)

Closed enums: [sysml-memnet-patterns.md](../sysml-memnet-documentation/references/sysml-memnet-patterns.md).

| SysML v2 | Node | Typical rels |
|----------|------|--------------|
| part | `:PRT` | `:declaredIn`, `:hasPort` |
| port | `:POR` | `:typedBy`, port-port `:BIND` |
| connection | `:CON` (node, not a bare edge) | `:connects` |
| requirement | `:REQ` | — |
| item | `:ITM` | `:flowOf` |
| state / action | `:BEH` | `:declaredIn` |
| satisfy / allocate | rel only | `:satisfies` / `:allocates` |
| file / line | `:MOD` / `:SYM` | `:inFile` |

Product `SoftwareAllocate` (SSOT part → live module) is the implementation ledger in `sysml-models/models/implementation.sysml`. Cue `goal=TSK_model_alloc`. Skill: [sysml-ssot-to-code](../sysml-ssot-to-code/SKILL.md). MUST NOT invent a `sysmledge` path. leftover pack `sysml-allocate-generator` is **not** vendored here.

`:CON` matches Schummer & Hyba (2022) `:HYPERNODE` — SysML connector as LPG node ([arXiv:2201.06363](https://arxiv.org/abs/2201.06363)). Ends stay edges. Not a mission `TSK`.

```cypher
MATCH (t:TSK {goal: 'TSK_model_<short>'})
CREATE (p:PRT {name: 'Pdu', kind: 'partUsage'})-[:hasPort]->(por:POR {name: 'pwr_in', kind: 'portUsage', dir: 'in'})
CREATE (p)-[:satisfies]->(:REQ {requirementId: 'R1'})
```

Cue and MATCH by labels+properties (`goal`, `name`, `qname`, `path`, `requirementId`). leftover nickname `id` / `locators=['id=…']` are leftover.

## Related

[mcp-memnet](../mcp-memnet/SKILL.md) · [memnet-format](../memnet-format/SKILL.md) · [sysml-memnet-cache](../sysml-memnet-cache/SKILL.md)
