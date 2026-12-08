"""Lightweight SVA source scanner shared by lint_sva.py and check_sva_cover.py.

Understands both the project macros (`SVA_ASSERT/`SVA_ASSUME/`SVA_COVER(label, prop)) and raw
`label: assert|assume|cover property (...)` syntax. Not a full SV parser: it strips comments,
then balances parentheses to extract each property body.
"""
import re

MACRO_RE = re.compile(r"`SVA_(ASSERT|ASSUME|COVER)\s*\(")
RAW_RE = re.compile(r"(?:\b([A-Za-z_]\w*)\s*:\s*)?\b(assert|assume|cover)\s+property\s*\(")
MODULE_RE = re.compile(r"\b(module|interface|checker)\s+([A-Za-z_]\w*)")
BIND_RE = re.compile(r"\bbind\s+([A-Za-z_][\w.]*)\s+(?:#\s*\(.*?\)\s*)?([A-Za-z_]\w*)\b", re.S)
KIND = {"ASSERT": "assert", "ASSUME": "assume", "COVER": "cover"}


def strip_comments(text):
    """Remove // and /* */ comments but keep line structure (so line numbers stay valid)."""
    def repl(m):
        return re.sub(r"[^\n]", " ", m.group(0))
    text = re.sub(r"/\*.*?\*/", repl, text, flags=re.S)
    return re.sub(r"//[^\n]*", repl, text)


def balanced(text, start):
    """text[start] == '(' → (inner, end_index_after_close)."""
    depth = 0
    for i in range(start, len(text)):
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i + 1
    return text[start + 1:], len(text)


def split_first_arg(inner):
    depth = 0
    for i, c in enumerate(inner):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "," and depth == 0:
            return inner[:i].strip(), inner[i + 1:].strip()
    return inner.strip(), ""


def split_args(inner):
    """Split a macro argument list on top-level commas."""
    out, depth, cur = [], 0, ""
    for c in inner:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
    if cur.strip():
        out.append(cur.strip())
    return out


def line_of(text, idx):
    return text.count("\n", 0, idx) + 1


def scan(path):
    raw = open(path, encoding="utf-8", errors="replace").read()
    text = strip_comments(raw)
    raw_lines = raw.splitlines()
    items = []
    for m in MACRO_RE.finditer(text):
        if text[max(0, m.start() - 8):m.start()].rstrip().endswith("define"):
            continue
        inner, _ = balanced(text, m.end() - 1)
        args = split_args(inner)
        label = args[0] if args else ""
        prop = args[1] if len(args) > 1 else ""
        items.append({"kind": KIND[m.group(1)], "label": label, "prop": prop, "macro": True, "nargs": len(args),
                      "line": line_of(text, m.start()), "file": path})
    for m in RAW_RE.finditer(text):
        # skip raw forms produced inside a `define body
        ln = line_of(text, m.start())
        src_line = raw_lines[ln - 1] if ln - 1 < len(raw_lines) else ""
        if "`define" in src_line or src_line.rstrip().endswith("\\"):
            continue
        inner, _ = balanced(text, m.end() - 1)
        items.append({"kind": m.group(2), "label": m.group(1) or "", "prop": inner.strip(), "macro": False,
                      "line": ln, "file": path})
    for it in items:
        lo = max(0, it["line"] - 6)
        ctx = "\n".join(raw_lines[lo:it["line"]])
        it["context"] = ctx
        it["src_line"] = raw_lines[it["line"] - 1] if it["line"] - 1 < len(raw_lines) else ""
    modules = [(m.group(1), m.group(2), line_of(text, m.start())) for m in MODULE_RE.finditer(text)]
    return {"items": items, "modules": modules, "text": text, "raw": raw}


def binds(path):
    text = strip_comments(open(path, encoding="utf-8", errors="replace").read())
    return [(m.group(1), m.group(2)) for m in BIND_RE.finditer(text)]
