# Circuit schematic and s-domain analysis

Wire: GQL only ([`gql-wire-profile.md`](../../grammar/gql-wire-profile.md)). Worked example: [`inverting-amplifier-gql-case-study.md`](../examples/inverting-amplifier-gql-case-study.md). Maths: [`inverting-amplifier-memnet.md`](../examples/inverting-amplifier-memnet.md). Node method: [`llm-nodal-analysis-formulas.md`](llm-nodal-analysis-formulas.md). SysML locators: [`llm-sysml-v2-modeling.md`](../system/llm-sysml-v2-modeling.md).

Use: hold a schematic and its linear (LTI) analysis in the Laplace (s) domain, so one `pin_map` returns a small subgraph (one IC, one star, one result). MemNet stores facts. It does not solve circuits: you or an external solver compute values and write them back.

In the s domain, DC, sinusoid and transient are special cases of one model. Store one s-domain set (`domain:'s'`) and derive other views by evaluation.

## 1. Session setup

Open the session with these map lines (`session_open(map_lines=[...])`):

```text
SCHEMA CST ; fields=id name role law ports domain R a_s A_s A_s_lim Vin Vout Rin Rf recycle
SCHEMA TSK ; fields=id goal phase status title recycle
```

Add every property you write to `fields`. The `bind` verb is in the default relation set. `about` is not: pass `allow_new_relation=true` on the `mutate` call that first uses it.

## 2. Rules

1. One device = one `:CST` node with `ports` and `law` (plus parameters). No pin-list property.
2. `ports` is a map on the node: `{name: {direc:'in'|'out'|'inout', V:'@alias', I:'@alias'}}`. Do not create `PIN` nodes.
3. Copper = relationship `:bind` with `fromPort` / `toPort` (optional `carries:'I'`). The arrow is not current direction.
4. Current direction lives in port `direc` and signed `I` in `law`. Never on `:bind`.
5. `law` goes on nodes only, never on a relationship. Ohm, KCL and gain stay on the node.
6. Golden rules are `law` on the node or on a small result `:CST`. Do not use engine `LAW01` rows.
7. Omit `recycle` (session default). Use `view=` on `pin_map`: `shell` (seed grain) or `interior`.

| Shape | Meaning |
|-------|---------|
| `:CST` + `ports` + `law` | Device or result |
| `(a)-[:bind {fromPort,toPort}]->(b)` | Ideal connection |
| `(a)-[:about]->(b)` | Chart link between node ids (no ports) |

## 3. Write forms

Snippets in this note that lack `CREATE` or `MATCH` are `pin_map` display patterns. To write, send each line through `mutate(wire_lines=[...], session=...)` as:

```cypher
CREATE (:CST {id:'CST_R', name:'R1', R:50, ports:{a:{direc:'inout', V:'@va', I:'@ia'}, b:{direc:'inout', V:'@vb', I:'@ib'}}, law:'$@va-@vb=@ia*R$,$@ia=-@ib$'})
MATCH (a:CST {id:'CST_R'}), (b:CST {id:'CST_Src'}) CREATE (a)-[:bind {fromPort:'a', toPort:'p', carries:'I'}]->(b)
```

`id` is a locator you choose. It is a property, not the engine key.

Known issue (checked on 0.21.2): the `:bind` line above is rejected on a live session with `@ERR: snapshot_unsaveable|EDG nick=E1 field=src_port fixed_tag extra` (`snapshot.py:136`), because the port fields are not declared on the built-in `EDG` row. `:bind` without `fromPort`/`toPort` fails `bind_ports_required` (`gql.py:842`), and another verb with ports fails `mixed_grain`. Node `CREATE` with `ports` / `law`, `:about` and `MATCH … SET` run fine. Until this is fixed, record copper as an id-to-id verb such as `:about` and stop on `snapshot_unsaveable`: do not retry.

| Field | Role |
|-------|------|
| `ports` | map `name -> {direc, V, I}` |
| `law` | LaTeX string on the node; several equations joined by `,` |
| `R`, `a_s`, `A_s` | Parameters on the node |
| `domain:'s'` | Marks s-domain analysis (optional on result nodes) |
| `role` | Short disambiguator; not a new label |

Aliases: declare `V:'@va', I:'@ia'` in the port and repeat `@va`, `@ia` inside `law`. An alias is valid on its own node only. Link nodes with `:bind`.

## 4. Ideal op-amp and golden rules (s domain)

| Familiar view | From the s model |
|---------------|------------------|
| DC / bias | Evaluate at s -> 0 |
| Steady sinusoid | Set s = j*omega |
| Transient | Inverse Laplace of V(s) |
| Transfer function | H(s); Bode from H(j*omega) |

Use one set of s-domain nodes. Do not fork a second equation set for the same network. Saturation, slew, switching and hard limits are outside it: store them as separate nodes and do not reuse G1/G2.

| Id | Statement | Where |
|----|-----------|-------|
| G1 | V+(s) = V-(s) under negative feedback (virtual short) | Ideal limit in `law` or result node. Use finite `a(s)` first |
| G2 | I+(s) = I-(s) = 0 | `law` on the op-amp node |

G1 and G2 are not engine invariants. They fail for large signals and without a negative-feedback path.

Finite-gain op-amp node (take a -> infinity only at the end):

```cypher
CREATE (:CST {
  id:'CST_U1', name:'opamp', a_s:1000000,
  ports:{
    inp:{direc:'in', V:'@vp', I:'@ip'},
    inm:{direc:'in', V:'@vm', I:'@im'},
    out:{direc:'out', V:'@vo', I:'@io'}
  },
  law:'$@ip=0$,$@im=0$,$@vo=a_s*(@vp-@vm)$'
})
```

Negative feedback is topology: the `:bind` edges that close the loop. Record it with an optional `:about` edge. Do not reverse copper arrows to mean feedback.

## 5. Inverting amplifier

```text
Vin -- Rin -- (IN-) -- U1 -- (OUT) -- Vout
              |              |
              +----- Rf -----+
(IN+) -------- GND
```

- `Rin.b` and `Rf.b` both `:bind` to `U1.inm`.
- The ideal limit H(s) = -Rf/Rin goes on `CST_A` as `A_s_lim` / `law`, not on a relationship.
- Full `mutate` lines and `pin_map` output: [`inverting-amplifier-gql-case-study.md`](../examples/inverting-amplifier-gql-case-study.md).

## 6. Nodal analysis in s

| Nodal concept | GQL shape |
|---------------|-----------|
| Essential node | Equipotential at a star of `:bind` |
| Reference | Ground `:CST` with `law:'$@vg=0$'` |
| Branch | Device node + port binds |
| Unknown V(s) | Port `V:'@…'` alias or absolute value |
| KCL | Implied at the star with I=0 ports, or a small KCL node |
| Ideal constraints | Op-amp `law` + feedback topology |

Read with `pin_map`, solve outside MemNet, then write the values back with `MATCH … SET`. Detail: [`llm-nodal-analysis-formulas.md`](llm-nodal-analysis-formulas.md).

## 7. Agent loop

Single agent: in-process MCP. Tool arg is `session`.

1. Cue: labels + properties, keyword, or `find(kind='CST', limit=L)`. No seed matches: skip step 2. More than one seed matches: the reply starts `## CueConflict |Q|=n` (a `mutate` match gives `@ERR: cue_conflict`); add a locator, do not pick one. Do not use `anchor=` or `--anchor`.
2. `pin_map` from the cue. Start with `view=shell`; use `view=interior` when blocked. If the emit has a truncation mark, treat it as incomplete: narrow the cue or raise `max_rows`.
3. Reason only from that slice and the user ask.
4. `mutate` (`CREATE`, `MATCH … SET`, `:bind`). Do not use `id:'NEW'`, `add` or `update`.
5. Re-run `pin_map` from the cue before the next edit.

```cypher
CREATE (:TSK {id:'TSK_inv_nfb', goal:'Analyse inverting NFB amp in s-domain', phase:'nodal', status:'in_progress'})
MATCH (t:TSK {id:'TSK_inv_nfb'}), (u:CST {id:'CST_U1'}) CREATE (t)-[:about]->(u)
MATCH (t:TSK {id:'TSK_inv_nfb'}), (a:CST {id:'CST_A'}) CREATE (t)-[:about]->(a)
```

| Error | Action |
|-------|--------|
| `unknown_tag` | Add the kind to `SCHEMA` (section 1). Retry once |
| `unknown_relation` | Pass `allow_new_relation=true` on that `mutate`, or use a default verb. Retry once |
| `cue_conflict` | Add a locator. Retry once |
| any other code | Stop. Report the code and the failing line |

## 8. Two grains

| Grain | Shape | Use for |
|-------|-------|---------|
| Electrical | `:CST` + `ports` + `law` + `:bind` | Wiring, Ohm, gain, s-domain stamps |
| SysML / locator | `:PRT` / `:POR` / `:PKG` + id-to-id relationships | Interface contracts, file locators |

One device may appear in both (`CST_U1` and a SysML part). Keep ids stable and link them with id-to-id relationships. Do not merge the two into one node. Do not invent `self` ports to force a `:bind`.

## 9. Pitfalls

| Mistake | Fix |
|---------|-----|
| Flat `PIN` nodes or `connects_to` as the primary link | Port maps + `:bind` |
| `law` on a relationship | `law` on the node |
| Treating a bind arrow as current or feedback direction | Bind = continuity; feedback = topology |
| Golden rules as prose on the package | `law` on the op-amp node; finite `a(s)`, then the limit |
| Expecting MemNet to solve the circuit | You or a solver write the values |
