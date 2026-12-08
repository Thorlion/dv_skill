#!/usr/bin/env python3
"""Extract the facts needed to triage a failing simulation, and check reproduction.

Usage:
    python log_triage.py fail.log [--context 40] [--json triage.json]
    python log_triage.py fail.log --compare repro.log      # exit 0 only if the same failure reproduced

Reports: test name, seed, sim command line (if logged), first failure (UVM_ERROR/UVM_FATAL/SVA_FAIL/
tool error) with sim time, component, message ID, a normalised signature, an error histogram by ID,
and the log lines leading up to the first failure. Read-only: it never modifies anything.
"""
import argparse
import json
import re
import sys

UVM_MSG = re.compile(r"^\W*(UVM_(?:ERROR|FATAL|WARNING))\s+(?:(\S+)\((\d+)\)\s+)?@\s*([\d.]+)\s*(\w*)\s*:\s*(\S+)\s+\[([^\]]+)\]\s*(.*)$")
SVA_FAIL = re.compile(r"SVA_FAIL\s+(\w+)\s+(\S+)")
TOOL_ERR = re.compile(r"^\s*(?:\w+:\s*)?\*[EF],(\w+)|^\s*Error-\[([^\]]+)\]|^\s*\*\* (?:Error|Fatal)\b|^\s*%(?:Error|Fatal)\b")
TIME_IN_LINE = re.compile(r"(?:@|at|time)\s*:?\s*([\d.]+)\s*(fs|ps|ns|us|ms|s)?\b", re.I)
SEED_RES = [re.compile(p, re.I) for p in (
    r"(?:-svseed|-sv_seed|\+ntb_random_seed=|ntb_random_seed\s*=|SVSEED\s*(?:set from|=|:)?)\s*(\d+)",
    r"Random seed\s*(?:=|:|is|used)?\s*:?\s*(\d+)", r"\bseed\s*[=:]\s*(\d+)")]
TEST_RE = re.compile(r"UVM_TESTNAME=(\w+)|Running test (\w+)")
CMD_RE = re.compile(r"^\s*(?:Command|command line|xrun|irun|vcs|simv|\./simv|vsim|qrun)\b.*", re.I)


def normalise(msg):
    # VPlan IDs (VP-0012 in SEQ_CHECK, VP_0012 in SVA labels) stay intact so different items never merge.
    s = re.sub(r"0x[0-9a-fA-F]+|'h[0-9a-fA-F]+|(?<!VP-)(?<!VP_)\b\d+(?:\.\d+)?\b", "N", msg)
    return re.sub(r"\s+", " ", s).strip()[:200]


def triage(path, context):
    lines = open(path, errors="replace").read().splitlines()
    text = "\n".join(lines)
    out = {"log": path, "test": None, "seed": None, "command": None, "first_failure": None,
           "histogram": {}, "uvm_summary": {}, "context": []}
    m = TEST_RE.search(text)
    if m:
        out["test"] = m.group(1) or m.group(2)
    for rx in SEED_RES:
        sm = rx.search(text)
        if sm:
            out["seed"] = int(sm.group(1))
            break
    for ln in lines[:200]:
        if CMD_RE.match(ln) and ("+UVM_TESTNAME" in ln or "seed" in ln.lower()):
            out["command"] = ln.strip()
            break
    for k, v in re.findall(r"^\W*(UVM_(?:WARNING|ERROR|FATAL))\s*:\s*(\d+)\s*$", text, re.M):
        out["uvm_summary"][k] = int(v)

    first_idx = None
    for i, ln in enumerate(lines):
        m = UVM_MSG.match(ln)
        if m and m.group(1) != "UVM_WARNING":
            key = f"{m.group(1)} [{m.group(7)}]"
            out["histogram"][key] = out["histogram"].get(key, 0) + 1
            if first_idx is None:
                first_idx = i
                out["first_failure"] = {
                    "kind": m.group(1), "id": m.group(7), "component": m.group(6),
                    "time": f"{m.group(4)}{m.group(5) or ''}", "file": m.group(2), "line": m.group(3),
                    "message": m.group(8).strip(), "raw": ln.strip()}
            continue
        s = SVA_FAIL.search(ln)
        if s:
            key = f"SVA_FAIL [{s.group(1)}]"
            out["histogram"][key] = out["histogram"].get(key, 0) + 1
            if first_idx is None:
                first_idx = i
                t = TIME_IN_LINE.search(ln)
                out["first_failure"] = {"kind": "SVA_FAIL", "id": s.group(1), "component": s.group(2),
                                        "time": "".join(t.groups("")) if t else None,
                                        "message": ln.strip(), "raw": ln.strip()}
            continue
        e = TOOL_ERR.search(ln)
        if e:
            code = e.group(1) or e.group(2) or "TOOL"
            key = f"TOOL_ERROR [{code}]"
            out["histogram"][key] = out["histogram"].get(key, 0) + 1
            if first_idx is None:
                first_idx = i
                t = TIME_IN_LINE.search(ln)
                out["first_failure"] = {"kind": "TOOL_ERROR", "id": code, "component": None,
                                        "time": "".join(t.groups("")) if t else None,
                                        "message": ln.strip(), "raw": ln.strip()}
    if first_idx is not None:
        lo = max(0, first_idx - context)
        out["context"] = [f"{n + 1}: {lines[n]}" for n in range(lo, min(len(lines), first_idx + 5))]
        ff = out["first_failure"]
        out["signature"] = f"{ff['kind']}|{ff['id']}|{normalise(ff['message'])}"
    elif not out["uvm_summary"]:
        out["first_failure"] = {"kind": "NO_SUMMARY", "id": "CRASH?", "message": "no failure line and no UVM summary",
                                "raw": lines[-1] if lines else "<empty>"}
        out["signature"] = "NO_SUMMARY"
        out["context"] = [f"{n + 1}: {lines[n]}" for n in range(max(0, len(lines) - context), len(lines))]
    else:
        out["signature"] = None
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--compare", help="log of the re-run with the same seed")
    ap.add_argument("--context", type=int, default=40)
    ap.add_argument("--json")
    a = ap.parse_args()

    t = triage(a.log, a.context)
    ff = t["first_failure"]
    print(f"log      : {a.log}\ntest     : {t['test']}\nseed     : {t['seed']}\ncommand  : {t['command']}")
    print(f"summary  : {t['uvm_summary'] or 'n/a'}")
    if ff:
        print(f"FIRST    : {ff['kind']} [{ff['id']}] @ {ff.get('time')} in {ff.get('component')}\n"
              f"           {ff['message'][:300]}")
        print(f"signature: {t['signature']}")
    else:
        print("FIRST    : none (log looks clean)")
    if t["histogram"]:
        print("histogram:")
        for k, v in sorted(t["histogram"].items(), key=lambda kv: -kv[1]):
            print(f"  {v:5d}  {k}")
    if t["context"]:
        print("\ncontext before first failure:")
        print("\n".join(t["context"]))

    rc = 0
    if a.compare:
        r = triage(a.compare, a.context)
        same_sig = t.get("signature") and r.get("signature") == t.get("signature")
        same_time = (r["first_failure"] or {}).get("time") == (ff or {}).get("time")
        if same_sig:
            verdict = "REPRODUCED" + ("" if same_time else " (same failure, different sim time: check the seed/plusargs)")
        elif r.get("signature"):
            verdict = f"DIFFERENT FAILURE: {r['signature']}"
            rc = 1
        else:
            verdict = "NOT REPRODUCED (re-run is clean): check the seed, plusargs, build and RTL version"
            rc = 1
        t["repro"] = {"log": a.compare, "verdict": verdict, "repro_signature": r.get("signature")}
        print(f"\nREPRO    : {verdict}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(t, fh, indent=2)
    return rc


if __name__ == "__main__":
    sys.exit(main())
