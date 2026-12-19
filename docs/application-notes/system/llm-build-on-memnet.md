# LLM Build on MemNet — A MemNet Application Note

> **Dialect:** GQL only — [`docs/grammar/gql-wire-profile.md`](../../grammar/gql-wire-profile.md). Do **not** teach Layer / Tier A. Wire shapes: [`examples/inverting-amplifier-gql-case-study.md`](../examples/inverting-amplifier-gql-case-study.md).

**Builders only.** Read this note only when you are writing a new MCP server or a Cursor skill pack on top of MemNet. For normal work (using MemNet) skip it: see [`llm-software-development.md`](llm-software-development.md).

Worked example: the `mcp-memnet` skill pack ([`.cursor/skills/mcp-memnet/`](../../../.cursor/skills/mcp-memnet/)) plus the `memnet-mcp` server ([`parts/memnet-mcp/software/memnet_mcp/`](../../../parts/memnet-mcp/software/memnet_mcp/)). Put domain-specific MCPs in **separate packages** so `memnet-mcp` stays a thin graph wrapper. This note covers code structure and routing files; there is no new tag map.

## 1. Two surfaces

A raw CLI consumer must spell out argv, parse stdout/stderr, track session ids and relearn the goldfish loop each chat. Two surfaces remove that:

| Surface | Audience | Job |
|---------|----------|-----|
| **MCP server** (`memnet-mcp`; optional domain MCPs) | LLM via tool calls | Wrap the CLI in typed tools; return a JSON envelope |
| **Skill pack** (`.cursor/skills/<name>/` in a repo, or the user's `~/.cursor/skills/<name>/`) | Cursor agent router | Say *when* and *how* to call the tools; carry token guardrails and references |

A skill without an MCP only documents. An MCP without a skill is invisible until the agent guesses the tool name.

CLI: every `memnet` subcommand except `serve` needs a running serve process, and you pass `--session mn_<masked>` explicitly (serve proxies argv, not env). `memnet-mcp` runs the engine **in-process** by default (single agent, no serve). Set `MEMNET_MCP_TRANSPORT=tcp` to use `memnet serve` for a shared graph: the MCP bridge speaks TCP only (`client.py` calls `memnet.serve.send_command`); the CLI also proxies over IPC.

| Owner | Owns | Does **not** own |
|-------|------|------------------|
| **Engine** (`memnet serve`) | Graph state, LAW enforcement, TCP / IPC | MCP knowledge, domain logic |
| **`memnet-mcp`** | CLI argv shape, JSON envelope, engine-LAW supplementation on `session_open` | Domain tools |
| **Domain MCP** (optional, separate package) | Domain side-effects (file I/O, gates, metrics) | Graph state (stays in `memnet-mcp`) |
| **Skill pack** | Trigger phrases, token guardrails, references | Code execution |

Add a domain MCP only when its side-effects do not belong in `memnet-mcp`. Graph primitives (`pin_map`, `mutate`, `session_*`) go in `memnet-mcp`; domain orchestration goes in a separate package that calls `run_memnet` with the **same session id**.

## 2. MCP server pattern

Copy the pattern in `server.py`: `@mcp.tool()` function → build argv → `_run(argv, session=session)` → return the envelope JSON.

| File (in `memnet_mcp/`) | Role |
|------|------|
| `server.py` | `@mcp.tool()` wrappers; no graph-mutation logic |
| `client.py` | `run_memnet(argv)` CLI bridge; `MemNetResponse`; transport switch |
| `seed.py` | `supplement_seed_lines()`: adds engine rows LAW01–LAW05 on `session_open` |
| `parse.py` | Extracts `session_id` and error lines from CLI stderr |
| `entry.py` | Console-script entry point |

### JSON envelope

Every tool returns `MemNetResponse.to_json()`:

```json
{
  "exit_code": 0,
  "stdout": "(:TSK {goal: '…', status: 'in_progress'})\n",
  "stderr": "",
  "session_id": "mn_<masked>",
  "errors": [],
  "warnings": []
}
```

Branch on `exit_code` and `errors[]`. Parse `stdout` for shaped GQL / `pin_map` rows. Wire text passes through verbatim: do not translate it to JSON graphs. Never paste a real session id into docs or PRs; write `mn_<masked>`.

### LAW supplementation

`session_open` prepends engine rows LAW01–LAW05 when they are missing (`supplement_seed_lines` in `seed.py`). If your domain MCP wraps `session_open`, call `supplement_seed_lines` too. Never hand-write LAW rows.

### Console script

`pyproject.toml`:

```toml
[project.scripts]
memnet-mcp = "memnet_mcp.entry:main"

[project.optional-dependencies]
mcp = ["mcp>=1.8,<2", ...]
```

Install: `pip install 'memnet-llm[mcp]'` (contributors: `pip install -e ".[mcp]"`). Missing extra → `@ERR: mcp_extra_missing` (exit 2): run that install.

### Domain MCP layout

```text
parts/
  memnet-mcp/software/memnet_mcp/   # graph wrapper
  <your-domain>/software/<pkg>/     # domain tools (separate repo or part)
```

The domain MCP gets its own `mcp.json` key and its own optional-dependency group.

## 3. Skill pack

Layout (worked example in this repo: `.cursor/skills/mcp-memnet/`, `SKILL.md` + `references/*.md`):

```text
<name>/
├── SKILL.md
└── references/*.md
```

`SKILL.md` frontmatter fields (copy from `.cursor/skills/mcp-memnet/SKILL.md`):

| Field | Purpose |
|-------|---------|
| `name` | Skill id; matches the folder name |
| `description` | Used by the router. **Include trigger phrases** |
| `metadata.version` | Bump on a material change to references or guardrails |
| `metadata.product` | Package pin the skill was written for (the example has `memnet-llm==0.22.6`) |
| `token_guardrails` | A few imperative lines the agent reads every call (the example has 3) |

The example has no `mcp_key` field: name the `mcp.json` server key (`memnet`) in the body, and keep it identical to the key you register in §4.

Body sections in the example: transport, agent loop, maps, product tools, leftover names (do not teach), MUST NOT. A new pack also needs trigger phrases in `description` and a quick start (`pip install`, `mcp.json`, first tool call).

Keep `SKILL.md` at or below 200 lines. Move any section over 200 lines, or about one domain only, to `references/<name>.md` and link it. Cursor loads references only on demand; this keeps each call cheap and the router context small.

Skill-pack edits use the same 6-step loop as [`llm-software-development.md`](llm-software-development.md) §2; step 5 is a file edit, not `mutate`.

## 4. Register the MCP (`mcp.json`)

Cursor reads `~/.cursor/mcp.json` at startup (restart Cursor after edits; on Windows use the full path to `memnet-mcp.exe` if it is not on `PATH`):

```json
{
  "mcpServers": {
    "memnet": {
      "command": "memnet-mcp",
      "args": [],
      "env": {
        "MEMNET_MCP_TRANSPORT": "tcp",
        "MEMNET_SERVE_HOST": "127.0.0.1",
        "MEMNET_SERVE_PORT": "18765"
      }
    }
  }
}
```

| Env var | Set when |
|---------|----------|
| `MEMNET_MCP_TRANSPORT=tcp` | Required to use serve. Default is in-process. Drop the env block for a single agent |
| `MEMNET_SERVE_HOST` / `MEMNET_SERVE_PORT` | Serve on another host or port (only with `tcp`) |
| `MEMNET_SESSION` | Default `session` when a tool call omits it |

## 5. Tests and checks

- Envelope test: `tests/test_mcp.py::test_pin_map_tool_envelope`. Run `pytest tests/test_mcp.py -q`. Tests run in-process by default; no env needed.
- Do **not** set `MEMNET_TEST_INLINE` in a config: it also bypasses ACL checks (`acl.py:60`).
- Shared-graph check: `MEMNET_MCP_TRANSPORT=tcp python -c "from memnet_mcp.client import run_memnet; print(run_memnet(['session','list']).to_json())"` (needs a running `memnet serve`; otherwise `serve_required`).
- No automated test exists for a skill pack. Edit `SKILL.md`; in a fresh chat type a trigger phrase from `description`; the skill must appear in the available-skills list and its tool calls must use the server key from `mcp.json`. If it does not appear, the triggers are too narrow or the YAML frontmatter has a syntax error.

Expected: the envelope has all five fields (`exit_code`, `stdout`, `stderr`, `session_id`, `errors`); settled rows do not appear in later `pin_map` output (LAW01).

## 6. Pitfalls

| Pitfall | Fix |
|---------|-----|
| MCP auto-spawns `memnet serve` | Do not. A single in-process agent needs no serve; call `serve_status` only when sharing |
| Domain logic in `memnet-mcp` | Move it to a new MCP package with its own `pyproject` script entry |
| `SKILL.md` over 200 lines | Move per-domain content to `references/<name>.md` |
| No `token_guardrails` | The agent will not limit its own prose |
| Generic triggers (`"agent"`) | They collide with other skills; use domain phrases |
| Custom `session_open` wrapper skips `supplement_seed_lines` | Agents lose LAW01–LAW05; the loop breaks |
| LAW rows in `description` | Wrong place: guardrails go in `token_guardrails`; LAW comes from the seed |
| No `metadata.version` bump on a breaking reference change | Stale installs keep old guardrails |
| Skill names a server key that is not in `mcp.json` | The agent looks for a server that does not exist |
| `MEMNET_TEST_INLINE` in `mcp.json` | See §5 |

## Related

- [`llm-software-development.md`](llm-software-development.md) — using MemNet from a coding agent
- [`llm-mud.md`](../domains/llm-mud.md) — consumer pattern on a shared world graph
- [`tests/test_mcp.py`](../../../tests/test_mcp.py) — envelope and supplementation tests
- [`.cursor/skills/mcp-memnet/`](../../../.cursor/skills/mcp-memnet/) — worked skill and `references/`
