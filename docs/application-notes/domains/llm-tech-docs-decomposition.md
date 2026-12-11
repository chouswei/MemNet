# Technical manual decomposition

Wire: GQL only ([`gql-wire-profile.md`](../../grammar/gql-wire-profile.md)). Write forms: [`inverting-amplifier-gql-case-study.md`](../examples/inverting-amplifier-gql-case-study.md). Design memory instead of manual ingest: [`llm-sysml-v2-modeling.md`](../system/llm-sysml-v2-modeling.md).

Use: split a long instrument manual (PDF, SCPI reference) into graph atoms. One `pin_map` then returns one remote-mode subsection, so you can drive the instrument. The PDF stays on disk; rows hold locators and distilled atoms, not manual text.

Worked example: [R&S RTO User Manual en rev 29](https://scdn.rohde-schwarz.com/ur/pws/dl_downloads/pdm/cl_manuals/user_manual/1332_9725_01/RTO_UserManual_en_29.pdf), remote mode (SCPI over LAN).

Seed file: `parts/common/memnet/memnet/examples/workflow.rto-remote.example.txt`. It is a `@TAG` pipe file with one `CMD` per command, for one-off import (`memnet add --file <part> --session <sid>`). Do not send it through `mutate`. It has 9273 lines and the default batch cap is 1000 lines (`MEMNET_MAX_BATCH_LINES`, `config.py:133`; whole file gives `limit_exceeded|batch_lines 9273/1000`): split it or raise the cap on `memnet serve`. Regenerate it with `python scripts/extract_rto_scpi.py` when the PDF is available.

## 1. Atoms

| Atom | Kind |
|------|------|
| Manual | `ART` |
| Chapter | `SEC` |
| One idea | `CLM` |
| One SCPI command (tree in `scpi`) | `CMD` |
| Procedure | `CLM` + `:precedes` / `:requires` |
| Automation goal | `TSK` |

## 2. Session setup

Open with `session_open(map_file='parts/common/memnet/memnet/examples/schema.techdocs.example.txt')`. It declares `CFG ART SEC CLM CMD ENT TSK USR`.

`:precedes` and `:requires` are not in the default relation set. Pass `allow_new_relation=true` on the first `mutate` that uses each.

Sessions expire after 60 minutes by default. For a long run open with `ttl=<minutes>`, or call `session_save` before you stop.

## 3. Rules

1. Manual text stays in the PDF. Rows hold locators, codes and SCPI trees.
2. One SCPI command per `CMD`.
3. Put awkward SCPI characters in quoted string properties. Never use bare pipe wire.
4. Order: handshake, then setup and trigger, then acquire, then measure.
5. Cue, then `pin_map`. Never dump the whole corpus. Do not use `anchor=`.

## 4. Seed

```cypher
CREATE (:CFG {id:'CFG01', corpus:'rto_remote', anchor:'ART_rto_um', version:29, notes:'scpi_acq_trig_meas'})
CREATE (:ART {id:'ART_rto_um', title:'R&S RTO User Manual', source:'1332_9725_01/RTO_UserManual_en_29.pdf', kind:'instrument_manual', status:'active'})
```

## 5. Procedure links

Snippets here without `CREATE` / `MATCH` are real `pin_map` output (trimmed, run on 0.21.2). `pin_map` omits the nickname `id` and edge ids, so match nodes on the observable properties shown (`scpi`, `role`, `code`). To write an edge, send `MATCH (a:CMD {id:'CMD_cls'}), (b:CMD {id:'CMD_idn'}) CREATE (a)-[:precedes {id:'E_h1'}]->(b)`.

Hello / connect:

```cypher
(:CMD {scpi: '*CLS', role: 'set'})-[:precedes]->(:CMD {scpi: '*IDN?', role: 'query'})
(:CMD {scpi: '*IDN?', role: 'query'})-[:precedes]->(:CMD {scpi: '*RST', role: 'set'})
(:CMD {scpi: '*RST', role: 'set'})-[:precedes]->(:CMD {scpi: '*OPC?', role: 'query'})
(:CMD {scpi: '*OPC?', role: 'query'})-[:precedes]->(:CMD {scpi: 'SYST:ERR?', role: 'query'})
```

Setup (channel, timebase, trigger):

```cypher
(:CMD {scpi: 'CHAN1:SCAL', role: 'set'})-[:precedes]->(:CMD {scpi: 'TIM:SCAL', role: 'set'})
(:CMD {scpi: 'TIM:SCAL', role: 'set'})-[:precedes]->(:CMD {scpi: 'TRIG1:SOUR', role: 'set'})
(:CMD {scpi: 'TRIG1:SOUR', role: 'set'})-[:precedes]->(:CMD {scpi: 'TRIG1:MODE', role: 'set'})
(:CMD {scpi: 'TRIG1:MODE', role: 'set'})-[:precedes]->(:CMD {scpi: 'TRIG1:LEV1', role: 'set'})
(:CLM {type: 'constraint', code: 'setup_seq'})-[:requires]->(:CLM {type: 'constraint', code: 'hello_seq'})
```

Measure:

```cypher
(:CMD {scpi: 'MEAS1:ENAB', role: 'set'})-[:precedes]->(:CMD {scpi: 'MEAS1:RES?', role: 'query'})
(:CLM {type: 'constraint', code: 'meas_seq'})-[:requires]->(:CLM {type: 'constraint', code: 'capture_seq'})
```

## 6. Agent turn

Single agent: in-process MCP. Tool arg is `session`.

```text
pin_map(kind='TSK', locators=['id=TSK_rto_capture_ch1'], depth=3, session=sid)
mutate(wire_lines=["CREATE (c:CLM {id:'CLM_ch1_1v_div', sec:'S_chan_remote', type:'constraint', code:'ch1_scale_1v_div', status:'active'})"], session=sid)
mutate(wire_lines=["MATCH (t:TSK {id:'TSK_rto_capture_ch1'}) SET t.status = 'settled', t.recycle = 'delete_on_settle'"], session=sid)
```

Do not use `pin_map(anchor=...)`, `add` or `update`.

A record that carries `recycle='delete_on_settle'` is hidden from `pin_map` as soon as that value is set (checked: the `TSK` above no longer shows after the `SET`). Do not re-create it.

| Error | Action |
|-------|--------|
| `unknown_tag` | Add the kind to the session map. Retry once |
| `unknown_relation` | Pass `allow_new_relation=true`. Retry once |
| `cue_conflict` | Add a locator. Retry once |
| any other code | Stop. Report the code and the failing line |

## 7. Domain rules

| Id | Rule |
|----|------|
| DOC01 | Locator, not body: manual text stays in the PDF |
| SCPI01 | One command per row; tree in `scpi` |
| SCPI02 | Special characters via quoted string |
| SCPI03 | Handshake before setup |
| SCPI04 | Setup and trigger before acquire before measure |
