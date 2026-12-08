#!/usr/bin/env python3
"""Rank coverage holes (functional + code coverage) by testplan priority and closure cost (COV-01).

Usage:
    python rank_holes.py merged_cov.csv [--testplan testplan_<IP>.xlsx [--sheet IP]] [--waivers dv/cov/waivers.yaml]
                         [--top 50] [--out dv/cov/holes_<date>]

Input: normalised coverage CSV (see cov_common.py; ucis_to_csv.py converts UCIS XML exports).
100%-covered items are stripped. Only APPROVED waivers remove bins; DRAFT waivers are listed as
"awaiting approval" and their bins stay in the ranking (COV-02: never auto-apply exclusions).
Output: <out>.md (ranked table + per-item summary + draft waivers) and <out>.json.

Classes and suggested actions:
  ZERO_ITEM        whole coverpoint/cross/cover never hit → stimulus missing → hand off to dv-seq-builder
  EDGE_BIN         min/max/zero/full/boundary-looking bin → re-weight a c_dist_* block / targeted sequence
  CROSS_HOLE       cross bin missing while its coverpoints are hit → joint constraint (targeted sequence)
  TARGET           partially hit item → targeted sequence with tighter constraints
  CODE_HOLE        FSM arc/state, branch, condition, line or toggle not hit → find the stimulus that reaches it
                   (rtl_file:line) or, if architecturally unreachable, draft an exclusion with rtl_file:line
  EXCLUSION_CANDIDATE  bin named illegal/reserved/unused/unreachable → prove with spec + rtl_file:line, draft waiver
Score = priority weight (HIGH 3, LOW 1, untraced 2) × item weight × (1 + item completion).
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cov_common import (CODE, FUNCTIONAL, PRIO_W, is_approved, load_cov, load_testplan_cov,  # noqa: E402
                        load_waivers, score, tp_lookup, validate_waivers, waived_by)

EDGE_RE = re.compile(r"(^|_)(min|max|zero|full|empty|first|last|edge|boundary|limit|wrap|overflow|underflow|"
                     r"all_?ones|all_?zeros|hi|lo|top|bottom)($|_|\d)|\[\s*\$|\$\s*\]|^0$|^'1$", re.I)
EXCL_RE = re.compile(r"illegal|reserved|rsvd|unused|unreach|impossible|na$|n_a|ignore|invalid", re.I)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cov_csv")
    ap.add_argument("--testplan")
    ap.add_argument("--sheet")
    ap.add_argument("--waivers")
    ap.add_argument("--top", type=int, default=50)
    ap.add_argument("--out", default="dv/cov/holes")
    a = ap.parse_args()

    rows = load_cov(a.cov_csv)
    waivers = load_waivers(a.waivers)
    tp = load_testplan_cov(a.testplan, a.sheet)
    wv_problems = validate_waivers(waivers)

    items = {}
    for r in rows:
        items.setdefault((r["group"], r["item"]), []).append(r)

    holes, item_summary, untraced, drafts = [], [], set(), {}
    for (g, it), bins in items.items():
        live = [b for b in bins if not waived_by(b, waivers)]          # APPROVED waivers only
        if not live:
            continue
        for b in live:
            wid = waived_by(b, waivers, approved_only=False)
            if wid:
                drafts.setdefault(wid, []).append(f"{g}.{it}.{b['bin']}")
        nhit = sum(b["hits"] >= b["at_least"] for b in live)
        if nhit == len(live):
            continue                                                    # strip 100%-covered items
        kind = bins[0]["kind"]
        comp = nhit / len(live)
        tpr = tp_lookup(bins[0], tp) if tp else None
        if tp and tpr is None and kind in FUNCTIONAL:
            untraced.add(f"{g}.{it}")
        prio = tpr[1] if tpr else None
        pw = PRIO_W.get(prio, 2.0)
        item_summary.append({"group": g, "item": it, "kind": kind, "bins": len(live), "hit": nhit,
                             "pct": round(100 * comp, 1), "vplan_id": tpr[0] if tpr else None, "priority": prio})
        miss = [b for b in live if b["hits"] < b["at_least"]]
        base = {"group": g, "item": it, "kind": kind, "priority": prio or "-", "vplan_id": tpr[0] if tpr else None}
        if kind in CODE:
            for b in miss:
                holes.append(dict(base, cls="CODE_HOLE", bin=b["bin"], hits=b["hits"], rtl_ref=b["rtl_ref"],
                                  score=round(pw * b["weight"] * (1 + comp), 2),
                                  action=f"reach {b['rtl_ref'] or 'the RTL code'} with a targeted sequence; if "
                                         f"architecturally unreachable, draft an exclusion citing rtl_file:line"))
            continue
        if nhit == 0:
            holes.append(dict(base, cls="ZERO_ITEM", bin=f"* ({len(miss)} bins)", rtl_ref="",
                              score=round(pw * bins[0]["weight"] * 1.5, 2),
                              action="no stimulus reaches this item: new scenario/knob → hand-off to dv-seq-builder "
                                     "(or the covergroup is never sampled: hand-off to dv-uvm-env)"))
            continue
        for b in miss:
            if EXCL_RE.search(b["bin"]) or EXCL_RE.search(it):
                cls, act = "EXCLUSION_CANDIDATE", ("prove unreachability (spec clause + rtl_file:line), draft a waiver "
                                                   "(status DRAFT) for engineer approval; never add ignore_bins yourself")
            elif b["kind"] == "cross":
                cls, act = "CROSS_HOLE", "targeted sequence constraining the combination jointly (cfg_override / with {})"
            elif EDGE_RE.search(b["bin"]):
                cls, act = "EDGE_BIN", "re-weight the c_dist_* block for the extreme value, or a targeted sequence"
            else:
                cls, act = "TARGET", "targeted sequence: tighten the existing sequence's knobs toward this bin"
            holes.append(dict(base, cls=cls, bin=b["bin"], hits=b["hits"], rtl_ref=b["rtl_ref"],
                              score=round(pw * b["weight"] * (1 + comp), 2), action=act))

    holes.sort(key=lambda h: (-h["score"], h["cls"] == "EXCLUSION_CANDIDATE", h["group"], h["item"], h["bin"]))
    f_pct, _, _ = score(rows, waivers, FUNCTIONAL)
    c_pct, _, c_tot = score(rows, waivers, CODE)
    by_cls = {}
    for h in holes:
        by_cls[h["cls"]] = by_cls.get(h["cls"], 0) + 1

    md = [f"# Coverage holes: {os.path.basename(a.cov_csv)}", "",
          f"Functional coverage **{f_pct:.2f}%**" + (f", code coverage **{c_pct:.2f}%**" if c_tot else "") +
          " (approved waivers only). " + f"{len(holes)} hole entries: " +
          ", ".join(f"{k}={v}" for k, v in sorted(by_cls.items())), ""]
    for p in wv_problems:
        md.append(f"> ⚠ waiver problem: {p}")
    if untraced:
        md += [f"> {len(untraced)} functional coverage item(s) are not referenced by any testplan [Ref] Cov= key: "
               + ", ".join(sorted(untraced)[:15]) + (" …" if len(untraced) > 15 else ""), ""]
    md += ["| # | Score | Class | Prio | VPlan | Group | Item | Bin | RTL | Suggested action |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for i, h in enumerate(holes[:a.top], 1):
        md.append(f"| {i} | {h['score']} | {h['cls']} | {h['priority']} | {h['vplan_id'] or '-'} | {h['group']} | "
                  f"{h['item']} | {h['bin']} | {h['rtl_ref'] or '-'} | {h['action']} |")
    md += ["", "## Items below 100 %", "", "| Group | Item | Kind | Hit/Bins | % | Prio | VPlan |", "|---|---|---|---|---|---|---|"]
    for s in sorted(item_summary, key=lambda s: s["pct"]):
        md.append(f"| {s['group']} | {s['item']} | {s['kind']} | {s['hit']}/{s['bins']} | {s['pct']} | "
                  f"{s['priority'] or '-'} | {s['vplan_id'] or '-'} |")
    if drafts:
        md += ["", "## Draft waivers awaiting engineer approval (NOT applied)", ""]
        for wid, bins_ in drafts.items():
            md.append(f"- {wid}: {len(bins_)} bin(s), e.g. {', '.join(bins_[:4])}")
    text = "\n".join(md) + "\n"
    print(text)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    with open(a.out + ".md", "w") as fh:
        fh.write(text)
    with open(a.out + ".json", "w") as fh:
        json.dump({"functional_pct": f_pct, "code_pct": c_pct, "holes": holes, "items": item_summary,
                   "untraced_items": sorted(untraced), "draft_waivers": drafts,
                   "waiver_problems": wv_problems}, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
