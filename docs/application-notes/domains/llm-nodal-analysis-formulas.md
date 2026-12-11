# Nodal analysis (ports / law / bind)

Wire: GQL only ([`gql-wire-profile.md`](../../grammar/gql-wire-profile.md)). Worked example: [`inverting-amplifier-gql-case-study.md`](../examples/inverting-amplifier-gql-case-study.md). Maths: [`inverting-amplifier-memnet.md`](../examples/inverting-amplifier-memnet.md). Schematic grain, session map, write forms, agent loop and error table: [`llm-circuit-schematic.md`](llm-circuit-schematic.md) (read it first).

MemNet stores topology (`:bind`), numbers and `law` LaTeX. It does not assemble or invert the conductance matrix: you or an external solver compute node voltages and write them back.

## 1. Circuit concept to GQL

A MemNet node is any row. A circuit node is an equipotential across bound ports. Do not conflate them.

| Circuit concept | GQL shape |
|-----------------|-----------|
| Device | `:CST` with `ports` + `law` + parameters (`R`, ...) |
| Terminal (across + through) | One port map entry `name: {direc, V:'@…', I:'@…'}`. No `PIN` node |
| Copper / equipotential | `:bind` with `fromPort` / `toPort` (optional `carries:'I'`) |
| Reference / ground | `:CST` with `law` fixing V=0, or a port bound to it |
| KCL residual (optional) | Small `:CST` whose `law` sums incident currents to 0. Or leave KCL implied by I=0 ports + resistor laws at a star |
| Closed-loop result | `:CST` with `A_s` / `law` for A(s) |

Rules:

- No `law` on a relationship. No `connects_to`, `derives` or `feeds` edges.
- Use `direc` = `in` / `out` / `inout`. Omit `recycle`.
- Two edge grains: `:bind` joins ports (copper); any other verb (`:owns`, `:about`) joins node ids (chart link).
- Snippets without `CREATE` / `MATCH` are `pin_map` display patterns. Write them as in section 3 of the circuit note.
- First use of a verb outside the default relation set (for example `about`) needs `allow_new_relation=true` on `mutate`.

```cypher
(:CST {id:'CST_R'})-[:bind {id:'E1', fromPort:'a', toPort:'p', carries:'I'}]->(:CST {id:'CST_Src'})
(:CST {id:'CST_Stage'})-[:about {id:'E2'}]->(:CST {id:'CST_R'})
```

## 2. Ohm and KCL on the node

Ohm (branch law):

```cypher
(:CST {
  id:'CST_R', R:10000,
  ports:{a:{direc:'inout', V:'@va', I:'@ia'}, b:{direc:'inout', V:'@vb', I:'@ib'}},
  law:'$@va-@vb=@ia*R$,$@ia=-@ib$'
})
```

KCL at a star (I1 + I2 + ... = 0):

- Preferred: `:bind` the branch ports that share the equipotential. Put I=0 on high-impedance ports. Check the current sum from port values.
- Optional explicit node:

```cypher
(:CST {
  id:'CST_KCL', name:'KCL_mid',
  ports:{i1:{direc:'in', q:'@i1'}, i2:{direc:'in', q:'@i2'}, out:{direc:'out', q:'@res'}},
  law:'$@res=@i1+@i2$'
})
```

Do not make a hyper-edge for KCL. Do not store a dense matrix as one value.

Ground:

```cypher
(:CST {id:'CST_Gnd', name:'GND', ports:{a:{direc:'inout', V:'@vg', I:'@ig'}}, law:'$@vg=0$'})
```

## 3. Values versus law text

| Concern | On `pin_map` | `mutate` |
|---------|--------------|----------|
| Voltages, currents, R, residual | Numbers or `@` aliases in ports | `MATCH … SET` with literals |
| Ohm, KCL, gain | `law` on the node | Create or patch the node |
| Topology | `:bind` between ports | Port on both ends |

Cue, then `pin_map`; skip it if the cue matches nothing. Evaluate offline and write numbers back.

## 4. Resistive divider

```cypher
CREATE (:CST {id:'CST_Vin', name:'Vin', Vin:5.0, ports:{p:{direc:'out', V:'@vin', I:'@iin'}}, law:'$@vin=Vin$'})
CREATE (:CST {id:'CST_R1', R:1000, ports:{a:{direc:'inout', V:'@va1', I:'@ia1'}, b:{direc:'inout', V:'@vb1', I:'@ib1'}}, law:'$@va1-@vb1=@ia1*R$,$@ia1=-@ib1$'})
CREATE (:CST {id:'CST_R2', R:1000, ports:{a:{direc:'inout', V:'@va2', I:'@ia2'}, b:{direc:'inout', V:'@vb2', I:'@ib2'}}, law:'$@va2-@vb2=@ia2*R$,$@ia2=-@ib2$'})
CREATE (:CST {id:'CST_Gnd', name:'GND', ports:{a:{direc:'inout', V:'@vg', I:'@ig'}}, law:'$@vg=0$'})
MATCH (a:CST {id:'CST_Vin'}), (b:CST {id:'CST_R1'}) CREATE (a)-[:bind {fromPort:'p', toPort:'a', carries:'I'}]->(b)
MATCH (a:CST {id:'CST_R1'}), (b:CST {id:'CST_R2'}) CREATE (a)-[:bind {fromPort:'b', toPort:'a', carries:'I'}]->(b)
MATCH (a:CST {id:'CST_R2'}), (b:CST {id:'CST_Gnd'}) CREATE (a)-[:bind {fromPort:'b', toPort:'a', carries:'I'}]->(b)
```

The three `:bind` lines hit the 0.21.2 `snapshot_unsaveable` issue described in the circuit note, section 3; the four `CREATE` nodes run fine. Hand-solved values to write back: V_mid = 2.5 V, I = 2.5 mA. The `SCHEMA CST` line in section 1 of the circuit note covers every property above.

## 5. Risks

| Risk | Rule |
|------|------|
| Solving vs stating | The graph holds stamps and results. A solver or you produce V. No SPICE in the engine |
| Bind as current sense | Bind is continuity only. Signed `I`, `direc` and device `law` carry direction |
| Formula on a relationship, `derives` | Not supported. Put the formula in node `law` |
