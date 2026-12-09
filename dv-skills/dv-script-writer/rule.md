# dv-script-writer rules (Runstrings, YAML, File Locating, Regression)

These rules are mandatory on every run. A script or config change that breaks one isn't finished, even if it
works. Where SKILL.md or a script disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| SCR-01 | Discover Before Writing | report lists what was found and reused |
| SCR-02 | Single Source of Configuration | review: commands come from `sim_config.yaml`; no absolute home paths |
| SCR-03 | Preview Before Change | `yaml_edit.py` diff / `--launcher print` / `runstring.py` print-by-default |
| SCR-04 | Reproducible Runs | explicit seeds, `cmd_history.log`, repro command in every failure report |
| SCR-05 | Ownership & Gate Independence | `yaml_edit.py` ownership guard + review |
| SCR-06 | Safe Execution | review of every command that deletes, moves or submits |
| SCR-07 | Script Verification Gate | dry run + smoke run + fixtures |
| FILE-01 | `ftel_` File Names (project-wide) | `scripts/check_sv_files.py` `dv/scripts/gen` (NAME) |
| FILE-02 | Include Guard in Every SV File (project-wide) | `scripts/check_sv_files.py` `dv/scripts/gen` (GUARD) |
| FILE-03 | One Class Per File; Typedefs/Defines in Lib File | `scripts/check_sv_files.py` (ONECLS, TYPEDEF) |
| FILE-04 | Extern Method Declarations (project-wide) | `scripts/check_sv_files.py` (EXTERN) |

---

## SCR-01: Discover Before Writing
**Rule.** Before writing a script or config, locate what the project already has (runner, wrappers, configs,
filelists, environment setup) and extend it. Never create a parallel flow that duplicates an existing one.

**Why.** Two ways to run the same simulation drift apart, and then nobody knows which result is real.

**Comply.**
- Search first (`locate.py files`, `frun --help`, existing `*.yaml`, `*.f`, Makefiles) and list what you found.
- Use the project runner (`frun`) when it exists. The direct `vcs` mode is for flows that have no runner, or for
  debugging the runner.
- Options you can't confirm from the runner's help or source stay `TODO` in `sim_config.yaml` and are asked about.
  Never invent them.

## SCR-02: Single Source of Configuration
**Rule.** Every runstring is generated from `dv/scripts/sim_config.yaml`. Tool options, defines, filelists, plusargs
and paths live there once. No hard-coded absolute or home-directory paths in scripts or configs.

**Why.** A flag copied into five scripts is changed in four. Paths like `/home/<user>/…` break for everyone else.

**Comply.**
- Scripts read `sim_config.yaml` (via `sw_common.py`). They don't contain tool flags of their own.
- Paths are relative to `project_root` (`${DV_ROOT}`) or use environment variables. Generated filelists use
  `--env-prefix DV_ROOT=…`.
- The base test name, the `+SEQ` plusarg name and sequence names match dv-uvm-env and the testplan exactly.

## SCR-03: Preview Before Change
**Rule.** Show what will change before changing it: diffs for file edits, printed commands for anything that runs.
YAML edits preserve comments, key order and formatting.

**Why.** Config edits and batch launches are easy to get wrong and expensive to undo (a broken nightly, 500 wasted
LSF slots, a lost comment explaining a waiver).

**Comply.**
- `yaml_edit.py` without `--write` and `runstring.py` / `regress.py` in print mode come first. Changes the user didn't
  spell out are shown to them before `--write` / `--exec` / `--launcher local|lsf`.
- Use `yaml_edit.py` (ruamel.yaml round-trip) for YAML. Never rewrite a YAML file with a plain dump that drops comments.
- Writes are atomic and keep a `.bak`.

## SCR-04: Reproducible Runs
**Rule.** Every simulation run must be reproducible from what was recorded: the exact command, seed and config.

**Why.** A failure you can't reproduce can't be debugged (DBG-02 needs the command and seed).

**Comply.**
- Seeds are explicit (generated from `--base-seed` when a repeatable set is needed) and appear in the command,
  the log name and the regression JSON.
- Executed commands are appended to `sim/cmd_history.log`. Every failure group in a regression report carries a
  ready-to-paste repro command.
- `--rerun-failed` reruns the original (sequence, seed) pairs, never new seeds.

## SCR-05: Ownership & Gate Independence
**Rule.** Don't edit files owned by other skills, and never change the pass/fail logic of another skill's gate
script. Requests go to the owner as a hand-off.

**Why.** A gate that the runner of the work can loosen isn't a gate. Ownership keeps each artifact's rules intact.

**Comply.**
- Protected without the owner's workflow: `dv/plan/*_testplan.yaml` (dv-testplan), `dv/cov/waivers.yaml` and
  `dv/cov/vplan_sync_*.yaml` (dv-cov-closure), `dv/spec/*` (dv-spec-reader), `dv/tb/ftel_<ip>_tb.f` (dv-uvm-env), SV
  sources, and every gate script (`check_*.py`, `lint_sva.py`, `run_seeds.py`, `cov_gate.py`, `log_triage.py` …).
- Generated filelists go to `dv/scripts/gen/` and are handed to dv-uvm-env. A gate-logic change is a hand-off to the
  gate's owner with the evidence.
- `regress.py`'s classifier mirrors `run_seeds.py`. If they ever disagree, raise it with dv-seq-builder. Never
  relax either one locally.

## SCR-06: Safe Execution
**Rule.** Scripts never delete, move or overwrite anything outside their own output directories, always bound run
time, and quote their arguments.

**Why.** A regression script runs unattended in a shared checkout. One bad `rm -rf "$DIR/"` with an empty variable
destroys someone's work.

**Comply.**
- Deletion only inside `sim/` run/build directories the script created, with the path checked to be non-empty and
  inside `project_root`. Never `rm -rf` a variable that could be empty.
- Every launched run has a wall-clock timeout (`timeout_s`) so a hang can't block the farm.
- Shell commands are built from config values with quoting. No user-controlled strings are interpolated unquoted.
- LSF submission (`--launcher lsf`) is shown in print mode first and needs the user's go-ahead for large suites.

## SCR-07: Script Verification Gate
**Rule.** A new or changed script or config isn't done until its dry run is right, a real smoke run passes end to end,
and new parsing logic is proven on fixtures.

**Why.** Plumbing that fails silently (a log never classified, a seed never passed) makes every gate downstream lie.

**Comply.**
1. `--help` works. The dry run prints the expected commands or diff.
2. Compile + `regress.py --suite smoke --launcher local` (at least 1 sequence × 1 seed) passes, with logs where the config says.
3. New classification/parsing logic has a known-good and a known-bad fixture that it decides correctly.
4. The report states the exact commands run and their results.

## FILE-01: `ftel_` File Names (project-wide)
**Rule.** Every `.sv`, `.svh` and `.f` file this skill creates is named `ftel_<rest>`, e.g. `ftel_uart_env_cfg.svh`,
`ftel_apb_if.sv`, `ftel_uart_tb.f`. Only file names carry the prefix: classes, modules, interfaces, packages,
sequence names (`+SEQ=`) and Test Commands keep their names (`ftel_uart_traffic_seq.svh` holds `uart_traffic_seq`).

**Why.** One project prefix keeps DV sources apart from RTL and third-party files in filelists, searches and
tool outputs, and makes a file's ownership visible at a glance.

**Comply.** Templates and generators already produce `ftel_` names. A new file you add by hand follows the same
pattern, and every `` `include `` and filelist entry uses the full `ftel_` name. RTL, VIP sources from outside the
project and `uvm_macros.svh` keep their own names.

## FILE-02: Include Guard in Every SV File (project-wide)
**Rule.** Wrap every `.sv` and `.svh` file in an include guard named from its file name, upper-case, with
non-alphanumerics as `_`:
```systemverilog
// ftel_uart_env_cfg.svh : header comments first
`ifndef FTEL_UART_ENV_CFG_SVH
`define FTEL_UART_ENV_CFG_SVH
...
`endif // FTEL_UART_ENV_CFG_SVH
```

**Why.** A file compiled twice (included from two packages, listed twice in a filelist, pulled in at SoC level)
then fails cleanly or is skipped, instead of redefining classes, modules or macros.

**Comply.** The guard is the first code line after the header comments and its `` `endif `` is the last line.
Other guards (`SYNTHESIS` / `ASSERT_ON`, per-macro `ifndef`) go inside it. Gate: `scripts/check_sv_files.py dv/scripts/gen`
must PASS (`--fix-guards` inserts or renames a guard; review the diff).

## FILE-03: One Class Per File; Typedefs & Defines in Dedicated Lib File (project-wide)
**Rule.** Put at most **one `class`** in each `.sv` / `.svh` file, and place shared top-level `typedef`s and
non-guard `` `define ``s in a dedicated lib/types/defs file (`ftel_<ip>_lib.svh` / `ftel_<ip>_types.svh` /
`ftel_<ip>_defs.svh`), never mixed into a class file. Gate: `scripts/check_sv_files.py` (`ONECLS`, `TYPEDEF`).

## FILE-04: Extern Method Declarations (project-wide)
**Rule.** Declare every `function` and `task` inside a class body with `extern` and define it out-of-class below
`endclass`. Gate: `scripts/check_sv_files.py` (`EXTERN`).

