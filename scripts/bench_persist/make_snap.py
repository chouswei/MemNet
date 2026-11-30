"""Build a gen_graph json in-process and save it as a snapshot for `session load --file`.

Run by `bench.py data` inside a sandbox HOME / MEMNET_STATE_DIR with MEMNET_MAX_ROWS=400000.
The minted session id in the @SNAP header is replaced by a placeholder (load mints a new id).
usage: make_snap.py GRAPH.json OUT.snap
"""

import json
import re
import sys
import time
from pathlib import Path

from memnet.in_process_engine import run_argv

SID_RE = re.compile(r"mn_\w+")
g = json.load(open(sys.argv[1]))
out = Path(sys.argv[2])
r = run_argv(g["open_args"])
sid = re.search(r"@SESSION: (\S+?)\|", r["stdout"]).group(1)
t0 = time.perf_counter()
fails = 0
for b in g["batches"]:
    r = run_argv([a if a != "SID" else sid for a in g["add_args"]], stdin=b)
    m = re.search(r"ok=(\d+) fail=(\d+)", r["stdout"] + r.get("stderr", ""))
    if r["exit_code"] != 0 or not m or int(m.group(2)):
        fails += 1
print(
    f"built {len(g['batches'])} batches in {time.perf_counter() - t0:.1f}s failed_batches={fails}"
)
if fails:
    sys.exit(1)
tmp = out.with_suffix(".tmp")
r = run_argv(["session", "save", "--file", str(tmp), "--session", sid])
assert r["exit_code"] == 0, SID_RE.sub("mn_REDACTED", json.dumps(r)[:500])
text = tmp.read_text().replace(sid, "mn_0000fake")
tmp.unlink()
out.write_text(text)
print(f"saved {out.name} bytes={out.stat().st_size}")
