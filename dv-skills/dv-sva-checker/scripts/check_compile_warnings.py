#!/usr/bin/env python3
"""Strict warning gate (SVA-06): no compile/elaboration warning may point at assertion sources.

Usage:
    python check_compile_warnings.py comp.log --paths dv/sva dv/vip/apb_vip/ftel_apb_if_sva.svh [--json out.json]

A warning counts when its line (or, for VCS-style multi-line messages, the next 3 lines) mentions one of the
--paths or the basename of a file under them. Recognises Xcelium (*W,…), VCS (Warning-[…]), Questa
(** Warning:), Verilator (%Warning) and Riviera (WARNING …). Exit 1 if any counted warning is found.
"""
import argparse
import json
import os
import re
import sys

WARN_RE = re.compile(r"^\s*(?:\w+:\s*)?\*W,\w+|^\s*Warning-\[|^\s*\*\* Warning\b|^\s*%Warning|^\s*WARNING\b|^\s*Lint-\[")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--paths", nargs="+", required=True, help="assertion directories/files")
    ap.add_argument("--json")
    a = ap.parse_args()
    keys = set()
    for p in a.paths:
        keys.add(os.path.normpath(p))
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                keys.update(f for f in files if f.endswith((".sv", ".svh", ".v")))
        else:
            keys.add(os.path.basename(p))
    lines = open(a.log, errors="replace").read().splitlines()
    hits = []
    for i, ln in enumerate(lines):
        if WARN_RE.search(ln):
            ctx = " ".join(lines[i:i + 4])
            if any(k in ctx for k in keys):
                hits.append(f"{i + 1}: {ln.strip()[:220]}")
    for h in hits:
        print(f"WARN-IN-SVA: {h}")
    ok = not hits
    print(f"GATE {'PASS' if ok else 'FAIL'}: {len(hits)} warning(s) in assertion sources")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"pass": ok, "warnings": hits}, fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
