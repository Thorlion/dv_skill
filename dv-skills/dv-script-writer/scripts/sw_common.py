"""Shared helpers for dv-script-writer: sim_config.yaml loading, path/variable expansion, runstring building.

sim_config.yaml (see assets/sim_config_template.yaml) is the single source of tool options. Every command
is built from it, so a flag changes in one place. Placeholders available in strings:
  {ip} {base_test} {seq} {seed} {seq_plusarg} {run_name} and ${ENV_VARS}
"""
import os
import re
import shlex

import yaml

VAR_RE = re.compile(r"\{(\w+)\}")


class ConfigError(Exception):
    pass


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}
    for k in ("ip", "base_test", "runner"):
        if k not in cfg:
            raise ConfigError(f"{path}: missing top-level key '{k}'")
    if cfg["runner"] not in ("vcs", "frun"):
        raise ConfigError(f"{path}: runner must be 'vcs' or 'frun', got {cfg['runner']!r}")
    cfg.setdefault("seq_plusarg", "SEQ")
    root = os.path.expandvars(str(cfg.get("project_root", ".")))
    if "$" in root:
        raise ConfigError(f"project_root {cfg.get('project_root')!r}: environment variable not set")
    cfg["_root"] = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(path)), root)
                                   if not os.path.isabs(root) else root)
    return cfg


def fill(text, **vals):
    """Substitute {placeholders} (unknown ones are left as-is so they are visible) and ${ENV}."""
    text = os.path.expandvars(str(text))
    return VAR_RE.sub(lambda m: str(vals[m.group(1)]) if m.group(1) in vals else m.group(0), text)


def base_vals(cfg, **extra):
    v = {"ip": cfg["ip"], "base_test": cfg["base_test"], "seq_plusarg": cfg["seq_plusarg"]}
    v.update(extra)
    if "seq" in v and "seed" in v:
        v.setdefault("run_name", f"{v['seq']}_{v['seed']}")
    return v


def as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def join(parts):
    return " ".join(p for p in (str(x).strip() for x in parts) if p)


# ----------------------------------------------------------------------------- VCS
def vcs_compile_cmd(cfg, cov=False, fsdb=False):
    v = cfg.get("vcs") or {}
    c = v.get("compile") or {}
    vals = base_vals(cfg)
    build = fill(v.get("build_dir", "sim/build/{ip}"), **vals)
    parts = [c.get("cmd", "vcs")] + as_list(c.get("opts"))
    parts += [f"+define+{d}" for d in as_list(c.get("defines"))]
    parts += [f"+incdir+{d}" for d in as_list(c.get("incdirs"))]
    parts += [f"-f {f}" for f in as_list(c.get("filelists"))]
    parts += [f"-top {t}" for t in as_list(c.get("top"))]
    if cov:
        cv = v.get("coverage") or {}
        parts += [f"-cm {cv.get('metrics', 'line+cond+fsm+tgl+branch+assert')}",
                  f"-cm_dir {fill(cv.get('cm_dir', 'sim/cov/{ip}.vdb'), **vals)}"]
    if fsdb:
        parts += as_list((v.get("fsdb") or {}).get("compile_opts"))
    parts += [f"-o {build}/simv", f"-l {build}/{fill(c.get('log', 'comp.log'), **vals)}"]
    return fill(join(parts), **vals), build


def vcs_run_cmd(cfg, seq, seed, cov=False, fsdb=False, extra=""):
    v = cfg.get("vcs") or {}
    r = v.get("run") or {}
    vals = base_vals(cfg, seq=seq, seed=seed)
    build = fill(v.get("build_dir", "sim/build/{ip}"), **vals)
    run_dir = fill(r.get("run_dir", "sim/run/{ip}/{run_name}"), **vals)
    log = fill(r.get("log", "{run_name}.log"), **vals)
    parts = [f"{build}/simv", f"+UVM_TESTNAME={cfg['base_test']}", f"+{cfg['seq_plusarg']}={seq}",
             f"+ntb_random_seed={seed}"] + as_list(r.get("opts"))
    if cov:
        cv = v.get("coverage") or {}
        parts += [f"-cm {cv.get('metrics', 'line+cond+fsm+tgl+branch+assert')}",
                  f"-cm_dir {fill(cv.get('cm_dir', 'sim/cov/{ip}.vdb'), **vals)}",
                  f"-cm_name {vals['run_name']}"]
    if fsdb:
        parts += as_list((v.get("fsdb") or {}).get("run_opts"))
    if extra:
        parts.append(extra)
    parts.append(f"-l {run_dir}/{log}")
    return fill(join(parts), **vals), run_dir, os.path.join(run_dir, log)


def urg_merge_cmd(cfg):
    v = cfg.get("vcs") or {}
    u = v.get("urg") or {}
    vals = base_vals(cfg)
    cm_dir = fill((v.get("coverage") or {}).get("cm_dir", "sim/cov/{ip}.vdb"), **vals)
    parts = [u.get("cmd", "urg"), f"-dir {cm_dir}"]
    if u.get("merged"):
        parts.append(f"-dbname {fill(u['merged'], **vals)}")
    parts.append(f"-report {fill(u.get('report_dir', 'sim/cov/urgReport'), **vals)}")
    parts += as_list(u.get("opts"))
    parts += [f"-elfile {e}" for e in as_list(u.get("elfiles"))]   # APPROVED exclusions only (COV-02)
    return fill(join(parts), **vals)


# ----------------------------------------------------------------------------- frun (project runner)
def frun_run_cmd(cfg, seq, seed, cov=False, fsdb=False, extra=""):
    f = cfg.get("frun") or {}
    vals = base_vals(cfg, seq=seq, seed=seed)
    tmpl = f.get("template", "frun test-test_c={base_test}-seq_c={seq} --ip {ip} {seed_opt} {fsdb_opt} {cov_opt} {extra}")
    vals["seed_opt"] = fill(f.get("seed_opt", ""), **vals)
    vals["fsdb_opt"] = f.get("fsdb_opt", "--fsdb") if fsdb else ""
    vals["cov_opt"] = f.get("cov_opt", "") if cov else ""
    vals["extra"] = extra or ""
    cmd = re.sub(r"\s+", " ", fill(tmpl, **vals)).strip()
    log = fill(f.get("log", "sim/run/{ip}/{run_name}.log"), **vals)
    return cmd, os.path.dirname(log) or ".", log


def run_cmd(cfg, seq, seed, cov=False, fsdb=False, extra=""):
    if cfg["runner"] == "frun":
        return frun_run_cmd(cfg, seq, seed, cov, fsdb, extra)
    return vcs_run_cmd(cfg, seq, seed, cov, fsdb, extra)


def quote(s):
    return shlex.quote(s)
