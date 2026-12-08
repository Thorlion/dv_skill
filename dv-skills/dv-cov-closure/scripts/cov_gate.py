#!/usr/bin/env python3
"""Closure gate (COV-05): merged coverage went up, nothing regressed. Also writes the VPlan sync file (COV-06).

Usage:
    python cov_gate.py --base-cov base.csv --new-cov new.csv \
        --base-regress dv/regress/base.json --new-regress dv/regress/new.json \
        [--waivers dv/cov/waivers.yaml] [--testplan testplan_<IP>.xlsx [--sheet IP]] \
        [--sync-out dv/cov/vplan_sync_<date>.yaml] [--allow-equal] [--json dv/cov/gate_<date>.json]

Coverage CSVs: normalised format (cov_common.py; functional and code coverage). Regression JSONs: run_seeds.py
output. Only APPROVED waivers apply, and each must carry rtl_ref (file:line), a justification and a reviewer.

PASS requires all of:
  1. new weighted coverage  >  base  (>= with --allow-equal, e.g. for a pure exclusion review)
  2. no bin hit in base is unhit in new (coverage regression), unless approved-waived
  3. zero test regressions: every failing run in the new regression has the same (test, signature) as a
     failure already present in the base regression, no base sequence is missing, and each base sequence ran
     at least as many seeds as in the baseline
  4. every APPROVED waiver is complete (rtl_ref, justification, reviewer)
--sync-out lists, per VPlan_ID, the bins closed since base and the approved exclusions, for
`build_testplan.py cov-sync` (dv-testplan applies it to the plan; this skill never writes the testplan).
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cov_common import (CODE, FUNCTIONAL, is_approved, key, load_cov, load_testplan_cov, load_waivers,  # noqa: E402
                        score, tp_lookup, validate_waivers, waived_by)


def load_reg(path):
    with open(path) as fh:
        return json.load(fh).get("runs", [])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-cov", required=True)
    ap.add_argument("--new-cov", required=True)
    ap.add_argument("--base-regress", required=True)
    ap.add_argument("--new-regress", required=True)
    ap.add_argument("--waivers")
    ap.add_argument("--testplan")
    ap.add_argument("--sheet")
    ap.add_argument("--sync-out")
    ap.add_argument("--allow-equal", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()

    waivers = load_waivers(a.waivers)
    base, new = load_cov(a.base_cov), load_cov(a.new_cov)
    bp, bh, bt = score(base, waivers)
    np_, nh, nt = score(new, waivers)
    fails = [f"waiver: {p}" for p in validate_waivers(waivers)]

    if np_ < bp or (np_ == bp and not a.allow_equal):
        fails.append(f"coverage did not increase: base {bp:.3f}% → new {np_:.3f}%")
    if nt < bt * 0.98:
        fails.append(f"coverage model shrank ({bt:g} → {nt:g} weighted bins): bins removed without approved waivers? (COV-03)")

    new_by_key = {key(r): r for r in new}
    base_by_key = {key(r): r for r in base}
    lost, closed = [], []
    for r in base:
        if r["hits"] >= r["at_least"] and not waived_by(r, waivers):
            n = new_by_key.get(key(r))
            if n is None or n["hits"] < n["at_least"]:
                lost.append(".".join(key(r)))
    for r in new:
        b = base_by_key.get(key(r))
        if r["hits"] >= r["at_least"] and (b is None or b["hits"] < b["at_least"]):
            closed.append(r)
    if lost:
        fails.append(f"{len(lost)} bin(s) hit in base are unhit/missing in new: {', '.join(lost[:10])}"
                     + (" …" if len(lost) > 10 else ""))

    breg, nreg = load_reg(a.base_regress), load_reg(a.new_regress)
    base_known = {(r["test"], r.get("signature", "")) for r in breg if r["status"] != "PASS"}
    missing = sorted({r["test"] for r in breg} - {r["test"] for r in nreg})
    if missing:
        fails.append(f"tests/sequences in base regression missing from new: {', '.join(missing)}")
    bcount, ncount = {}, {}
    for r in breg:
        bcount[r["test"]] = bcount.get(r["test"], 0) + 1
    for r in nreg:
        ncount[r["test"]] = ncount.get(r["test"], 0) + 1
    fewer = [f"{t} ({ncount.get(t, 0)} < {n})" for t, n in sorted(bcount.items()) if t not in missing and ncount.get(t, 0) < n]
    if fewer:
        fails.append(f"fewer seeds than the baseline (COV-05: same regression): {', '.join(fewer)}")
    new_fail = [r for r in nreg if r["status"] != "PASS"]
    regress = [r for r in new_fail if (r["test"], r.get("signature", "")) not in base_known]
    known = [r for r in new_fail if (r["test"], r.get("signature", "")) in base_known]
    for r in regress[:10]:
        fails.append(f"REGRESSION {r['test']} seed={r['seed']} {r['status']}: {r.get('first_error', '')[:160]}")
    if len(regress) > 10:
        fails.append(f"... {len(regress) - 10} more regressions")

    sync = None
    if a.sync_out:
        tp = load_testplan_cov(a.testplan, a.sheet) if a.testplan else {}
        entries, untraced = {}, []
        for r in closed:
            t = tp_lookup(r, tp)
            if t:
                entries.setdefault(t[0], {"vplan_id": t[0], "closed": [], "exclusions": []})["closed"].append(".".join(key(r)))
            elif r["kind"] in FUNCTIONAL:
                untraced.append(".".join(key(r)))
        for w in waivers:
            if is_approved(w):
                vid = w.get("vplan_id")
                if vid:
                    entries.setdefault(vid, {"vplan_id": vid, "closed": [], "exclusions": []})["exclusions"].append(w.get("id", "?"))
                else:
                    fails.append(f"waiver {w.get('id', '?')}: APPROVED without vplan_id (COV-06 sync)")
        sync = {"date": dt.date.today().isoformat(), "entries": list(entries.values()),
                "untraced_closed_bins": untraced}
        import yaml
        os.makedirs(os.path.dirname(os.path.abspath(a.sync_out)) or ".", exist_ok=True)
        with open(a.sync_out, "w") as fh:
            yaml.safe_dump(sync, fh, sort_keys=False)

    ok = not fails
    fp_b, _, _ = score(base, waivers, FUNCTIONAL)
    fp_n, _, _ = score(new, waivers, FUNCTIONAL)
    cp_b, _, ct = score(base, waivers, CODE)
    cp_n, _, _ = score(new, waivers, CODE)
    print(f"coverage : base {bp:.3f}% ({bh:g}/{bt:g})  →  new {np_:.3f}% ({nh:g}/{nt:g})  Δ {np_ - bp:+.3f}%")
    print(f"           functional {fp_b:.2f}% → {fp_n:.2f}%" + (f" | code {cp_b:.2f}% → {cp_n:.2f}%" if ct else ""))
    print(f"closed   : {len(closed)} bin(s) newly hit")
    print(f"regress  : base {len(breg)} runs ({len(breg) - sum(r['status'] == 'PASS' for r in breg)} fail), "
          f"new {len(nreg)} runs ({len(new_fail)} fail: {len(regress)} new, {len(known)} pre-existing)")
    if sync is not None:
        print(f"sync     : {a.sync_out}: {len(sync['entries'])} VPlan item(s); "
              f"{len(sync['untraced_closed_bins'])} closed bin(s) not traced to the plan")
    for f in fails:
        print(f"FAIL : {f}")
    print(f"GATE {'PASS' if ok else 'FAIL'}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"pass": ok, "base_pct": bp, "new_pct": np_, "delta": np_ - bp, "lost_bins": lost,
                       "closed_bins": [".".join(key(r)) for r in closed],
                       "regressions": [{k: r.get(k) for k in ("test", "seed", "status", "first_error", "log")}
                                       for r in regress], "failures": fails}, fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
