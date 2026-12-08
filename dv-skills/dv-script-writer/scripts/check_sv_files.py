#!/usr/bin/env python3
"""Project file rules for every generated DV source (FILE-01, FILE-02 in README; each skill's gate runs this).

Usage:
    python check_sv_files.py dv/env dv/tb dv/tests [more dirs or files] [--exclude GLOB ...] [--json out.json]
    python check_sv_files.py dv --fix-guards        # rewrite a missing/misnamed guard in place (review the diff)

Rules (errors, exit 1):
  NAME   every .sv / .svh / .f file name starts with "ftel_"
  GUARD  every .sv / .svh file is wrapped in its own include guard, named from the file name:
             ftel_uart_env_cfg.svh  ->  `ifndef FTEL_UART_ENV_CFG_SVH
                                        `define FTEL_UART_ENV_CFG_SVH
                                        ...
                                        `endif // FTEL_UART_ENV_CFG_SVH
         The `ifndef is the first line after the header comments and the matching `endif is the last line.
Third-party and RTL files are not DV sources: keep them out of the paths, or --exclude them.
"""
import argparse
import fnmatch
import json
import os
import re
import sys

EXTS = (".sv", ".svh", ".f")


def guard_name(fname):
    return re.sub(r"[^A-Za-z0-9]", "_", fname).upper()


def collect(paths, excludes):
    out = []
    for p in paths:
        cands = [p] if os.path.isfile(p) else [os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs]
        for f in sorted(cands):
            if f.endswith(EXTS) and not any(fnmatch.fnmatch(f, g) for g in excludes):
                out.append(f)
    return out


def check_guard(path, lines):
    """Return (ok, message, first_code_idx)."""
    g = guard_name(os.path.basename(path))
    k = 0
    while k < len(lines) and (not lines[k].strip() or lines[k].lstrip().startswith("//")):
        k += 1
    if k >= len(lines):
        return False, "empty file", k
    if not re.fullmatch(r"\s*`ifndef\s+" + g + r"\s*(//.*)?", lines[k]):
        found = lines[k].strip()[:60]
        return False, f"first code line must be `ifndef {g} (found: {found})", k
    if k + 1 >= len(lines) or not re.fullmatch(r"\s*`define\s+" + g + r"\s*(//.*)?", lines[k + 1]):
        return False, f"line after `ifndef must be `define {g}", k
    last = len(lines) - 1
    while last > k and not lines[last].strip():
        last -= 1
    if not re.fullmatch(r"\s*`endif\b.*", lines[last]):
        return False, f"last line must be `endif // {g}", k
    return True, "", k


def fix_guard(path, lines):
    g = guard_name(os.path.basename(path))
    k = 0
    while k < len(lines) and (not lines[k].strip() or lines[k].lstrip().startswith("//")):
        k += 1
    body = lines[k:]
    m = re.fullmatch(r"\s*`ifndef\s+(\w+)\s*", body[0]) if body else None
    if m and len(body) > 1 and re.fullmatch(r"\s*`define\s+" + m.group(1) + r"\s*", body[1]):
        body = body[2:]                                 # drop the old (misnamed) file guard and its last `endif
        for j in range(len(body) - 1, -1, -1):
            if body[j].strip().startswith("`endif"):
                del body[j]
                break
    while body and not body[-1].strip():
        body.pop()
    new = lines[:k] + [f"`ifndef {g}", f"`define {g}", ""] + body + ["", f"`endif // {g}"]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(new) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--exclude", action="append", default=[], help="glob of paths to skip (repeatable)")
    ap.add_argument("--fix-guards", action="store_true", help="insert/rename the guard in files that fail GUARD")
    ap.add_argument("--json")
    a = ap.parse_args()
    files = collect(a.paths, a.exclude)
    if not files:
        sys.exit("no .sv/.svh/.f files found")
    findings = []
    for f in files:
        base = os.path.basename(f)
        if not base.startswith("ftel_"):
            findings.append({"file": f, "code": "NAME", "msg": f"file name must start with ftel_ (ftel_{base})"})
        if f.endswith((".sv", ".svh")):
            lines = open(f, encoding="utf-8", errors="replace").read().splitlines()
            ok, msg, _ = check_guard(f, lines)
            if not ok:
                if a.fix_guards:
                    fix_guard(f, lines)
                    msg += "  [fixed]"
                findings.append({"file": f, "code": "GUARD", "msg": msg})
    for x in findings:
        print(f"ERROR {x['code']:5} {x['file']}: {x['msg']}")
    errs = sum(1 for x in findings if not x["msg"].endswith("[fixed]"))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"files": len(files), "errors": errs, "findings": findings}, fh, indent=2)
    print(f"\n{len(files)} file(s), {errs} error(s): {'PASS' if errs == 0 else 'FAIL'}")
    sys.exit(0 if errs == 0 else 1)


if __name__ == "__main__":
    main()
