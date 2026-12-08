#!/usr/bin/env python3
"""Verification gate for dv-spec-reader: validate csr.json (and optionally spec_summary.md).

Usage:
    python check_csr.py dv/spec/csr.json [--summary dv/spec/spec_summary.md] [--strict] [--json out.json]

Exit code 0 = gate passed, 1 = errors (or warnings with --strict), 2 = file/parse problem.

Errors (SPEC-01..05):
  * overlapping bit fields, field outside register width, reset wider than its field,
    register reset != composition of field resets, unaligned/overlapping registers, address overflow
  * access policy not a UVM policy (null = unresolved is allowed, see below)
  * spec_name missing, sv_name not a legal SystemVerilog identifier, duplicate names
  * source citation missing page AND section ("p.42 §4.3.2" or 'p.42 "Heading"')
  * null reset/access (unresolved) not listed in the Open questions section of spec_summary.md
  * spec_ref to an unknown REQ ID; duplicate REQ IDs; REQ rows without a page+section citation
  * SPEC-07 (with --summary): a field that both software and hardware can change (volatile and not RO, or access
    unresolved) has no REQ-RACE-NNN row naming it; a race row without both operations, the shared state and a
    winner; an UNSPECIFIED winner whose REQ-RACE ID is not in the Open questions section
Warnings that must be passed to the user:
  * SPEC GAP: every race row whose winner is UNSPECIFIED (printed again in a SPEC GAPS block at the end)
"""
import argparse
import json
import re
import sys

ACCESS = {
    "RO", "RW", "RC", "RS", "WRC", "WRS", "WC", "WS", "WSRC", "WCRS", "W1C", "W1S", "W1T",
    "W0C", "W0S", "W0T", "W1SRC", "W1CRS", "W0SRC", "W0CRS", "WO", "WOC", "WOS", "W1", "WO1",
    "NOACCESS",
}
VOLATILE_HINT = {"RC", "RS", "W1C", "W0C", "WRC", "WC", "W1CRS", "W0CRS", "WSRC", "W1SRC", "W0SRC"}
SV_KEYWORDS = set("""
alias always always_comb always_ff always_latch and assert assign assume automatic before begin bind
bins binsof bit break buf bufif0 bufif1 byte case casex casez cell chandle checker class clocking cmos
config const constraint context continue cover covergroup coverpoint cross deassign default defparam
design disable dist do edge else end endcase endchecker endclass endclocking endconfig endfunction
endgenerate endgroup endinterface endmodule endpackage endprimitive endprogram endproperty endspecify
endsequence endtable endtask enum event eventually expect export extends extern final first_match for
force foreach forever fork forkjoin function generate genvar global highz0 highz1 if iff ifnone
ignore_bins illegal_bins implements implies import incdir include initial inout input inside instance
int integer interconnect interface intersect join join_any join_none large let liblist library local
localparam logic longint macromodule matches medium modport module nand negedge nettype new nexttime
nmos nor noshowcancelled not notif0 notif1 null or output package packed parameter pmos posedge
primitive priority program property protected pull0 pull1 pulldown pullup pulsestyle_ondetect
pulsestyle_onevent pure rand randc randcase randsequence rcmos real realtime ref reg reject_on release
repeat restrict return rnmos rpmos rtran rtranif0 rtranif1 s_always s_eventually s_nexttime s_until
s_until_with scalared sequence shortint shortreal showcancelled signed small soft solve specify
specparam static string strong strong0 strong1 struct super supply0 supply1 sync_accept_on
sync_reject_on table tagged task this throughout time timeprecision timeunit tran tranif0 tranif1 tri
tri0 tri1 triand trior trireg type typedef union unique unique0 unsigned until until_with untyped use
uwire var vectored virtual void wait wait_order wand weak weak0 weak1 while wildcard wire with within
wor xnor xor
""".split())
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
REQ_RE = re.compile(r"\bREQ-[A-Z0-9]+-\d{3}\b")
# SPEC-01: page AND section: "p.42 §4.3.2" (optionally "Table 4-7" after it) or 'p.42 "TX Control"'
CITE_RE = re.compile(r"\bp\.\s*\d+(?:\s*-\s*\d+)?\s*(?:§\s*\d+(?:\.\d+)*|\"[^\"]+\")")


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"{where}: {msg}")


def parse_int(v, where, rep, what):
    if v is None:
        return None
    if isinstance(v, bool):
        rep.err(where, f"{what} must be a number or hex string, got bool")
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        s = v.strip().lower().replace("_", "")
        try:
            if s.startswith("0x"):
                return int(s, 16)
            if s.startswith("0b"):
                return int(s, 2)
            m = re.match(r"^(\d+)'([hbd])([0-9a-f]+)$", s)  # SV literal 8'h1f
            if m:
                return int(m.group(3), {"h": 16, "b": 2, "d": 10}[m.group(2)])
            return int(s, 10)
        except ValueError:
            pass
    rep.err(where, f"cannot parse {what} {v!r}")
    return None


def names_of(obj, where, rep):
    """Return (spec_name, sv_name). SPEC-03: spec_name is the exact spec text, sv_name the code identifier."""
    spec = obj.get("spec_name")
    sv = obj.get("sv_name")
    if spec is None and sv is None and "name" in obj:       # legacy single-name files
        rep.warn(where, "uses legacy 'name'; split into 'spec_name' (exact spec text) and 'sv_name'")
        spec = sv = obj["name"]
    if not spec or not isinstance(spec, str):
        rep.err(where, "missing spec_name (exact name as written in the spec)")
    if not sv or not isinstance(sv, str):
        rep.err(where, "missing sv_name (legal SystemVerilog identifier)")
        return spec, None
    if not IDENT_RE.match(sv):
        rep.err(where, f"sv_name {sv!r} is not a legal SystemVerilog identifier")
    elif sv.lower() in SV_KEYWORDS:
        rep.err(where, f"sv_name {sv!r} is a SystemVerilog keyword")
    return spec, sv


def check_cite(src, where, rep):
    if not src:
        rep.err(where, "missing 'source' citation (SPEC-01: p.<page> §<section>)")
    elif not CITE_RE.search(str(src)):
        rep.err(where, f"source {src!r} must cite page AND section, e.g. \"p.42 §4.3.2\" or 'p.42 \"TX Control\"'")


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


RACE_ID_RE = re.compile(r"^REQ-RACE-\d{3}$")


def load_summary(path, rep):
    """Return (req_ids, open_questions_text, race_rows)."""
    ids, seen, oq, races = set(), set(), [], []
    in_oq = False
    with open(path, encoding="utf-8") as fh:
        for ln, line in enumerate(fh, 1):
            s = line.strip()
            if s.startswith("#"):
                in_oq = "open question" in s.lower()
                continue
            if in_oq:
                oq.append(s)
            if not s.startswith("|"):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if not cells:
                continue
            first = cells[0]
            if first.startswith("~~"):  # removed requirement
                continue
            m = re.fullmatch(r"\**(REQ-[A-Z0-9]+-\d{3})\**", first)
            if not m:
                if REQ_RE.search(first):
                    rep.warn(f"{path}:{ln}", f"malformed requirement ID cell {first!r}")
                continue
            rid = m.group(1)
            if rid in seen:
                rep.err(f"{path}:{ln}", f"duplicate requirement ID {rid}")
            seen.add(rid)
            ids.add(rid)
            src = cells[-1] if len(cells) >= 4 else ""
            if not CITE_RE.search(src):
                rep.err(f"{path}:{ln}", f"{rid}: Source {src!r} must cite page AND section (SPEC-01)")
            if RACE_ID_RE.match(rid):
                # | ID | Operation A | Operation B | Shared state | Winner / outcome | Source |
                if len(cells) < 6 or not all(cells[1:5]):
                    rep.err(f"{path}:{ln}", f"{rid}: race row needs Operation A, Operation B, Shared state, "
                                            f"Winner/outcome and Source (SPEC-07)")
                    continue
                races.append({"id": rid, "a": cells[1], "b": cells[2], "shared": cells[3], "winner": cells[4],
                              "source": src, "where": f"{path}:{ln}",
                              "unspecified": cells[4].upper().startswith("UNSPECIFIED")})
    if not ids:
        rep.err(path, "no requirement rows (| REQ-AREA-NNN | ... |) found")
    return ids, "\n".join(oq), races


def race_candidates(data):
    """Fields software AND hardware can both change: volatile and not read-only, or access still unresolved."""
    out = []
    for r in data.get("registers") or []:
        rs = r.get("spec_name") or r.get("sv_name") or r.get("name")
        for f in r.get("fields") or []:
            fs = f.get("spec_name") or f.get("sv_name") or f.get("name")
            acc = f.get("access")
            if (f.get("volatile") and acc not in ("RO", "NOACCESS")) or acc is None:
                out.append((rs, fs, acc))
    return out


def check_races(data, races, oq_text, rep):
    """SPEC-07. Returns the list of SPEC GAP rows (winner UNSPECIFIED)."""
    gaps = []
    for rs, fs, acc in race_candidates(data):
        names = {f"{rs}.{fs}".lower(), f"{rs}::{fs}".lower()}
        if not any(any(n in r["shared"].lower() for n in names) for r in races):
            why = "access unresolved" if acc is None else f"{acc}, volatile"
            rep.err(f"field {rs}.{fs}", f"software and hardware can both change it ({why}) but no REQ-RACE row "
                                        f"names '{rs}.{fs}' in its Shared state: state which write wins when both "
                                        f"happen in the same cycle, or UNSPECIFIED (SPEC-07)")
    for r in races:
        if r["unspecified"]:
            gaps.append(r)
            rep.warn(r["where"], f"SPEC GAP {r['id']}: the spec does not say which wins when '{r['a']}' and "
                                 f"'{r['b']}' hit {r['shared']} together ({r['source']})")
            if oq_text is not None and r["id"] not in oq_text:
                rep.err(r["where"], f"{r['id']} winner is UNSPECIFIED but {r['id']} is not in the Open questions "
                                    f"section (SPEC-02, SPEC-07)")
    return gaps


def check(data, summary_ids, oq_text, rep):
    stats = {"registers": 0, "register_instances": 0, "fields": 0, "memories": 0, "unresolved": 0}
    unresolved = []
    if not isinstance(data, dict):
        rep.err("csr.json", "top level must be an object")
        return stats, unresolved
    if data.get("schema_version") is None:
        rep.err("csr.json", "missing schema_version")
    blk = data.get("block") or {}
    if not blk:
        rep.err("block", "missing 'block' object")
    bname = blk.get("sv_name") or blk.get("name")
    if not bname or not IDENT_RE.match(str(bname)):
        rep.err("block", f"block sv_name {bname!r} must be a legal SV identifier")
    dw = parse_int(blk.get("data_width"), "block.data_width", rep, "data_width")
    aw = parse_int(blk.get("addr_width"), "block.addr_width", rep, "addr_width")
    if dw is None or dw not in (8, 16, 32, 64, 128):
        rep.err("block.data_width", f"must be 8/16/32/64/128, got {blk.get('data_width')!r}")
        dw = 32
    if aw is None or not (1 <= aw <= 64):
        rep.err("block.addr_width", f"must be 1..64, got {blk.get('addr_width')!r}")
        aw = 64
    bus_bytes = dw // 8
    space = 1 << aw

    spans = []  # (start, end_exclusive, label)
    sv_names, spec_names = {}, {}

    regs = data.get("registers")
    if not isinstance(regs, list) or not regs:
        rep.err("registers", "must be a non-empty list")
        regs = []

    for ri, r in enumerate(regs):
        spec, sv = names_of(r, f"reg #{ri}", rep)
        rname = spec or sv or f"<reg#{ri}>"
        where = f"reg {rname}"
        stats["registers"] += 1
        if sv:
            if sv in sv_names:
                rep.err(where, f"duplicate sv_name {sv} (also {sv_names[sv]})")
            sv_names[sv] = where
        if spec:
            if spec in spec_names:
                rep.err(where, f"duplicate spec_name {spec!r} (also {spec_names[spec]})")
            spec_names[spec] = where
        check_cite(r.get("source"), where, rep)
        refs = as_list(r.get("spec_ref"))
        if not refs:
            rep.warn(where, "no spec_ref linking to spec_summary.md")
        width = parse_int(r.get("width", dw), where, rep, "width")
        if width is None or width <= 0 or width % 8:
            rep.err(where, f"width {r.get('width')!r} must be a positive multiple of 8")
            width = dw
        if width > dw:
            rep.warn(where, f"width {width} exceeds bus data_width {dw}; spans {width // dw} bus words")
        nbytes = max(width // 8, bus_bytes)
        off = parse_int(r.get("offset"), where, rep, "offset")
        if off is None:
            rep.err(where, "missing/invalid offset")
            continue
        if off % bus_bytes:
            rep.err(where, f"offset {hex(off)} not aligned to {bus_bytes}-byte bus word")
        count, stride = 1, nbytes
        if "array" in r:
            arr = r["array"] or {}
            count = parse_int(arr.get("count"), where, rep, "array.count") or 0
            stride = parse_int(arr.get("stride"), where, rep, "array.stride") or 0
            if count < 1:
                rep.err(where, "array.count must be >= 1")
                count = 1
            if stride < nbytes:
                rep.err(where, f"array.stride {hex(stride)} smaller than register size {nbytes} bytes")
                stride = nbytes
            if stride % bus_bytes:
                rep.err(where, f"array.stride {hex(stride)} not aligned to bus word")
        for i in range(count):
            a = off + i * stride
            label = f"{rname}[{i}]" if "array" in r else rname
            spans.append((a, a + nbytes, label))
            stats["register_instances"] += 1

        fields = r.get("fields")
        if not isinstance(fields, list) or not fields:
            rep.warn(where, "no fields defined; RAL generation needs at least one field")
            fields = []
        used = [None] * width
        f_sv, f_spec = set(), set()
        composed, reg_reset_known = 0, True
        for fi, f in enumerate(fields):
            fspec, fsv = names_of(f, f"{where}.field#{fi}", rep)
            fname = fspec or fsv or f"<field#{fi}>"
            fw = f"{where}.{fname}"
            stats["fields"] += 1
            if fsv and (fsv.upper() in ("RSVD", "RESERVED") or fsv.upper().startswith("RESERVED")):
                rep.err(fw, "reserved bits must be omitted, not listed as fields")
            if fsv in f_sv or fspec in f_spec:
                rep.err(fw, "duplicate field name in register")
            f_sv.add(fsv)
            f_spec.add(fspec)
            lsb = parse_int(f.get("lsb"), fw, rep, "lsb")
            w = parse_int(f.get("width"), fw, rep, "width")
            if lsb is None or w is None:
                rep.err(fw, "lsb and width are required integers")
                continue
            if lsb < 0 or w < 1:
                rep.err(fw, f"illegal lsb={lsb} width={w}")
                continue
            if lsb + w > width:
                rep.err(fw, f"bits [{lsb + w - 1}:{lsb}] exceed register width {width}")
            for b in range(lsb, min(lsb + w, width)):
                if used[b] is not None:
                    rep.err(fw, f"bit {b} overlaps field {used[b]}")
                else:
                    used[b] = fname
            if "access" not in f:
                rep.err(fw, "missing access (use null only if the spec is silent or contradictory)")
            acc = f.get("access")
            if acc is None:
                unresolved.append((fw, "access"))
            elif acc not in ACCESS:
                rep.err(fw, f"access {acc!r} is not a UVM access policy")
            if "volatile" not in f:
                rep.warn(fw, "no explicit \"volatile\" tag (SPEC-05: true if hardware can change the value)")
            vol = f.get("volatile", False)
            if acc in VOLATILE_HINT and not vol:
                rep.warn(fw, f"access {acc} is usually HW-updated; consider \"volatile\": true")
            if acc == "RW" and vol:
                rep.warn(fw, "RW field marked volatile; hw_reset/bit_bash will skip checks. Confirm it with the spec")
            if "reset" not in f:
                rep.err(fw, "missing reset (use null only if the spec is silent or contradictory)")
                reg_reset_known = False
            elif f["reset"] is None:
                unresolved.append((fw, "reset"))
                reg_reset_known = False
            else:
                rv = parse_int(f["reset"], fw, rep, "reset")
                if rv is not None:
                    if rv < 0 or rv >= (1 << w):
                        rep.err(fw, f"reset {f['reset']} does not fit in {w} bit(s)")
                    else:
                        composed |= rv << lsb
            if "enum" in f:
                for k, ev in (f["enum"] or {}).items():
                    if not isinstance(ev, int) or ev < 0 or ev >= (1 << w):
                        rep.err(f"{fw}.enum.{k}", f"value {ev!r} does not fit in {w} bit(s)")
            check_cite(f.get("source"), fw, rep)          # SPEC-01: a register citation does not cover its fields
            for ref in as_list(f.get("spec_ref")):
                refs.append(ref)
            # SPEC-02: every unresolved value must be raised as an open question naming the field
            for (uw, what) in [u for u in unresolved if u[0] == fw]:
                stats["unresolved"] += 1
                if oq_text is not None and not (fspec and fspec in oq_text):
                    rep.err(fw, f"{what} is null (unresolved) but {fspec!r} is not listed in the Open questions "
                                f"section of spec_summary.md (SPEC-02)")
        if "reset" in r and r["reset"] is not None:
            rr = parse_int(r["reset"], where, rep, "reset")
            if rr is not None:
                if rr >= (1 << width):
                    rep.err(where, f"register reset {r['reset']} wider than {width} bits")
                elif reg_reset_known and rr != composed:
                    rep.err(where, f"register reset {r['reset']} != composed field resets {hex(composed)}")
                elif not reg_reset_known:
                    rep.warn(where, "register reset given but some field resets are unresolved (null)")
        for ref in refs:
            if not isinstance(ref, str) or not REQ_RE.fullmatch(ref):
                rep.err(where, f"spec_ref {ref!r} is not of form REQ-<AREA>-<NNN>")
            elif summary_ids is not None and ref not in summary_ids:
                rep.err(where, f"spec_ref {ref} not defined in spec_summary.md")

    for mi, m in enumerate(data.get("memories") or []):
        spec, sv = names_of(m, f"mem #{mi}", rep)
        mname = spec or sv or f"<mem#{mi}>"
        where = f"mem {mname}"
        stats["memories"] += 1
        if sv in sv_names:
            rep.err(where, f"duplicate sv_name {sv} (also {sv_names[sv]})")
        sv_names[sv] = where
        check_cite(m.get("source"), where, rep)
        off = parse_int(m.get("offset"), where, rep, "offset")
        size = parse_int(m.get("size"), where, rep, "size")
        mw = parse_int(m.get("width", dw), where, rep, "width")
        if off is None or not size or not mw:
            rep.err(where, "offset, size and width required")
            continue
        if off % bus_bytes:
            rep.err(where, f"offset {hex(off)} not aligned")
        if m.get("access", "RW") not in ("RW", "RO", "WO"):
            rep.err(where, "memory access must be RW, RO or WO")
        ebytes = max(mw // 8, bus_bytes)
        spans.append((off, off + size * ebytes, mname))

    spans.sort()
    for (a0, e0, l0), (a1, e1, l1) in zip(spans, spans[1:]):
        if a1 < e0:
            rep.err("address map", f"{l1} @ {hex(a1)} overlaps {l0} @ {hex(a0)}..{hex(e0 - 1)}")
    for a, e, l in spans:
        if e > space:
            rep.err("address map", f"{l} ends at {hex(e - 1)}, beyond addr_width={aw} ({hex(space - 1)})")
    for fw_, what in unresolved:
        rep.warn(fw_, f"{what} unresolved (null): gen_ral.py will refuse until the designer answers")
    return stats, unresolved


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csr_json")
    ap.add_argument("--summary", help="spec_summary.md to cross-check spec_ref IDs and open questions")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--json", help="write machine-readable result here")
    a = ap.parse_args()

    rep = Report()
    try:
        with open(a.csr_json, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as e:
        print(f"FATAL: cannot load {a.csr_json}: {e}")
        return 2
    ids, oq, races, gaps = None, None, [], []
    if a.summary:
        try:
            ids, oq, races = load_summary(a.summary, rep)
        except OSError as e:
            print(f"FATAL: cannot read {a.summary}: {e}")
            return 2
    stats, _ = check(data, ids, oq, rep)
    if a.summary:
        gaps = check_races(data, races, oq, rep)

    for w in rep.warnings:
        print(f"WARN : {w}")
    for e in rep.errors:
        print(f"ERROR: {e}")
    ok = not rep.errors and not (a.strict and rep.warnings)
    print(f"\n{stats['registers']} registers ({stats['register_instances']} instances), "
          f"{stats['fields']} fields, {stats['memories']} memories, {stats['unresolved']} unresolved value(s)"
          + (f", {len(ids)} REQ IDs, {len(races)} race rows" if ids is not None else ""))
    if gaps:
        print(f"\nSPEC GAPS ({len(gaps)}): the spec does not define which operation wins. Tell the user and the "
              f"designer; downstream skills cover these races but assert no winner until answered:")
        for g in gaps:
            print(f"  {g['id']}: {g['a']}  vs  {g['b']}  on {g['shared']}  ({g['source']})")
    print(f"GATE {'PASS' if ok else 'FAIL'}: {len(rep.errors)} error(s), {len(rep.warnings)} warning(s)")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"pass": ok, "errors": rep.errors, "warnings": rep.warnings, "stats": stats,
                       "spec_gaps": [{k: g[k] for k in ("id", "a", "b", "shared", "source")} for g in gaps]},
                      fh, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
