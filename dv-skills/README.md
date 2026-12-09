# DV Agent Skills: 8-stage verification pipeline + script writer

Eight pipeline skills plus one support skill (dv-script-writer) that split a UVM/SystemVerilog verification flow into separate jobs.
Each skill **exclusively owns** its outputs. It may *read* other skills' outputs but never
edits them (the few scoped exceptions are listed below), and it isn't done until its **verification gate** passes.

| # | Skill | Exclusive ownership | Consumes | Produces | Verification gate |
|---|-------|--------------------|----------|----------|-------------------|
| 1 | `dv-spec-reader` | Parse spec PDF into structured CSR & functional requirements | Spec PDF | `csr.json` (opt. `.rdl`), `spec_summary.md` | `check_csr.py`: no overlapping bit fields, valid offsets / reset widths, cited sources, nulls raised as open questions |
| 2 | `dv-testplan` | Traceable verification plan in the FU3 IP testplan format | `spec_summary.md`, `csr.json` | `<ip>_testplan.yaml` → `testplan_<IP>.xlsx` | `check_testplan.py`: 100% of CSRs & spec IDs mapped to VPlan_IDs, Check/Scope set, corner items present |
| 3 | `dv-vip-builder` | Protocol-pure UVM VIPs (APB, AXI, SPI, I2C, custom) **including bus assertions in the interface** | Protocol spec | `<proto>_vip/` pkg | Back-to-back master↔slave loopback (incl. mid-sim reset, passive observer): zero errors, zero warnings |
| 4 | `dv-uvm-env` | Env wiring, RAL (+ adapter/predictor), scoreboard, harness, single base test | `csr.json`, RTL ports, VIP pkgs | `<ip>_env/`, RAL, vseqr, harness bind, base test, smoke + CSR sequences | Clean compile/elab + `uvm_reg_hw_reset_seq` + smoke pass |
| 5 | `dv-seq-builder` | Layered, constrained-random & virtual sequences (no env edits, no test classes) | testplan, VIP seqs, RAL, vseqr | `<ip>_seq_lib/` root sequences run via `+SEQ=` | `run_seeds.py`: ≥ 3 seeds, zero randomize() fails, zero timeouts |
| 6 | `dv-sva-checker` | IP (white-box DUT) SVA modules + bind files; may modify VIP interface assertions | `spec_summary.md`, RTL | `*_sva.sv`, `*_bind.sv` | Compile clean with zero warnings in assertion sources + every cover hit non-vacuously |
| 7 | `dv-debug` | Read-only triage: log + waveform trace vs spec | Sim log, VCD/FSDB, RTL, `spec_summary.md` | Triage report (RTL Bug / TB/VIP Bug / SVA Bug / Spec Ambiguity / Env/Tool Issue) + repro seed | Failing seed reproduced; patch applied only after the report is approved |
| 8 | `dv-cov-closure` | Coverage mining (functional + code), edge-case constraints, exclusion review | Merged cov report, testplan | Hole ranking, targeted sequences / `c_dist_*` re-weights, DRAFT waivers, VPlan sync file | `cov_gate.py`: merged coverage increases, zero regressions |
| 9 | `dv-script-writer` | Runstrings (VCS / frun / urg), YAML config edits, file & definition locating, filelists, regression scripts | `sim_config.yaml`, repo tree, regression YAML | `dv/scripts/**`, regression JSON (run_seeds format), generated filelists | Dry run reviewed + smoke regression passes + fixtures for new parsing logic |

## Rules

Each skill folder has a `rule.md` with its mandatory rules (SPEC-, VPLAN-, VIP-, ENV-, SEQ-, SVA-, DBG-, COV-).
A skill run isn't finished until it meets its rules *and* passes its verification gate. Where SKILL.md or a
script disagrees with a rule, the rule wins.

## Key decisions shared by all skills

* **Assertions:** bus/protocol assertions live in the VIP interface (`ftel_<proto>_if_sva.svh`, owned by
  dv-vip-builder). IP assertions live in `dv/sva` (owned by dv-sva-checker). dv-sva-checker may modify the VIP
  interface assertions; dv-vip-builder never modifies IP assertions.
* **One base test:** every scenario is a root virtual sequence run by `<ip>_base_test` with `+SEQ=<seq>`
  (testplan Test Command `frun test-test_c=<ip>_base_test-seq_c=<seq> …`). No per-scenario `uvm_test` classes.
  The base test owns the only run-phase objection, and sequences never raise or drop objections.
* **VPlan_ID:** the testplan's "No." column (`VP-0001`). Sequence headers (`// VPlan: VP-0004`), SVA labels
  (`a_VP_0004_<rule>`), coverage `[Ref] Cov=` keys and waivers all refer to it.
* **csr.json names:** every item stores `spec_name` (exact spec text) and `sv_name` (legal SV identifier). Unknown
  or contradictory values are `null` and are raised in the *Open questions* section of `spec_summary.md`. The RAL
  generator refuses to run until they are resolved. Every field carries a `volatile` tag.
* **Harness:** a bind-based `<ip>_harness` owns every TB interface and registers all virtual interfaces in
  `uvm_config_db`. The env decides topology only from `env_cfg` flags (`is_active`, optional `has_monitor`,
  `has_scoreboard`, `has_coverage`, `has_ral`) and wires its own RAL adapter/predictor. `has_coverage` controls
  only the env's own coverage; VIP protocol coverage is always on. Monitors are optional for IP-specific
  control/sideband agents when bus VIP monitors and SVA already provide passive checking.
* **Naming:** every runnable sequence is `<ip>_<feature>_seq`, exactly as in the testplan's Test Command (no `_vseq`).
* **Base sequence (tasks and functions, no macros in sequences):** common sequence operations (register/field
  access, polling, wait cycles, waiting on and checking DUT signals, randomize checks) are `extern` tasks and
  functions in `<ip>_env_base_seq` (owned by dv-uvm-env, ENV-07); IP-level repeated steps (`set_unlock`, …) are
  `extern` tasks in `<ip>_seq_base` (dv-seq-builder). Sequences call them directly, never through a project macro,
  and read as the testplan's Test Flow (numbered steps, no nested loops over different settings, SEQ-07). IP → SoC
  porting is done by `ifndef`-guarded port macros in `ftel_<ip>_port_macros.svh`, used only inside the base
  sequence.
* **Pure TLM in sequences (zero virtual interfaces; one interface per signal group via modports):** **no sequence
  (not even the base sequence) holds or accesses a virtual interface**. All pin driving, clock waits, and DUT
  signal waits/sampling go through TLM (`start_item`/`finish_item` → sequencer → driver) or RAL. Only drivers and
  monitors touch virtual interfaces (via `drv_mp` / `mon_mp` modports on one interface per signal group — never
  creating duplicate interfaces for driver vs monitor views, ENV-01/07). Sequence checks
  (`SEQ_CHECK "<VPlan_ID>: expected … got …"`) supplement, never replace, the scoreboard/SVA/RAL check named in the
  testplan, and are never a testplan `Check=` value (SEQ-08, VPLAN-03).
* **File names, guards, layout, and `extern` methods (FILE-01..04, project-wide):** every `.sv`, `.svh` and `.f`
  file the skills create is named `ftel_<rest>` (file names only: class, module, interface, package and sequence
  names, `+SEQ=` and Test Commands are unchanged), every `.sv`/`.svh` is wrapped in
  `` `ifndef FTEL_<FILE_NAME>_<EXT> `` / `` `define `` / `` `endif // … `` as its first and last code lines,
  **each class lives in its own file** (never bundling item, sequencer, driver, monitor and agent into one file;
  generated `*_ral_pkg.sv` exempted), shared top-level `typedef`s / `` `define ``s live in a dedicated
  lib/types/defs file (e.g. `ftel_<ip>_lib.svh`), and **every class method is declared `extern` inside the class
  and defined out-of-class below `endclass`**. `dv-script-writer/scripts/check_sv_files.py` checks all four in every
  SV-producing skill's gate.
* **Race and priority corners:** see SPEC-07 / VPLAN-04 / SEQ-09 / SVA-07: simultaneous operations on shared state
  are listed with the spec's winner; where the spec is silent the skill warns the user and raises an open question.
* **Scripts and gates:** dv-script-writer builds the plumbing (runstrings, regressions, YAML edits, filelists) but
  never edits files owned by other skills or the pass/fail logic of their gate scripts.
* **Exclusions:** written as DRAFT in `dv/cov/waivers.yaml` with `rtl_file:line` evidence. Only an engineer approves.

## Shared project layout (the contract between skills)

```
dv/
├── spec/            # owner: dv-spec-reader   → csr.json, spec_summary.md (incl. Open questions), <ip>.rdl, extract/
├── plan/            # owner: dv-testplan      → <ip>_testplan.yaml (source), testplan_<IP>.xlsx (rendered sheet)
├── vip/<proto>_vip/ # owner: dv-vip-builder   → VIP incl. ftel_<proto>_if_sva.svh (dv-sva-checker may edit that file)
├── agent/           # owner: dv-uvm-env       → IP-specific agent components (item, sequencer, driver, optional monitor, agent)
├── env/<ip>_env/    # owner: dv-uvm-env       → env, env_cfg, scoreboard, env_cov, vseqr, env_base_seq (helpers), env_pkg, generated RAL pkg, adapter, bring-up sequences
├── tb/              # owner: dv-uvm-env       → tb_top, harness (interfaces + config_db), harness bind, filelist
├── tests/           # owner: dv-uvm-env       → ftel_<ip>_test_pkg.sv: the single <ip>_base_test
├── seq/<ip>_seq_lib/# owner: dv-seq-builder   → sequences, root virtual sequences, cfg items
│                    #   (exception: dv-cov-closure may re-weight `c_dist_*` constraint blocks)
├── sva/             # owner: dv-sva-checker   → ftel_<ip>_sva.sv, ftel_<ip>_bind.sv, ftel_sva_macros.svh (master copy), ftel_<ip>_sva.f
├── debug/           # owner: dv-debug         → triage reports (+ scratch/, never merged)
├── cov/             # owner: dv-cov-closure   → hole rankings, waivers.yaml (DRAFT), gate results, vplan_sync, seq/
├── scripts/         # owner: dv-script-writer → sim_config.yaml, regress/<ip>_regress.yaml, gen/ (generated filelists)
├── regress/         # shared, append-only     → run_seeds.py / regress.py outputs (JSON summaries, logs)
└── handoffs/        # shared, append-only     → cross-skill requests
```

The project master testplan workbook (all IPs, Summary sheet with charts) is never written by a script:
openpyxl drops its charts and images on save. dv-testplan renders one IP sheet in the exact template format,
and the engineer copies it into the master in Excel. Checks read the master read-only.

## Hand-off protocol

When a skill needs a change in a file it does not own, it does **not** edit it. It writes
`dv/handoffs/<YYYYMMDD>-<from>-to-<to>-<slug>.md`:

```markdown
# Hand-off: <one-line summary>
- From: dv-seq-builder        - To: dv-uvm-env
- Blocking: yes/no
- Evidence: <log path / seed / file:line>
- Request: <exactly what must change and why>
- Acceptance: <how the receiver proves it is done (usually its own gate)>
```

The owning skill picks it up, makes the change, re-runs its own gate, and appends
`## Resolved <date>` with the gate result.

## Common IDs

* **Spec IDs**: `REQ-<AREA>-<NNN>`, e.g. `REQ-CTRL-003`. Defined only in `spec_summary.md`.
* **CSR names**: exact `spec_name` from `csr.json` in documents and the testplan; `sv_name` in code. Arrays: `NAME[*]`.
* **VPlan_IDs**: `VP-<NNNN>` in the testplan's "No." column. Never renumbered or reused; removed items become
  Status WAIVE + Note `OBSOLETE: <reason>`.

## Log conventions every gate relies on

| Tag / ID | Printed by | Caught by |
|----------|-----------|-----------|
| UVM Report Summary (`UVM_ERROR : N`) | UVM | `check_uvm_log.py`, `run_seeds.py`, `log_triage.py` |
| `SVA_FAIL <label> <scope> t=<time> <values>` | `SVA_ASSERT` macro (VIP interface + dv/sva) | all three above + `check_sva_cover.py` |
| `SVA_COVER_HIT <label> <scope>` | `SVA_COVER` macro | `check_sva_cover.py` |
| `[RAND] … randomize() failed` | `check_randomize()` (base sequence), VIP seqs, base test | `run_seeds.py` → RANDOMIZE_FAIL |
| `[SEQ_TIMEOUT]`, `[PH_TIMEOUT]`, `[WATCHDOG]` | env base-sequence helpers, UVM, loopback top | `run_seeds.py` → TIMEOUT |
| `[SEQ_CHECK] VP-NNNN: expected … got …` | `expect_eq` / `reg_read_check` / `expect_signal` | `run_seeds.py` → UVM_ERROR; `log_triage.py` signature |
| `[SPEC_GAP] REQ-RACE-NNN: … observed …` (UVM_WARNING) | `spec_gap` helper in race sequences | not a failure; listed to the user as a spec gap |
| `[SEQ_CSR]`, `[SEQ_CFG]` | base-sequence RAL status check / handle resolution | `run_seeds.py` → UVM_ERROR / UVM_FATAL |
| `TEST PASSED` / `TEST FAILED` | `<ip>_base_test::report_phase` | `check_uvm_log.py --require` |
| `LOOPBACK PASSED: N transfers` | VIP loopback scoreboard | `check_uvm_log.py --min-count` |

## Script inventory

| Skill | Scripts |
|-------|---------|
| dv-spec-reader | `extract_pdf.py`, `check_csr.py` (gate) |
| dv-testplan | `build_testplan.py` (skeleton / import / render / cov-sync), `check_testplan.py` (gate) |
| dv-vip-builder | `new_vip.py`, `check_uvm_log.py` (gate) |
| dv-uvm-env | `new_env.py`, `gen_ral.py`, `check_uvm_log.py` (gate) |
| dv-seq-builder | `new_seq_lib.py`, `check_seq_style.py` (gate), `run_seeds.py` (gate) |
| dv-sva-checker | `lint_sva.py`, `check_compile_warnings.py`, `check_sva_cover.py` (gate) |
| dv-debug | `log_triage.py` (repro gate), `vcd_window.py` |
| dv-cov-closure | `ucis_to_csv.py`, `rank_holes.py`, `cov_gate.py` (gate + VPlan sync) |
| dv-script-writer | `runstring.py`, `yaml_edit.py`, `locate.py`, `regress.py` (+ `sw_common.py`), `check_sv_files.py` (FILE-01/02 gate for every skill) |

## Tooling notes

* Python 3.8+ for all scripts; `openpyxl` (testplan, coverage lookup), `pyyaml` (testplan source, waivers, sync),
  `ruamel.yaml` (comment-preserving YAML edits in dv-script-writer)
  and `pdfplumber` or `pdftotext` (spec reading) are the only third-party packages.
* Simulator-neutral: scripts parse logs from Xcelium, VCS and Questa. Where a script runs a simulation, you pass
  the command as a template (e.g. `--cmd "frun test-test_c=uart_base_test-seq_c={seq} --ip uart --seed {seed}"`).
* Simulation compiles with `+define+ASSERT_ON` (VIP and IP assertions are guarded by it and `SYNTHESIS`).
* Each skill folder is self-contained and can be installed on its own; shared helpers (`check_uvm_log.py`,
  `ftel_sva_macros.svh`) are duplicated where needed and must stay identical.
