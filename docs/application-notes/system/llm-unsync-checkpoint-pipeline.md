# Unsync checkpoint pipeline — a MemNet application note

> **Dialect:** GQL only — [`docs/grammar/gql-wire-profile.md`](../../grammar/gql-wire-profile.md). Product shape: [`docs/SHAPE.md`](../../SHAPE.md). Shared contract: [`docs/application-notes/README.md`](../README.md). Do **not** teach Layer / Tier A.

**Class:** coordinator doctrine for unsync Multitask waves. Teaching only: no new MemNet verbs, no MN-REQ-12 change.

**Purpose.** The parent coordinates unsync waves while MemNet is **shared working memory** (mission campaign). Chat is never mission SSOT. MemNet is not the structural model graph. Roles are roles, not nicknames. The next coordinator turn is a **checkpoint**, not a poll.

## Cite, do not fork

This note is **not** a second SSOT for transport, shared session or parent/worker MemNet MUST. Cite these and stop. MUST NOT restate their TCP / HTTP / in-process tables or parent-worker MUST tables.

| Layer | Owns | Path |
|-------|------|------|
| **This note** | Role pipeline, atom positioning, checkpoint gates, soft-pass kills | this file |
| **memnet-multitask** | Shared-session transport, `pin_map` first, parent/worker MUST | [`.cursor/skills/memnet-multitask/`](../../../.cursor/skills/memnet-multitask/) |
| **memnet-format** | GQL wire, shaped `pin_map` | [`.cursor/skills/memnet-format/`](../../../.cursor/skills/memnet-format/) |
| Product ops | Multitask operating model | [`docs/operations/multi-agent-sessions.md`](../../operations/multi-agent-sessions.md) |
| System-dev adoption | Two-store pattern + Multitask in `modelbasedPrj-*` / `SysMLEdgePrj-*` | [`llm-system-dev-multitask.md`](llm-system-dev-multitask.md) |

## Roles

| Role | Does | MUST NOT |
|------|------|----------|
| **Architect** | Complex **root plan** or complex **diagnosis** only. Thin I/O | Emit atoms, waves, patches or file contents |
| **Bind** | Plan detail. Decompose into positioned, role-tagged atoms. Return the atom list and **stop** | Implement those atoms in the same worker |
| **Diagnose** | Name the cause with checkable proof | Implement |
| **Implement** | One bound atom (`path`, `qname`, proof) | Plan, diagnose or deploy |
| **Deploy** | Ship a **committed** change to the live host, verify, state rollback | Author the change |
| **Web / Visual / Prose / Unclear** | Research or review when needed | Replace Bind, Implement or Deploy |

The parent coordinates. The parent MUST NOT do a worker role when that role applies.

## Model policy

- State the model used.
- Resolve the newest live allowlisted model for the role family and tier. MUST NOT hard-code an unlisted model version as product law.
- MUST NOT use `*-fast` models for Architect, Bind, Diagnose, Deploy, Visual or Web.

## Architect I/O

- **Input (thin):** problem, constraints, `path` / `qname` pointers. MUST NOT send `.sysml` bodies, skill stacks, bulk code, atom lists or patches.
- **Output (thin):** purpose, constraints, approach, `path` / `qname` pointers. MUST NOT emit atoms, waves, patches or file contents.

## Bind

**Bind ready** = an atom list with **position** (`wave`, `order`) and **required role**.

- Same wave = **disjoint scopes** only; otherwise serial.
- MUST NOT collapse disjoint atoms into one worker.
- MUST NOT Bind and Implement in one worker.
- One worker only when Bind emits **one** atom, the step is serial on prior proof, or the answer is a trivial parent call.

## Runtime (unsync)

1. The parent mints and settles `TSK_*` / `USR_*` (lifecycle: memnet-multitask). The parent MUST NOT play a worker role when a role applies.
2. **Complex** → Architect root plan → **Architect accept** → Bind. **Normal** → Bind plans and decomposes. **Unknown cause** → Diagnose → Bind.
3. After Bind ready, spawn **one worker per ready atom** with that atom's **required role**. MUST NOT default every atom to Implement.
4. MUST spawn **unsync** (background / Multitask) and MUST **end the turn**: no poll, no await. Transport and shared `session` id: memnet-multitask / [`multi-agent-sessions.md`](../../operations/multi-agent-sessions.md).
5. The next coordinator turn is a **checkpoint**. Campaign: MemNet `pin_map` first; settle `TSK_*` / `USR_*` from that session. Model facts:
   - **SysMLEdge-based** (`SysMLEdgePrj-*`, bound): product `pin_map` / `ask` / `gql`. MemNet `pin_map` is campaign only, not model SSOT.
   - **repo-based** (`modelbasedPrj-*`; this engine is desk-based, `sysml-models/` is its export): git `sysml-models/`. **MUST NOT** use SysMLEdge as model SSOT.

   Then spawn the next wave or stop.
6. Multitask Mode governs **spawn-async + end-turn only**. It MUST NOT change atom count or required role.

Commit with `mutate`; recall with `pin_map`. Cite [`memnet-format`](../../../.cursor/skills/memnet-format/SKILL.md).

## Checkpoint kinds

| Kind | Ready when |
|------|------------|
| **Architect accept** | Thin root plan exists. Human gate if user-bound. Skip when a plan exists, the patch is obvious, or Bind planned |
| **Diagnose proof** | Cause named and checkable. Then Bind |
| **Bind ready** | Atoms have position and required role. Ready wave may start |
| **Wave proof** | Wave proof commands produced sane output |
| **Deploy proof** | Live host shows the change; PIDs / markers recorded; rollback stated. A local test pass is **not** deploy proof |
| **Review pass** | Visual / Web / Prose / Unclear only when needed; coordinator-auto unless the user asked for review |

A checkpoint is the **coordinator** turn after a wave. Workers MUST NOT settle parent-owned `TSK_*` / `USR_*`.

## Soft-pass kills

Any of these fails the checkpoint:

- Chat as mission SSOT
- Poll or await after spawn
- Bind + Implement in the same worker
- Implement before Bind ready
- Deploy bundled into an Implement atom
- Several Implements on one atom
- Invented ids, or parent `TSK_*` / `USR_*` settled from worker chat
- Multitask Mode used to change atom count or required role

## SysML note

The Architect I/O gate is unchanged (thin `path` / `qname` pointers). Bind or the parent fills purpose, packages, part / port / `qname` from the model host ([`llm-system-dev-multitask.md`](llm-system-dev-multitask.md)):

- **`SysMLEdgePrj-*`** and bound: product `pin_map` / `ask`, then `propose`. A human Saves; the agent does not finish the Save.
- **`modelbasedPrj-*`:** Implement edits `.sysml` after Bind ready, then outputs and allocated `parts/**`. **MUST NOT** use SysMLEdge as model SSOT on `modelbasedPrj-*`.
- **This MemNet engine checkout:** the desk memnet is the model truth; `sysml-models/` is its export only (never hand-edit); model changes go through the desk and an export PR.

MemNet stays campaign working memory. The two `pin_map` tools MUST NOT substitute for each other.

## Related

| Topic | Path |
|-------|------|
| Product Multitask ops | [`docs/operations/multi-agent-sessions.md`](../../operations/multi-agent-sessions.md) |
| System-dev two-store + Multitask | [`llm-system-dev-multitask.md`](llm-system-dev-multitask.md) |
| memnet-multitask skill | [`.cursor/skills/memnet-multitask/`](../../../.cursor/skills/memnet-multitask/) |
| GQL wire | [`.cursor/skills/memnet-format/`](../../../.cursor/skills/memnet-format/) · [`gql-wire-profile.md`](../../grammar/gql-wire-profile.md) |
| MN-REQ-12 case study | [`docs/case-studies/multitask-case-study.md`](../../../docs/case-studies/multitask-case-study.md) |
