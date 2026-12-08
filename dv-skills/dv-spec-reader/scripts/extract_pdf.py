#!/usr/bin/env python3
"""Extract a spec PDF into per-page text, tables and register-candidate pages.

Usage:
    python extract_pdf.py spec.pdf dv/spec/extract/ [--pages 30-80]

Outputs:
    pages/pNNNN.txt            text of each page (layout-preserving where possible)
    tables.json                [{"page": n, "index": k, "rows": [[cell, ...], ...]}, ...]
    register_candidates.txt    pages ranked by how much they look like register descriptions

Uses pdfplumber if installed, otherwise falls back to the `pdftotext` CLI (no tables).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

REG_PATTERNS = [
    (re.compile(r"\b(?:offset|address)\s*[:=]?\s*0x[0-9a-f]+", re.I), 3),
    (re.compile(r"\b0x[0-9a-f]{2,}\b", re.I), 1),
    (re.compile(r"\[\s*\d+\s*:\s*\d+\s*\]"), 2),
    (re.compile(r"\bbits?\s+\d+(?:\s*[:\-]\s*\d+)?\b", re.I), 1),
    (re.compile(r"\breset(?:\s+value)?\b", re.I), 2),
    (re.compile(r"\b(?:R/W|RW|RO|WO|W1C|RC|read[- ]only|write[- ]only|write 1 to clear)\b", re.I), 2),
    (re.compile(r"\breserved\b", re.I), 1),
    (re.compile(r"\bregister\b", re.I), 1),
]


def parse_range(spec, n):
    if not spec:
        return list(range(1, n + 1))
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return [p for p in out if 1 <= p <= n]


def score(text):
    s = 0
    for rx, w in REG_PATTERNS:
        s += w * min(len(rx.findall(text)), 20)
    return s


def with_pdfplumber(pdf, outdir, pages_spec):
    import pdfplumber
    texts, tables = {}, []
    with pdfplumber.open(pdf) as doc:
        pages = parse_range(pages_spec, len(doc.pages))
        for pno in pages:
            page = doc.pages[pno - 1]
            try:
                txt = page.extract_text(layout=True) or ""
            except TypeError:
                txt = page.extract_text() or ""
            texts[pno] = txt
            try:
                found = page.extract_tables() or []
                strategy = "lines"
                # Many register tables have no ruling lines: retry by text alignment on register-like pages.
                if not found and score(txt) >= 10:
                    found = page.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"}) or []
                    strategy = "text"
                for k, t in enumerate(found):
                    rows = [[(c or "").replace("\n", " ").strip() for c in row] for row in t]
                    rows = [r for r in rows if any(r)]
                    if rows:
                        tables.append({"page": pno, "index": k, "strategy": strategy, "rows": rows})
            except Exception as e:  # table extraction is best-effort
                print(f"warn: table extraction failed on page {pno}: {e}", file=sys.stderr)
    return texts, tables


def with_pdftotext(pdf, pages_spec):
    exe = shutil.which("pdftotext")
    if not exe:
        sys.exit("Neither pdfplumber nor pdftotext is available. pip install pdfplumber")
    info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout if shutil.which("pdfinfo") else ""
    m = re.search(r"Pages:\s+(\d+)", info)
    n = int(m.group(1)) if m else 9999
    texts = {}
    for pno in parse_range(pages_spec, n):
        r = subprocess.run([exe, "-layout", "-f", str(pno), "-l", str(pno), pdf, "-"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            break
        texts[pno] = r.stdout
    return texts, []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("outdir")
    ap.add_argument("--pages", help="page range, e.g. 30-80,95")
    a = ap.parse_args()

    os.makedirs(os.path.join(a.outdir, "pages"), exist_ok=True)
    try:
        texts, tables = with_pdfplumber(a.pdf, a.outdir, a.pages)
        engine = "pdfplumber"
    except ImportError:
        texts, tables = with_pdftotext(a.pdf, a.pages)
        engine = "pdftotext (no tables)"

    for pno, txt in texts.items():
        with open(os.path.join(a.outdir, "pages", f"p{pno:04d}.txt"), "w", encoding="utf-8") as fh:
            fh.write(txt)
    with open(os.path.join(a.outdir, "tables.json"), "w", encoding="utf-8") as fh:
        json.dump(tables, fh, indent=1)

    ranked = sorted(((score(t), p) for p, t in texts.items()), reverse=True)
    with open(os.path.join(a.outdir, "register_candidates.txt"), "w", encoding="utf-8") as fh:
        fh.write("# score  page   (higher = more register-like; read these first)\n")
        for s, p in ranked:
            if s >= 10:
                fh.write(f"{s:6d}  p{p:04d}\n")
    empty = [p for p, t in texts.items() if len(t.strip()) < 20]
    print(f"engine={engine} pages={len(texts)} tables={len(tables)} "
          f"register_candidate_pages={sum(1 for s, _ in ranked if s >= 10)}")
    if empty:
        print(f"warn: {len(empty)} page(s) have almost no text (scanned images?): "
              f"{empty[:15]}{' …' if len(empty) > 15 else ''}. View them as images")
    return 0


if __name__ == "__main__":
    sys.exit(main())
