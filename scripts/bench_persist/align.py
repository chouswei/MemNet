"""Spike vs flush alignment across measured full runs -> runs/alignment.md.

Per cell/verb: median over runs of (share of requests overlapping a flush window, share of the
top-1% slowest overlapping, p99 of overlapping vs non-overlapping requests), plus flush busy share.
A flush window is MANIFEST `updated` (end of capture) -> MANIFEST mtime (commit).
"""

import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RUNS  # noqa: E402


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def fmt(x, d=1):
    return "-" if x is None else f"{x:.{d}f}"


rows = [json.loads(f.read_text()) for f in sorted(RUNS.glob("*/*-full-r*.json"))]
out = [
    "| cell | verb | runs | flush busy share | share of requests in a window"
    " | share of top-1% in a window | p99 in window ms | p99 outside ms |",
    "|---|---|---|---|---|---|---|---|",
]
for cell in sorted({r["cell"] for r in rows}):
    rs = [r for r in rows if r["cell"] == cell]
    for v in ("pin_map", "add_batch", "lbatch_add"):
        if v not in rs[0]["verbs"]:
            continue
        vs = [r["verbs"][v] for r in rs]
        busy = med([r["flush_timed"]["busy_share"] for r in rs])
        out.append(
            f"| {cell} | {v} | {len(rs)} | {fmt(busy, 3)} | "
            f"{fmt(med([s['share_overlapping_all'] for s in vs]), 3)} | "
            f"{fmt(med([s['share_overlapping_top1pct'] for s in vs]), 2)} | "
            f"{fmt(med([s['overlap_flush']['p99'] for s in vs]))} | "
            f"{fmt(med([s['no_overlap']['p99'] for s in vs]))} |"
        )
(RUNS / "alignment.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
