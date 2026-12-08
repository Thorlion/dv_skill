#!/usr/bin/env python3
"""Pass/fail a compile or simulation log (Xcelium, VCS, Questa, Verilator, Riviera).

Usage:
    python check_uvm_log.py sim.log [--require REGEX ...] [--forbid REGEX ...]
                            [--min-count REGEX=N ...] [--compile-only] [--max-uvm-warnings N]
                            [--json out.json]

FAIL when any of:
  * compile/elab error lines (e.g. "*E,", "Error-[", "** Error", "%Error")
  * UVM_ERROR or UVM_FATAL count > 0 (from the UVM report summary, else from message lines)
  * any "SVA_FAIL" line (assertion failure printed by dv-sva-checker's macros)
  * no UVM report summary in a sim log (simulation crashed / never finished), unless --compile-only
  * a --require pattern never appears, a --forbid pattern appears, a --min-count is not reached

Examples:
  # VIP loopback gate
  check_uvm_log.py loopback.log --require "LOOPBACK PASSED" --min-count "LOOPBACK PASSED: (\\d+)=200"
  # env gate (compile, then the reset test)
  check_uvm_log.py comp.log --compile-only
  check_uvm_log.py hw_reset.log --require "uvm_reg_hw_reset_seq|HW_RESET" --require "TEST PASSED"
"""
import argparse
import json
import re
import sys

TOOL_ERR = [
    re.compile(r"^\s*(?:xmvlog|xmelab|xmsim|xrun|ncvlog|ncelab|ncsim|irun)?:?\s*\*[EF],\w+"),  # Xcelium/Incisive
    re.compile(r"^\s*Error-\[[^\]]+\]"),                                                      # VCS
    re.compile(r"^\s*\*\* (?:Error|Fatal)\b"),                                                # Questa
    re.compile(r"^\s*%(?:Error|Fatal)\b"),                                                    # Verilator
    re.compile(r"^\s*(?:ERROR|FATAL) VCP\d+|^\s*KERNEL: Error"),                               # Riviera
]
UVM_SUMMARY = re.compile(r"^\s*(UVM_(?:INFO|WARNING|ERROR|FATAL))\s*:\s*(\d+)\s*$")
UVM_MSG = re.compile(r"^\s*#?\s*(UVM_(?:WARNING|ERROR|FATAL))\s+(?:\S+\(\d+\)\s+)?@")


def analyse(lines, compile_only):
    res = {"tool_errors": [], "uvm_msgs": {"UVM_WARNING": [], "UVM_ERROR": [], "UVM_FATAL": []},
           "summary": {}}
    in_summary = False
    for ln, line in enumerate(lines, 1):
        if "UVM Report Summary" in line or "Report counts by severity" in line:
            in_summary = True
        m = UVM_SUMMARY.match(line.lstrip("# "))
        if m and in_summary:
            res["summary"][m.group(1)] = int(m.group(2))
            continue
        if any(rx.search(line) for rx in TOOL_ERR):
            res["tool_errors"].append((ln, line.rstrip()))
        m = UVM_MSG.match(line)
        if m:
            res["uvm_msgs"][m.group(1)].append((ln, line.rstrip()))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--require", action="append", default=[], help="regex that must appear")
    ap.add_argument("--forbid", action="append", default=[], help="regex that must not appear")
    ap.add_argument("--min-count", action="append", default=[],
                    help="REGEX=N : REGEX with one capture group whose integer must be >= N")
    ap.add_argument("--compile-only", action="store_true", help="log is a compile/elab log (no UVM summary)")
    ap.add_argument("--max-uvm-warnings", type=int, default=None)
    ap.add_argument("--json")
    a = ap.parse_args()

    try:
        with open(a.log, errors="replace") as fh:
            lines = fh.readlines()
    except OSError as e:
        print(f"FATAL: cannot read {a.log}: {e}")
        return 2
    text = "".join(lines)
    r = analyse(lines, a.compile_only)
    fails = []

    for ln, l in r["tool_errors"][:10]:
        fails.append(f"tool error @{ln}: {l}")
    if len(r["tool_errors"]) > 10:
        fails.append(f"... {len(r['tool_errors']) - 10} more tool errors")

    sva = [l.strip() for l in lines if "SVA_FAIL" in l]
    if sva:
        fails.append(f"{len(sva)} SVA assertion failure(s); first: {sva[0][:200]}")

    s = r["summary"]
    if not a.compile_only:
        if not s:
            fails.append("no UVM Report Summary found (crash, $finish before report, or log truncated)")
            n_err = len(r["uvm_msgs"]["UVM_ERROR"])
            n_fat = len(r["uvm_msgs"]["UVM_FATAL"])
        else:
            n_err, n_fat = s.get("UVM_ERROR", 0), s.get("UVM_FATAL", 0)
        if n_err or n_fat:
            fails.append(f"UVM_ERROR={n_err} UVM_FATAL={n_fat}")
            for sev in ("UVM_FATAL", "UVM_ERROR"):
                for ln, l in r["uvm_msgs"][sev][:5]:
                    fails.append(f"  first {sev} @{ln}: {l[:300]}")
        n_warn = s.get("UVM_WARNING", len(r["uvm_msgs"]["UVM_WARNING"]))
        if a.max_uvm_warnings is not None and n_warn > a.max_uvm_warnings:
            fails.append(f"UVM_WARNING={n_warn} > allowed {a.max_uvm_warnings}")

    for pat in a.require:
        if not re.search(pat, text, re.M):
            fails.append(f"required pattern not found: {pat}")
    for pat in a.forbid:
        m = re.search(pat, text, re.M)
        if m:
            fails.append(f"forbidden pattern found: {pat} -> {m.group(0)[:200]}")
    for spec in a.min_count:
        pat, _, n = spec.rpartition("=")
        vals = [int(x) for x in re.findall(pat, text, re.M) if str(x).isdigit()]
        if not vals or max(vals) < int(n):
            fails.append(f"min-count not met: {pat} >= {n} (found {vals[-3:] if vals else 'none'})")

    ok = not fails
    for f in fails:
        print(f"FAIL : {f}")
    print(f"{a.log}: summary={s or 'n/a'} tool_errors={len(r['tool_errors'])}")
    print(f"GATE {'PASS' if ok else 'FAIL'}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"pass": ok, "failures": fails, "summary": s,
                       "tool_errors": len(r["tool_errors"])}, fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
