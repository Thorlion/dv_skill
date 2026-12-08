#!/usr/bin/env python3
"""Gate: every cover property was hit (non-vacuously) and no assertion failed, across a set of sims.

Log mode (default, simulator-independent; needs the `SVA_COVER / `SVA_ASSERT macros):
    python check_sva_cover.py --sva "dv/sva/*_sva.sv" "dv/vip/*/*_if_sva.svh" --logs "dv/regress/logs/*.log" [--per-instance]

Report mode (tool coverage export, for raw covers or formal):
    python check_sva_cover.py --sva "dv/sva/*_sva.sv" --report-csv cover_report.csv
    CSV columns (header required): name,hits[,vacuous]   name may be a full path ending in the label

Fails when: a cover label from the sources has 0 hits · an SVA_FAIL line appears in any log ·
no logs/report matched. Writes an optional JSON with hit counts per label.
"""
import argparse
import csv
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sva_parse import scan  # noqa: E402

HIT_RE = re.compile(r"SVA_COVER_HIT\s+(\w+)\s+(\S+)")
FAIL_RE = re.compile(r"SVA_FAIL\s+(\w+)\s+(\S+)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sva", nargs="+", required=True)
    ap.add_argument("--logs", nargs="*", default=[])
    ap.add_argument("--report-csv")
    ap.add_argument("--per-instance", action="store_true",
                    help="list hits per bound instance (scope) as well; a label counts as hit if any instance hit it")
    ap.add_argument("--json")
    a = ap.parse_args()

    files = sorted({p for g in a.sva for p in glob.glob(g)})
    covers = {}
    for f in files:
        for it in scan(f)["items"]:
            if it["kind"] == "cover" and it["label"]:
                covers.setdefault(it["label"], f"{f}:{it['line']}")
    if not covers:
        print("FATAL: no labelled cover properties found in --sva files")
        return 2

    hits = {c: 0 for c in covers}
    scopes = {c: set() for c in covers}
    fails = {}
    logs = sorted({p for g in a.logs for p in glob.glob(g)})
    for lp in logs:
        with open(lp, errors="replace") as fh:
            for line in fh:
                m = HIT_RE.search(line)
                if m and m.group(1) in hits:
                    hits[m.group(1)] += 1
                    scopes[m.group(1)].add(m.group(2))
                m = FAIL_RE.search(line)
                if m:
                    fails.setdefault(m.group(1), []).append(f"{os.path.basename(lp)}: {line.strip()[:200]}")
    if a.report_csv:
        with open(a.report_csv, newline="") as fh:
            for row in csv.DictReader(fh):
                name = (row.get("name") or "").strip()
                label = re.split(r"[./:]", name)[-1]
                if label in hits:
                    h = int(float(row.get("hits") or 0)) - int(float(row.get("vacuous") or 0))
                    hits[label] += max(0, h)
    if not logs and not a.report_csv:
        print("FATAL: no logs matched and no --report-csv given")
        return 2

    unhit = sorted(c for c, n in hits.items() if n == 0)
    print(f"{len(covers)} cover properties, {len(covers) - len(unhit)} hit, {len(unhit)} unhit "
          f"(from {len(logs)} log(s){' + report' if a.report_csv else ''})")
    for c in unhit:
        print(f"UNVERIFIED: {c} never hit ({covers[c]}). Keep the cover; get stimulus or an approved exclusion")
    for lab, ls in sorted(fails.items()):
        print(f"FAIL  : assertion {lab} failed {len(ls)}x, first: {ls[0]}")
    if a.per_instance:
        for c in sorted(covers):
            print(f"  {c}: {hits[c]} run(s) hit; scopes: {', '.join(sorted(scopes[c])) or '-'}")
    ok = not unhit and not fails
    pct = 100.0 * (len(covers) - len(unhit)) / len(covers)
    print(f"GATE {'PASS' if ok else 'FAIL'}: cover {pct:.1f}%, {sum(len(v) for v in fails.values())} assertion failure(s)")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"pass": ok, "hits": hits, "unhit": unhit, "covers": covers,
                       "assert_failures": {k: len(v) for k, v in fails.items()}}, fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
