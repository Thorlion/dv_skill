---
name: dv-script-writer
description: Write and maintain the DV project's scripts and configs, covering VCS compile/run/urg runstrings (or the project's frun runner), comment-preserving edits to YAML config files, locating files, module/package definitions and references in the source tree, dependency-ordered filelists and +incdir+ sets, and regression scripts (suites, seeds, LSF/local launch, pass/fail classification, failed-seed reruns, coverage merge). Use whenever someone asks for a run command, runstring, compile/sim options, a regression or nightly script, a filelist, "where is X defined", editing a .yaml config, or automating any DV flow step, even if they just say "how do I run this" or "add this sequence to the nightly".
---

# dv-script-writer

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

The other skills produce verification content (spec, plan, VIP, env, sequences, SVA) and judge it with their
gate scripts. This skill builds the plumbing that runs everything: how to compile and simulate, which
sequences run in which regression, where files are, and how YAML configs change. Good plumbing is boring:
one config, reproducible commands, previews before changes, and no surprises in someone's checkout.

## Ownership

* **Owns (write):** `dv/scripts/**`: `sim_config.yaml` (tool options), `regress/<ip>_regress.yaml` (suites),
  generated filelists under `dv/scripts/gen/`, and any project helper scripts (wrappers, Makefile, LSF
  submit scripts). Also `sim/cmd_history.log`.
* **May edit at the user's request:** other project YAML/config files that no skill owns.
* **Reads:** the whole repo (RTL, `dv/**`), the project runner (`frun`) and its help/config, environment setup files.
* **Never writes:** files owned by other skills: the testplan YAML (dv-testplan), waivers and sync files
  (dv-cov-closure), `dv/spec/*` (dv-spec-reader), `dv/tb/ftel_<ip>_tb.f` (dv-uvm-env), SV sources. Never changes the
  pass/fail logic of another skill's gate script (`check_*.py`, `run_seeds.py`, `cov_gate.py`, …). A needed change
  goes to the owner as a hand-off in `dv/handoffs/`. Generated filelists are written to `dv/scripts/gen/` and handed
  to dv-uvm-env to adopt.

## Workflow

1. **Discover what already exists (SCR-01).** Before writing anything, find the project's runner, configs and
   conventions, and extend them rather than creating a parallel flow:
   ```bash
   python scripts/locate.py files "frun*" --root $DV_ROOT        # project runner
   python scripts/locate.py files "*.yaml" --root $DV_ROOT/dv     # existing configs
   python scripts/locate.py files "*.f" --root $DV_ROOT           # filelists
   ```
   Read `frun --help` (or its source) before guessing its options. The testplan's Test Command column shows the
   real invocation: `frun test-test_c=<ip>_base_test-seq_c=<seq> --ip <ip> --fsdb`. Any option you can't confirm
   (seed, coverage) stays a `TODO` in `sim_config.yaml` and is asked about, never invented.

2. **One config for every command (SCR-02).** Start from `assets/sim_config_template.yaml` → `dv/scripts/sim_config.yaml`.
   It holds the runner choice (`frun` or direct `vcs`), compile options, defines (`ASSERT_ON`), filelists, top,
   run plusargs (`+UVM_TESTNAME=<ip>_base_test +SEQ=<seq>`), coverage metrics and `cm_dir`, FSDB options, the urg
   merge, and LSF settings. Paths are relative to `project_root` (`${DV_ROOT}`), never absolute paths into a home directory.
   ```bash
   python scripts/runstring.py --config dv/scripts/sim_config.yaml show --seq uart_fifo_boundary_seq --seed 42 --cov
   python scripts/runstring.py --config … compile --cov --exec       # VCS compile (runner: vcs)
   python scripts/runstring.py --config … run --seq uart_smoke_seq --seed 7 --exec
   python scripts/runstring.py --config … merge --exec               # urg merge of the coverage database
   ```
   Commands are printed by default and run only with `--exec`. Every executed command is appended to
   `sim/cmd_history.log`. Approved exclusion files (`.el`) are listed in `vcs.urg.elfiles` only after
   dv-cov-closure's engineer approval.

3. **Edit YAML without breaking it (SCR-03).**
   ```bash
   python scripts/yaml_edit.py dv/scripts/regress/uart_regress.yaml set "suites.nightly.entries[seq=uart_baud_oversampling_seq].seeds" 12
   python scripts/yaml_edit.py … append suites.smoke.entries "{seq: uart_reg_rw_seq, vplan: [VP-0003]}"
   python scripts/yaml_edit.py … delete "suites.sequences.entries[seq=uart_back_to_back_seq]"
   ```
   It shows a unified diff and writes nothing until you add `--write` (then it writes atomically and keeps a `.bak`).
   Comments, key order, quoting and flow style are preserved (ruamel.yaml). It refuses files owned by other
   skills (testplan YAML, waivers, spec) unless you are acting as that owner (`--owner`). Show the diff to the user
   before `--write` for any change they didn't spell out.

4. **Locate files and definitions.**
   ```bash
   python scripts/locate.py def uart_env_pkg --root dv rtl            # where is it defined (warns on duplicates)
   python scripts/locate.py refs uart_harness --root dv               # who uses it (comments ignored)
   python scripts/locate.py incdirs dv/env/uart_env/ftel_uart_env_pkg.sv   # +incdir+ set for its `include files
   python scripts/locate.py filelist --top uart_tb_top --root dv rtl \
       --also dv/tb/ftel_uart_harness_bind.sv dv/sva/ftel_uart_bind.sv --env-prefix DV_ROOT=$DV_ROOT -o dv/scripts/gen/ftel_uart.f
   ```
   `filelist` writes packages before their importers, keeps `include-only files out (their directories become
   `+incdir+`), and adds bind files given with `--also` (nothing instantiates them). It's a scanner, not an
   elaborator: compile the result, and fix what it reports as unresolved before handing it to dv-uvm-env.

5. **Regressions.** Suites live in `dv/scripts/regress/<ip>_regress.yaml` (`assets/regress_template.yaml`): root
   sequences named exactly as in the testplan Test Command, with seeds, extra plusargs, wall-clock timeouts,
   VPlan_IDs, and `include` to compose suites.
   ```bash
   python scripts/regress.py --config dv/scripts/sim_config.yaml --regress dv/scripts/regress/uart_regress.yaml \
       --suite nightly                                   # dry run (default launcher: print)
   python scripts/regress.py … --suite nightly --launcher lsf --jobs 50 --compile --merge-cov
   python scripts/regress.py … --suite nightly --launcher local --rerun-failed dv/regress/nightly_<date>.json
   ```
   Each run gets its own directory and log, a wall-clock timeout, and a classification that matches
   dv-seq-builder's `run_seeds.py` (TOOL_ERROR > RANDOMIZE_FAIL > TIMEOUT > UVM_FATAL > SVA_FAIL > UVM_ERROR >
   NO_SUMMARY > PASS). The JSON output uses the `run_seeds.py` format, so `cov_gate.py` (dv-cov-closure) and
   `log_triage.py` (dv-debug) read it directly. The markdown summary groups failures by signature with a ready
   repro command. `--rerun-failed` reruns exactly the failing (sequence, seed) pairs. Seeds are generated from
   `--base-seed` when you need the same set again.

6. **Verification gate (SCR-07).** A new or changed script or config isn't done until:
   1. `--help` works and the dry run (`show`, `--launcher print`, `yaml_edit` without `--write`) prints the
      expected commands or diff, reviewed with the user for anything that runs or writes;
   2. a real smoke run passes end to end: compile + `regress.py --suite smoke --launcher local` (1 sequence ×
      1 seed at least), with classification PASS and the log where the config says;
   3. any new parsing or classification logic has a known-good and a known-bad fixture showing it decides correctly.
   Report the exact commands you ran and their results.

   **File rules (FILE-01/02), part of the gate:** every `.sv` / `.svh` / `.f` file you created is named `ftel_…`
   (file names only; class, module and sequence names don't change) and every `.sv` / `.svh` is wrapped in its own
   guard, `` `ifndef FTEL_<FILE_NAME>_<EXT> `` … `` `endif ``, as the first and last code lines:
   ```bash
   python scripts/check_sv_files.py dv/scripts/gen
   ```

## Handing off

Report: files created or changed (with diffs for YAML), the runstrings as they now print, the smoke-run result, open
`TODO`s in `sim_config.yaml` (unconfirmed runner options), and hand-offs (e.g. a generated filelist for dv-uvm-env,
a gate-script change request to its owner).

## Files

* `scripts/sw_common.py`: config loading, placeholder expansion, VCS/frun/urg command builders.
* `scripts/runstring.py`: print or run compile / run / merge commands.
* `scripts/yaml_edit.py`: comment-preserving get/set/append/delete/merge with path selectors and ownership guard.
* `scripts/locate.py`: files, definitions, references, incdirs, dependency-ordered filelists.
* `scripts/regress.py`: suite expansion, local/LSF/print launch, classification, rerun, coverage merge.
* `scripts/check_sv_files.py`: project file rules for every skill's gate: `ftel_` file names (FILE-01) and an
  `FTEL_<FILE>` include guard in every .sv/.svh (FILE-02); `--fix-guards` repairs guards. Other skills run it on
  their own folders; it only reads unless `--fix-guards` is given on files you own.
* `assets/sim_config_template.yaml`, `assets/regress_template.yaml`.
