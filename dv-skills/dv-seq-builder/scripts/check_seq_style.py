#!/usr/bin/env python3
"""Style gate for sequence files (SEQ-04, SEQ-06, SEQ-07, SEQ-08).

Usage:
    python check_seq_style.py dv/seq [dv/cov/seq ...] [--json out.json] [--strict]

Scans *.sv / *.svh, checking only lines inside sequence classes (named *_seq / *_seq_base or extending a
sequence) and their out-of-class methods, so it can be pointed at a whole env directory. Base sequences
(*_seq_base.svh, *_base_seq.svh, *_env_base_seq.svh) are ALSO checked for SEQ08-VIF, SEQ08-DRIVE, SEQ07-TIME,
and SEQ04-OBJ — NO sequence may hold a virtual interface; all DUT interaction must go through TLM (sequencer -> driver).
Only port-macro files (*_port_macros.svh) and RAL test wrappers (*_csr_seqs.svh) are skipped.

Errors (exit 1):
  SEQ08-VIF      a virtual interface or vif handle is used in a sequence (drive or read)
  SEQ08-DRIVE    an assignment to anything that looks like an interface signal (vif / _if / cb)
  SEQ07-RAL      direct uvm_reg call in a sequence (.write/.read/.mirror/.update/.poll/.peek/.poke/.predict)
  SEQ07-TIME     #delay, @(posedge/negedge ...) or a bare wait(...) in a sequence
  SEQ08-CHECK    a hand-written `uvm_error("SEQ_CHECK", ...): use expect_eq / reg_read_check
  SEQ07-MACRO    a project macro call in a sequence (`<IP>_..., `WDT_TEST_...): call the base-sequence task or
                 function instead (UVM's own `uvm_* macros and `ifdef-style directives are fine)
  SEQ08-VPID     an expect/check helper call whose VPlan argument is not a "VP-NNNN" string literal
  SEQ04-OBJ      raise_objection / drop_objection / starting_phase
  SEQ05-RAND     randomize() not wrapped in check_randomize(obj.randomize() with {...}, "obj")
  SEQ06-VPLAN    a sequence class with no "// VPlan:" comment in the 8 lines above it
  SEQ01-NAME     a class named *_vseq (project naming is *_seq)
Warnings (exit 0 unless --strict):
  SEQ07-STEPS    a body() longer than 12 statement lines with no "// 1)" step comments
  SEQ07-LONG     a body() longer than 60 statement lines (split into named local tasks)
  SEQ07-NEST     a loop nested inside another loop (combine settings with rand knobs or numbered steps;
                 a single loop scanning one value is fine)
  SEQ08-ERR      `uvm_error in a sequence (quick checks go through the expect_* helpers)

Waive one line with a trailing comment:  // seq-style: allow <CODE> <reason>
"""
import argparse
import json
import os
import re
import sys

SKIP_SUFFIXES = ("_port_macros.svh", "_csr_seqs.svh")
BASE_SEQ_SUFFIXES = ("_env_base_seq.svh", "_seq_base.svh", "_base_seq.svh")
EXTS = (".sv", ".svh")

RE_WAIVE = re.compile(r"//\s*seq-style:\s*allow\s+(\S+)")
RE_CLASS = re.compile(r"^\s*(?:virtual\s+)?class\s+(\w+)\s+extends\s+([\w:]+)")
RE_VPLAN = re.compile(r"//\s*VPlan:")
RE_STEP = re.compile(r"//\s*\d+[\)\.]\s")

CHECKS = [
    ("SEQ08-VIF", re.compile(r"\bvirtual\s+\w+_if\b|\b\w*vif\b"),
     "no sequence (not even base sequences) may hold or use a vif; communicate with DUT purely through TLM (sequencer -> driver)"),
    ("SEQ08-DRIVE", re.compile(r"\b\w*(?:vif|_if|_cb)\b[\w\.\[\]]*\s*(?:<=|=(?!=))"),
     "only drivers drive interface signals"),
    ("SEQ07-RAL", re.compile(r"\.(?:write|read|mirror|update|poll|peek|poke|predict)\s*\(\s*(?:\w*status\b|\.status)"),
     "call the helper tasks (reg_write / field_write / reg_read / field_set + update_regs / poll_field / reg_read_check)"),
    ("SEQ07-TIME", re.compile(r"(?:^|[;:]|\bbegin\b|\belse\b|\))\s*#\s*(?:\d|\(|[A-Za-z_]\w*\s*;)"
                              r"|@\s*\(\s*(?:posedge|negedge)\b|(?<![\w`])wait\s*\("),
     "no delays, clock edges, or wait() in sequences; send a TLM item via wait_cycles / wait_for_signal to the driver"),
    ("SEQ08-CHECK", re.compile(r"`uvm_error\s*\(\s*\"SEQ_CHECK\""),
     "report checks through expect_eq / reg_read_check / expect_signal so the VPlan_ID format is uniform"),
    ("SEQ04-OBJ", re.compile(r"\b(?:raise_objection|drop_objection|starting_phase)\b"),
     "the base test owns the only objection"),
    ("SEQ07-MACRO", re.compile(r"`(?!uvm_|UVM_|ifdef\b|ifndef\b|else\b|elsif\b|endif\b|define\b|undef\b|include\b|"
                               r"timescale\b|line\b|__FILE__|__LINE__)[A-Za-z_]\w*"),
     "call the base-sequence task/function directly (reg_write, wait_cycles, ...), not a macro"),
]
RE_CHECK_CALL = re.compile(r"\b(?:reg_read_check|expect_signal|expect_eq)\s*\(")
RE_RANDOMIZE = re.compile(r"\brandomize\s*\(")
RE_CHECK_RAND = re.compile(r"\bcheck_randomize\s*\(")
RE_VPID_LIT = re.compile(r"\"VP-\d{4}\"")
RE_UVM_ERR = re.compile(r"`uvm_error\s*\(")


def strip_comments(lines, keep_strings=True):
    """Return code-only lines (comments removed; string contents kept or blanked), same line count."""
    out, in_block = [], False
    for ln in lines:
        s, i, buf = ln, 0, []
        while i < len(s):
            if in_block:
                j = s.find("*/", i)
                if j < 0:
                    i = len(s)
                    break
                in_block, i = False, j + 2
                continue
            if s.startswith("/*", i):
                in_block, i = True, i + 2
                continue
            if s.startswith("//", i):
                break
            if s[i] == '"':                       # keep the quotes; contents kept or blanked
                j = i + 1
                while j < len(s) and s[j] != '"':
                    j += 2 if s[j] == "\\" else 1
                buf.append('"' + (s[i + 1:j] if keep_strings else "") + '"')
                i = j + 1
                continue
            buf.append(s[i])
            i += 1
        out.append("".join(buf))
    return out


RE_SEQ_CLASS_BASE = re.compile(r"(?:uvm_sequence|uvm_reg_sequence|_seq|_seq_base)(?:\s*#.*)?$")
RE_OOB = re.compile(r"^\s*(?:task|function)\b.*?\b(\w+)::\w+")


def seq_lines(code):
    """Indices of lines that belong to a sequence class body or to an out-of-class method of one."""
    keep, seq_classes, i = set(), set(), 0
    while i < len(code):
        m = RE_CLASS.match(code[i])
        if m and (m.group(1).endswith(("_seq", "_seq_base")) or RE_SEQ_CLASS_BASE.search(m.group(2))):
            seq_classes.add(m.group(1))
            j = i
            while j < len(code) and not re.match(r"\s*endclass\b", code[j]):
                keep.add(j)
                j += 1
            i = j
        i += 1
    i = 0
    while i < len(code):
        m = RE_OOB.match(code[i])
        if m and m.group(1) in seq_classes:
            end = "endtask" if re.match(r"\s*task\b", code[i]) else "endfunction"
            j = i
            while j < len(code) and not re.match(r"\s*" + end + r"\b", code[j]):
                keep.add(j)
                j += 1
            i = j
        i += 1
    return keep


def vplan_above(raw, n):
    """True if a '// VPlan:' comment sits in the comment / blank / preprocessor block directly above line n
    (so a file header above the include guard counts)."""
    k = n - 1
    while k >= 0:
        t = raw[k].strip()
        if RE_VPLAN.search(t):
            return True
        if t and not t.startswith(("//", "`ifndef", "`define", "`timescale", "`include", "`ifdef", "`endif")):
            return False
        k -= 1
    return False


RE_TOK = re.compile(r"\b(foreach|forever|repeat|while|for|do|begin|end|fork|join_any|join_none|join|wait|disable)\b"
                    r"|[;()]")
LOOPS = {"for", "foreach", "repeat", "while", "forever", "do"}


def nested_loops(code, lines):
    """Line indices (within `lines`) where a loop starts inside another loop's body."""
    hits, stack, pending, depth_paren, skip_paren, prev = [], [], 0, 0, False, ""
    for n in lines:
        for m in RE_TOK.finditer(code[n]):
            t = m.group(0)
            if t == "(":
                depth_paren += 1
                continue
            if t == ")":
                depth_paren = max(0, depth_paren - 1)
                continue
            if depth_paren:                      # inside a loop header or call arguments
                continue
            if t in LOOPS:
                if t == "while" and prev == "end":     # the `while` that closes do ... while (cond);
                    prev = t
                    continue
                if sum(c for k, c in stack if k == "L") + pending >= 1 and (not hits or hits[-1] != n):
                    hits.append(n)
                pending += 1
            elif t in ("begin", "fork"):
                if t == "fork" and prev in ("wait", "disable"):
                    prev = t
                    continue
                stack.append(("L", pending) if pending else ("B", 0))
                pending = 0
            elif t in ("end", "join", "join_any", "join_none"):
                if stack:
                    stack.pop()
            elif t == ";":
                pending = 0
            prev = t
    return hits


def body_spans(code):
    """Yield (start_idx, end_idx) of every `task body();` ... `endtask`."""
    i = 0
    while i < len(code):
        if re.match(r"\s*(?:virtual\s+)?task\s+body\s*\(", code[i]):
            j = i + 1
            while j < len(code) and not re.match(r"\s*endtask\b", code[j]):
                j += 1
            yield i, j
            i = j
        i += 1


def scan(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read().splitlines()
    code = strip_comments(raw)                       # strings kept (for "SEQ_CHECK")
    bare = strip_comments(raw, keep_strings=False)  # strings blanked (no matches inside messages)
    findings = []
    in_seq = seq_lines(code)
    is_base_seq = os.path.basename(path).endswith(BASE_SEQ_SUFFIXES)

    def add(code_id, sev, n, msg):
        w = RE_WAIVE.search(raw[n])
        if w and w.group(1) in (code_id, "ALL"):
            return
        findings.append({"file": path, "line": n + 1, "code": code_id, "severity": sev,
                         "text": raw[n].strip()[:120], "msg": msg})

    for n, ln in enumerate(code):
        if n not in in_seq or not ln.strip() or ln.lstrip().startswith("`define"):
            continue
        for cid, rx, msg in CHECKS:
            if is_base_seq and cid in ("SEQ07-RAL", "SEQ08-CHECK"):
                continue
            if rx.search(ln if cid == "SEQ08-CHECK" else bare[n]):
                add(cid, "error", n, msg)
        if RE_RANDOMIZE.search(bare[n]) and not RE_CHECK_RAND.search(bare[n]):
            add("SEQ05-RAND", "error", n, 'wrap it: check_randomize(obj.randomize() with {...}, "obj") so a solver '
                                          'failure is a RAND fatal')
        if not is_base_seq and RE_CHECK_CALL.search(ln):
            # join continuation lines until the call's closing paren
            stmt, k = raw[n], n
            while stmt.count("(") > stmt.count(")") and k + 1 < len(raw):
                k += 1
                stmt += " " + raw[k]
            if not RE_VPID_LIT.search(stmt):
                add("SEQ08-VPID", "error", n, 'pass the testplan VPlan_ID as a literal, e.g. "VP-0007"')
        if not is_base_seq and RE_UVM_ERR.search(ln) and not re.search(r'"SEQ_CHECK"', ln):
            add("SEQ08-ERR", "warning", n, "quick checks go through expect_eq / reg_read_check / expect_signal")

    for n, ln in enumerate(code):
        m = RE_CLASS.match(ln)
        if not m:
            continue
        name = m.group(1)
        if name.endswith("_vseq"):
            add("SEQ01-NAME", "error", n, "name root sequences <ip>_<feature>_seq (no _vseq)")
        if not is_base_seq and re.search(r"_v?seq$", name) and not name.endswith("_base_seq") and not vplan_above(raw, n):
            add("SEQ06-VPLAN", "error", n, "add '// VPlan: VP-NNNN ...' above the class")

    for n in nested_loops(bare, sorted(in_seq)):
        add("SEQ07-NEST", "warning", n, "loop inside a loop: make the outer setting a rand knob or numbered steps "
                                        "(a single scan over one value is fine)")

    for s, e in body_spans(code):
        if s not in in_seq:
            continue
        stmts = [k for k in range(s + 1, e) if code[k].strip() and code[k].strip() not in ("begin", "end")]
        has_steps = any(RE_STEP.search(raw[k]) for k in range(s + 1, e))
        if len(stmts) > 12 and not has_steps:
            add("SEQ07-STEPS", "warning", s, f"body() has {len(stmts)} statement lines and no '// 1)' step comments")
        if len(stmts) > 60:
            add("SEQ07-LONG", "warning", s, f"body() has {len(stmts)} statement lines; split into named tasks")
    return findings


def collect(paths):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
            continue
        for root, _, names in os.walk(p):
            for fn in sorted(names):
                if fn.endswith(EXTS) and not fn.endswith(SKIP_SUFFIXES):
                    files.append(os.path.join(root, fn))
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--strict", action="store_true", help="warnings fail too")
    a = ap.parse_args()
    files = collect(a.paths)
    if not files:
        sys.exit("no .sv/.svh sequence files found")
    findings = [f for p in files for f in scan(p)]
    for f in findings:
        print(f"{f['severity'].upper():7} {f['code']:12} {f['file']}:{f['line']}  {f['msg']}\n        {f['text']}")
    errs = sum(f["severity"] == "error" for f in findings)
    warns = len(findings) - errs
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"files": files, "errors": errs, "warnings": warns, "findings": findings}, fh, indent=2)
    ok = errs == 0 and (warns == 0 or not a.strict)
    print(f"\n{len(files)} file(s), {errs} error(s), {warns} warning(s): {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
