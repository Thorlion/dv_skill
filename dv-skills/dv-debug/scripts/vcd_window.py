#!/usr/bin/env python3
"""Read a VCD around a failure time and print the value changes of selected signals.

Usage:
    python vcd_window.py wave.vcd --list [--signals REGEX]
    python vcd_window.py wave.vcd --signals "u_dut\\.(state_q|fifo_cnt_q)|csr_if\\.(valid|ready)" \
        --from 1150ns --to 1250ns [--csv out.csv] [--max-changes 2000]
    python vcd_window.py wave.vcd --signals "..." --at 1205ns

* REGEX is matched (re.search) against the full dotted hierarchical name.
* Times accept units (fs ps ns us ms s) or raw VCD ticks.
* Values: vectors print as hex when they hold no x/z, otherwise binary.
* Streams the file and stops after --to, so large dumps are fine.
FSDB: convert first with your vendor's fsdb-to-vcd utility, limited to the scopes and time window you
need (full-chip conversions are huge).
"""
import argparse
import csv
import re
import sys

UNIT = {"fs": 1e-15, "ps": 1e-12, "ns": 1e-9, "us": 1e-6, "ms": 1e-3, "s": 1.0}


def parse_time(s, tick_s):
    if s is None:
        return None
    m = re.fullmatch(r"\s*([\d.]+)\s*(fs|ps|ns|us|ms|s)?\s*", s)
    if not m:
        sys.exit(f"bad time {s!r}")
    v = float(m.group(1))
    return int(round(v * UNIT[m.group(2)] / tick_s)) if m.group(2) else int(v)


def fmt_val(v, width):
    if v is None:
        return "?"
    if width == 1 or v.startswith("r"):
        return v.lstrip("r")
    if re.search(r"[xzXZ]", v):
        return "b" + v
    return f"0x{int(v, 2):0{(width + 3) // 4}x}"


def tokens(fh):
    for line in fh:
        for t in line.split():
            yield t


def read_header(tok):
    scope, sigs, tick = [], {}, 1e-9
    for t in tok:
        if t == "$scope":
            next(tok)
            scope.append(next(tok))
            next(tok)  # $end
        elif t == "$upscope":
            scope.pop()
            next(tok)
        elif t == "$var":
            _typ, width, ident, name = next(tok), int(next(tok)), next(tok), next(tok)
            rest = next(tok)
            while rest != "$end":
                name += rest if rest.startswith("[") else ""
                rest = next(tok)
            full = ".".join(scope + [name])
            sigs.setdefault(ident, []).append((full, width))
        elif t == "$timescale":
            spec = ""
            nt = next(tok)
            while nt != "$end":
                spec += nt
                nt = next(tok)
            m = re.fullmatch(r"(\d+)(fs|ps|ns|us|ms|s)", spec)
            if m:
                tick = int(m.group(1)) * UNIT[m.group(2)]
        elif t in ("$comment", "$date", "$version"):
            for nt in tok:
                if nt == "$end":
                    break
        elif t == "$enddefinitions":
            next(tok)
            return sigs, tick
    raise SystemExit("no $enddefinitions in VCD header")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vcd")
    ap.add_argument("--signals", default=".*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--from", dest="t0")
    ap.add_argument("--to", dest="t1")
    ap.add_argument("--at")
    ap.add_argument("--csv")
    ap.add_argument("--max-changes", type=int, default=5000)
    a = ap.parse_args()

    fh = open(a.vcd, errors="replace")
    tok = tokens(fh)
    sigs, tick = read_header(tok)
    rx = re.compile(a.signals)
    sel = {i: [(n, w) for n, w in lst if rx.search(n)] for i, lst in sigs.items()}
    sel = {i: v for i, v in sel.items() if v}
    if a.list:
        for i, lst in sorted(sel.items(), key=lambda kv: kv[1][0][0]):
            for n, w in lst:
                print(f"{n}  [{w}]")
        print(f"{sum(len(v) for v in sel.values())} signal(s); timescale {tick:g}s per tick")
        return 0
    if not sel:
        sys.exit(f"no signal matches {a.signals!r}; use --list")
    if a.at:
        t0 = t1 = parse_time(a.at, tick)
    else:
        t0 = parse_time(a.t0, tick) or 0
        t1 = parse_time(a.t1, tick)
    cur = {i: None for i in sel}
    changes = []
    now = 0
    started = False

    def snapshot():
        for i in sel:
            for n, w in sel[i]:
                changes.append((t0, n, fmt_val(cur[i], w), "initial"))

    for t in tok:
        c = t[0]
        if c == "#":
            now = int(t[1:])
            if not started and now >= t0:
                snapshot()
                started = True
            if t1 is not None and now > t1:
                break
            continue
        if c == "$":
            if t == "$comment":
                for nt in tok:
                    if nt == "$end":
                        break
            continue
        if c in "bBrR":
            val, ident = t[1:], next(tok)
            val = ("r" + val) if c in "rR" else val
        elif c in "01xzXZ":
            val, ident = c, t[1:]
        else:
            continue
        if ident in cur:
            cur[ident] = val
            if started and now >= t0 and not (a.at and now > t0):
                for n, w in sel[ident]:
                    changes.append((now, n, fmt_val(val, w), "change"))
                    if len(changes) >= a.max_changes:
                        break
        if len(changes) >= a.max_changes:
            print(f"warn: stopped at --max-changes {a.max_changes}", file=sys.stderr)
            break
    if not started:
        snapshot()

    unit_ns = tick / 1e-9
    if a.at:
        latest = {}
        for tm, n, v, _ in changes:
            latest[n] = v
        for n in sorted(latest):
            print(f"{n:<60} {latest[n]}")
    else:
        print(f"{'time(ticks)':>12} {'time(ns)':>10}  {'signal':<55} value")
        for tm, n, v, k in changes:
            print(f"{tm:>12} {tm * unit_ns:>10.3f}  {n:<55} {v}{'  (value at window start)' if k == 'initial' else ''}")
    if a.csv:
        with open(a.csv, "w", newline="") as out:
            w = csv.writer(out)
            w.writerow(["time_ticks", "time_ns", "signal", "value", "kind"])
            for tm, n, v, k in changes:
                w.writerow([tm, f"{tm * unit_ns:.3f}", n, v, k])
    return 0


if __name__ == "__main__":
    sys.exit(main())
