#!/usr/bin/env python3
"""Static checks for assertion sources (runs before compile; part of the dv-sva-checker gate).

Usage:
    python lint_sva.py "dv/sva/*_sva.sv" "dv/vip/*/*_if_sva.svh" --bind "dv/sva/*_bind.sv" [--strict] [--json out.json]

Two kinds of file:
  IP checkers    (*_sva.sv, owned by dv-sva-checker)  labels must carry a VPlan_ID or Spec_Ref
  protocol files (*_if_sva.svh inside a VIP interface) labels a_/c_/m_ + a "SPEC: <doc> §x.y" comment
Errors:
  * file not guarded by `ifndef SYNTHESIS and `ifdef ASSERT_ON (SVA-06)
  * assert/assume/cover without a label, or duplicate labels in a module
  * `SVA_ASSERT / `SVA_ASSUME without the third (failing-values message) argument (SVA-05)
  * IP checker label not of the form a_|c_|m_ + VP_NNNN_ or REQ_<AREA>_NNN_ prefix (SVA-05)
  * no clock: neither `default clocking` nor an explicit @(...) in each property (SVA-02)
  * no reset: neither `default disable iff` nor `disable iff` in each property (SVA-02)
  * implication assertion (|-> / |=>) with no companion cover c_<suffix> (SVA-03)
    (opt out per line with  // sva_lint: no_companion  and a reason)
  * cover written with |-> or |=> (counts vacuous successes; write antecedent ##0 consequent)
  * IP checker module not bound in any --bind file
Warnings:
  * raw `cover property` (not `SVA_COVER) is invisible to check_sva_cover.py's log mode
  * protocol property without a SPEC:/REQ-/VP- reference in the 6 lines above
  * disable iff written as a hard-coded `!rst_n` / `rst_n` literal (use a polarity parameter, SVA-02)
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sva_parse import binds, scan  # noqa: E402

PREFIX = {"assert": "a_", "assume": "m_", "cover": "c_"}
REF_LABEL = re.compile(r"^[acm]_(VP_\d{4}|REQ_[A-Z0-9]+_\d{3})_\w+$")
REF_TEXT = re.compile(r"\b(REQ-[A-Z0-9]+-\d{3}|VP-\d{4})\b|SPEC:")


def module_spans(info):
    mods = sorted(info["modules"], key=lambda m: m[2])
    out = {}
    for it in info["items"]:
        owner = None
        for kind, name, ln in mods:
            if ln <= it["line"]:
                owner = name
        out[id(it)] = owner
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sva", nargs="+", help="assertion source files (globs ok)")
    ap.add_argument("--bind", nargs="*", default=[], help="bind files (globs ok)")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()

    files = sorted({p for g in a.sva for p in glob.glob(g)})
    bfiles = sorted({p for g in a.bind for p in glob.glob(g)})
    if not files:
        print("FATAL: no SVA files found")
        return 2
    errors, warnings = [], []
    bound = set()
    for bf in bfiles:
        raw = open(bf, encoding="utf-8", errors="replace").read()
        if "`ifndef SYNTHESIS" not in raw or "`ifdef ASSERT_ON" not in raw:
            errors.append(f"{bf}: bind file not guarded by `ifndef SYNTHESIS / `ifdef ASSERT_ON (SVA-06)")
        for _target, mod in binds(bf):
            bound.add(mod)

    n_a = n_c = 0
    for f in files:
        info = scan(f)
        protocol = f.endswith("_if_sva.svh")
        raw = info["raw"]
        if "`ifndef SYNTHESIS" not in raw or "`ifdef ASSERT_ON" not in raw:
            errors.append(f"{f}: not guarded by `ifndef SYNTHESIS / `ifdef ASSERT_ON (SVA-06)")
        owners = module_spans(info)
        text = info["text"]
        default_dis = "default disable iff" in text
        default_clk = re.search(r"\bdefault\s+clocking\b", text) is not None
        for m in re.finditer(r"disable\s+iff\s*\(\s*(!?\s*rst_n)\s*\)", text):
            warnings.append(f"{f}: disable iff ({m.group(1)}) hard-codes reset polarity; derive it from a parameter")
        per_mod = {}
        for it in info["items"]:
            per_mod.setdefault(owners[id(it)], []).append(it)

        for mod, items in per_mod.items():
            labels = {}
            covers = {it["label"] for it in items if it["kind"] == "cover"}
            for it in items:
                where = f"{f}:{it['line']}" + (f" ({mod})" if mod else "")
                lab = it["label"]
                if it["kind"] == "cover":
                    n_c += 1
                else:
                    n_a += 1
                if it["macro"] and it["kind"] in ("assert", "assume") and it.get("nargs", 3) < 3:
                    errors.append(f"{where}: `SVA_{it['kind'].upper()}({lab}, …) needs a 3rd argument: a $sformatf "
                                  f"message with the failing $sampled() values (SVA-05)")
                if not lab:
                    errors.append(f"{where}: unlabeled {it['kind']} property")
                else:
                    if lab in labels:
                        errors.append(f"{where}: duplicate label {lab} (also line {labels[lab]})")
                    labels[lab] = it["line"]
                    if not lab.startswith(PREFIX[it["kind"]]):
                        errors.append(f"{where}: {it['kind']} label {lab} must start with {PREFIX[it['kind']]}")
                    elif not protocol and not REF_LABEL.match(lab):
                        errors.append(f"{where}: label {lab} must carry the VPlan_ID or Spec_Ref, e.g. "
                                      f"{PREFIX[it['kind']]}VP_0004_<rule> or {PREFIX[it['kind']]}REQ_CTRL_001_<rule> (SVA-05)")
                prop = it["prop"]
                if not default_dis and "disable iff" not in prop:
                    errors.append(f"{where}: {lab or it['kind']} has no reset disable (add `default disable iff`)")
                if not default_clk and "@(" not in prop.replace(" ", ""):
                    errors.append(f"{where}: {lab or it['kind']} has no clock (add `default clocking`)")
                has_impl = "|->" in prop or "|=>" in prop
                if it["kind"] == "cover":
                    if has_impl:
                        errors.append(f"{where}: cover {lab} uses an implication; vacuous passes may count. "
                                      f"Write the antecedent ##0 consequent sequence instead")
                    if not it["macro"]:
                        warnings.append(f"{where}: raw cover {lab}; use `SVA_COVER so check_sva_cover.py sees hits")
                elif it["kind"] == "assert" and has_impl and lab:
                    suffix = lab[2:] if lab.startswith("a_") else lab
                    if f"c_{suffix}" not in covers and "sva_lint: no_companion" not in it["src_line"]:
                        errors.append(f"{where}: implication assertion {lab} has no companion cover c_{suffix}")
                if protocol and not REF_TEXT.search(it["context"]):
                    warnings.append(f"{where}: {lab or it['kind']} has no SPEC:/REQ-/VP- reference in the 6 lines above")
        for kind, name, ln in info["modules"]:
            if not protocol and name in per_mod and bfiles and name not in bound:
                errors.append(f"{f}:{ln}: {kind} {name} is not bound in any of {', '.join(bfiles)}")
    if not bfiles:
        warnings.append("no --bind files given; bind coverage not checked")

    for w in warnings:
        print(f"WARN : {w}")
    for e in errors:
        print(f"ERROR: {e}")
    ok = not errors and not (a.strict and warnings)
    print(f"\n{len(files)} file(s): {n_a} assert/assume, {n_c} cover")
    print(f"GATE {'PASS' if ok else 'FAIL'}: {len(errors)} error(s), {len(warnings)} warning(s)")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"pass": ok, "errors": errors, "warnings": warnings}, fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
