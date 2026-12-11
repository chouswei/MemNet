# Inverting amplifier: GQL case study

Worked example: the inverting op-amp on the GQL wire. Write with `mutate`; read with shaped `pin_map`. Wire rules: [`gql-wire-profile.md`](../../grammar/gql-wire-profile.md). Maths: [`inverting-amplifier-memnet.md`](inverting-amplifier-memnet.md) sections 1-2. MemNet stores stamps; you or a solver compute values.

## 1. Topology and session

```text
Vin -- Rin -- VMINUS ---- U1 ---- Vout
                |                  |
                +------- Rf -------+
(IN+) ---------- VGND
```

Values: Rin = 10 kOhm, Rf = 100 kOhm, Vin = 1 V, finite a_s = 1e6.

Open with `session_open(map_lines=[...])`:

```text
SCHEMA CST ; fields=id name role law ports domain R a_s A_s A_s_lim Vin Vout Rin Rf recycle
SCHEMA TSK ; fields=id goal phase status title recycle
```

`:bind` is in the default relation set. `:about` is not: pass `allow_new_relation=true` on the first `mutate` that uses it. Error table: [`llm-circuit-schematic.md`](../domains/llm-circuit-schematic.md) section 7.

## 2. Encoding

| Construct | Convention |
|-----------|------------|
| Label | `:CST` (device or result) |
| Locator | property `id` (`CST_*`). You choose it. It is a property, not the store key, and `pin_map` omits it |
| Law | node property `law` (LaTeX string). Never on a relationship |
| Ports | node property `ports`: map of port name to `{direc, V, I}` |
| Parameters | node properties (`R`, `a_s`, ...) |

| Edge grain | Type | Endpoints |
|------------|------|-----------|
| Copper | `:bind` | Ports, via `fromPort` / `toPort` |
| Chart link | `:about` or another verb | Node ids only |

Never put Ohm, KCL or gain on a relationship.

## 3. Write

Send these as `mutate(wire_lines=[...], session=...)`. Each `CREATE` is one physical line (a node split over several lines fails `invalid_line`); a `MATCH` plus its `CREATE` may use two lines.

**Engine limit (0.21.2, checked by running it):** the six node `CREATE`s commit. A `:bind` edge does not: `bind_ports_required` without `fromPort` / `toPort`, and `@ERR: snapshot_unsaveable|EDG nick=E_vin field=src_port fixed_tag extra` with them (port keys are undeclared fixed-`EDG` extras). Until that is fixed, keep ports on the node `ports` bag and treat the `:bind` lines below as the target wire, not a working write.

```cypher
CREATE (vin:CST { id: 'CST_Vin', name: 'Vin', Vin: 1.0, ports: {p: {direc: 'out', V: '@vin', I: '@iin'}}, law: '$@vin=Vin$' })
CREATE (rin:CST { id: 'CST_Rin', name: 'Rin', R: 10000, ports: { a: {direc: 'inout', V: '@va_r', I: '@ia_r'}, b: {direc: 'inout', V: '@vb_r', I: '@ib_r'} }, law: '$@va_r-@vb_r=@ia_r*R$,$@ia_r=-@ib_r$' })
CREATE (rf:CST { id: 'CST_Rf', name: 'Rf', R: 100000, ports: { a: {direc: 'inout', V: '@va_f', I: '@ia_f'}, b: {direc: 'inout', V: '@vb_f', I: '@ib_f'} }, law: '$@va_f-@vb_f=@ia_f*R$,$@ia_f=-@ib_f$' })
CREATE (u1:CST { id: 'CST_U1', name: 'opamp', a_s: 1000000, ports: { inp: {direc: 'in', V: '@vp', I: '@ip'}, inm: {direc: 'in', V: '@vm', I: '@im'}, out: {direc: 'out', V: '@vo', I: '@io'} }, law: '$@ip=0$,$@im=0$,$@vo=a_s*(@vp-@vm)$' })
CREATE (gnd:CST { id: 'CST_Gnd', name: 'VGND', ports: {a: {direc: 'inout', V: '@vg', I: '@ig'}}, law: '$@vg=0$' })
CREATE (cl:CST { id: 'CST_A', name: 'closed_loop', a_s: 1000000, Rin: 10000, Rf: 100000, A_s: -10.0, A_s_lim: -10.0, Vin: 1.0, Vout: -10.0, ports: { in: {direc: 'in', V: '@vin_a'}, out: {direc: 'out', V: '@vout_a'} }, law: '$@vout_a=@vin_a*A_s$,$A_s=-(Rf/Rin)*a_s/(a_s+1+Rf/Rin)$,$A_s_lim=-(Rf/Rin)$' })

MATCH (vin:CST {id:'CST_Vin'}), (rin:CST {id:'CST_Rin'})
CREATE (vin)-[:bind {id:'E_vin', fromPort:'p', toPort:'a', carries:'I'}]->(rin)

MATCH (rin:CST {id:'CST_Rin'}), (u1:CST {id:'CST_U1'})
CREATE (rin)-[:bind {id:'E_sum_r', fromPort:'b', toPort:'inm', carries:'I'}]->(u1)

MATCH (rf:CST {id:'CST_Rf'}), (u1:CST {id:'CST_U1'})
CREATE (rf)-[:bind {id:'E_sum_f', fromPort:'b', toPort:'inm', carries:'I'}]->(u1)

MATCH (u1:CST {id:'CST_U1'}), (rf:CST {id:'CST_Rf'})
CREATE (u1)-[:bind {id:'E_out_f', fromPort:'out', toPort:'a', carries:'I'}]->(rf)

MATCH (u1:CST {id:'CST_U1'}), (gnd:CST {id:'CST_Gnd'})
CREATE (u1)-[:bind {id:'E_inp', fromPort:'inp', toPort:'a', carries:'I'}]->(gnd)

MATCH (vin:CST {id:'CST_Vin'}), (cl:CST {id:'CST_A'})
CREATE (vin)-[:bind {id:'E_A_in', fromPort:'p', toPort:'in'}]->(cl)

MATCH (u1:CST {id:'CST_U1'}), (cl:CST {id:'CST_A'})
CREATE (u1)-[:bind {id:'E_A_out', fromPort:'out', toPort:'out'}]->(cl)
```

Optional chart link (not copper): a task about the closed-loop result.

```cypher
CREATE (tsk:TSK {id:'TSK_inv_gain', status:'active', title:'Confirm A_s limit'})
MATCH (tsk:TSK {id:'TSK_inv_gain'}), (cl:CST {id:'CST_A'})
CREATE (tsk)-[:about]->(cl)
```

## 4. Read with `pin_map`

Do not read with a raw `MATCH (n)-[r]->(m) RETURN n, r, m`. Call:

`pin_map(kind='CST', locators=['id=CST_U1'], depth=2, view='shell', session=...)`

- The cue `locators=['id=CST_U1']` matches the property `id`. Do not use `anchor=`.
- `view='shell'` sets the grain on that seed. An empty cue returns the session outline whatever `view` says.
- The result is a bounded subgraph. It omits `id`, `hid`, `_memnet_hid` and `elementId`.

Output only (illustrative; the node rows match a real run, the `:bind` rows need the §3 edge write that 0.21.2 refuses):

```cypher
(:CST {name:'opamp', a_s:1000000, law:'$@ip=0$,$@im=0$,$@vo=a_s*(@vp-@vm)$', ...})
(:CST {name:'Rin', R:10000, ...})
(:CST {name:'Rf', R:100000, ...})
(:CST {name:'VGND', ...})
(:CST {name:'closed_loop', A_s:-10.0, ...})
(:CST {name:'Rin'})-[:bind {fromPort:'b', toPort:'inm'}]->(:CST {name:'opamp'})
(:CST {name:'Rf'})-[:bind {fromPort:'b', toPort:'inm'}]->(:CST {name:'opamp'})
(:CST {name:'opamp'})-[:bind {fromPort:'out', toPort:'a'}]->(:CST {name:'Rf'})
(:CST {name:'opamp'})-[:bind {fromPort:'inp', toPort:'a'}]->(:CST {name:'VGND'})
(:CST {name:'opamp'})-[:bind {fromPort:'out', toPort:'out'}]->(:CST {name:'closed_loop'})
```

- Do not paste this output into `mutate`. It has no `id`, so a paste creates unnamed duplicates. Write with the `CST_*` locator as a property.
- Engine-law rows may come first. Neighbours that are recyclable or outside the budget are hidden.
- A truncation mark means the Shape is incomplete: narrow the cue or raise `max_rows`.

## 5. Where things live

| Concern | Location |
|---------|----------|
| Device law | `law` on `:CST` |
| Port V/I and `direc` | `ports` on `:CST` |
| Copper | `:bind` + `fromPort` / `toPort` |
| Chart / mission links | Other verbs, between node ids |
| Read budget | `pin_map` `view`, `depth`, `max_rows` |
| Durable copy | `session_save` / `session_load` |

## 6. Related

- [`inverting-amplifier-memnet.md`](inverting-amplifier-memnet.md): derivation
- [`llm-circuit-schematic.md`](../domains/llm-circuit-schematic.md): circuit rules
- [`gql-wire-profile.md`](../../grammar/gql-wire-profile.md): wire rules
