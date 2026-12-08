"""Shared helpers for the FU3 IP testplan format (build_testplan.py / check_testplan.py).

Sheet layout (from assets/ip_testplan_template.xlsx, a blank copy of the project's UART template sheet):
  rows 1-2   template notes          rows 4-8   status summary block (O4:AD8, formulas in row 8)
  row 9      header                  rows 10+   test items; a separator row (non-breaking spaces)
                                                between main categories; Main category merged per group
Columns (header row 9):
  A No. | B Main category | C Sub category | D HW Feature Description | E Cover bins | F Check Criteria |
  G Test Flow | H Test Command | I Status | J Note | K Owner | L Total | M Covered | N Priority

Machine-readable traceability lives in ONE line at the end of the "HW Feature Description" cell
(provisional convention until the field definitions are finalised):
  [Ref] Spec=REQ-CTRL-001, REQ-CTRL-002; CSR=TX-CTRL, STATUS.TX_DONE; Check=Scoreboard, SVA; Scope=IP;
        Cov=cg_ctrl.cp_en, c_VP_0004_tx_start; Corner=RESET_DEFAULT
The VPlan_ID is the value in column "No." (e.g. VP-0001).
"""
import json
import re

HEADERS = ["No.", "Main category", "Sub category", "HW Feature Description", "Cover bins", "Check Criteria",
           "Test Flow", "Test Command", "Status", "Note", "Owner", "Total", "Covered", "Priority"]
COL = {h: i + 1 for i, h in enumerate(HEADERS)}          # template column numbers (A=1)
HEADER_ROW = 9
FIRST_ITEM_ROW = 10
FORMULA_LAST_ROW = 1022
NBSP = "\xa0"

STATUSES = ["PASS", "FAIL", "TODO", "WIP", "WAIVE"]
PRIORITIES = ["HIGH", "LOW"]
CHECKS = ["Scoreboard", "SVA", "RAL", "Covergroup"]
SCOPES = ["IP", "SoC", "Both"]
CORNERS = {
    "RESET_DEFAULT": "reset defaults: registers and outputs take their reset values",
    "INVALID_ADDR": "reserved/invalid address accesses",
    "ILLEGAL_STROBE_BURST": "illegal strobes / bursts / sizes",
    "B2B_SATURATION": "back-to-back saturation (zero-idle traffic, FIFOs full, back-pressure)",
    "ERROR_RECOVERY": "error recovery (normal operation resumes after an error/overflow/abort)",
    "RACE_PRIORITY": "race / priority: two operations on the same state in the same cycle (spec winner, or SPEC GAP)",
}
REF_KEYS = ["Spec", "CSR", "Check", "Scope", "Cov", "Corner"]
REQ_RE = re.compile(r"^REQ-[A-Z0-9]+-\d{3}$")
DEFAULT_ID_RE = r"^VP-\d{4}$"
REF_RE = re.compile(r"^\s*\[Ref\]\s*(.*)$")
OBSOLETE_PREFIX = "OBSOLETE:"


def norm(v):
    """Cell text with non-breaking spaces treated as empty."""
    if v is None:
        return ""
    return str(v).replace(NBSP, " ").strip()


# ----------------------------------------------------------------------------- Ref line
def split_desc(text):
    """'description...\\n[Ref] ...' -> (description, ref_dict or None, ref_line or None)."""
    lines = norm(text).splitlines()
    for i in range(len(lines) - 1, -1, -1):
        m = REF_RE.match(lines[i])
        if m:
            return "\n".join(lines[:i]).rstrip(), parse_ref(m.group(1)), lines[i].strip()
    return "\n".join(lines).rstrip(), None, None


def parse_ref(body):
    ref = {k.lower(): [] for k in REF_KEYS}
    for part in body.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        key = next((x for x in REF_KEYS if x.lower() == k.lower()), None)
        if key is None:
            ref.setdefault("_unknown", []).append(k)
            continue
        ref[key.lower()] = [t.strip() for t in v.split(",") if t.strip()]
    return ref


def format_ref(ref):
    parts = []
    for k in REF_KEYS:
        vals = ref.get(k.lower()) or []
        if isinstance(vals, str):
            vals = [vals]
        if vals:
            parts.append(f"{k}={', '.join(vals)}")
    return "[Ref] " + "; ".join(parts) if parts else ""


# ----------------------------------------------------------------------------- bullets
def to_bullets(items):
    return "\n".join(f"* {x}" for x in items or [])


def to_steps(items):
    return "\n".join(f"{i}) {x}" for i, x in enumerate(items or [], 1))


def from_bullets(text):
    out = []
    for ln in norm(text).splitlines():
        ln = ln.strip()
        if not ln:
            continue
        m = re.match(r"^(?:[*\-•]\s*|\d+[.)]\s*)(.*)$", ln)
        if m and m.group(1):
            out.append(m.group(1).strip())
        elif out:
            out[-1] += " " + ln          # continuation line
        else:
            out.append(ln)
    return out


# ----------------------------------------------------------------------------- sheet reading
def find_header(ws, max_scan=15):
    """Return (header_row, {header: column}) by locating the 'Main category' header cell."""
    for r in range(1, max_scan + 1):
        vals = [norm(c.value) for c in ws[r]]
        if "Main category" in vals:
            cols = {}
            for ci, v in enumerate(vals, 1):
                if v in HEADERS and v not in cols:
                    cols[v] = ci
            return r, cols
    return None, {}


def read_items(ws):
    """Parse item rows. Main category is carried forward (merged cells read as empty after the first row)."""
    hr, cols = find_header(ws)
    if hr is None:
        raise ValueError(f"sheet {ws.title!r}: no header row with 'Main category'")
    items, main = [], ""
    for r in range(hr + 1, ws.max_row + 1):
        g = lambda h: ws.cell(row=r, column=cols[h]).value if h in cols else None  # noqa: E731
        sub = norm(g("Sub category"))
        mc = norm(g("Main category"))
        if mc:
            main = mc
        if not sub:
            if not any(norm(g(h)) for h in ("HW Feature Description", "Test Command", "Status")):
                continue          # separator / empty row
        desc, ref, ref_line = split_desc(g("HW Feature Description"))
        cmd = norm(g("Test Command"))
        seqs = re.findall(r"seq_c=([A-Za-z_]\w*)", cmd)
        items.append({
            "row": r, "id": norm(g("No.")), "main_category": main, "sub_category": sub,
            "description": desc, "ref": ref, "ref_line": ref_line,
            "cover_bins": from_bullets(g("Cover bins")), "check_criteria": from_bullets(g("Check Criteria")),
            "test_flow": from_bullets(g("Test Flow")), "test_command": cmd, "seq": seqs,
            "status": norm(g("Status")).upper(), "note": norm(g("Note")), "owner": norm(g("Owner")),
            "total": g("Total"), "covered": g("Covered"), "priority": norm(g("Priority")).upper(),
        })
    return hr, cols, items


def is_obsolete(item):
    return item.get("status") == "WAIVE" and str(item.get("note", "")).strip().upper().startswith(OBSOLETE_PREFIX)


# ----------------------------------------------------------------------------- spec inputs
def load_req_ids(summary_path):
    """{REQ-ID: {text, type, source}} from spec_summary.md table rows (struck-through rows skipped)."""
    reqs = {}
    with open(summary_path, encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s.startswith("|"):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            m = re.fullmatch(r"\**(REQ-[A-Z0-9]+-\d{3})\**", cells[0]) if cells else None
            if not m:
                continue
            rid = m.group(1)
            if rid.startswith("REQ-RACE-") and len(cells) >= 6:
                # | ID | Operation A | Operation B | Shared state | Winner / outcome | Source |   (spec_summary §7)
                winner = cells[4]
                reqs[rid] = {"text": f"{cells[1]} vs {cells[2]} in the same cycle on {cells[3]}: {winner}",
                             "type": "Race", "source": cells[-1], "race": True, "a": cells[1], "b": cells[2],
                             "shared": cells[3], "winner": winner,
                             "unspecified": winner.upper().startswith("UNSPECIFIED")}
            else:
                reqs[rid] = {"text": cells[1] if len(cells) > 1 else "",
                             "type": cells[2] if len(cells) > 2 else "",
                             "source": cells[3] if len(cells) > 3 else ""}
    return reqs


def load_csrs(csr_path):
    """Ordered {spec_name: {sv_name, fields:[spec_name..], field_sv:[..], is_array, desc, spec_ref, kind}}."""
    with open(csr_path, encoding="utf-8") as fh:
        data = json.load(fh)
    out = {}

    def names(o):
        sp = o.get("spec_name") or o.get("name")
        return sp, o.get("sv_name") or o.get("name") or sp

    for r in data.get("registers", []):
        sp, sv = names(r)
        refs = r.get("spec_ref") or []
        refs = refs if isinstance(refs, list) else [refs]
        fl = [names(f) for f in r.get("fields", [])]
        out[sp] = {"sv_name": sv, "fields": [f[0] for f in fl], "field_sv": [f[1] for f in fl],
                   "is_array": "array" in r, "desc": r.get("desc", ""), "spec_ref": refs, "kind": "reg",
                   "access": sorted({str(f.get("access")) for f in r.get("fields", [])})}
    for m in data.get("memories", []) or []:
        sp, sv = names(m)
        out[sp] = {"sv_name": sv, "fields": [], "field_sv": [], "is_array": False, "desc": "memory",
                   "spec_ref": [], "kind": "mem", "access": [m.get("access", "RW")]}
    blk = data.get("block", {})
    return out, (blk.get("sv_name") or blk.get("name") or "ip")


def resolve_csr(token, csrs):
    """'TX-CTRL', 'STATUS.TX_DONE', 'TXDATA[*]' -> (reg_spec_name or None, field or None, field_ok)."""
    t = token.strip()
    reg, _, fld = t.partition(".")
    reg = re.sub(r"\[[^\]]*\]$", "", reg).strip()
    hit = reg if reg in csrs else next((k for k, v in csrs.items() if v["sv_name"] == reg), None)
    if hit is None:
        return None, None, False
    if not fld:
        return hit, None, True
    ok = fld in csrs[hit]["fields"] or fld in csrs[hit]["field_sv"]
    return hit, fld, ok
