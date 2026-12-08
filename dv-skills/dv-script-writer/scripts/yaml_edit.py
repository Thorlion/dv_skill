#!/usr/bin/env python3
"""Comment- and order-preserving YAML editor with path selectors. Shows a diff; writes only with --write.

Usage:
    python yaml_edit.py FILE get    PATH
    python yaml_edit.py FILE set    PATH VALUE   [--str] [--write]
    python yaml_edit.py FILE append PATH VALUE   [--str] [--write]
    python yaml_edit.py FILE delete PATH                 [--write]
    python yaml_edit.py FILE merge  PATCH.yaml           [--write]     # deep-merge a YAML fragment

PATH syntax (dots between keys, brackets for list items):
    vcs.compile.defines                     a key
    suites.nightly.entries[2].seeds         list index
    suites.nightly.entries[seq=uart_fifo_seq].seeds   first list item whose key 'seq' equals the value
VALUE is parsed as YAML ("20" → int, "[a, b]" → list, "{seq: x, seeds: 3}" → map) unless --str.

Without --write the unified diff is printed and nothing changes (SCR-03). With --write the file is replaced
atomically and a .bak copy is kept. Requires ruamel.yaml (pip install ruamel.yaml), which preserves comments,
key order and quoting. With plain PyYAML, comments would be lost, so the script refuses unless
--allow-comment-loss is given.

Files owned by other skills are refused (they are edited only through their owner's workflow):
  dv/plan/*_testplan.yaml (dv-testplan) · dv/cov/waivers.yaml, dv/cov/vplan_sync_*.yaml (dv-cov-closure)
  dv/spec/* (dv-spec-reader). Override only when acting as that owner: --owner <skill-name>.
"""
import argparse
import difflib
import fnmatch
import io
import os
import re
import shutil
import sys
import tempfile

PROTECTED = [("*/dv/plan/*_testplan.yaml", "dv-testplan"), ("*/dv/cov/waivers.yaml", "dv-cov-closure"),
             ("*/dv/cov/vplan_sync_*.yaml", "dv-cov-closure"), ("*/dv/spec/*", "dv-spec-reader")]
TOKEN = re.compile(r"([^.\[\]]+)|\[(\d+)\]|\[([^=\]]+)=([^\]]*)\]")


def owner_of(path):
    p = "/" + os.path.abspath(path).lstrip("/")
    for pat, owner in PROTECTED:
        if fnmatch.fnmatch(p, pat):
            return owner
    return None


def parse_path(path):
    out, pos = [], 0
    while pos < len(path):
        if path[pos] == ".":
            pos += 1
            continue
        m = TOKEN.match(path, pos)
        if not m:
            sys.exit(f"bad path near {path[pos:]!r}")
        if m.group(1) is not None:
            out.append(("key", m.group(1)))
        elif m.group(2) is not None:
            out.append(("idx", int(m.group(2))))
        else:
            out.append(("sel", (m.group(3).strip(), m.group(4).strip())))
        pos = m.end()
    if not out:
        sys.exit("empty path")
    return out


def step(node, tok, create=False):
    kind, val = tok
    if kind == "key":
        if not isinstance(node, dict):
            raise KeyError(f"{val!r}: parent is not a mapping")
        if val not in node:
            if create:
                node[val] = {}
            else:
                raise KeyError(f"no key {val!r} (have: {', '.join(map(str, node.keys()))})")
        return node[val]
    if not isinstance(node, list):
        raise KeyError(f"{tok}: parent is not a list")
    if kind == "idx":
        if val >= len(node):
            raise KeyError(f"index {val} out of range (len {len(node)})")
        return node[val]
    k, want = val
    for item in node:
        if isinstance(item, dict) and str(item.get(k)) == want:
            return item
    raise KeyError(f"no list item with {k}={want}")


def parent_and_last(root, toks, create=False):
    node = root
    for t in toks[:-1]:
        node = step(node, t, create)
    return node, toks[-1]


def locate_index(parent, last):
    kind, val = last
    if kind == "key":
        return val
    if kind == "idx":
        return val
    k, want = val
    for i, item in enumerate(parent):
        if isinstance(item, dict) and str(item.get(k)) == want:
            return i
    raise KeyError(f"no list item with {k}={want}")


def deep_merge(dst, src):
    for k, v in src.items():
        if k in dst and isinstance(dst[k], dict) and isinstance(v, dict):
            deep_merge(dst[k], v)
        else:
            dst[k] = v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("op", choices=["get", "set", "append", "delete", "merge"])
    ap.add_argument("path", nargs="?")
    ap.add_argument("value", nargs="?")
    ap.add_argument("--str", action="store_true", help="treat VALUE as a plain string")
    ap.add_argument("--write", action="store_true", help="apply the change (default: show diff only)")
    ap.add_argument("--owner", help="acting as the owning skill of a protected file")
    ap.add_argument("--allow-comment-loss", action="store_true")
    a = ap.parse_args()

    try:
        from ruamel.yaml import YAML
        yml = YAML()
        yml.preserve_quotes = True
        yml.width = 4096
        yml.indent(mapping=2, sequence=4, offset=2)

        def load(text):
            return yml.load(text)

        def dump(obj):
            buf = io.StringIO()
            yml.dump(obj, buf)
            return buf.getvalue()

        def parse_value(text):
            return yml.load(text)          # round-trip load keeps flow style ({…} / […]) of the value
    except ImportError:
        if not a.allow_comment_loss and a.op != "get":
            sys.exit("ruamel.yaml not installed (pip install ruamel.yaml). PyYAML would drop comments; "
                     "rerun with --allow-comment-loss only if that is acceptable")
        import yaml as pyyaml

        def load(text):
            return pyyaml.safe_load(text)

        def dump(obj):
            return pyyaml.safe_dump(obj, sort_keys=False, allow_unicode=True)

        def parse_value(text):
            return pyyaml.safe_load(text)

    if a.op != "get":
        own = owner_of(a.file)
        if own and a.owner != own:
            sys.exit(f"{a.file} is owned by {own}; edit it through that skill's workflow "
                     f"(or pass --owner {own} when acting as {own})")

    original = open(a.file, encoding="utf-8").read() if os.path.exists(a.file) else ""
    data = load(original) if original.strip() else {}
    if data is None:
        data = {}

    try:
        if a.op == "get":
            node = data
            for t in parse_path(a.path):
                node = step(node, t)
            print(dump(node).rstrip() if isinstance(node, (dict, list)) else node)
            return 0
        if a.op == "merge":
            if not a.path:
                sys.exit("merge needs PATCH.yaml")
            patch = parse_value(open(a.path, encoding="utf-8").read()) or {}
            if not isinstance(patch, dict) or not isinstance(data, dict):
                sys.exit("merge needs mappings on both sides")
            deep_merge(data, patch)
        else:
            if not a.path:
                sys.exit(f"{a.op} needs PATH")
            toks = parse_path(a.path)
            if a.op in ("set", "append") and a.value is None:
                sys.exit(f"{a.op} needs VALUE")
            val = a.value if a.str or a.value is None else parse_value(a.value)
            parent, last = parent_and_last(data, toks, create=(a.op == "set"))
            if a.op == "set":
                parent[locate_index(parent, last)] = val
            elif a.op == "append":
                tgt = step(parent, last, create=False) if (last[0] != "key" or last[1] in parent) else None
                if tgt is None:
                    parent[last[1]] = [val]
                elif not isinstance(tgt, list):
                    sys.exit(f"{a.path} is not a list")
                else:
                    tgt.append(val)
            elif a.op == "delete":
                del parent[locate_index(parent, last)]
    except KeyError as e:
        sys.exit(f"path error: {e.args[0]}")

    new = dump(data)
    diff = list(difflib.unified_diff(original.splitlines(True), new.splitlines(True),
                                     fromfile=a.file, tofile=a.file + " (new)"))
    if not diff:
        print("no change")
        return 0
    sys.stdout.writelines(diff)
    if not a.write:
        print("\n(dry run: nothing written; add --write to apply)")
        return 0
    if os.path.exists(a.file):
        shutil.copy2(a.file, a.file + ".bak")
    d = os.path.dirname(os.path.abspath(a.file))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".yaml_edit_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(new)
    os.replace(tmp, a.file)
    print(f"\nwritten: {a.file} (backup {a.file}.bak)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
