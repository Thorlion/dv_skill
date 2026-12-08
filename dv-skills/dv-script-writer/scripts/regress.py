#!/usr/bin/env python3
"""Regression runner: suites from a regression YAML, runstrings from sim_config.yaml.

Usage:
    python regress.py --config dv/scripts/sim_config.yaml --regress dv/scripts/regress/uart_regress.yaml \
        --suite nightly [--launcher local|lsf|print] [--jobs 8] [--base-seed 1] [--compile] [--cov] \
        [--merge-cov] [--rerun-failed dv/regress/nightly_<date>.json] [--out dv/regress/nightly_<date>.json]

Regression YAML (assets/regress_template.yaml):
    suites:
      smoke:   {seeds: 1, entries: [{seq: uart_smoke_seq}, {seq: uart_hw_reset_seq}]}
      nightly: {seeds: 20, coverage: true, include: [smoke],
                entries: [{seq: uart_fifo_boundary_seq, seeds: 5, args: "+NUM_TXN=200", timeout_s: 1800,
                           vplan: [VP-0012]}]}

Launchers:  local = run here with --jobs in parallel · lsf = wrap each run in `bsub -K` (blocking) using
            sim_config lsf.queue / lsf.opts · print = dry run: print every command, run nothing.
Output: JSON in the same format as dv-seq-builder's run_seeds.py ({"pass", "by_status", "runs": [...]}), so
dv-cov-closure's cov_gate.py and dv-debug can consume it, plus a markdown summary next to it.
Classification (worst wins): TOOL_ERROR > RANDOMIZE_FAIL > TIMEOUT > UVM_FATAL > SVA_FAIL > UVM_ERROR > NO_SUMMARY > PASS
(identical patterns to run_seeds.py; keep the two in sync).
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import time

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sw_common import ConfigError, load_config, run_cmd, urg_merge_cmd, vcs_compile_cmd  # noqa: E402

# ---- classification: same patterns as dv-seq-builder/scripts/run_seeds.py -------------------------------
RANDOMIZE = re.compile(
    r"randomiz\w*\(?\)?\s*(?:call\s+|method\s+call\s+)?fail|Error-\[CNST-\w+\]|vsim-7084|No solutions? (?:exist|found)"
    r"|SVRNDF|randomize method call failed|constraints? (?:are |is )?(?:inconsistent|conflict)"
    r"|Constraint solver (?:failed|failure)", re.I)
TIMEOUT = re.compile(r"\[PH_TIMEOUT\]|Explicit timeout of|\[WATCHDOG\]|\[\w*TIMEOUT\w*\]"
                     r"|reached (?:the )?(?:simulation )?time limit|Simulation time limit", re.I)
TOOL_ERR = re.compile(r"^\s*(?:\w+:\s*)?\*[EF],\w+|^\s*Error-\[(?!CNST)|^\s*\*\* (?:Error|Fatal)\b(?!.*vsim-7084)"
                      r"|^\s*%(?:Error|Fatal)\b", re.M)
SUMMARY = re.compile(r"^\W*(UVM_(?:WARNING|ERROR|FATAL))\s*:\s*(\d+)\s*$", re.M)
UVM_MSG = re.compile(r"^\W*(UVM_(?:ERROR|FATAL))\s+(?:\S+\(\d+\)\s+)?@\s*[\d.]+\s*\w*:\s*(\S+)\s+\[([^\]]+)\]\s*(.*)$", re.M)
SVA_FAIL_RE = re.compile(r"SVA_FAIL\s+\w+")
ORDER = ["PASS", "NO_SUMMARY", "UVM_ERROR", "SVA_FAIL", "UVM_FATAL", "TIMEOUT", "RANDOMIZE_FAIL", "TOOL_ERROR"]


def signature(msg):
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
            ls = text.rfind("\n", 0, m.start()) + 1
            le = text.find("\n", m.end())
            first = text[ls:le if le > 0 else None].strip()
    if not first and "NO_SUMMARY" in flags:
        tail = [ln for ln in text.strip().splitlines()[-3:] if ln.strip()]
        first = "no UVM report summary (crash/kill?) last: " + (tail[-1] if tail else "<empty log>")
    return {"status": status, "flags": sorted(flags, key=ORDER.index), "summary": summ,
            "first_error": first[:400], "signature": signature(first) if first else ""}


# ---- suites ------------------------------------------------------------------------------------------------
def expand(reg, suite, seen=None):
    seen = seen or set()
    if suite in seen:
        raise ConfigError(f"suite include loop at {suite!r}")
    seen.add(suite)
    s = (reg.get("suites") or {}).get(suite)
    if s is None:
        raise ConfigError(f"no suite {suite!r}; have {list((reg.get('suites') or {}).keys())}")
    out = []
    for inc in s.get("include", []) or []:
        out += expand(reg, inc, seen)
    for e in s.get("entries", []) or []:
        if "seq" not in e:
            raise ConfigError(f"suite {suite}: entry without 'seq': {e}")
        ent = dict(e)
        ent.setdefault("seeds", s.get("seeds", 1))
        ent.setdefault("timeout_s", s.get("timeout_s", 3600))
        ent.setdefault("args", "")
        out.append(ent)
    return out


def lsf_wrap(cfg, cmd, name, log):
    lsf = cfg.get("lsf") or {}
    q = lsf.get("queue", "normal")
    return f"bsub -K -q {q} -J {name} {lsf.get('opts', '')} -o {log}.lsf \"{cmd}\"".replace("  ", " ")


def run_one(cfg, job, launcher, cov):
    cmd, run_dir, log = run_cmd(cfg, job["seq"], job["seed"], cov=cov, fsdb=job.get("fsdb", False), extra=job["args"])
    root = cfg["_root"]
    if launcher == "lsf":
        cmd = lsf_wrap(cfg, cmd, f"{job['seq']}_{job['seed']}", log)
    res = {"test": job["seq"], "seed": job["seed"], "cmd": cmd, "log": os.path.join(root, log),
           "vplan": job.get("vplan", [])}
    if launcher == "print":
        res.update(status="NOT_RUN", flags=[], first_error="", signature="", duration_s=0)
        return res
    os.makedirs(os.path.join(root, run_dir), exist_ok=True)
    t0, killed = time.time(), False
    try:
        with open(os.path.join(root, log) + ".stdout", "w") as fh:
            subprocess.run(cmd, shell=True, cwd=root, timeout=job["timeout_s"], stdout=fh, stderr=subprocess.STDOUT)
    except subprocess.TimeoutExpired:
        killed = True
    path = os.path.join(root, log)
    if not os.path.exists(path) and os.path.exists(path + ".stdout"):
        path += ".stdout"                     # runner wrote nothing itself: classify captured stdout
    text = open(path, errors="replace").read() if os.path.exists(path) else ""
    c = classify(text, wall_timeout=killed)
    if killed:
        c["flags"] = sorted(set(c["flags"]) | {"TIMEOUT"}, key=ORDER.index)
        c["status"] = max(c["flags"], key=ORDER.index)
        c["first_error"] = f"killed after {job['timeout_s']}s wall clock; " + c["first_error"]
    res.update(c, duration_s=round(time.time() - t0, 1), log=path)
    return res


def report(runs, out, suite):
    by = {}
    for r in runs:
        by[r["status"]] = by.get(r["status"], 0) + 1
    ran = [r for r in runs if r["status"] != "NOT_RUN"]
    ok = bool(ran) and all(r["status"] == "PASS" for r in ran)
    lines = [f"# Regression {suite}: {'PASS' if ok else ('DRY RUN' if not ran else 'FAIL')}", "",
             f"{len(runs)} runs: " + ", ".join(f"{k}={v}" for k, v in sorted(by.items())), "",
             "| Sequence | Runs | Pass | Fail | VPlan |", "|---|---|---|---|---|"]
    for t in sorted({r["test"] for r in runs}):
        rs = [r for r in runs if r["test"] == t]
        p = sum(r["status"] == "PASS" for r in rs)
        f = sum(r["status"] not in ("PASS", "NOT_RUN") for r in rs)
        lines.append(f"| {t} | {len(rs)} | {p} | {f} | {', '.join(rs[0].get('vplan') or []) or '-'} |")
    groups = {}
    for r in ran:
        if r["status"] != "PASS":
            groups.setdefault((r["status"], r["signature"]), []).append(r)
    if groups:
        lines += ["", "## Failure signatures (repro: first seed listed)", ""]
        for (st, sig), rs in sorted(groups.items(), key=lambda kv: (-ORDER.index(kv[0][0]), -len(kv[1]))):
            seeds = ", ".join("%s:%s" % (r["test"], r["seed"]) for r in rs[:8])
            lines += [f"- **{st}** ×{len(rs)}: `{sig or rs[0]['first_error'][:120]}`",
                      f"  - seeds: {seeds}",
                      f"  - repro: `{rs[0]['cmd']}`"]
    md = "\n".join(lines) + "\n"
    print(md)
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with open(out, "w") as fh:
        json.dump({"pass": ok, "suite": suite, "by_status": by, "runs": runs}, fh, indent=1)
    with open(os.path.splitext(out)[0] + ".md", "w") as fh:
        fh.write(md)
    return ok or not ran


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--regress", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--launcher", choices=["local", "lsf", "print"], default="print")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--base-seed", type=int, help="reproducible seed generation")
    ap.add_argument("--compile", action="store_true", help="compile first (runner: vcs)")
    ap.add_argument("--cov", action="store_true", help="force coverage on (default: the suite's 'coverage' key)")
    ap.add_argument("--merge-cov", action="store_true", help="run the urg merge after the runs (runner: vcs)")
    ap.add_argument("--rerun-failed", help="previous regression JSON: rerun only its failing (seq, seed) pairs")
    ap.add_argument("--out", help="default: dv/regress/<suite>_<YYYYMMDD_HHMM>.json under project_root")
    a = ap.parse_args()
    try:
        cfg = load_config(a.config)
        with open(a.regress, encoding="utf-8") as fh:
            reg = yaml.safe_load(fh) or {}
        entries = expand(reg, a.suite)
    except (ConfigError, OSError) as e:
        sys.exit(f"config error: {e}")
    suite_cfg = reg["suites"][a.suite]
    cov = a.cov or bool(suite_cfg.get("coverage", False))

    rng = random.Random(a.base_seed)
    if a.rerun_failed:
        prev = json.load(open(a.rerun_failed))["runs"]
        by_seq = {e["seq"]: e for e in entries}
        jobs = [dict(by_seq.get(r["test"], {"seq": r["test"], "args": "", "timeout_s": 3600}), seed=r["seed"])
                for r in prev if r["status"] not in ("PASS", "NOT_RUN")]
        print(f"rerunning {len(jobs)} failing run(s) from {a.rerun_failed} with their original seeds")
    else:
        jobs = [dict(e, seed=rng.randrange(1, 2 ** 31 - 1)) for e in entries for _ in range(int(e["seeds"]))]
    small = sorted({e["seq"] for e in entries if int(e["seeds"]) < 3})
    if small and not a.rerun_failed:
        print(f"note: fewer than 3 seeds for {', '.join(small)} (SEQ-06 needs ≥ 3 for new/changed sequences)")

    if a.compile:
        if cfg["runner"] != "vcs":
            sys.exit("--compile needs runner: vcs (frun compiles itself)")
        ccmd, build = vcs_compile_cmd(cfg, cov=cov)
        print(f"compile: {ccmd}")
        if a.launcher != "print":
            os.makedirs(os.path.join(cfg["_root"], build), exist_ok=True)
            if subprocess.call(ccmd, shell=True, cwd=cfg["_root"]) != 0:
                sys.exit("compile failed; see the compile log")

    print(f"{len(jobs)} run(s), launcher={a.launcher}, jobs={a.jobs}, coverage={'on' if cov else 'off'}")
    runs = []
    with cf.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futs = [ex.submit(run_one, cfg, j, a.launcher, cov) for j in jobs]
        for f in cf.as_completed(futs):
            r = f.result()
            runs.append(r)
            print(f"  {r['status']:<14} {r['test']} seed={r['seed']}" + (f"   {r['cmd']}" if a.launcher == "print" else ""))
    runs.sort(key=lambda r: (r["test"], r["seed"]))
    out = a.out or os.path.join(cfg["_root"], "dv", "regress", f"{a.suite}_{dt.datetime.now():%Y%m%d_%H%M}.json")
    ok = report(runs, out, a.suite)

    if a.merge_cov and cov:
        if cfg["runner"] != "vcs":
            print("note: runner is frun; merge coverage with the project's flow")
        else:
            mcmd = urg_merge_cmd(cfg)
            print(f"merge: {mcmd}")
            if a.launcher != "print":
                subprocess.call(mcmd, shell=True, cwd=cfg["_root"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
