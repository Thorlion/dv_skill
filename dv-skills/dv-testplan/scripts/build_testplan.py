#!/usr/bin/env python3
"""Build the IP testplan sheet (FU3 format) from a structured YAML source (VPLAN-02).

The YAML file (dv/plan/<ip>_testplan.yaml) is the source of truth for plan content. The xlsx is rendered
from it with the exact layout of assets/ip_testplan_template.xlsx (a blank copy of the project UART
template sheet). Never hand-edit the YAML's structure in Excel; runtime fields (Status, Note, Owner,
Total, Covered) edited in Excel are pulled back with `import --merge`.

Subcommands
  skeleton  --summary S --csr C --yaml Y [--ip NAME]      create/update Y from spec_summary.md + csr.json
            adds items for unmapped REQ IDs / CSRs and missing mandatory corner categories,
            marks items whose references all disappeared as OBSOLETE (never deletes, never renumbers)
  import    --xlsx X --sheet NAME --yaml Y [--merge]       read an existing sheet into YAML
            (without --merge: full import, assigns VPlan_IDs to rows with an empty "No.")
            (with --merge: only Status/Note/Owner/Total/Covered of existing IDs are updated in Y)
  render    --yaml Y --out testplan_<ip>.xlsx              write a standalone workbook: INFO + <IP> sheet
  cov-sync  --yaml Y --sync dv/cov/vplan_sync_<date>.yaml  append closed holes / approved exclusions to Notes

The master project workbook is NEVER written: openpyxl drops its charts and images on save. Copy the
rendered <IP> sheet into the master in Excel (right-click tab > Move or Copy).
"""
import argparse
import copy
import datetime as dt
import os
import re
import sys

import yaml
from openpyxl import load_workbook
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tp_common import (COL, CORNERS, FIRST_ITEM_ROW, FORMULA_LAST_ROW, HEADERS, NBSP, OBSOLETE_PREFIX,  # noqa: E402
                       PRIORITIES, STATUSES, format_ref, is_obsolete, load_csrs, load_req_ids, read_items,
                       resolve_csr, to_bullets, to_steps)

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "ip_testplan_template.xlsx")
TEMPLATE_SHEET = "IP_TEMPLATE"
ITEM_STYLE_ROW, SEP_STYLE_ROW = 10, 13          # style prototypes in the template sheet
DEFAULT_CMD = "frun test-test_c={ip_lc}_base_test-seq_c={seq} --ip {ip_lc} --fsdb"
ID_PREFIX = "VP-"
TODAY = dt.date.today().isoformat()


# ----------------------------------------------------------------------------- YAML io
class _Dumper(yaml.SafeDumper):
    pass


def _str_rep(d, s):
    style = "|" if "\n" in s else None
    return d.represent_scalar("tag:yaml.org,2002:str", s, style=style)


_Dumper.add_representer(str, _str_rep)


def load_yaml(path):
    with open(path, encoding="utf-8") as fh:
        d = yaml.safe_load(fh) or {}
    d.setdefault("items", [])
    return d


def save_yaml(d, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# IP testplan source (dv-testplan). Render with build_testplan.py render. VPlan_IDs are permanent.\n")
        yaml.dump(d, fh, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=110)


def new_item(iid, **kw):
    item = {"id": iid, "main_category": "", "sub_category": "", "description": "",
            "ref": {"spec": [], "csr": [], "check": [], "scope": "", "cov": [], "corner": []},
            "cover_bins": [], "check_criteria": [], "test_flow": [], "seq": "",
            "status": "TODO", "note": "", "owner": "", "total": None, "covered": None, "priority": "HIGH"}
    for k, v in kw.items():
        if k == "ref":
            item["ref"].update(v)
        else:
            item[k] = v
    return item


def next_id(items):
    n = 0
    for it in items:
        m = re.match(re.escape(ID_PREFIX) + r"(\d+)$", str(it.get("id", "")))
        if m:
            n = max(n, int(m.group(1)))
    return n + 1


def as_list(v):
    if v is None or v == "":
        return []
    return v if isinstance(v, list) else [v]


# ----------------------------------------------------------------------------- skeleton
def cmd_skeleton(a):
    reqs = load_req_ids(a.summary)
    csrs, block = load_csrs(a.csr)
    d = load_yaml(a.yaml) if os.path.exists(a.yaml) else {
        "ip": a.ip or block.upper(), "ip_lc": (a.ip or block).lower(), "default_owner": "",
        "test_command": DEFAULT_CMD, "items": []}
    items = d["items"]
    n = next_id(items)
    added, obsoleted = [], []

    covered_req, covered_csr, corners = set(), set(), set()
    for it in items:
        if it.get("obsolete"):
            continue
        ref = it.get("ref") or {}
        spec = [s for s in as_list(ref.get("spec")) if s != "ASSUMED"]
        csr = as_list(ref.get("csr"))
        live_s = [s for s in spec if s in reqs]
        live_c = [c for c in csr if resolve_csr(c, csrs)[0]]
        if (spec or csr) and not live_s and not live_c and "ASSUMED" not in as_list(ref.get("spec")):
            gone = ", ".join(spec + csr)
            it["obsolete"] = f"{gone} no longer in spec_summary.md/csr.json ({TODAY}); confirm and add the spec revision"
            it["status"] = "WAIVE"
            obsoleted.append(it["id"])
            continue
        covered_req.update(live_s)
        covered_csr.update(resolve_csr(c, csrs)[0] for c in live_c)
        corners.update(as_list(ref.get("corner")))

    def add(**kw):
        nonlocal n
        it = new_item(f"{ID_PREFIX}{n:04d}", owner=d.get("default_owner", ""), **kw)
        items.append(it)
        added.append(it["id"])
        n += 1
        return it

    if "RESET_DEFAULT" not in corners:
        rst = [r for r, i in reqs.items() if i["type"].lower() == "reset"]
        add(main_category="Basic Operation", sub_category="Register Reset Value",
            description="Reset sets every register to its csr.json reset value; outputs take their reset levels.",
            ref={"spec": rst, "csr": list(csrs.keys()), "check": ["RAL"], "corner": ["RESET_DEFAULT"]},
            check_criteria=["Register: every readable register = reset value (uvm_reg_hw_reset_seq, RAL)"],
            seq=f"{d.get('ip_lc', block)}_hw_reset_seq")
        covered_req.update(rst)
        covered_csr.update(csrs.keys())
        corners.add("RESET_DEFAULT")

    for rid, info in reqs.items():
        if rid in covered_req:
            continue
        regs = [k for k, v in csrs.items() if rid in v["spec_ref"]]
        if info.get("race"):
            regs = sorted({k for k in csrs if k.lower() in info["shared"].lower()} | set(regs))
            gap = info["unspecified"]
            add(main_category="Negative & Corner", sub_category=f"Race: {info['a']} vs {info['b']}"[:60],
                description=(f"Same-cycle collision on {info['shared']}: {info['a']} and {info['b']}, swept across "
                             f"the relative offsets that include the exact same cycle. "
                             + ("SPEC GAP: the spec does not define the winner; cover the collision and report the "
                                "observed outcome, assert nothing." if gap else f"Expected: {info['winner']}.")),
                ref={"spec": [rid], "csr": regs, "check": ["SVA"], "corner": ["RACE_PRIORITY"]},
                note=(f"SPEC GAP: priority unspecified, see open question {rid} in spec_summary.md; "
                      if gap else "") + f"auto-added {TODAY} from {info['source']}")
            covered_csr.update(regs)
            if gap:
                print(f"WARN : SPEC GAP {rid}: the spec does not define which wins ({info['a']} vs {info['b']} "
                      f"on {info['shared']}). Item added with no expected winner; tell the user.")
            continue
        short = re.sub(r"[.:;].*$", "", info["text"])[:60]
        add(main_category=rid.split("-")[1], sub_category=short, description=info["text"],
            ref={"spec": [rid], "csr": regs}, note=f"auto-added {TODAY} from {info['source']}".strip())
        covered_csr.update(regs)

    for reg, ci in csrs.items():
        if reg in covered_csr:
            continue
        tok = f"{reg}[*]" if ci["is_array"] else reg
        add(main_category="Register", sub_category=f"{reg} Access",
            description=f"{reg} ({ci['desc']}): access policy {'/'.join(ci['access'])} and functional effect of each field.",
            ref={"spec": ci["spec_ref"], "csr": [tok], "check": ["RAL"]})

    for cat, text in CORNERS.items():
        if cat not in corners:
            add(main_category="Negative & Corner", sub_category=cat.replace("_", " ").title(),
                description=f"TODO: {text}. Link the governing REQ, or mark Spec=ASSUMED with an open question, "
                            f"or set Status WAIVE with 'N/A: <reason>' if the category cannot apply.",
                ref={"corner": [cat]})

    save_yaml(d, a.yaml)
    print(f"{a.yaml}: {len(items)} items ({len(added)} added, {len(obsoleted)} marked OBSOLETE)")
    if added:
        print("  added   : " + ", ".join(added))
    if obsoleted:
        print("  obsolete: " + ", ".join(obsoleted))
    print("Next: engineer every added item (description, Check, Scope, bins, criteria, flow, seq), then render.")
    return 0


# ----------------------------------------------------------------------------- import
def cmd_import(a):
    wb = load_workbook(a.xlsx, data_only=False, read_only=False)
    if a.sheet not in wb.sheetnames:
        sys.exit(f"no sheet {a.sheet!r} in {a.xlsx}; sheets: {wb.sheetnames}")
    _, _, rows = read_items(wb[a.sheet])
    if a.merge:
        d = load_yaml(a.yaml)
        by_id = {it["id"]: it for it in d["items"]}
        upd, unknown = 0, []
        for r in rows:
            it = by_id.get(r["id"])
            if it is None:
                unknown.append(f"row {r['row']} ({r['id'] or 'no id'}: {r['sub_category']})")
                continue
            for k in ("status", "note", "owner", "total", "covered"):
                v = r[k]
                if v not in (None, "") and v != it.get(k):
                    it[k] = v
                    upd += 1
        save_yaml(d, a.yaml)
        print(f"merged runtime fields: {upd} change(s) into {a.yaml}")
        for u in unknown:
            print(f"  not in YAML (add it to the YAML, not to the sheet): {u}")
        return 0
    d = {"ip": a.sheet, "ip_lc": a.sheet.lower(), "default_owner": "", "test_command": DEFAULT_CMD, "items": []}
    n = 1 + max([int(m.group(1)) for r in rows for m in [re.match(re.escape(ID_PREFIX) + r"(\d+)$", r["id"])] if m] or [0])
    for r in rows:
        iid = r["id"] if r["id"] else f"{ID_PREFIX}{n:04d}"
        if not r["id"]:
            n += 1
        ref = r["ref"] or {}
        item = new_item(iid, main_category=r["main_category"], sub_category=r["sub_category"],
                        description=r["description"],
                        ref={k: ref.get(k, []) if k != "scope" else (ref.get("scope") or [""])[0]
                             for k in ("spec", "csr", "check", "scope", "cov", "corner")},
                        cover_bins=r["cover_bins"], check_criteria=r["check_criteria"], test_flow=r["test_flow"],
                        seq=r["seq"], status=r["status"] or "TODO", note=r["note"], owner=r["owner"],
                        total=r["total"], covered=r["covered"], priority=r["priority"] or "HIGH")
        if len(item["seq"]) == 1:
            item["seq"] = item["seq"][0]
        if not r["seq"] and r["test_command"]:
            item["test_command_override"] = r["test_command"]
        if is_obsolete(r):
            item["obsolete"] = r["note"][len(OBSOLETE_PREFIX):].strip()
        d["items"].append(item)
    save_yaml(d, a.yaml)
    no_ref = sum(1 for r in rows if not r["ref"])
    print(f"imported {len(rows)} items from {a.xlsx}:{a.sheet} into {a.yaml}"
          f" ({sum(1 for r in rows if not r['id'])} new VPlan_IDs, {no_ref} without a [Ref] line)")
    return 0


# ----------------------------------------------------------------------------- render
def copy_style(src, dst):
    dst.font = copy.copy(src.font)
    dst.fill = copy.copy(src.fill)
    dst.border = copy.copy(src.border)
    dst.alignment = copy.copy(src.alignment)
    dst.number_format = src.number_format
    dst.protection = copy.copy(src.protection)


def est_height(values, widths):
    lines = 1
    for col, v in values.items():
        if not v:
            continue
        w = max(widths.get(col, 10.0), 4.0)
        per = max(int(w * 1.15), 8)
        n = sum(max(1, -(-len(seg) // per)) for seg in str(v).split("\n"))
        lines = max(lines, n)
    return min(409.0, max(17.25, 15.75 * lines + 3))


def cmd_render(a):
    d = load_yaml(a.yaml)
    ip = d.get("ip") or "IP"
    ip_lc = d.get("ip_lc") or ip.lower()
    cmd_t = d.get("test_command") or DEFAULT_CMD
    wb = load_workbook(a.template or TEMPLATE)
    ws = wb[TEMPLATE_SHEET]
    ws.title = ip
    proto = {c: copy.copy(ws.cell(row=ITEM_STYLE_ROW, column=c)._style) for c in range(1, 17)}
    sep_proto = {c: copy.copy(ws.cell(row=SEP_STYLE_ROW, column=c)._style) for c in range(1, 17)}
    for r in range(FIRST_ITEM_ROW, ws.max_row + 1):          # wipe prototype rows
        for c in range(1, 17):
            ws.cell(row=r, column=c).value = None
    widths = {k: (v.width or 10.0) for k, v in ws.column_dimensions.items()}
    from openpyxl.utils import get_column_letter
    col_letter = {c: get_column_letter(c) for c in range(1, 17)}

    row = FIRST_ITEM_ROW
    groups = []                     # (main_category, first_row, last_row)
    items = d["items"]
    for idx, it in enumerate(items):
        mc = it.get("main_category") or ""
        if groups and groups[-1][0] != mc:
            for c in range(1, 17):                          # separator row between main categories
                cell = ws.cell(row=row, column=c)
                cell._style = copy.copy(sep_proto[c])
                cell.value = NBSP if 2 <= c <= 8 else None
            ws.row_dimensions[row].height = 17.25
            row += 1
        if not groups or groups[-1][0] != mc:
            groups.append([mc, row, row])
        groups[-1][2] = row
        ref = dict(it.get("ref") or {})
        if isinstance(ref.get("scope"), str):
            ref["scope"] = [ref["scope"]] if ref["scope"] else []
        ref_line = format_ref(ref)
        desc = (it.get("description") or "").rstrip()
        status = it.get("status") or "TODO"
        note = it.get("note") or ""
        if it.get("obsolete"):
            status = "WAIVE"
            reason = f"{OBSOLETE_PREFIX} {it['obsolete']}"
            note = reason if not note else (note if note.startswith(OBSOLETE_PREFIX) else f"{reason}\n{note}")
        seqs = as_list(it.get("seq"))
        cmd = it.get("test_command_override") or "\n".join(cmd_t.format(ip=ip, ip_lc=ip_lc, seq=q) for q in seqs)
        values = {
            COL["No."]: it.get("id"),
            COL["Main category"]: mc if groups[-1][1] == row else None,
            COL["Sub category"]: it.get("sub_category"),
            COL["HW Feature Description"]: desc + (("\n" if desc else "") + ref_line if ref_line else ""),
            COL["Cover bins"]: to_bullets(it.get("cover_bins")),
            COL["Check Criteria"]: to_bullets(it.get("check_criteria")),
            COL["Test Flow"]: to_steps(it.get("test_flow")),
            COL["Test Command"]: cmd,
            COL["Status"]: status,
            COL["Note"]: note,
            COL["Owner"]: it.get("owner") or d.get("default_owner") or "",
            COL["Total"]: it.get("total"),
            COL["Covered"]: it.get("covered"),
            COL["Priority"]: it.get("priority") or "HIGH",
        }
        for c in range(1, 17):
            cell = ws.cell(row=row, column=c)
            cell._style = copy.copy(proto[c])
            v = values.get(c)
            cell.value = v if v not in ("", None) else None
        ws.row_dimensions[row].height = est_height(
            {col_letter[c]: v for c, v in values.items() if isinstance(v, str)}, widths)
        row += 1
    last = row - 1
    for mc, r0, r1 in groups:                               # Main category merged per group
        if r1 > r0:
            ws.merge_cells(start_row=r0, start_column=COL["Main category"], end_row=r1, end_column=COL["Main category"])

    end = max(FORMULA_LAST_ROW, last + 50)
    for c in range(15, 31):                                 # summary block formulas (row 8), template text
        cell = ws.cell(row=8, column=c)
        if isinstance(cell.value, str) and cell.value.startswith("="):
            cell.value = re.sub(r"\$(\w+)\$\d+:\$(\w+)\$\d+", lambda m: f"${m.group(1)}${FIRST_ITEM_ROW}:${m.group(2)}${end}",
                                cell.value)
    dv_s = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True)
    dv_p = DataValidation(type="list", formula1='"' + ",".join(PRIORITIES) + '"', allow_blank=True)
    ws.add_data_validation(dv_s)
    ws.add_data_validation(dv_p)
    dv_s.add(f"I{FIRST_ITEM_ROW}:I{end}")
    dv_p.add(f"N{FIRST_ITEM_ROW}:N{end}")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    wb.save(a.out)
    print(f"rendered {len(items)} items into {a.out} (sheet {ip!r}, rows {FIRST_ITEM_ROW}-{last}). "
          f"Copy the sheet into the master workbook in Excel; never re-save the master with openpyxl.")
    return 0


# ----------------------------------------------------------------------------- cov-sync
def cmd_cov_sync(a):
    d = load_yaml(a.yaml)
    with open(a.sync, encoding="utf-8") as fh:
        sync = yaml.safe_load(fh) or {}
    by_id = {it["id"]: it for it in d["items"]}
    date = sync.get("date", TODAY)
    n, unknown = 0, []
    for e in sync.get("entries", []):
        it = by_id.get(e.get("vplan_id"))
        if it is None:
            unknown.append(e.get("vplan_id"))
            continue
        parts = []
        if e.get("closed"):
            parts.append(f"closed {len(e['closed'])} hole(s): {', '.join(e['closed'][:6])}"
                         + (" …" if len(e["closed"]) > 6 else ""))
        if e.get("exclusions"):
            parts.append("approved exclusion(s): " + ", ".join(e["exclusions"]))
        if not parts:
            continue
        line = f"COV {date}: " + "; ".join(parts)
        if line not in (it.get("note") or ""):
            it["note"] = ((it.get("note") or "") + "\n" + line).strip()
            n += 1
    save_yaml(d, a.yaml)
    print(f"cov-sync: {n} item note(s) updated in {a.yaml}")
    for u in unknown:
        print(f"  unknown VPlan_ID in sync file: {u}")
    return 0 if not unknown else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("skeleton")
    p.add_argument("--summary", required=True)
    p.add_argument("--csr", required=True)
    p.add_argument("--yaml", required=True)
    p.add_argument("--ip", help="sheet / IP name as in the Summary sheet (default: csr.json block name upper-case)")
    p = sub.add_parser("import")
    p.add_argument("--xlsx", required=True)
    p.add_argument("--sheet", required=True)
    p.add_argument("--yaml", required=True)
    p.add_argument("--merge", action="store_true")
    p = sub.add_parser("render")
    p.add_argument("--yaml", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--template", help="override assets/ip_testplan_template.xlsx")
    p = sub.add_parser("cov-sync")
    p.add_argument("--yaml", required=True)
    p.add_argument("--sync", required=True)
    a = ap.parse_args()
    return {"skeleton": cmd_skeleton, "import": cmd_import, "render": cmd_render, "cov-sync": cmd_cov_sync}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
