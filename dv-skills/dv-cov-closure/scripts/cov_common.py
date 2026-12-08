"""Shared helpers: normalised coverage CSV, waivers, FU3 testplan lookup (VPlan_ID, Priority, Cov keys).

Normalised coverage CSV (one row per bin; header required):
    group,item,bin,hits,at_least[,weight][,kind][,rtl_ref]
  group    covergroup type/instance path, SVA module, or (code coverage) the module/instance path
  item     coverpoint / cross / cover-property label / code item (e.g. "fsm:state_q", "branch:42")
  bin      bin name ('*' for a cover property; arc "IDLE->TX" for FSM; "true"/"false" for a branch)
  hits     integer hit count (merged over the regression)
  at_least goal (default 1)
  weight   optional item weight (default 1)
  kind     bin | cross | cover | fsm | branch | line | cond | toggle
           (default: 'cross' if item starts with x_/cross, else 'bin')
  rtl_ref  optional rtl_file:line of the code item (required evidence for code-coverage exclusions)
"""
import csv
import fnmatch
import re

FUNCTIONAL = {"bin", "cross", "cover"}
CODE = {"fsm", "branch", "line", "cond", "toggle"}
PRIO_W = {"HIGH": 3.0, "LOW": 1.0}


def load_cov(path):
    rows = []
    with open(path, newline="") as fh:
        rd = csv.DictReader(fh)
        need = {"group", "item", "bin", "hits"}
        if not need <= set(rd.fieldnames or []):
            raise SystemExit(f"{path}: header must contain {sorted(need)} (got {rd.fieldnames})")
        for r in rd:
            item = r["item"].strip()
            kind = (r.get("kind") or "").strip().lower() or ("cross" if re.match(r"(x_|cross)", item, re.I) else "bin")
            rows.append({
                "group": r["group"].strip(), "item": item, "bin": r["bin"].strip(),
                "hits": int(float(r["hits"] or 0)), "at_least": int(float(r.get("at_least") or 1)),
                "weight": float(r.get("weight") or 1), "kind": kind, "rtl_ref": (r.get("rtl_ref") or "").strip(),
            })
    return rows


def key(r):
    return (r["group"], r["item"], r["bin"])


def load_waivers(path):
    """YAML list (or {waivers: [...]}) of {id, group, item, bin, status, rtl_ref, reviewer, vplan_id, ...}."""
    if not path:
        return []
    try:
        import yaml
    except ImportError:
        raise SystemExit("pyyaml needed for --waivers (pip install pyyaml)")
    data = yaml.safe_load(open(path)) or []
    if isinstance(data, dict):
        data = data.get("waivers", [])
    return data


def is_approved(w):
    return str(w.get("status", "")).upper() == "APPROVED"


def validate_waivers(waivers):
    """COV-02: an APPROVED waiver must carry rtl_ref (file:line), a justification and a named reviewer."""
    problems = []
    for w in waivers:
        wid = w.get("id", "?")
        if is_approved(w):
            if not re.search(r"\S+:\d+", str(w.get("rtl_ref", ""))):
                problems.append(f"{wid}: APPROVED but rtl_ref is not 'rtl_file:line'")
            if not str(w.get("reviewer", "")).strip():
                problems.append(f"{wid}: APPROVED without a reviewer")
            if not str(w.get("justification", "")).strip():
                problems.append(f"{wid}: APPROVED without a justification")
    return problems


def waived_by(r, waivers, approved_only=True):
    """Only APPROVED waivers apply unless approved_only=False (used to list draft candidates, never to exclude)."""
    for w in waivers:
        if approved_only and not is_approved(w):
            continue
        if (fnmatch.fnmatch(r["group"], str(w.get("group", "*"))) and
                fnmatch.fnmatch(r["item"], str(w.get("item", "*"))) and
                fnmatch.fnmatch(r["bin"], str(w.get("bin", "*")))):
            return w.get("id", "?")
    return None


def score(rows, waivers=(), kinds=None):
    """Weighted bin coverage % with APPROVED-waived bins removed from the denominator."""
    tot = hit = 0.0
    for r in rows:
        if kinds and r["kind"] not in kinds:
            continue
        if waivers and waived_by(r, waivers):
            continue
        tot += r["weight"]
        if r["hits"] >= r["at_least"]:
            hit += r["weight"]
    return (100.0 * hit / tot) if tot else 0.0, hit, tot


# ----------------------------------------------------------------------------- FU3 testplan (read-only)
REF_RE = re.compile(r"^\s*\[Ref\]\s*(.*)$", re.M)


def _norm(v):
    return "" if v is None else str(v).replace("\xa0", " ").strip()


def load_testplan_cov(xlsx, sheet=None):
    """{coverage token: (VPlan_ID, Priority)} from the [Ref] Cov= keys of an FU3 IP sheet (read-only).
    Tokens are 'cg', 'cg.cp', or cover-property labels, exactly as written in the plan."""
    if not xlsx:
        return {}
    from openpyxl import load_workbook
    wb = load_workbook(xlsx, data_only=True)
    names = [sheet] if sheet else [s for s in wb.sheetnames if s not in
                                   ("INFO", "Summary", "Covearge", "Coverage", "TL Review", "Bug", "Reference")]
    out = {}
    for sn in names:
        ws = wb[sn]
        hr, cols = None, {}
        for r in range(1, 16):
            vals = [_norm(c.value) for c in ws[r]]
            if "Main category" in vals:
                hr = r
                cols = {v: i + 1 for i, v in enumerate(vals) if v}
                break
        if hr is None or not {"No.", "Priority", "HW Feature Description"} <= set(cols):
            continue
        for r in range(hr + 1, ws.max_row + 1):
            vid = _norm(ws.cell(row=r, column=cols["No."]).value)
            status = _norm(ws.cell(row=r, column=cols.get("Status", 0) or 1).value).upper() if "Status" in cols else ""
            note = _norm(ws.cell(row=r, column=cols["Note"]).value).upper() if "Note" in cols else ""
            if not vid or (status == "WAIVE" and note.startswith("OBSOLETE")):
                continue
            m = REF_RE.search(_norm(ws.cell(row=r, column=cols["HW Feature Description"]).value))
            if not m:
                continue
            prio = _norm(ws.cell(row=r, column=cols["Priority"]).value).upper() or "LOW"
            for part in m.group(1).split(";"):
                k, _, v = part.partition("=")
                if k.strip().lower() == "cov":
                    for tok in (t.strip() for t in v.split(",")):
                        if tok and (tok not in out or PRIO_W.get(prio, 1) > PRIO_W.get(out[tok][1], 1)):
                            out[tok] = (vid, prio)
    return out


def tp_lookup(r, tp):
    grp_leaf = re.split(r"[.:]", r["group"])[-1]
    for tok in (f"{grp_leaf}.{r['item']}", r["item"], grp_leaf, r["group"]):
        if tok in tp:
            return tp[tok]
    return None
