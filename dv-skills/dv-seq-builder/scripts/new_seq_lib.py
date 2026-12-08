#!/usr/bin/env python3
"""Scaffold the sequence library for an IP.

Usage:
    python new_seq_lib.py --ip uart --bus apb --dv-root dv [--force]

Writes <dv-root>/seq/<ip>_seq_lib/ (pkg, seq_base, cfg_seq, example traffic_seq). No test classes:
every root sequence runs with +UVM_TESTNAME=<ip>_base_test +SEQ=<seq>. Requires the env from dv-uvm-env.
"""
import argparse
import os
import re
import sys

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "template")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", required=True)
    ap.add_argument("--bus", required=True)
    ap.add_argument("--dv-root", default="dv")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    for k in ("ip", "bus"):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", getattr(a, k)):
            sys.exit(f"--{k} must be an SV identifier")
    ip, bus = a.ip.lower(), a.bus.lower()
    env_pkg = os.path.join(a.dv_root, "env", f"{ip}_env", f"ftel_{ip}_env_pkg.sv")
    if not os.path.exists(env_pkg):
        print(f"warn: {env_pkg} not found. dv-uvm-env must build the env first")
    subs = {"{{ip}}": ip, "{{IP}}": ip.upper(), "{{bus}}": bus, "{{BUS}}": bus.upper()}
    for fn in sorted(os.listdir(TEMPLATE)):
        out = fn.replace("IP", ip, 1)
        sub = os.path.join("seq", f"{ip}_seq_lib")
        dst = os.path.join(a.dv_root, sub, out)
        if os.path.exists(dst) and not a.force:
            sys.exit(f"{dst} exists; refusing to overwrite (use --force)")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        txt = open(os.path.join(TEMPLATE, fn), encoding="utf-8").read()
        for k, v in subs.items():
            txt = txt.replace(k, v)
        open(dst, "w", encoding="utf-8").write(txt)
        print(f"  {dst}")
    print(f"Add to the filelist (hand-off to dv-uvm-env if it owns the filelist):\n"
          f"  +incdir+seq/{ip}_seq_lib\n  seq/{ip}_seq_lib/ftel_{ip}_seq_lib_pkg.sv   (after the env package, before tb_top)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
