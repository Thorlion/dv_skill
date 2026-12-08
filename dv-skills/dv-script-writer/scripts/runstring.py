#!/usr/bin/env python3
"""Build (and optionally execute) VCS / frun runstrings from dv/scripts/sim_config.yaml.

Usage:
    python runstring.py --config dv/scripts/sim_config.yaml compile [--cov] [--fsdb] [--exec]
    python runstring.py --config … run --seq uart_smoke_seq [--seed 1234] [--cov] [--fsdb] [--extra "+NUM_TXN=10"] [--exec]
    python runstring.py --config … merge [--exec]          # urg coverage merge (VCS)
    python runstring.py --config … show                    # print all three for review

Default is PRINT ONLY (the command is shown, nothing runs). --exec runs it from project_root, creating the
build/run directory first, and returns the tool's exit code. Every executed command is appended to
<project_root>/sim/cmd_history.log with a timestamp (reproducibility, SCR-04).
With runner: frun the run command uses the project runner template; compile/merge are frun's business.
"""
import argparse
import datetime as dt
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sw_common import ConfigError, load_config, run_cmd, urg_merge_cmd, vcs_compile_cmd  # noqa: E402


def execute(cfg, cmd, mkdir=None):
    root = cfg["_root"]
    if mkdir:
        os.makedirs(os.path.join(root, mkdir), exist_ok=True)
    os.makedirs(os.path.join(root, "sim"), exist_ok=True)
    with open(os.path.join(root, "sim", "cmd_history.log"), "a") as fh:
        fh.write(f"{dt.datetime.now().isoformat(timespec='seconds')}  cwd={root}  {cmd}\n")
    return subprocess.call(cmd, shell=True, cwd=root)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("compile", "run", "merge", "show"):
        p = sub.add_parser(name)
        p.add_argument("--exec", action="store_true", help="run the command (default: print only)")
        if name in ("compile", "run", "show"):
            p.add_argument("--cov", action="store_true")
            p.add_argument("--fsdb", action="store_true")
        if name in ("run", "show"):
            p.add_argument("--seq", default=None)
            p.add_argument("--seed", type=int, default=None, help="default: a fresh random seed (printed)")
            p.add_argument("--extra", default="", help="extra plusargs, e.g. '+NUM_TXN=10'")
    a = ap.parse_args()
    try:
        cfg = load_config(a.config)
    except ConfigError as e:
        sys.exit(f"config error: {e}")

    seed = getattr(a, "seed", None)
    if seed is None:
        seed = random.randrange(1, 2 ** 31 - 1)
    seq = getattr(a, "seq", None) or f"{cfg['ip']}_smoke_seq"

    if a.cmd == "show":
        if cfg["runner"] == "vcs":
            print("# compile\n" + vcs_compile_cmd(cfg, a.cov, a.fsdb)[0])
        print(f"# run (seed {seed})\n" + run_cmd(cfg, seq, seed, a.cov, a.fsdb, a.extra)[0])
        if cfg["runner"] == "vcs":
            print("# merge\n" + urg_merge_cmd(cfg))
        return 0
    if a.cmd == "compile":
        if cfg["runner"] != "vcs":
            sys.exit("runner is frun: compilation is handled by frun")
        cmd, build = vcs_compile_cmd(cfg, a.cov, a.fsdb)
        print(cmd)
        return execute(cfg, cmd, build) if a.exec else 0
    if a.cmd == "run":
        cmd, run_dir, log = run_cmd(cfg, seq, seed, a.cov, a.fsdb, a.extra)
        print(f"# seed {seed}  log {log}")
        print(cmd)
        return execute(cfg, cmd, run_dir) if a.exec else 0
    if a.cmd == "merge":
        if cfg["runner"] != "vcs":
            sys.exit("runner is frun: use the project's coverage merge flow")
        cmd = urg_merge_cmd(cfg)
        print(cmd)
        return execute(cfg, cmd) if a.exec else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
