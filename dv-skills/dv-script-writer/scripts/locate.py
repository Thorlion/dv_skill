#!/usr/bin/env python3
"""Locate files and SystemVerilog definitions, and build dependency-ordered filelists.

Usage:
    python locate.py files   PATTERN [--root DIR ...] [--regex]        # by basename glob (or path regex)
    python locate.py def     NAME    [--root DIR ...] [--kind module]   # where is module/interface/package/class NAME defined
    python locate.py refs    NAME    [--root DIR ...]                   # where is NAME used (word match, comments ignored)
    python locate.py incdirs FILE... [--root DIR ...]                   # +incdir+ set for the `include files they use
    python locate.py filelist --top MODULE [--root DIR ...] [--also BIND.sv ...] [-o ftel_<ip>.f] [--rel-to DIR]
                             [--env-prefix DV_ROOT=/abs/path]

filelist: indexes every .sv/.svh/.v under the roots, follows the top module's dependencies (package imports
and pkg:: references, module/interface instantiations, `include files), and writes them in compile order:
+incdir+ lines first, then packages and interfaces before the modules that use them. Files that are only ever
`include-d are not listed (their directories become +incdir+). Best-effort: it is a scanner, not an elaborator,
so compile the result and review unresolved names it reports.
Default roots: the current directory. Build/sim output directories are skipped.
"""
import argparse
import fnmatch
import os
import re
import sys
from collections import defaultdict

SRC_EXT = (".sv", ".svh", ".v", ".vh", ".svi")
SKIP_DIRS = {".git", ".svn", "csrc", "simv.daidir", "AN.DB", "64", "INCA_libs", "xcelium.d", "work", "__pycache__",
             "verdiLog", "novas_dump", "urgReport"}
SKIP_SUFFIX = (".vdb", ".daidir", ".d")
DEF_RE = re.compile(r"^\s*(?:virtual\s+|static\s+|automatic\s+)*\b(module|macromodule|interface|package|program|checker|class)"
                    r"\s+(?:automatic\s+|static\s+)?([A-Za-z_]\w*)", re.M)
IMPORT_RE = re.compile(r"\bimport\s+([A-Za-z_]\w*)\s*::")
SCOPE_RE = re.compile(r"\b([A-Za-z_]\w*)\s*::")
INCLUDE_RE = re.compile(r"`include\s+\"([^\"]+)\"")
INST_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*(?:#\s*\((?:[^()]|\([^()]*\))*\)\s*)?([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)?\(", re.M)
BIND_RE = re.compile(r"\bbind\s+[\w.]+\s+([A-Za-z_]\w*)")
KEYWORDS = {"module", "begin", "end", "if", "else", "for", "foreach", "while", "case", "assign", "always", "initial",
            "function", "task", "return", "wait", "repeat", "fork", "assert", "assume", "cover", "property", "sequence",
            "class", "new", "super", "this", "input", "output", "inout", "logic", "wire", "reg", "bit", "int"}


def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def walk(roots, exts=SRC_EXT):
    for root in roots:
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.endswith(SKIP_SUFFIX) and not x.startswith(".")]
            for f in files:
                if exts is None or f.endswith(exts):
                    yield os.path.join(d, f)


def read(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def build_index(roots):
    defs = defaultdict(list)       # name -> [(kind, file, line)]
    info = {}                      # file -> {"defs", "imports", "scopes", "includes", "insts"}
    by_base = defaultdict(list)    # basename -> [file]
    for p in walk(roots):
        by_base[os.path.basename(p)].append(p)
        t = strip_comments(read(p))
        ds = []
        for m in DEF_RE.finditer(t):
            ln = t.count("\n", 0, m.start()) + 1
            defs[m.group(2)].append((m.group(1), p, ln))
            ds.append(m.group(2))
        info[p] = {"defs": ds, "imports": set(IMPORT_RE.findall(t)), "scopes": set(SCOPE_RE.findall(t)),
                   "includes": INCLUDE_RE.findall(t),
                   "insts": {m.group(1) for m in INST_RE.finditer(t) if m.group(1) not in KEYWORDS}
                   | set(BIND_RE.findall(t))}
    return defs, info, by_base


def cmd_files(a):
    rx = re.compile(a.pattern) if a.regex else None
    n = 0
    for p in walk(a.root, exts=None):
        if (rx and rx.search(p)) or (not rx and fnmatch.fnmatch(os.path.basename(p), a.pattern)):
            print(p)
            n += 1
    print(f"# {n} file(s)", file=sys.stderr)
    return 0 if n else 1


def cmd_def(a):
    defs, _, _ = build_index(a.root)
    hits = [h for h in defs.get(a.name, []) if not a.kind or h[0] == a.kind]
    for kind, f, ln in hits:
        print(f"{f}:{ln}: {kind} {a.name}")
    if len(hits) > 1:
        print(f"# warning: {a.name} defined {len(hits)} times; the filelist must pick one", file=sys.stderr)
    return 0 if hits else 1


def cmd_refs(a):
    rx = re.compile(r"\b" + re.escape(a.name) + r"\b")
    n = 0
    for p in walk(a.root):
        for i, line in enumerate(strip_comments(read(p)).splitlines(), 1):
            if rx.search(line):
                print(f"{p}:{i}: {line.strip()[:160]}")
                n += 1
    print(f"# {n} reference(s)", file=sys.stderr)
    return 0 if n else 1


def resolve_includes(files, by_base, info_cache=None):
    """Return (incdirs, included_files, unresolved) following `include recursively."""
    incdirs, included, unresolved = [], set(), set()
    todo = list(files)
    seen = set()
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        incs = (info_cache[f]["includes"] if info_cache and f in info_cache
                else INCLUDE_RE.findall(strip_comments(read(f))))
        for inc in incs:
            base = os.path.basename(inc)
            cands = by_base.get(base, [])
            local = os.path.join(os.path.dirname(f), inc)
            if os.path.exists(local):
                cands = [local] + [c for c in cands if os.path.abspath(c) != os.path.abspath(local)]
            if not cands:
                if base not in ("uvm_macros.svh",):
                    unresolved.add(inc)
                continue
            hit = cands[0]
            d = os.path.dirname(os.path.abspath(hit))
            sub = os.path.dirname(inc)
            if sub and d.endswith(sub):
                d = d[: -len(sub)].rstrip(os.sep)
            if d not in incdirs:
                incdirs.append(d)
            included.add(os.path.abspath(hit))
            todo.append(hit)
    return incdirs, included, unresolved


def cmd_incdirs(a):
    _, info, by_base = build_index(a.root)
    incdirs, _, unresolved = resolve_includes(a.files, by_base, info)
    for d in incdirs:
        print(f"+incdir+{d}")
    for u in sorted(unresolved):
        print(f"# unresolved include: {u}", file=sys.stderr)
    return 0 if not unresolved else 1


def fmt(path, a):
    p = os.path.abspath(path)
    if a.env_prefix:
        var, _, base = a.env_prefix.partition("=")
        base = os.path.abspath(base)
        if p.startswith(base + os.sep) or p == base:
            return "${" + var + "}" + p[len(base):]
    return os.path.relpath(p, a.rel_to) if a.rel_to else p


def cmd_filelist(a):
    defs, info, by_base = build_index(a.root)
    if a.top not in defs:
        sys.exit(f"top {a.top!r} not defined under {a.root}")
    owner = {}
    dup = []
    for name, hits in defs.items():
        files = sorted({h[1] for h in hits})
        if len(files) > 1:
            dup.append((name, files))
        owner[name] = files[0]
    # files that are only ever `include-d are not compiled on their own
    _, included_all, _ = resolve_includes(list(info.keys()), by_base, info)

    def deps(f):
        i = info[f]
        names = i["imports"] | i["scopes"] | i["insts"]
        out = []
        for n in names:
            g = owner.get(n)
            if g and g != f:
                out.append(g)
        # dependencies of included files belong to the including file
        _, inc, _ = resolve_includes([f], by_base, info)
        for h in inc:
            hi = info.get(h) or info.get(os.path.relpath(h)) or {}
            for n in hi.get("imports", set()) | hi.get("scopes", set()):
                g = owner.get(n)
                if g and g != f and os.path.abspath(g) not in inc:
                    out.append(g)
        return out

    order, state, unresolved = [], {}, set()

    def visit(f, stack):
        if state.get(f) == 2:
            return
        if state.get(f) == 1:
            print(f"# warning: dependency cycle through {f}", file=sys.stderr)
            return
        state[f] = 1
        for g in sorted(set(deps(f))):
            if os.path.abspath(g) in included_all and g not in (owner.get(a.top),):
                continue
            visit(g, stack + [f])
        state[f] = 2
        order.append(f)

    top_file = owner[a.top]
    visit(top_file, [])
    for extra in a.also or []:                       # bind files etc.: nothing instantiates them
        if extra not in info:
            extra = next((f for f in info if os.path.abspath(f) == os.path.abspath(extra)), extra)
        if extra in info:
            visit(extra, [])
        else:
            print(f"# warning: --also {extra} not found under the roots", file=sys.stderr)
    for f in order:
        for n in info[f]["imports"]:
            if n not in owner and n not in ("uvm_pkg",):
                unresolved.add(n)
    incdirs, _, unres_inc = resolve_includes(order, by_base, info)
    lines = [f"// filelist for top {a.top}: generated by dv-script-writer/locate.py (review, then compile)"]
    lines += [f"+incdir+{fmt(d, a)}" for d in incdirs]
    lines += [fmt(f, a) for f in order if os.path.abspath(f) not in included_all or f == top_file]
    text = "\n".join(lines) + "\n"
    if a.o:
        if not os.path.basename(a.o).startswith("ftel_"):
            print(f"warn: {os.path.basename(a.o)} does not follow the ftel_ file-name prefix (e.g. ftel_<ip>.f)",
                  file=sys.stderr)
        os.makedirs(os.path.dirname(os.path.abspath(a.o)) or ".", exist_ok=True)
        open(a.o, "w").write(text)
        print(f"wrote {a.o}: {len(order)} file(s), {len(incdirs)} incdir(s)")
    else:
        sys.stdout.write(text)
    for name, files in dup:
        if any(f in order for f in files):
            print(f"# warning: {name} defined in several files; using {files[0]} (others: {', '.join(files[1:])})",
                  file=sys.stderr)
    for u in sorted(unresolved):
        print(f"# unresolved import: {u}", file=sys.stderr)
    for u in sorted(unres_inc):
        print(f"# unresolved include: {u}", file=sys.stderr)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("files")
    p.add_argument("pattern")
    p.add_argument("--regex", action="store_true")
    p = sub.add_parser("def")
    p.add_argument("name")
    p.add_argument("--kind", choices=["module", "interface", "package", "program", "checker", "class"])
    p = sub.add_parser("refs")
    p.add_argument("name")
    p = sub.add_parser("incdirs")
    p.add_argument("files", nargs="+")
    p = sub.add_parser("filelist")
    p.add_argument("--top", required=True)
    p.add_argument("-o")
    p.add_argument("--rel-to")
    p.add_argument("--env-prefix", help="VAR=/abs/path: write paths under /abs/path as ${VAR}/…")
    p.add_argument("--also", nargs="+", help="extra files nothing instantiates (bind files, SVA bind): "
                                              "added with their dependencies")
    for sp in sub.choices.values():
        sp.add_argument("--root", nargs="+", default=["."])
    a = ap.parse_args()
    return {"files": cmd_files, "def": cmd_def, "refs": cmd_refs, "incdirs": cmd_incdirs,
            "filelist": cmd_filelist}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
