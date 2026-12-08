#!/usr/bin/env python3
"""Scaffold a protocol VIP from the generic valid/ready template.

Usage:
    python new_vip.py --proto spi --out dv/vip [--force]

Creates dv/vip/spi_vip/ with ftel_spi_if.sv, ftel_spi_pkg.sv, ftel_spi_*.svh and tb/ (loopback).
Placeholders {{proto}} / {{PROTO}} and the PROTO file-name prefix are replaced.
The result compiles as a working valid/ready VIP; you then rewrite the signal-level parts for
the real protocol (see SKILL.md "Adapting the template").
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "template")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--proto", required=True, help="protocol name, lower-case SV identifier (apb, axi4l, spi, ...)")
    ap.add_argument("--out", default="dv/vip")
    ap.add_argument("--force", action="store_true", help="overwrite existing files")
    a = ap.parse_args()

    proto = a.proto.lower()
    if not re.fullmatch(r"[a-z][a-z0-9_]*", proto):
        sys.exit(f"--proto {a.proto!r} must be a lower-case SV identifier")
    dest = os.path.join(a.out, f"{proto}_vip")
    written = 0
    for root, _, files in os.walk(TEMPLATE):
        rel = os.path.relpath(root, TEMPLATE)
        for fn in sorted(files):
            src = os.path.join(root, fn)
            out_name = fn.replace("PROTO", proto, 1)   # ftel_PROTO_x.svh -> ftel_<proto>_x.svh
            dst = os.path.normpath(os.path.join(dest, rel, out_name))
            if os.path.exists(dst) and not a.force:
                sys.exit(f"{dst} exists; refusing to overwrite (use --force)")
            with open(src, encoding="utf-8") as fh:
                txt = fh.read()
            txt = txt.replace("{{proto}}", proto).replace("{{PROTO}}", proto.upper())
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(txt)
            written += 1
            print(f"  {dst}")
    print(f"{written} files written to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
