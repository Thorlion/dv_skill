#!/usr/bin/env python3
"""Scaffold the IP env, tests and tb from templates, and generate the RAL from csr.json.

Usage:
    python new_env.py --ip uart --bus apb --dut uart_top --dv-root dv [--csr dv/spec/csr.json] [--force]

Writes:
    <dv-root>/env/<ip>_env/   env pkg, cfg, adapter, scoreboard, vseqr, env, base sequence (helpers) + seq macros, smoke + CSR sequences (+ RAL)
    <dv-root>/tests/          ftel_<ip>_test_pkg.sv (the single <ip>_base_test; scenarios run via +SEQ=)
    <dv-root>/tb/             tb_top, probe_if, harness (owns interfaces + config_db), harness bind, ftel_<ip>_tb.f
The CSR bus VIP must already exist at <dv-root>/vip/<bus>_vip (from dv-vip-builder).
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "template")
DEST = {"env": os.path.join("env", "{ip}_env"), "tests": "tests", "tb": "tb"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", required=True)
    ap.add_argument("--bus", required=True, help="CSR bus VIP name (dv/vip/<bus>_vip)")
    ap.add_argument("--dut", required=True, help="DUT top module name")
    ap.add_argument("--dv-root", default="dv")
    ap.add_argument("--csr", help="csr.json; if given, ftel_<ip>_ral_pkg.sv is generated")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    for k in ("ip", "bus", "dut"):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", getattr(a, k)):
            sys.exit(f"--{k} must be an SV identifier")
    ip, bus = a.ip.lower(), a.bus.lower()
    vip = os.path.join(a.dv_root, "vip", f"{bus}_vip", f"ftel_{bus}_pkg.sv")
    if not os.path.exists(vip):
        print(f"warn: {vip} not found. Build the VIP with dv-vip-builder first")

    subs = {"{{ip}}": ip, "{{IP}}": ip.upper(), "{{bus}}": bus, "{{BUS}}": bus.upper(), "{{dut}}": a.dut}
    n = 0
    for sub, dest_t in DEST.items():
        src_dir = os.path.join(TEMPLATE, sub)
        dest_dir = os.path.join(a.dv_root, dest_t.format(ip=ip))
        os.makedirs(dest_dir, exist_ok=True)
        for fn in sorted(os.listdir(src_dir)):
            out = fn.replace("IP", ip, 1)   # ftel_IP_x.svh -> ftel_<ip>_x.svh
            dst = os.path.join(dest_dir, out)
            if os.path.exists(dst) and not a.force:
                sys.exit(f"{dst} exists; refusing to overwrite (use --force)")
            with open(os.path.join(src_dir, fn), encoding="utf-8") as fh:
                txt = fh.read()
            for k, v in subs.items():
                txt = txt.replace(k, v)
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(txt)
            print(f"  {dst}")
            n += 1
    if a.csr:
        out = os.path.join(a.dv_root, "env", f"{ip}_env", f"ftel_{ip}_ral_pkg.sv")
        rc = subprocess.call([sys.executable, os.path.join(HERE, "gen_ral.py"), a.csr, "-o", out])
        if rc == 0:
            n += 1
        else:
            print("RAL not generated (see above); re-run gen_ral.py once csr.json is resolved")
    left = []
    for root, _, files in os.walk(a.dv_root):
        for fn in files:
            if fn.endswith((".sv", ".svh", ".f")):
                p = os.path.join(root, fn)
                with open(p, encoding="utf-8", errors="replace") as fh:
                    c = sum(1 for line in fh if f"TODO({ip.upper()})" in line)
                if c:
                    left.append(f"{p}: {c}")
    print(f"{n} files written. TODO({ip.upper()}) markers to resolve:")
    for x in left:
        print(f"  {x}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
