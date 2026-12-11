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

Snippets here without `CREATE` / `MATCH` are `pin_map` display patterns. To write an edge, send `MATCH (a:CMD {id:'CMD_cls'}), (b:CMD {id:'CMD_idn'}) CREATE (a)-[:precedes {id:'E_h1'}]->(b)`.

Hello / connect:

```cypher
(:CMD {id:'CMD_cls'})-[:precedes {id:'E_h1'}]->(:CMD {id:'CMD_idn'})
(:CMD {id:'CMD_idn'})-[:precedes {id:'E_h2'}]->(:CMD {id:'CMD_rst'})
(:CMD {id:'CMD_rst'})-[:precedes {id:'E_h3'}]->(:CMD {id:'CMD_opc'})
(:CMD {id:'CMD_opc'})-[:precedes {id:'E_h4'}]->(:CMD {id:'CMD_err'})
```

Setup (channel, timebase, trigger):

```cypher
(:CMD {id:'CMD_chan_scal'})-[:precedes {id:'E_s1'}]->(:CMD {id:'CMD_tbase_scal'})
(:CMD {id:'CMD_tbase_scal'})-[:precedes {id:'E_s2'}]->(:CMD {id:'CMD_trig_sour'})
(:CMD {id:'CMD_trig_sour'})-[:precedes {id:'E_s3'}]->(:CMD {id:'CMD_trig_mode'})
(:CMD {id:'CMD_trig_mode'})-[:precedes {id:'E_s4'}]->(:CMD {id:'CMD_trig_lev'})
(:CLM {id:'CLM_setup_seq'})-[:requires {id:'E_req'}]->(:CLM {id:'CLM_hello_seq'})
```

Measure:

```cypher
(:CMD {id:'CMD_meas_enab'})-[:precedes {id:'E_m1'}]->(:CMD {id:'CMD_meas_res'})
(:CLM {id:'CLM_meas_seq'})-[:requires {id:'E_m2'}]->(:CLM {id:'CLM_capture_seq'})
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
