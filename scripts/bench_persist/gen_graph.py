"""Synthetic graphBuild-shaped batches (SysMLEdge Path-B shape, no SysMLEdge content).

Shape of a SysMLEdge reproject wire: session open with 8 SCHEMA maps, then
`add --stdin --allow-new-relation` batches of ~1000 lines; nodes first (1 line each,
~180 B), then edges as 2 lines `MATCH (a:T {qname:..}), (b:T {qname:..})` / `CREATE (a)-[:r]->(b)`.
S = 1387 nodes / 1923 edges / 3310 stmts / 6 batches (same as the real desk).

usage: gen_graph.py OUT.json NODES EDGES [SEED]   -> {"open_args", "batches", "nodes", "edges", ...}
Deterministic for a given (NODES, EDGES, SEED). Names are obviously synthetic (Syn*).
"""

from __future__ import annotations

import json
import random
import sys

MAPS = [
    "SCHEMA PKG ; fields=id name qname path sysml_kind session grain kind_band recycle",
    "SCHEMA PRT ; fields=id name qname path partNumber sysml_kind recycle",
    "SCHEMA REQ ; fields=id name qname path requirementId sysml_kind recycle",
    "SCHEMA CST ; fields=id name qname path sysml_kind recycle",
    "SCHEMA POR ; fields=id name qname path sysml_kind recycle",
    "SCHEMA CON ; fields=id name qname path sysml_kind kind recycle",
    "SCHEMA TSK ; fields=id goal anchor status recycle",
    "SCHEMA USR ; fields=id topic content status recycle",
]
# label mix and (src label, dst label, relation) mix counted from the real sysmledge wire
KINDS = [
    ("PKG", "package", 0.02),
    ("PRT", "part", 0.25),
    ("REQ", "requirement", 0.47),
    ("CST", "constraint", 0.01),
    ("POR", "port", 0.16),
    ("CON", "connection", 0.09),
]
EDGE_MIX = [
    (("PRT", "REQ", "satisfies"), 424),
    (("PKG", "REQ", "contains"), 345),
    (("REQ", "REQ", "contains"), 310),
    (("CON", "POR", "ends"), 240),
    (("PRT", "PRT", "contains"), 190),
    (("PRT", "POR", "owns"), 177),
    (("POR", "POR", "connects"), 120),
    (("PKG", "POR", "owns"), 54),
    (("PKG", "REQ", "satisfies"), 51),
    (("PRT", "PRT", "allocates"), 8),
    (("PRT", "CST", "contains"), 2),
    (("PKG", "CST", "contains"), 2),
]


def open_args(prefix: str = "") -> list[str]:
    out = ["session", "open"]
    for m in MAPS:
        out += ["--map", m]
    return out


def build(nodes: int, edges: int, seed: int = 7, prefix: str = "Syn") -> dict:
    rng = random.Random(seed)
    labels = [k for k, _, _ in KINDS]
    weights = [w for _, _, w in KINDS]
    kind_of = dict((k, s) for k, s, _ in KINDS)
    node_list: list[tuple[str, str]] = []
    lines: list[str] = []
    for i in range(nodes):
        lab = "PKG" if i == 0 else rng.choices(labels, weights)[0]
        pkg = f"{prefix}Pkg{i // 200:04d}"
        name = f"{prefix}{lab.title()}{i:06d}"
        qname = f"{pkg}::{prefix}Block{i // 20:05d}::{name}"
        path = f"models/{prefix.lower()}-{i // 200:04d}.sysml"
        extra = ""
        if lab == "PRT":
            extra = f", partNumber: 'SYN-{i:06d}'"
        elif lab == "REQ":
            extra = f", requirementId: 'SYN-REQ-{i:06d}'"
        elif lab == "CON":
            extra = ", kind: 'connection'"
        elif lab == "PKG":
            extra = ", grain: 'file', kind_band: 'structure'"
        lines.append(
            f"CREATE (:{lab} {{name: '{name}', qname: '{qname}', path: '{path}', "
            f"sysml_kind: '{kind_of[lab]}'{extra}, recycle: 'persistent'}})"
        )
        node_list.append((lab, qname))
    by_label: dict[str, list[str]] = {}
    for lab, q in node_list:
        by_label.setdefault(lab, []).append(q)
    combos = [c for c, _ in EDGE_MIX if c[0] in by_label and c[1] in by_label]
    cw = [w for c, w in EDGE_MIX if c in combos]
    for _ in range(edges):
        la, lb, rel = rng.choices(combos, cw)[0]
        qa, qb = rng.choice(by_label[la]), rng.choice(by_label[lb])
        lines.append(
            f"MATCH (a:{la} {{qname: '{qa}'}}), (b:{lb} {{qname: '{qb}'}})\n"
            f"CREATE (a)-[:{rel}]->(b)"
        )
    # pack ~1000 physical lines per batch, never splitting an edge statement
    batches: list[str] = []
    cur: list[str] = []
    n = 0
    for st in lines:
        k = st.count("\n") + 1
        if n + k > 1000 and cur:
            batches.append("\n".join(cur))
            cur, n = [], 0
        cur.append(st)
        n += k
    if cur:
        batches.append("\n".join(cur))
    return {
        "open_args": open_args(),
        "add_args": ["add", "--stdin", "--allow-new-relation", "--session", "SID"],
        "nodes": nodes,
        "edges": edges,
        "stmts": nodes + edges,
        "batches": batches,
        "batch_lines": [b.count("\n") + 1 for b in batches],
        "bytes": sum(len(b.encode()) for b in batches),
        "cue": node_list[1][1].split("::")[-1],
        "node_qnames_sample": [q for _, q in node_list[:: max(1, nodes // 50)]],
    }


if __name__ == "__main__":
    out, nodes, edges = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    seed = int(sys.argv[4]) if len(sys.argv) > 4 else 7
    g = build(nodes, edges, seed)
    with open(out, "w") as f:
        json.dump(g, f)
    print(json.dumps({k: g[k] for k in ("nodes", "edges", "stmts", "batch_lines", "bytes")}))
