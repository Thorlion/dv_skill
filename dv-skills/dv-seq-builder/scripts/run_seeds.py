#!/usr/bin/env python3
"""Multi-seed regression runner + classifier (gate for dv-seq-builder; input to dv-cov-closure).

Run mode:
    python run_seeds.py --tests uart_tx_rand_test,uart_cfg_sweep_test --seeds 20 \
        --cmd "make -C dv sim TEST={test} SEED={seed} LOG={log}" \
        [--jobs 8] [--wall-timeout-s 1800] [--base-seed 1] [--log-dir dv/regress/logs] \
        [--out dv/regress/seq_gate.json]

Classify-only mode (sims already run elsewhere, e.g. on LSF):
    python run_seeds.py --logs "dv/regress/logs/*.log" --out dv/regress/seq_gate.json

{test} (alias {seq}) {seed} {log} are substituted into --cmd. With one base test, --tests lists the root
SEQUENCES, e.g. --cmd "frun test-test_c=uart_base_test-seq_c={seq} --ip uart --seed {seed}".
If {log} is absent, stdout+stderr go to the log.
In classify-only mode test/seed come from the log ("+UVM_TESTNAME=", "seed") or the file name
"<test>_<seed>.log".

Each run gets a status (worst wins):
  TOOL_ERROR > RANDOMIZE_FAIL > TIMEOUT > UVM_FATAL > SVA_FAIL > UVM_ERROR > NO_SUMMARY > PASS
RANDOMIZE_FAIL and TIMEOUT are also detected when the test otherwise "passed" (e.g. a solver
warning). The gate passes only if every run is PASS. Exit 0 = gate pass, 1 = failures.
"""
import argparse
import concurrent.futures as cf
import glob
import json
import os
import random
import re
import shlex
import subprocess
import sys
import time

RANDOMIZE = re.compile(
    r"randomiz\w*\(?\)?\s*(?:call\s+|method\s+call\s+)?fail"      # "randomize() failed", "randomization failed"
    r"|Error-\[CNST-\w+\]"                                         # VCS constraint errors
    r"|vsim-7084|No solutions? (?:exist|found)"                    # Questa solver
    r"|SVRNDF|randomize method call failed"                       # Xcelium
    r"|constraints? (?:are |is )?(?:inconsistent|conflict)"
    r"|Constraint solver (?:failed|failure)", re.I)
TIMEOUT = re.compile(
    r"\[PH_TIMEOUT\]|Explicit timeout of|\[WATCHDOG\]|\[\w*TIMEOUT\w*\]"
    r"|reached (?:the )?(?:simulation )?time limit|Simulation time limit", re.I)
TOOL_ERR = re.compile(r"^\s*(?:\w+:\s*)?\*[EF],\w+|^\s*Error-\[(?!CNST)|^\s*\*\* (?:Error|Fatal)\b(?!.*vsim-7084)"
                      r"|^\s*%(?:Error|Fatal)\b", re.M)
SUMMARY = re.compile(r"^\W*(UVM_(?:WARNING|ERROR|FATAL))\s*:\s*(\d+)\s*$", re.M)
UVM_MSG = re.compile(r"^\W*(UVM_(?:ERROR|FATAL))\s+(?:\S+\(\d+\)\s+)?@\s*[\d.]+\s*\w*:\s*(\S+)\s+\[([^\]]+)\]\s*(.*)$", re.M)
SEED_RES = [re.compile(p, re.I) for p in (
    r"(?:svseed|sv_seed|ntb_random_seed|random_seed|SVSEED)\D{0,4}(\d+)",
    r"Random seed\s*(?:=|:|is)?\s*(\d+)", r"\bseed\s*[=:]\s*(\d+)")]
TEST_RES = [re.compile(p) for p in (r"\+SEQ=(\w+)", r"seq_c=(\w+)", r"UVM_TESTNAME=(\w+)", r"Running test (\w+)")]
SVA_FAIL_RE = re.compile(r"SVA_FAIL\s+\w+")
ORDER = ["PASS", "NO_SUMMARY", "UVM_ERROR", "SVA_FAIL", "UVM_FATAL", "TIMEOUT", "RANDOMIZE_FAIL", "TOOL_ERROR"]


def signature(msg):
    """Normalise an error message so the same bug on different seeds groups together."""
    # VPlan IDs (VP-0012, and VP_0012 in SVA labels) stay intact so different items never merge.
    s = re.sub(r"0x[0-9a-fA-F]+|(?<!VP-)(?<!VP_)\b\d+\b", "N", msg)
    s = re.sub(r"@\s*N\s*\w*", "@T", s)
    return re.sub(r"\s+", " ", s).strip()[:160]


def classify(text, wall_timeout=False):
    flags = set()
    if TOOL_ERR.search(text):
        flags.add("TOOL_ERROR")
    if RANDOMIZE.search(text):
        flags.add("RANDOMIZE_FAIL")
    if TIMEOUT.search(text) or wall_timeout:
        flags.add("TIMEOUT")
    sva = SVA_FAIL_RE.search(text)
    if sva:
        flags.add("SVA_FAIL")
    summ = {k: int(v) for k, v in SUMMARY.findall(text)}
    msgs = UVM_MSG.findall(text)
    if summ:
        if summ.get("UVM_FATAL", 0):
            flags.add("UVM_FATAL")
        if summ.get("UVM_ERROR", 0):
            flags.add("UVM_ERROR")
    else:
        flags.add("NO_SUMMARY")
        if any(m[0] == "UVM_FATAL" for m in msgs):
            flags.add("UVM_FATAL")
        if any(m[0] == "UVM_ERROR" for m in msgs):
            flags.add("UVM_ERROR")
    status = max(flags, key=ORDER.index) if flags else "PASS"
    first = ""
    if msgs:
        sev, comp, mid, body = msgs[0]
        first = f"{sev} [{mid}] {comp}: {body.strip()}"
    else:
        m = TOOL_ERR.search(text) or RANDOMIZE.search(text) or TIMEOUT.search(text) or sva
        if m:
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.end())
            first = text[line_start:line_end if line_end > 0 else None].strip()
    if not first and "NO_SUMMARY" in flags:
        tail = [ln for ln in text.strip().splitlines()[-3:] if ln.strip()]
        first = "no UVM report summary (crash/kill?) last: " + (tail[-1] if tail else "<empty log>")
    return {"status": status, "flags": sorted(flags, key=ORDER.index), "summary": summ,
            "first_error": first[:400], "signature": signature(first) if first else ""}


def run_one(test, seed, cmd_t, log_dir, wall, cwd):
    log = os.path.abspath(os.path.join(log_dir, f"{test}_{seed}.log"))
    cmd = cmd_t.format(test=test, seq=test, seed=seed, log=shlex.quote(log))
    t0 = time.time()
    killed = False
    try:
        if "{log}" in cmd_t:
            subprocess.run(cmd, shell=True, cwd=cwd, timeout=wall,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            with open(log, "w") as fh:
                subprocess.run(cmd, shell=True, cwd=cwd, timeout=wall, stdout=fh, stderr=subprocess.STDOUT)
    except subprocess.TimeoutExpired:
        killed = True
    dur = time.time() - t0
    text = open(log, errors="replace").read() if os.path.exists(log) else ""
    res = classify(text, wall_timeout=killed)
    if not text:
        res.update(status="NO_SUMMARY", flags=["NO_SUMMARY"], first_error="log missing or empty")
    if killed:
        res["flags"] = sorted(set(res["flags"]) | {"TIMEOUT"}, key=ORDER.index)
        res["status"] = max(res["flags"], key=ORDER.index)
        res["first_error"] = f"killed after {wall}s wall clock; " + res["first_error"]
    res.update(test=test, seed=seed, log=log, duration_s=round(dur, 1), cmd=cmd)
    return res


def from_log(path):
    text = open(path, errors="replace").read()
    res = classify(text)
    test = None
    for rx in TEST_RES:          # the sequence name wins over the (single) base test name
        m = rx.search(text)
        if m:
            test = m.group(1)
            break
    seed = None
    for rx in SEED_RES:
        sm = rx.search(text)
        if sm:
            seed = int(sm.group(1))
            break
    base = os.path.splitext(os.path.basename(path))[0]
    fm = re.match(r"(.+)_(\d+)$", base)
    if fm:
        test = test or fm.group(1)
        seed = seed if seed is not None else int(fm.group(2))
    res.update(test=test or base, seed=seed, log=os.path.abspath(path), duration_s=None)
    return res


def report(runs, out):
    by_status = {}
    for r in runs:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    groups = {}
    for r in runs:
        if r["status"] != "PASS":
            groups.setdefault((r["status"], r["signature"]), []).append(r)
    ok = all(r["status"] == "PASS" for r in runs) and bool(runs)
    tests = sorted({r["test"] for r in runs})
    lines = [f"# Seed regression: {'PASS' if ok else 'FAIL'}", "",
             f"{len(runs)} runs, {len(tests)} tests: " + ", ".join(f"{k}={v}" for k, v in sorted(by_status.items())), "",
             "| Test | Runs | Pass | Fail |", "|---|---|---|---|"]
    for t in tests:
        rs = [r for r in runs if r["test"] == t]
        p = sum(r["status"] == "PASS" for r in rs)
        lines.append(f"| {t} | {len(rs)} | {p} | {len(rs) - p} |")
    if groups:
        lines += ["", "## Failure signatures (repro: first seed listed)", ""]
        for (st, sig), rs in sorted(groups.items(), key=lambda kv: (-ORDER.index(kv[0][0]), -len(kv[1]))):
            seeds = ", ".join(f"{r['test']}:{r['seed']}" for r in rs[:8])
            lines += [f"- **{st}** ×{len(rs)}: `{sig or rs[0]['first_error'][:120]}`", f"  - seeds: {seeds}",
                      f"  - log: {rs[0]['log']}"]
    md = "\n".join(lines) + "\n"
    print(md)
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w") as fh:
            json.dump({"pass": ok, "by_status": by_status, "runs": runs}, fh, indent=1)
        with open(os.path.splitext(out)[0] + ".md", "w") as fh:
            fh.write(md)
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tests", help="comma-separated names substituted as {test}/{seq} (root sequences with one base test)")
    ap.add_argument("--testlist", help="file with one test per line ('#' comments)")
    ap.add_argument("--seeds", type=int, default=10, help="random seeds per test")
    ap.add_argument("--seed-list", help="explicit comma-separated seeds (overrides --seeds)")
    ap.add_argument("--base-seed", type=int, help="make the generated seeds reproducible")
    ap.add_argument("--cmd", help="command template with {test} {seed} [{log}]")
    ap.add_argument("--cwd", default=None)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--wall-timeout-s", type=int, default=3600)
    ap.add_argument("--log-dir", default="dv/regress/logs")
    ap.add_argument("--logs", help="classify-only: glob of existing logs")
    ap.add_argument("--out", default="dv/regress/seq_gate.json")
    a = ap.parse_args()

    if a.logs:
        paths = sorted(glob.glob(a.logs))
        if not paths:
            sys.exit(f"no logs match {a.logs}")
        runs = [from_log(p) for p in paths]
    else:
        tests = [t for t in (a.tests or "").split(",") if t.strip()]
        if a.testlist:
            tests += [ln.split("#")[0].strip() for ln in open(a.testlist) if ln.split("#")[0].strip()]
        if not tests or not a.cmd:
            ap.error("run mode needs --tests/--testlist and --cmd (or use --logs)")
        if a.seeds < 3 and not a.seed_list:
            print("warn: SEQ-06 requires at least 3 distinct seeds per sequence")
        rng = random.Random(a.base_seed)
        seeds = [int(s) for s in a.seed_list.split(",")] if a.seed_list else \
            [rng.randrange(1, 2 ** 31 - 1) for _ in range(a.seeds)]
        os.makedirs(a.log_dir, exist_ok=True)
        jobs = [(t, s) for t in tests for s in seeds]
        print(f"running {len(jobs)} sims ({len(tests)} tests × {len(seeds)} seeds), {a.jobs} parallel")
        runs = []
        with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
            futs = [ex.submit(run_one, t, s, a.cmd, a.log_dir, a.wall_timeout_s, a.cwd) for t, s in jobs]
            for f in cf.as_completed(futs):
                r = f.result()
                runs.append(r)
                print(f"  {r['status']:<14} {r['test']} seed={r['seed']} ({r['duration_s']}s)")
        runs.sort(key=lambda r: (r["test"], str(r["seed"])))
    return 0 if report(runs, a.out) else 1


if __name__ == "__main__":
    sys.exit(main())
