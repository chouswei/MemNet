# ruff: noqa: E501 - long table and f-string lines in a box benchmark script
"""Latency cost of MEMNET_PERSIST=full on a local sandbox `memnet serve` (box benchmark, not CI).

HOW TO RERUN (from the repo root, with the venv that has this checkout installed):
  export BENCH_ROOT=/some/scratch/dir          # optional; default <system tmp>/memnet-bench-persist
  PY=.venv/bin/python; B=scripts/bench_persist/bench.py
  $PY -I $B data                               # S.json, L.json, S.snap, L.snap into $BENCH_ROOT/data (~2 min)
  $PY -I $B run CELL MODE TAG [--dur S] [--warm S] [--pyspy gil|idle]   one run -> runs/CELL/MODE-TAG.json
  $PY -I $B matrix CELL[,CELL..] --pairs 5 [--dur S] [--warm S]         off/full pairs in ABBA order
  $PY -I $B summary                            # -> runs/summary.md, runs/summary.tsv
  $PY -I $B compare BEFORE_RUNS_DIR            # before/after table: same cells, same metrics
  Key cells: S-read-open (--dur 60) S-mixed-same S-write L-read Lctl-read (--dur 25) L-write60 (--dur 40)
  Other env: BENCH_DATA, BENCH_RUNS, BENCH_PY, BENCH_PORTS (see common.py), SERVE_CPUS (2,3),
  CLIENT_CPUS (4,5,6,7), BENCH_PYSPY (py-spy binary, only for --pyspy; profile runs are not reported).
  Persist env other than the on/off switch (e.g. MEMNET_PERSIST_SAVE_GAP_FACTOR) is passed through
  to the full side when set in this process's environment as BENCH_FULL_<VAR>=value.

What one run does: fresh sandbox serve (taskset SERVE_CPUS; clients and this script on CLIENT_CPUS),
production defaults except the persist switch and the labelled raised caps on L cells. Load the
cell's sessions, (full) wait for the first saves to settle, then client processes run for WARM+DUR
seconds; requests that start before WARM ends are discarded. A watcher polls
<live>/*/MANIFEST.json every 10 ms (capture stamp `updated` -> commit mtime = flush window) and
/proc/<serve>/status every 200 ms (RSS). `session expire-status` before and after the window gives
the @STAT persist counters. Serve is stopped with SIGTERM (full: drain + flush_all); MANIFEST
generations before and after the stop show the drain saved every session still dirty. The sandbox
is deleted after the raw run file is written; raw files carry labels, never session ids.
Q4: every non-ok reply is counted (exit!=0, fail>0 / ok count short, reader reply without the cue).
Q7: run file gets `work_check` (off: no live dir and no @STAT persist lines; full: saves happened,
last_bytes>0, no failure, drain saved what was dirty; Lctl full: persist_oversize, L MANIFEST
skipped=oversize, no L base file).
Durability: `dirty_wait` per written session = time from a save's commit to the next save's
capture (the session is re-dirtied within one client period), its max, and the open tail at the
end of the window; compare with k x the save window (k = MEMNET_PERSIST_SAVE_GAP_FACTOR).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, PY, RUNS, Serve, env_for, manifests, redact, sandbox, sid_of  # noqa: E402

SERVE_CPUS = os.environ.get("SERVE_CPUS", "2,3")
CLIENT_CPUS = {int(c) for c in os.environ.get("CLIENT_CPUS", "4,5,6,7").split(",")}
RAISED = {"MEMNET_MAX_ROWS": "400000", "MEMNET_PERSIST_FULL_MAX_ROWS": "400000"}
CTL = {"MEMNET_MAX_ROWS": "400000"}  # L must fit the row cap; persist cap stays at default 20000

# cell -> (env extra both sides, sessions to load {label: snap}, clients [(role, params)])
CELLS = {
    "S-write": ({}, {}, [("graphbuild", {"graph": "S.json"})]),
    "S-read": (
        {},
        {"A": "S.snap", "B": "S.snap"},
        [("reader", {"sess": "A"}), ("trickle", {"sess": "B", "period": 1.0})],
    ),
    "S-mixed-other": (
        {},
        {"A": "S.snap"},
        [("reader", {"sess": "A"}), ("graphbuild", {"graph": "S.json"})],
    ),
    "S-mixed-same": (
        {},
        {"A": "S.snap"},
        [("reader", {"sess": "A"}), ("updater", {"sess": "A", "period": 0.5, "n": 50})],
    ),
    # open loop: Poisson pin_map arrivals at 20/s (an interactive caller), same trickle as S-read
    "S-read-open": (
        {},
        {"A": "S.snap", "B": "S.snap"},
        [("reader", {"sess": "A", "rate": 20.0}), ("trickle", {"sess": "B", "period": 1.0})],
    ),
    "L-read": (
        RAISED,
        {"A": "S.snap", "L": "L.snap"},
        [("reader", {"sess": "A"}), ("trickle", {"sess": "L", "period": 1.0})],
    ),
    "L-same": (
        RAISED,
        {"L": "L.snap"},
        [("reader", {"sess": "L"}), ("trickle", {"sess": "L", "period": 1.0})],
    ),
    # fixed work: exactly 60 timed 1000-line batches on both sides (L 119k -> ~185k rows incl. warmup)
    "L-write60": (RAISED, {"L": "L.snap"}, [("lbatch", {"sess": "L", "n": 1000, "max_timed": 60})]),
    "Lctl-read": (
        CTL,
        {"A": "S.snap", "L": "L.snap"},
        [("reader", {"sess": "A"}), ("trickle", {"sess": "L", "period": 1.0})],
    ),
}


def now_tpe() -> str:
    return dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def uptime() -> str:
    return subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()


def pct(v: list[float], p: float) -> float | None:
    if not v:
        return None
    v = sorted(v)
    k = max(0, min(len(v) - 1, int(-(-p / 100 * len(v) // 1)) - 1))  # nearest rank
    return v[k]


def qnames_of(snap: str) -> list[str]:
    g = json.load(open(DATA / ("S.json" if snap.startswith("S") else "L.json")))
    return g["node_qnames_sample"]


# ---------------------------------------------------------------- client process


def ok_count(r: dict) -> tuple[int, int]:
    m = re.search(r"ok=(\d+) fail=(\d+)", r.get("stdout", "") + r.get("stderr", ""))
    return (int(m.group(1)), int(m.group(2))) if m else (-1, -1)


def client_main(spec: dict) -> None:
    os.sched_setaffinity(0, CLIENT_CPUS)
    from common import send

    port, role, p = spec["port"], spec["role"], spec["params"]
    start, end = spec["start"], spec["end"]
    rows: list[tuple] = []
    out = open(spec["tsv"], "w")

    def call(verb, args, stdin=None, expect=None, cue=None):
        t0w = time.time()
        t0 = time.perf_counter()
        try:
            r = send(port, args, stdin, timeout=600)
        except Exception as exc:  # noqa: BLE001 - counted as an error
            r = {"exit_code": -1, "stdout": "", "stderr": f"client:{type(exc).__name__}"}
        lat = (time.perf_counter() - t0) * 1000
        ok = r.get("exit_code") == 0
        note = ""
        if ok and expect is not None:
            got, fail = ok_count(r)
            ok = got == expect and fail == 0
            note = f"ok={got},fail={fail}"
        if ok and cue is not None:
            ok = cue in r.get("stdout", "")
            note = "" if ok else "cue_missing"
        if not ok and not note:
            note = redact((r.get("stderr", "") or "")[-120:]).replace("\t", " ").replace("\n", " ")
        rows.append((t0w, t0w + lat / 1000, lat, verb, int(ok), note))
        return r, ok

    while time.time() < start:
        time.sleep(0.005)
    k = 0
    if role == "reader":
        sid, qs = spec["sids"][p["sess"]], spec["qnames"][p["sess"]]
        rate = p.get("rate")
        rng = __import__("random").Random(1234)
        nxt = time.time()
        while time.time() < end:
            if rate:  # open loop: next arrival is independent of the previous reply
                nxt += rng.expovariate(rate)
                time.sleep(max(0.0, nxt - time.time()))
            q = qs[k % len(qs)]
            k += 1
            call(
                "pin_map",
                [
                    "query",
                    "pin-map",
                    "--session",
                    sid,
                    "--locator",
                    f"qname={q}",
                    "--depth",
                    "1",
                    "--max-rows",
                    "20",
                ],
                cue=q,
            )
    elif role in ("trickle", "updater"):
        sid = spec["sids"][p["sess"]]
        qs = spec["qnames"][p["sess"]]
        nxt = time.time()
        while time.time() < end:
            k += 1
            if role == "trickle":
                lines = "\n".join(
                    f"CREATE (:TSK {{goal: 'trickle {k}.{j}', status: 'open'}})" for j in range(10)
                )
                call("trickle_add", ["add", "--stdin", "--session", sid], lines, expect=10)
            else:
                n = p["n"]
                lines = "\n".join(
                    f"MATCH (n {{qname: '{qs[(k * n + j) % len(qs)]}'}}) SET n.path = 'models/upd-{k}-{j}.sysml'"
                    for j in range(n)
                )
                call("update", ["mutate", "--stdin", "--session", sid], lines, expect=n)
            nxt += p["period"]
            time.sleep(max(0.0, nxt - time.time()))
    elif role == "graphbuild":
        g = json.load(open(DATA / p["graph"]))
        exp = [b.count("CREATE (:") + b.count("MATCH (a:") for b in g["batches"]]
        while time.time() < end:
            r, ok = call("open", g["open_args"])
            if not ok:
                continue
            sid = sid_of(r)
            for i, b in enumerate(g["batches"]):
                call(
                    "add_batch", [a if a != "SID" else sid for a in g["add_args"]], b, expect=exp[i]
                )
            call("close", ["session", "close", sid])
            rows.append((time.time(), time.time(), 0.0, "cycle", 1, ""))
    elif role == "lbatch":
        sid = spec["sids"][p["sess"]]
        n = p["n"]
        cap, warm_end = p.get("max_timed"), spec.get("warm_end", start)
        while time.time() < end:
            if cap is not None and sum(1 for r in rows if r[0] >= warm_end) >= cap:
                break
            k += 1
            lines = "\n".join(
                f"CREATE (:PRT {{name: 'LwPrt{k:05d}{j:04d}', qname: 'LwPkg::LwBlock{k:05d}::LwPrt{k:05d}{j:04d}', "
                f"path: 'models/lw-{k:05d}.sysml', sysml_kind: 'part', partNumber: 'LW-{k}-{j}', recycle: 'persistent'}})"
                for j in range(n)
            )
            call(
                "lbatch_add",
                ["add", "--stdin", "--allow-new-relation", "--session", sid],
                lines,
                expect=n,
            )
    for row in rows:
        out.write("\t".join(f"{x:.6f}" if isinstance(x, float) else str(x) for x in row) + "\n")
    out.close()


# ---------------------------------------------------------------- watcher


class Watcher(threading.Thread):
    """FS poll of live MANIFESTs (flush windows) + serve RSS. Reads only; never talks to serve."""

    def __init__(self, serve: Serve, labels: dict[str, str]) -> None:
        super().__init__(daemon=True)
        self.serve, self.labels = serve, labels
        self.stop_ev = threading.Event()
        self.seen: dict[str, int] = {}
        self.flushes: list[dict] = []
        self.rss: list[tuple[float, int]] = []
        self.anon = 0

    def label(self, sid: str) -> str:
        if sid not in self.labels:
            self.anon += 1
            self.labels[sid] = f"g{self.anon}"  # graphBuild sessions minted during the run
        return self.labels[sid]

    def poll(self) -> None:
        live = self.serve.live_dir()
        if not live.is_dir():
            return
        for d in live.iterdir():
            man = d / "MANIFEST.json"
            try:
                st = man.stat()
                m = json.loads(man.read_text())
            except (OSError, ValueError):
                continue
            gen = m.get("gen", -1)
            if self.seen.get(d.name) == gen:
                continue
            self.seen[d.name] = gen
            cap = m.get("updated")
            cap_t = (
                dt.datetime.fromisoformat(cap.replace("Z", "+00:00")).timestamp() if cap else None
            )
            base = m.get("base") or {}
            self.flushes.append(
                {
                    "sess": self.label(d.name),
                    "gen": gen,
                    "capture_t": cap_t,
                    "commit_t": st.st_mtime,
                    "window_ms": round((st.st_mtime - cap_t) * 1000, 2) if cap_t else None,
                    "bytes": base.get("bytes", 0),
                    "rows": base.get("rows", m.get("rows")),
                    "skipped": m.get("skipped"),
                }
            )

    def run(self) -> None:
        last_rss = 0.0
        while not self.stop_ev.is_set():
            self.poll()
            t = time.time()
            if t - last_rss >= 0.2:
                self.rss.append((t, self.serve.proc_status().get("VmRSS", 0)))
                last_rss = t
            time.sleep(0.01)
        self.poll()


# ---------------------------------------------------------------- one run


def stats(lat: list[float]) -> dict:
    return {
        "n": len(lat),
        "p50": pct(lat, 50),
        "p95": pct(lat, 95),
        "p99": pct(lat, 99),
        "max": max(lat) if lat else None,
        "mean": statistics.fmean(lat) if lat else None,
    }


def run_one(
    cell: str,
    mode: str,
    tag: str,
    dur: float,
    warm: float,
    pyspy: str | None = None,
    outname: str | None = None,
) -> dict:
    extra_both, loads, clients = CELLS[cell]
    extra = dict(extra_both)
    if mode == "full":
        extra["MEMNET_PERSIST"] = "full"
        for k, v in os.environ.items():
            if k.startswith("BENCH_FULL_MEMNET_"):
                extra[k.removeprefix("BENCH_FULL_")] = v
    # a raised MEMNET_PERSIST_FULL_MAX_ROWS is inert when off; kept so both sides differ only
    # by the switch
    name = f"{cell}-{mode}-{tag}"
    outdir = RUNS / (outname or ("profile" if pyspy else cell))
    outdir.mkdir(parents=True, exist_ok=True)
    os.sched_setaffinity(0, CLIENT_CPUS)
    res: dict = {
        "cell": cell,
        "mode": mode,
        "tag": tag,
        "dur_s": dur,
        "warm_s": warm,
        "serve_cpus": SERVE_CPUS,
        "client_cpus": sorted(CLIENT_CPUS),
        "env_set": {k: v for k, v in extra.items()},
        "start_tpe": now_tpe(),
        "uptime_start": uptime(),
    }
    res["memnet_version"] = subprocess.run(
        [PY, "-I", "-c", "import memnet; print(memnet.__version__, memnet.__file__)"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    s = Serve(name, taskset=SERVE_CPUS, extra=extra)
    spy = None
    try:
        sids, labels, setup = {}, {}, {}
        for lab, snap in loads.items():
            t0 = time.perf_counter()
            r = s.cmd(["session", "load", "--file", str(DATA / snap), "--ttl", "600"])
            assert r["exit_code"] == 0, redact(json.dumps(r)[:300])
            sids[lab] = sid_of(r)
            labels[sids[lab]] = lab
            setup[f"load_{lab}_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        res["setup"] = setup
        if mode == "full":  # let the post-load first saves finish so the window is steady state
            need = len(loads) - (
                1 if cell.startswith("Lctl") else 0
            )  # Lctl: L is oversize, never saved
            deadline = time.time() + 120
            while time.time() < deadline:
                st = s.status()
                if (
                    int(st.get("persist_flush", {}).get("count", 0)) >= need
                    and st.get("persist", {}).get("dirty") == "0"
                    and (
                        not cell.startswith("Lctl") or st.get("persist", {}).get("oversize") == "1"
                    )
                ):
                    break
                time.sleep(0.2)
            else:
                res["pre_wait_timeout"] = True
        res["status_pre"] = s.status()
        res["proc_pre"] = s.proc_status()
        w = Watcher(s, labels)
        w.poll()
        pre = list(w.flushes)
        w.flushes.clear()
        w.start()
        start = time.time() + 0.5
        warm_end, end = start + warm, start + warm + dur
        if pyspy:
            spy = subprocess.Popen(
                [
                    os.environ.get("BENCH_PYSPY", "py-spy"),
                    "record",
                    "--pid",
                    str(s.pid),
                    "--rate",
                    "250",
                    "--threads",
                    "--gil" if pyspy == "gil" else "--idle",
                    "--format",
                    "raw",
                    "--duration",
                    str(int(warm + dur)),
                    "-o",
                    str(outdir / f"{name}.pyspy.txt"),
                ],
                stdout=open(outdir / f"{name}.pyspy.log", "w"),
                stderr=subprocess.STDOUT,
            )
        procs = []
        qn = {lab: qnames_of(snap) for lab, snap in loads.items()}
        for i, (role, params) in enumerate(clients):
            spec = {
                "port": s.port,
                "role": role,
                "params": params,
                "sids": sids,
                "qnames": qn,
                "start": start,
                "end": end,
                "warm_end": warm_end,
                "tsv": str(outdir / f"{name}.{i}-{role}.tmp"),
            }
            procs.append(subprocess.Popen([PY, "-I", __file__, "client", json.dumps(spec)]))
        cpu0 = s.cpu_ticks()
        t_cpu0 = time.time()
        time.sleep(max(0, warm_end - time.time()))
        cpu_w = s.cpu_ticks()
        t_cpuw = time.time()
        res["proc_after_warmup"] = s.proc_status()
        rcs = [p.wait() for p in procs]
        cpu1 = s.cpu_ticks()
        t_cpu1 = time.time()
        res["client_rc"] = rcs
        res["status_post"] = s.status()
        res["proc_post"] = s.proc_status()
        if spy:
            spy.wait(120)
        w.stop_ev.set()
        w.join(5)
        hz = os.sysconf("SC_CLK_TCK")
        res["serve_cpu_pct_timed"] = round(
            100 * ((cpu1[0] + cpu1[1]) - (cpu_w[0] + cpu_w[1])) / hz / (t_cpu1 - t_cpuw), 1
        )
        res["serve_cpu_pct_all"] = round(
            100 * ((cpu1[0] + cpu1[1]) - (cpu0[0] + cpu0[1])) / hz / (t_cpu1 - t_cpu0), 1
        )
        # ---- live dir facts for Q7 (labels only)
        live = s.live_dir()
        res["live_dir_exists"] = live.is_dir()
        files = []
        if live.is_dir():
            for d in sorted(live.iterdir()):
                if d.is_dir():
                    lab = labels.get(d.name, w.label(d.name))
                    for f in sorted(d.iterdir()):
                        files.append({"sess": lab, "file": f.name, "bytes": f.stat().st_size})
        res["live_files"] = files
        gen_before = {sid: m.get("gen") for sid, m in manifests(live).items()}
    finally:
        res["stop_rc"] = s.stop()
    if mode == "full":  # drain (SIGTERM -> flush_all) must save every session still dirty
        after = manifests(s.live_dir())
        res["drain_saved"] = sum(
            1 for sid, m in after.items() if m.get("gen") != gen_before.get(sid) and "base" in m
        )
        res["dirty_at_stop"] = int(res["status_post"].get("persist", {}).get("dirty", 0))
        res["uptime_end"] = uptime()
        res["end_tpe"] = now_tpe()
    # ---- serve log (redacted)
    log = redact((s.root / "serve.log").read_text(errors="replace"))
    res["serve_log_warn"] = sorted(
        {ln.split("|")[0] for ln in log.splitlines() if ln.startswith("@WRN")}
    )
    res["persist_oversize_logged"] = "@WRN: persist_oversize" in log
    (outdir / f"{name}.serve.log").write_text(log[-20000:])
    shutil.rmtree(s.root, ignore_errors=True)
    # ---- requests
    req = []
    for f in sorted(outdir.glob(f"{name}.*-*.tmp")):
        role = f.name.split(".")[-2]
        for line in f.read_text().splitlines():
            t0, t1, lat, verb, ok, *note = line.split("\t")
            req.append(
                (float(t0), float(t1), float(lat), verb, int(ok), note[0] if note else "", role)
            )
        f.unlink()
    req.sort()
    with open(outdir / f"{name}.req.tsv", "w") as f:
        f.write("t0_epoch\tt1_epoch\tlat_ms\tverb\tok\tnote\trole\ttimed\n")
        for r in req:
            f.write("\t".join(map(str, r)) + f"\t{int(r[0] >= warm_end)}\n")
    flushes = w.flushes
    with open(outdir / f"{name}.flush.tsv", "w") as f:
        f.write("sess\tgen\tcapture_epoch\tcommit_epoch\twindow_ms\tbytes\trows\tskipped\tphase\n")
        for phase, xs in (("pre", pre), ("run", flushes)):
            for x in xs:
                f.write("\t".join(str(x[k]) for k in FLUSH_COLS) + f"\t{phase}\n")
    res["dirty_wait"] = dirty_wait(pre + flushes, written(cell), end)
    timed = [r for r in req if r[0] >= warm_end and r[3] != "cycle"]
    wins = [
        (x["capture_t"], x["commit_t"])
        for x in flushes
        if x["capture_t"]
        and x["capture_t"] <= end
        and x["commit_t"] >= warm_end
        and not x["skipped"]
    ]
    verbs = {}
    for v in sorted({r[3] for r in timed}):
        rs = [r for r in timed if r[3] == v]
        good = [r[2] for r in rs if r[4]]
        st = stats(good)
        st["errors"] = sum(1 for r in rs if not r[4])
        st["error_notes"] = sorted({r[5] for r in rs if not r[4]})[:5]
        st["per_s"] = round(len(good) / dur, 2)
        # spike alignment: does the request overlap a flush window (capture -> commit)?
        ov = [r[2] for r in rs if r[4] and any(a <= r[1] and r[0] <= b for a, b in wins)]
        no = [r[2] for r in rs if r[4] and not any(a <= r[1] and r[0] <= b for a, b in wins)]
        thr = st["p99"]
        top = [r for r in rs if r[4] and thr is not None and r[2] >= thr]
        st["overlap_flush"] = {
            "n": len(ov),
            "p50": pct(ov, 50),
            "p99": pct(ov, 99),
            "max": max(ov) if ov else None,
        }
        st["no_overlap"] = {
            "n": len(no),
            "p50": pct(no, 50),
            "p99": pct(no, 99),
            "max": max(no) if no else None,
        }
        st["share_overlapping_all"] = round(len(ov) / max(1, len(good)), 4)
        st["share_overlapping_top1pct"] = round(
            sum(1 for r in top if any(a <= r[1] and r[0] <= b for a, b in wins)) / max(1, len(top)),
            4,
        )
        verbs[v] = st
    if "add_batch" in verbs:
        stm = sum(
            int(re.search(r"ok=(\d+)", r[5]).group(1))
            for r in timed
            if r[3] == "add_batch" and r[4]
        )
        verbs["add_batch"]["stmts_per_s"] = round(stm / dur, 1)
        verbs["cycles_per_s"] = round(
            sum(1 for r in req if r[0] >= warm_end and r[3] == "cycle") / dur, 3
        )
    if "lbatch_add" in verbs:
        lb = [r for r in timed if r[3] == "lbatch_add" and r[4]]
        span = (
            (max(r[1] for r in lb) - warm_end)
            if CELLS[cell][2][0][1].get("max_timed") and lb
            else dur
        )
        verbs["lbatch_add"]["stmts_per_s"] = round(len(lb) * 1000 / span, 1)
        verbs["lbatch_add"]["span_s"] = round(span, 2)
    res["verbs"] = verbs
    tw = [x for x in flushes if x["commit_t"] >= warm_end and x["commit_t"] <= end + 0.5]
    okw = [x for x in tw if not x["skipped"]]
    res["flush_timed"] = {
        "n": len(okw),
        "per_s": round(len(okw) / dur, 2),
        "skipped_oversize": sum(1 for x in tw if x["skipped"]),
        "bytes_sum": sum(x["bytes"] for x in okw),
        "bytes_med": statistics.median([x["bytes"] for x in okw]) if okw else 0,
        "window_ms_med": statistics.median([x["window_ms"] for x in okw]) if okw else None,
        "window_ms_max": max(x["window_ms"] for x in okw) if okw else None,
        "busy_share": round(sum(min(b, end) - max(a, warm_end) for a, b in wins) / dur, 4),
        "by_sess": sorted({x["sess"] for x in okw}),
    }
    rss_t = [v for t, v in w.rss if t >= warm_end]
    res["rss_kb"] = {
        "pre": res["proc_pre"].get("VmRSS"),
        "after_warmup": res["proc_after_warmup"].get("VmRSS"),
        "timed_max": max(rss_t) if rss_t else None,
        "hwm_end": max(res["proc_post"].get("VmHWM") or 0, max(rss_t) if rss_t else 0),
    }
    # timeline: 250 ms bins of reader / writer latency vs flush activity
    with open(outdir / f"{name}.bins.tsv", "w") as f:
        f.write("bin_start_s\tverb\tn\tp50\tmax\tflush_busy_ms\n")
        b = 0.25
        for v in verbs:
            if not isinstance(verbs[v], dict):
                continue
            rs = [r for r in timed if r[3] == v and r[4]]
            nb = int(dur / b)
            for i in range(nb):
                lo, hi = warm_end + i * b, warm_end + (i + 1) * b
                lat = [r[2] for r in rs if lo <= r[0] < hi]
                busy = sum(max(0.0, min(bb, hi) - max(a, lo)) for a, bb in wins) * 1000
                if lat:
                    f.write(
                        f"{i * b:.2f}\t{v}\t{len(lat)}\t{pct(lat, 50):.2f}\t{max(lat):.2f}\t{busy:.0f}\n"
                    )
    res["work_check"] = work_check(cell, mode, res)
    res["pre_window_flush_events"] = len(pre)
    (outdir / f"{name}.json").write_text(json.dumps(res, indent=1, default=str))
    return res


FLUSH_COLS = ("sess", "gen", "capture_t", "commit_t", "window_ms", "bytes", "rows", "skipped")


def written(cell: str) -> list[str]:
    """Labels of loaded sessions a client writes to during the window."""
    return sorted(
        {p["sess"] for role, p in CELLS[cell][2] if role in ("trickle", "updater", "lbatch")}
    )


def dirty_wait(flushes: list[dict], labels: list[str], end: float) -> dict:
    """Per written session: commit -> next capture gaps (s), each with the previous save window."""
    out = {}
    for lab in labels:
        xs = sorted(
            (x for x in flushes if x["sess"] == lab and not x["skipped"] and x["capture_t"]),
            key=lambda x: x["capture_t"],
        )
        gaps = [
            (round(b["capture_t"] - a["commit_t"], 3), a["window_ms"])
            for a, b in zip(xs, xs[1:], strict=False)
        ]
        out[lab] = {
            "saves": len(xs),
            "gaps_s": gaps,
            "max_gap_s": max((g for g, _ in gaps), default=None),
            "open_tail_s": round(end - xs[-1]["commit_t"], 3) if xs else None,
            "last_window_ms": xs[-1]["window_ms"] if xs else None,
        }
    return out


def _rechecked(r: dict) -> dict:
    """Re-run work_check on a stored run (this harness's runs only: they carry drain fields)."""
    if r.get("mode") == "full" and "drain_saved" in r and r.get("cell") in CELLS:
        r["work_check"] = work_check(r["cell"], r["mode"], r)
    return r


def work_check(cell: str, mode: str, res: dict) -> dict:
    pre, post = res["status_pre"], res["status_post"]
    errs = sum(v["errors"] for v in res["verbs"].values() if isinstance(v, dict))
    out = {"errors": errs, "client_rc_ok": all(rc == 0 for rc in res["client_rc"])}
    if mode == "off":
        out["no_persist_stat"] = not pre and not post
        out["no_live_dir"] = not res["live_dir_exists"]
        out["flush_count"] = 0 if out["no_persist_stat"] else None
        out["green"] = out["no_persist_stat"] and out["no_live_dir"]
    else:
        c0 = int(pre.get("persist_flush", {}).get("count", -1))
        c1 = int(post.get("persist_flush", {}).get("count", -1))
        out.update(
            flush_count_pre=c0,
            flush_count_post=c1,
            last_bytes=int(post.get("persist_flush", {}).get("last_bytes", 0)),
            last_ms=int(post.get("persist_flush", {}).get("last_ms", 0)),
            fail=int(post.get("persist_flush", {}).get("fail", 0)),
            oversize=int(post.get("persist", {}).get("oversize", 0)),
        )
        if cell.startswith("Lctl"):
            lfiles = [f["file"] for f in res["live_files"] if f["sess"] == "L"]
            out["L_files"] = lfiles
            out["L_base_files"] = [f for f in lfiles if f.startswith("base.")]
            out["green"] = (
                res["persist_oversize_logged"]
                and out["oversize"] >= 1
                and not out["L_base_files"]
                and "MANIFEST.json" in lfiles
                and res["flush_timed"]["skipped_oversize"] >= 0
                and not any(s == "L" for s in res["flush_timed"]["by_sess"])
            )
        else:  # with save spacing a session may get no save inside the window: the drain must save it
            out["drain_saved"], out["dirty_at_stop"] = res["drain_saved"], res["dirty_at_stop"]
            # S-write loads nothing (c0 may be 0) and closes every session it opens: status
            # may still count a session closed after the last pass as dirty, but no session
            # dir is left, so there is nothing for the drain to save.
            open_at_stop = bool({f["sess"] for f in res["live_files"]})
            out["green"] = (c1 > c0 >= 0 if not CELLS[cell][1] else c1 >= c0 > 0) and (
                out["last_bytes"] > 0
                and out["fail"] == 0
                and (res["drain_saved"] >= res["dirty_at_stop"] or not open_at_stop)
            )
    out["green"] = bool(out["green"]) and errs == 0 and out["client_rc_ok"]
    return out


def brief(res: dict) -> str:
    parts = [f"{res['cell']} {res['mode']} {res['tag']}"]
    for v, st in res["verbs"].items():
        if isinstance(st, dict):
            parts.append(
                f"{v}: n={st['n']} p50={st['p50'] or 0:.1f} p99={st['p99'] or 0:.1f} max={st['max'] or 0:.1f} err={st['errors']}"
                + (f" stmts/s={st['stmts_per_s']}" if "stmts_per_s" in st else "")
            )
    ft = res["flush_timed"]
    parts.append(
        f"flush n={ft['n']} win_med={ft['window_ms_med']} busy={ft['busy_share']} skipped={ft['skipped_oversize']}"
    )
    parts.append(
        f"rss={res['rss_kb']} cpu={res['serve_cpu_pct_timed']}% green={res['work_check']['green']}"
    )
    return " | ".join(parts)


# ---------------------------------------------------------------- data


def make_data() -> None:
    """S: the real desk's size (1387 nodes / 1923 edges); L: 50k / 69.3k (about 119k rows)."""
    from gen_graph import build

    DATA.mkdir(parents=True, exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    for name, nodes, edges, seed in (("S", 1387, 1923, 7), ("L", 50000, 69300, 11)):
        graph = DATA / f"{name}.json"
        if not graph.is_file():
            graph.write_text(json.dumps(build(nodes, edges, seed)))
        snap = DATA / f"{name}.snap"
        if snap.is_file():
            print(f"keep {snap}")
            continue
        box = sandbox(f"data-{name}")
        env = env_for(box, None, {"MEMNET_MAX_ROWS": "400000"})
        subprocess.run(
            [PY, "-I", os.path.join(here, "make_snap.py"), str(graph), str(snap)],
            env=env,
            check=True,
        )
        shutil.rmtree(box, ignore_errors=True)


# ---------------------------------------------------------------- summary


def summary() -> None:
    rows = []
    for f in sorted(RUNS.glob("*/*.json")):
        if f.parent.name in ("profile", "dryrun"):
            continue
        rows.append(_rechecked(json.loads(f.read_text())))
    md, tsv = [], ["cell\tmode\tverb\truns\tstat\tmedian\tmin\tmax"]

    def mr(vals):
        vals = [v for v in vals if v is not None]
        if not vals:
            return "-", None, None, None
        m = statistics.median(vals)
        return f"{m:.1f} ({min(vals):.1f}-{max(vals):.1f})", m, min(vals), max(vals)

    md.append(
        "| cell | persist | verb | runs | p50 ms | p95 ms | p99 ms | max ms | throughput /s | errors | flushes/run | flush window ms med (max) | busy share | max commit-to-next-save s | MB written/run | RSS after warmup MB | RSS peak MB | all green |"
    )
    md.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for cell in CELLS:
        for mode in ("off", "full"):
            rs = [r for r in rows if r["cell"] == cell and r["mode"] == mode]
            if not rs:
                continue
            vs = sorted({v for r in rs for v, st in r["verbs"].items() if isinstance(st, dict)})
            for v in vs:
                cells = []
                for stat in ("p50", "p95", "p99", "max"):
                    s, m, lo, hi = mr([r["verbs"].get(v, {}).get(stat) for r in rs])
                    cells.append(s)
                    tsv.append(f"{cell}\t{mode}\t{v}\t{len(rs)}\t{stat}\t{m}\t{lo}\t{hi}")
                tkey = "stmts_per_s" if v in ("add_batch", "lbatch_add") else "per_s"
                s, m, lo, hi = mr([r["verbs"].get(v, {}).get(tkey) for r in rs])
                tsv.append(f"{cell}\t{mode}\t{v}\t{len(rs)}\t{tkey}\t{m}\t{lo}\t{hi}")
                cells.append(s + (" stmts" if tkey == "stmts_per_s" else ""))
                cells.append(str(sum(r["verbs"].get(v, {}).get("errors", 0) for r in rs)))
                fl = mr([r["flush_timed"]["n"] for r in rs])[0]
                wmed = mr([r["flush_timed"]["window_ms_med"] for r in rs])[1]
                wmax = max([r["flush_timed"]["window_ms_max"] or 0 for r in rs])
                busy = mr([100 * r["flush_timed"]["busy_share"] for r in rs])[0]
                mg = [
                    g
                    for r in rs
                    for d in r.get("dirty_wait", {}).values()
                    for g in [d["max_gap_s"]]
                    if g is not None
                ]
                mgap = f"{max(mg):.1f}" if mg else "-"
                mb = mr([r["flush_timed"]["bytes_sum"] / 1e6 for r in rs])[0]
                rw = mr([(r["rss_kb"]["after_warmup"] or 0) / 1024 for r in rs])[0]
                rp = mr([(r["rss_kb"]["hwm_end"] or 0) / 1024 for r in rs])[0]
                green = all(r["work_check"]["green"] for r in rs)
                md.append(
                    f"| {cell} | {mode} | {v} | {len(rs)} | "
                    + " | ".join(cells)
                    + f" | {fl} | {'-' if wmed is None else f'{wmed:.0f} ({wmax:.0f})'} | {busy} % | {mgap} | {mb} | {rw} | {rp} | {green} |"
                )
    (RUNS / "summary.md").write_text("\n".join(md) + "\n")
    (RUNS / "summary.tsv").write_text("\n".join(tsv) + "\n")
    print("\n".join(md))


# ---------------------------------------------------------------- compare

PRIMARY = {"reader": "pin_map", "graphbuild": "add_batch", "lbatch": "lbatch_add"}


def load_runs(runs: Path) -> list[dict]:
    out = []
    for f in sorted(runs.glob("*/*.json")):
        if f.parent.name in ("profile", "dryrun") or not re.search(r"-r\d+$", f.stem):
            continue
        r = _rechecked(json.loads(f.read_text()))
        if r["cell"] not in CELLS:  # retired cells (e.g. the invalid L-write v1)
            continue
        if "dirty_wait" not in r:  # runs made before this field: rebuild it from the flush log
            flushes = []
            tsv = f.parent / (f.stem + ".flush.tsv")
            if tsv.is_file():
                for line in tsv.read_text().splitlines()[1:]:
                    c = line.split("\t")
                    num = lambda v: None if v in ("None", "") else float(v)  # noqa: E731
                    flushes.append(
                        {
                            "sess": c[0],
                            "capture_t": num(c[2]),
                            "commit_t": num(c[3]),
                            "window_ms": num(c[4]),
                            "skipped": None if c[7] == "None" else c[7],
                        }
                    )
            end = max(
                [x["commit_t"] for x in flushes if x["commit_t"]], default=0.0
            )  # no open tail
            r["dirty_wait"] = dirty_wait(flushes, written(r["cell"]), end)
        out.append(r)
    return out


def compare(before_dir: str) -> None:
    """Before (old runs dir) vs after (RUNS), off and full, median (range) over runs."""
    sides = {"before": load_runs(Path(before_dir)), "after": load_runs(RUNS)}
    cells = [c for c in CELLS if any(r["cell"] == c for r in sides["after"])]

    def mr(vals, d=1):
        vals = [v for v in vals if v is not None]
        if not vals:
            return "-"
        return f"{statistics.median(vals):.{d}f} ({min(vals):.{d}f}-{max(vals):.{d}f})"

    hdr = (
        "| cell | verb | side | persist | runs | p50 ms | p99 ms | throughput | flushes/run | busy share % "
        "| max commit-to-next-save s | k x save s (median) | RSS peak MB | errors | green |"
    )
    md = [hdr, "|" + "---|" * (hdr.count("|") - 1)]
    for cell in cells:
        verb = PRIMARY[CELLS[cell][2][0][0]]
        for side in ("before", "after"):
            for mode in ("off", "full"):
                rs = [r for r in sides[side] if r["cell"] == cell and r["mode"] == mode]
                if not rs:
                    continue
                tkey = "stmts_per_s" if verb in ("add_batch", "lbatch_add") else "per_s"
                k = int(
                    (rs[0].get("env_set") or {}).get(
                        "MEMNET_PERSIST_SAVE_GAP_FACTOR", 99 if side == "after" else 0
                    )
                )
                gaps = [
                    d["max_gap_s"]
                    for r in rs
                    for d in r.get("dirty_wait", {}).values()
                    if d["max_gap_s"] is not None
                ]
                wins = [
                    d["last_window_ms"]
                    for r in rs
                    for d in r.get("dirty_wait", {}).values()
                    if d["last_window_ms"]
                ]
                exp = (
                    f"{k * statistics.median(wins) / 1000:.1f}"
                    if (mode == "full" and wins)
                    else "-"
                )
                md.append(
                    "| "
                    + " | ".join(
                        [
                            cell,
                            verb,
                            side,
                            mode,
                            str(len(rs)),
                            mr([r["verbs"].get(verb, {}).get("p50") for r in rs]),
                            mr([r["verbs"].get(verb, {}).get("p99") for r in rs]),
                            mr([r["verbs"].get(verb, {}).get(tkey) for r in rs])
                            + (" stmts/s" if tkey == "stmts_per_s" else " /s"),
                            mr([r["flush_timed"]["n"] for r in rs], 0),
                            mr([100 * r["flush_timed"]["busy_share"] for r in rs], 2),
                            f"{max(gaps):.1f}" if gaps else "-",
                            exp,
                            mr([(r["rss_kb"]["hwm_end"] or 0) / 1024 for r in rs]),
                            str(sum(r["work_check"]["errors"] for r in rs)),
                            str(all(r["work_check"]["green"] for r in rs)),
                        ]
                    )
                    + " |"
                )
    print("\n".join(md))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("run")
    a.add_argument("cell")
    a.add_argument("mode")
    a.add_argument("tag")
    a.add_argument("--dur", type=float, default=25)
    a.add_argument("--warm", type=float, default=5)
    a.add_argument("--pyspy", choices=["gil", "idle"], default=None)
    a.add_argument("--outdir", default=None)
    m = sub.add_parser("matrix")
    m.add_argument("cells")
    m.add_argument("--pairs", type=int, default=5)
    m.add_argument("--dur", type=float, default=25)
    m.add_argument("--warm", type=float, default=5)
    c = sub.add_parser("client")
    c.add_argument("spec")
    sub.add_parser("summary")
    sub.add_parser("data")
    cp = sub.add_parser("compare")
    cp.add_argument("before")
    args = ap.parse_args()
    if args.cmd == "client":
        client_main(json.loads(args.spec))
    elif args.cmd == "run":
        print(
            brief(
                run_one(
                    args.cell, args.mode, args.tag, args.dur, args.warm, args.pyspy, args.outdir
                )
            ),
            flush=True,
        )
    elif args.cmd == "matrix":
        print(
            f"# matrix {args.cells} pairs={args.pairs} start {now_tpe()} | {uptime()}", flush=True
        )
        for i in range(args.pairs):
            for cell in args.cells.split(","):
                order = ("off", "full") if i % 2 == 0 else ("full", "off")
                for mode in order:
                    print(brief(run_one(cell, mode, f"r{i + 1}", args.dur, args.warm)), flush=True)
        print(f"# matrix end {now_tpe()} | {uptime()}", flush=True)
    elif args.cmd == "summary":
        summary()
    elif args.cmd == "data":
        make_data()
    elif args.cmd == "compare":
        compare(args.before)


if __name__ == "__main__":
    main()
