#!/usr/bin/env python3
"""Best-effort converter: UCIS XML coverage export → normalised coverage CSV (cov_common.py format).

Usage:
    python ucis_to_csv.py merged_ucis.xml -o merged_cov.csv [--include REGEX] [--debug]

UCIS (Accellera Unified Coverage Interoperability Standard) XML is exportable from the major
simulators' coverage tools. Vendors differ in details, so this parser matches elements by tag
suffix and ignores namespaces:
  covergroup scopes : *covergroupCoverage, *cgInstance, *cgId
  items             : *coverpoint, *cross  (attribute name)
  bins              : *coverpointBin, *crossBin  (attribute name), hit count from the first descendant
                      carrying a coverageCount attribute; at_least from an atLeast/goal attribute if present
  cover properties  : *assertionCoverage/*cover* elements with coverageCount
  code coverage     : elements whose tag mentions fsm / branch / statement / condition / toggle and that carry a
                      coverageCount (kind fsm / branch / line / cond / toggle); rtl_ref is filled from file/line
                      attributes when the export has them (UCIS sourceFiles ids are resolved when present)
ALWAYS sanity-check the result against the tool's own summary (total bins and % per covergroup)
before trusting the ranking. If your export is not UCIS, write the CSV from the tool's text/CSV
report with a small script; the CSV header is all the other scripts need.
"""
import argparse
import csv
import re
import sys
import xml.etree.ElementTree as ET


def local(tag):
    return tag.rsplit("}", 1)[-1]


def count_of(el):
    for d in el.iter():
        for k, v in d.attrib.items():
            if local(k) == "coverageCount":
                try:
                    return int(float(v))
                except ValueError:
                    return 0
    return 0


def goal_of(el):
    for d in el.iter():
        for k, v in d.attrib.items():
            if local(k) in ("atLeast", "at_least", "goal"):
                try:
                    return max(1, int(float(v)))
                except ValueError:
                    pass
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xml")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--include", help="only groups whose path matches this regex")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()

    root = ET.parse(a.xml).getroot()
    rows = []
    files = {}
    for el in root.iter():
        if local(el.tag).lower().startswith("sourcefile"):
            fid = el.attrib.get("id") or el.attrib.get("fileId")
            fname = el.attrib.get("fileName") or el.attrib.get("name")
            if fid and fname:
                files[fid] = fname
    CODE_KIND = (("fsm", "fsm"), ("branch", "branch"), ("statement", "line"), ("condition", "cond"),
                 ("expression", "cond"), ("toggle", "toggle"))

    def rtl_ref(el):
        for d in el.iter():
            at = {local(k): v for k, v in d.attrib.items()}
            if "line" in at and ("file" in at or "fileId" in at or "file_id" in at):
                f = at.get("file") or at.get("fileId") or at.get("file_id")
                return f"{files.get(f, f)}:{at['line']}"
        return ""
    inc = re.compile(a.include) if a.include else None

    def walk(el, path):
        t = local(el.tag)
        name = el.attrib.get("name") or el.attrib.get("alias") or ""
        if t.endswith(("covergroupCoverage", "cgInstance", "cgId", "instanceCoverages", "scope")) and name:
            path = path + [name]
        if t in ("coverpoint", "cross") or t.endswith(("Coverpoint", "Cross")) and name:
            item = name
            for b in el.iter():
                bt = local(b.tag)
                if bt.endswith(("coverpointBin", "crossBin")):
                    group = ".".join(path) or "?"
                    if inc and not inc.search(group):
                        continue
                    kind = "cross" if bt.endswith("crossBin") or t.lower().endswith("cross") else "bin"
                    btype = (b.attrib.get("type") or "").lower()
                    if btype in ("ignore", "illegal"):
                        continue
                    rows.append({"group": group, "item": item, "bin": b.attrib.get("name", "?"),
                                 "hits": count_of(b), "at_least": goal_of(b), "weight": 1, "kind": kind, "rtl_ref": ""})
            return
        tl = t.lower()
        ck = next((k for frag, k in CODE_KIND if frag in tl), None)
        if ck and any(local(k_) == "coverageCount" for k_ in el.attrib) and not tl.endswith("coverage"):
            group = ".".join(path) or "?"
            if not inc or inc.search(group):
                rows.append({"group": group, "item": f"{ck}:{name or t}", "bin": el.attrib.get("alias") or name or t,
                             "hits": count_of(el), "at_least": 1, "weight": 1, "kind": ck, "rtl_ref": rtl_ref(el)})
            return
        if "assertion" in t.lower() or (t.lower().startswith("cover") and "Bin" not in t and name and
                                        any(local(k) == "coverageCount" for d in el.iter() for k in d.attrib)):
            if "cover" in (el.attrib.get("kind", "") + t).lower():
                rows.append({"group": ".".join(path) or "sva", "item": name, "bin": "*",
                             "hits": count_of(el), "at_least": 1, "weight": 1, "kind": "cover", "rtl_ref": ""})
                return
        for c in el:
            walk(c, path)

    walk(root, [])
    if not rows:
        sys.exit("no coverpoint/cross bins found: export format not recognised; use --debug and adapt")
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["group", "item", "bin", "hits", "at_least", "weight", "kind", "rtl_ref"])
        w.writeheader()
        w.writerows(rows)
    groups = {r["group"] for r in rows}
    print(f"wrote {a.out}: {len(rows)} bins in {len(groups)} group(s)")
    if a.debug:
        for g in sorted(groups):
            gb = [r for r in rows if r["group"] == g]
            hit = sum(r["hits"] >= r["at_least"] for r in gb)
            print(f"  {g}: {hit}/{len(gb)} bins hit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
