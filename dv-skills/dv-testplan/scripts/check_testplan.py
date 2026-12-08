#!/usr/bin/env python3
"""Verification gate for dv-testplan (FU3 IP testplan format). Read-only: never writes the workbook.

Usage:
    python check_testplan.py testplan_UART.xlsx [--sheet UART] --summary dv/spec/spec_summary.md \
        --csr dv/spec/csr.json [--id-re '^VP-\\d{4}$'] [--require-seq] [--json out.json]
    (works on the rendered per-IP file or read-only on the master workbook with --sheet)

Errors:
  format   header row differs from the template (A..N: No. … Priority)
  VPLAN-01 a REQ ID or CSR (register/memory) not referenced by any active item; unknown REQ/CSR referenced
  VPLAN-04 race items (REQ-RACE-*) not tagged Corner=RACE_PRIORITY; an UNSPECIFIED race without 'SPEC GAP' in Note
  VPLAN-03 any item (active, N/A or obsolete) without Check (Scoreboard/SVA/RAL/Covergroup) or Scope (IP/SoC/Both)
  VPLAN-04 a mandatory corner category (RESET_DEFAULT, INVALID_ADDR, ILLEGAL_STROBE_BURST, B2B_SATURATION,
           ERROR_RECOVERY, RACE_PRIORITY) not tagged on any item (an item with Status WAIVE + Note "N/A: <reason>" counts)
  VPLAN-05 missing / duplicate / malformed VPlan_ID ("No."); WAIVE item without a Note reason
  VPLAN-06 item citing no REQ ID and not marked Spec=ASSUMED; ASSUMED item without an open-question reference
  values   Status not in PASS/FAIL/TODO/WIP/WAIVE; Priority not HIGH/LOW; [Ref] line missing or unknown key
  SEQ-01   (--require-seq) active item without a sequence in Test Command (seq_c=…), or test_c not <ip>_base_test
Obsolete items (Status WAIVE, Note "OBSOLETE: …") don't count toward coverage.
"""
import argparse
import json
import os
import re
import sys

from openpyxl import load_workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tp_common import (CHECKS, CORNERS, DEFAULT_ID_RE, HEADERS, PRIORITIES, REQ_RE, SCOPES, STATUSES,  # noqa: E402
                       find_header, is_obsolete, load_csrs, load_req_ids, norm, read_items, resolve_csr)

SKIP_SHEETS = {"INFO", "Summary", "Covearge", "Coverage", "TL Review", "Bug", "Reference", "IP_TEMPLATE"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xlsx")
    ap.add_argument("--sheet", help="IP sheet name (default: the only IP sheet in the file)")
    ap.add_argument("--summary", required=True)
    ap.add_argument("--csr", required=True)
    ap.add_argument("--id-re", default=DEFAULT_ID_RE)
    ap.add_argument("--require-seq", action="store_true", help="every active item must name a sequence")
    ap.add_argument("--json")
    a = ap.parse_args()

    errors, warnings = [], []
    reqs = load_req_ids(a.summary)
    csrs, block = load_csrs(a.csr)
    id_re = re.compile(a.id_re)
    try:
        wb = load_workbook(a.xlsx, read_only=False, data_only=False)
    except Exception as e:  # noqa: BLE001
        print(f"FATAL: cannot open {a.xlsx}: {e}")
        return 2
    sheet = a.sheet
    if not sheet:
        cands = [s for s in wb.sheetnames if s not in SKIP_SHEETS]
        if len(cands) != 1:
            print(f"FATAL: pass --sheet; candidate IP sheets: {cands}")
            return 2
        sheet = cands[0]
    if sheet not in wb.sheetnames:
        print(f"FATAL: no sheet {sheet!r}")
        return 2
    ws = wb[sheet]
    hr, cols = find_header(ws)
    if hr is None:
        print(f"FATAL: sheet {sheet!r} has no 'Main category' header row")
        return 2
    hdr = [norm(ws.cell(row=hr, column=c).value) for c in range(1, len(HEADERS) + 1)]
    if hdr != HEADERS:
        errors.append(f"format: header row {hr} is {hdr}, template expects {HEADERS}")
    if not any(isinstance(ws.cell(row=8, column=c).value, str) and str(ws.cell(row=8, column=c).value).startswith("=")
               for c in range(15, 31)):
        warnings.append("format: status summary formulas (row 8, O..AD) missing; the Summary sheet will not count this IP")
    _, _, items = read_items(ws)

    ip_lc = block.lower()
    seen = {}
    req_hit = {r: [] for r in reqs}
    csr_hit = {g: [] for g in csrs}
    corner_hit = {c: [] for c in CORNERS}
    gaps = {}
    active = 0
    stat = {}
    for it in items:
        rid = it["id"]
        where = f"row {it['row']} ({rid or 'no id'}: {it['sub_category'][:40]})"
        if not rid:
            errors.append(f"{where}: empty 'No.' (VPlan_ID)")
        elif not id_re.match(rid):
            errors.append(f"{where}: VPlan_ID {rid!r} does not match {a.id_re}")
        elif rid in seen:
            errors.append(f"{where}: duplicate VPlan_ID (also row {seen[rid]})")
        else:
            seen[rid] = it["row"]
        if it["status"] not in STATUSES:
            errors.append(f"{where}: Status {it['status']!r} not in {STATUSES}")
        if it["priority"] not in PRIORITIES:
            errors.append(f"{where}: Priority {it['priority']!r} not in {PRIORITIES}")
        stat[(it["priority"], it["status"])] = stat.get((it["priority"], it["status"]), 0) + 1
        if it["status"] == "WAIVE" and not it["note"]:
            errors.append(f"{where}: Status WAIVE needs a reason in Note ('OBSOLETE: …', 'N/A: …' or the waiver reason)")
        ref = it["ref"]
        if ref is None:
            errors.append(f"{where}: no '[Ref] …' line at the end of HW Feature Description")
            continue
        for k in ref.get("_unknown", []):
            errors.append(f"{where}: unknown [Ref] key {k!r}")
        if not ref.get("check"):
            errors.append(f"{where}: [Ref] Check is empty (VPLAN-03: {', '.join(CHECKS)})")
        for c in ref.get("check", []):
            if c not in CHECKS:
                hint = (" (a sequence SEQ_CHECK only supplements the checker; name the scoreboard/SVA/RAL check)"
                        if "seq" in c.lower() else "")
                errors.append(f"{where}: Check {c!r} not in {CHECKS}{hint}")
        scope = ref.get("scope", [])
        if len(scope) != 1 or scope[0] not in SCOPES:
            errors.append(f"{where}: [Ref] Scope must be one of {SCOPES}, got {scope or 'nothing'}")
        if is_obsolete(it):
            continue
        na = it["status"] == "WAIVE" and it["note"].upper().startswith("N/A")
        for c in ref.get("corner", []):
            if c not in CORNERS:
                errors.append(f"{where}: unknown Corner {c!r} (allowed: {', '.join(CORNERS)})")
            else:
                corner_hit[c].append(rid)
        if na:
            continue                       # N/A corner placeholder: counts for VPLAN-04 only
        active += 1
        spec = ref.get("spec", [])
        if "ASSUMED" in spec:
            if not re.search(r"open question|\bOQ\b|#\d+", it["note"] + " " + it["description"], re.I):
                errors.append(f"{where}: Spec=ASSUMED needs an open-question reference in Note (VPLAN-06)")
        elif not spec:
            if ref.get("csr"):
                warnings.append(f"{where}: no REQ ID; traced through CSR only")
            else:
                errors.append(f"{where}: cites no REQ ID or CSR; mark Spec=ASSUMED with an open question (VPLAN-06)")
        for s in spec:
            if s == "ASSUMED":
                continue
            info = reqs.get(s) or {}
            if info.get("race"):
                if "RACE_PRIORITY" not in ref.get("corner", []):
                    errors.append(f"{where}: covers race {s} but is not tagged Corner=RACE_PRIORITY (VPLAN-04)")
                if info.get("unspecified"):
                    gaps.setdefault(s, []).append(rid)
                    if "SPEC GAP" not in it["note"].upper():
                        errors.append(f"{where}: {s} has no spec-defined winner; Note must say 'SPEC GAP: … open "
                                      f"question {s}' and the checker must not assert a winner (VPLAN-04)")
            if not REQ_RE.match(s):
                errors.append(f"{where}: malformed spec ID {s!r}")
            elif s not in reqs:
                errors.append(f"{where}: references unknown spec ID {s} (stale? re-run build_testplan.py skeleton)")
            else:
                req_hit[s].append(rid)
        for tok in ref.get("csr", []):
            reg, fld, ok = resolve_csr(tok, csrs)
            if reg is None:
                errors.append(f"{where}: references unknown CSR {tok!r} (use the exact spec_name)")
            elif not ok:
                errors.append(f"{where}: {reg} has no field {fld!r}")
            else:
                csr_hit[reg].append(rid)
        if a.require_seq:
            if not it["seq"]:
                errors.append(f"{where}: no sequence in Test Command (expected …-seq_c=<seq> …, SEQ-01)")
            elif any("seq_c=" in ln and f"test_c={ip_lc}_base_test" not in ln for ln in it["test_command"].splitlines()):
                errors.append(f"{where}: Test Command must use test_c={ip_lc}_base_test (one base test, SEQ-01)")
        elif it["test_command"] and "seq_c=" in it["test_command"] and f"test_c={ip_lc}_base_test" not in it["test_command"]:
            warnings.append(f"{where}: Test Command uses a test other than {ip_lc}_base_test")

    unmapped_req = sorted(r for r, h in req_hit.items() if not h)
    unmapped_csr = [g for g, h in csr_hit.items() if not h]
    missing_corner = [c for c, h in corner_hit.items() if not h]
    for r in unmapped_req:
        errors.append(f"VPLAN-01: spec ID {r} is not referenced by any active item")
    for g in unmapped_csr:
        errors.append(f"VPLAN-01: CSR {g} is not referenced by any active item")
    for c in missing_corner:
        errors.append(f"VPLAN-04: no item tagged Corner={c} ({CORNERS[c]})")

    req_pct = 100.0 * (len(reqs) - len(unmapped_req)) / max(1, len(reqs))
    csr_pct = 100.0 * (len(csrs) - len(unmapped_csr)) / max(1, len(csrs))
    for w in warnings:
        print(f"WARN : {w}")
    for e in errors:
        print(f"ERROR: {e}")
    ok = not errors
    by_p = {p: {s: stat.get((p, s), 0) for s in STATUSES} for p in PRIORITIES}
    print(f"\nsheet {sheet!r}: {len(items)} items, {active} active | " +
          " | ".join(f"{p}: " + " ".join(f"{s}={n}" for s, n in v.items() if n) for p, v in by_p.items()))
    print(f"spec IDs mapped {len(reqs) - len(unmapped_req)}/{len(reqs)} ({req_pct:.1f}%) | "
          f"CSRs mapped {len(csrs) - len(unmapped_csr)}/{len(csrs)} ({csr_pct:.1f}%) | "
          f"corner categories {len(CORNERS) - len(missing_corner)}/{len(CORNERS)}")
    race_ids = sorted(r for r, v in reqs.items() if v.get("race"))
    unspec = sorted(r for r in race_ids if reqs[r].get("unspecified"))
    if unspec:
        print(f"\nSPEC GAPS ({len(unspec)}): race priority not defined by the spec. Tell the user; these items "
              f"cover the collision but cannot assert a winner until the designer answers:")
        for r in unspec:
            v = reqs[r]
            print(f"  {r}: {v['a']} vs {v['b']} on {v['shared']}  -> items {', '.join(gaps.get(r, [])) or 'NONE'}")
    print(f"GATE {'PASS' if ok else 'FAIL'}: {len(errors)} error(s), {len(warnings)} warning(s)")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"pass": ok, "errors": errors, "warnings": warnings, "req_pct": req_pct, "csr_pct": csr_pct,
                       "unmapped_req": unmapped_req, "unmapped_csr": unmapped_csr,
                       "missing_corner": missing_corner}, fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
