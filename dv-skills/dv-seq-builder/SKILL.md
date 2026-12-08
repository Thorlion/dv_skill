---
name: dv-seq-builder
description: Write layered UVM stimulus (DUT-aware sequences, constrained-random configuration objects and root virtual sequences run by one base test via +SEQ=) that implements testplan items on top of an existing env, VIP sequences and RAL, without modifying the env, proven by a multi-seed regression with zero randomize() failures and zero timeouts. Use whenever someone asks for sequences, virtual sequences, a test for a feature, constrained-random stimulus, directed scenarios, stress or corner-case tests, or to turn testplan items into runnable scenarios.
---

# dv-seq-builder

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 5 of the DV pipeline. You turn testplan items into stimulus. The env, VIPs and RAL are fixed inputs. You
build *on* them and never *in* them, so many scenario authors can work in parallel without breaking each other.
Every scenario is a **sequence**: the single `<ip>_base_test` runs whichever root sequence `+SEQ=` names, matching
the testplan's Test Command `frun test-test_c=<ip>_base_test-seq_c=<seq>`. **Naming:** every runnable (root)
sequence is `<ip>_<feature>_seq`, exactly as written in the testplan's Test Command (e.g. `uart_reset_check_seq`);
there is no `_vseq` suffix.

## Ownership

* **Owns (write):** `dv/seq/<ip>_seq_lib/**` only.
* **Reads:** the testplan (Test Command / sequence names, VPlan_IDs, priorities), VIP atomic sequences,
  RAL (`<ip>_ral_pkg`), `env.vseqr`, `<ip>_env_base_seq`, `<ip>_base_test`.
* **Never writes:** test classes, env, cfg classes, scoreboard, tb, VIP, RAL, testplan. Need a new knob in
  `<ip>_env_cfg`, a missing sequencer handle in the vseqr, a reset hook or a scoreboard feature? Stop that scenario and
  write a hand-off to `dv-uvm-env` (or `dv-vip-builder`). Don't work around it. Testplan status updates go to
  `dv-testplan`.

## Layering (keep it strict)

| Layer | Class | Runs on | Knows about |
|-------|-------|---------|-------------|
| L0 | VIP atomic seqs (`<bus>_write_seq`, `_rand_seq`…) | agent sequencer | protocol only. Reuse them, never copy them |
| L1 | `<ip>_<agent>_<feature>_seq` (e.g. `uart_rx_frame_seq`) | one agent sequencer | DUT data formats on one interface |
| L2 | `<ip>_<feature>_seq` (extends `<ip>_seq_base`), e.g. `uart_fifo_boundary_seq` | `env.vseqr` (virtual sequencer) | config (RAL) + traffic + checks over time |
| Root | the L2 sequence named by `+SEQ=` | started by `<ip>_base_test` | the scenario. There is no test class per scenario |

Configuration is an object (`<ip>_cfg_item`) whose hard constraints *are* the spec's legality rules.

**Call the common tasks and functions directly, never macros (SEQ-07).** The env's base sequence
(`<ip>_env_base_seq`, owned by dv-uvm-env) provides every generic operation as an `extern` task or function, and
`<ip>_seq_base` (yours) adds the IP's repeated steps (`set_unlock`, `set_enable`, `wait_idle`, …) built only from
those. Sequences call them as ordinary tasks, so status checks, timeouts and the SoC route come for free:

| Need | Call |
|------|------|
| register / field access | `reg_write(regmodel.REG, d)`, `reg_read(regmodel.REG, v)`, `field_write(regmodel.REG.FLD, d)`, `field_read(…)`, `field_set(…)` + `update_regs()` |
| wait | `wait_cycles(n)`, `wait_for_signal(<IP>_SIG_<NAME>, val, max_wait_cycles)`, `poll_field(regmodel.REG.FLD, val, max_wait_cycles)` |
| quick check | `reg_read_check(regmodel.REG.FLD, exp, "VP-0012")`, `expect_signal(…, "VP-0012")`, `void'(expect_eq("what", act, exp, "VP-0012"))`, `reg_mirror_check(regmodel.REG)` |
| randomize | `check_randomize(obj.randomize() with {…}, "obj")` |

Not this:
```systemverilog
`WDT_TEST_SET_UNLOCK(1'b1);
`WDT_TEST_REG_WR(WD_CNT_LD, INIT_LD);
`WDT_TEST_WAIT_CYC(10);
```
but this:
```systemverilog
// 1) Unlock and load the counter
set_unlock(1'b1);
reg_write(regmodel.WD_CNT_LD, INIT_LD);
// 2) Run for 10 cycles
reg_write(regmodel.WD_CNT_CTRL, CTRL_RUN);
wait_cycles(10);
```
Project macros (`` `<IP>_… ``) never appear in a sequence; `check_seq_style.py` fails on them (UVM's own
`` `uvm_* `` macros are fine). The IP→SoC switch lives inside the helpers (`ftel_<ip>_port_macros.svh`, env-owned).
Never raw bus items to register addresses, never `regmodel.X.write(status, …)` directly. The full table is in
`references/sequence_patterns.md` §9. A generic helper or probe signal you need but don't have is a hand-off to
dv-uvm-env; an IP-level step that several sequences repeat goes in `<ip>_seq_base` as an `extern` task.

**Only drivers drive (SEQ-08).** A sequence never touches a `vif`. It sees DUT signals only through `wait_for_signal` /
`expect_signal` (the probe's read-only monitor clocking block), to synchronise stimulus or state a quick expectation.
Read `references/sequence_patterns.md` before writing non-trivial stimulus. It covers constraint design,
randomize-failure avoidance, bounded waits, reading the DUT, quick checks, reset-in-flight, and parallel streams.

## Workflow

1. **Select the items.** From the testplan, take active items whose Check involves Scoreboard or Covergroup
   (and the stimulus for SVA/RAL items), HIGH priority first. Use the sequence names already written in the Test
   Command column. Group items that share configuration and traffic so that one sequence with knobs covers several.

2. **Scaffold once per IP** (skip if the library exists):
   ```bash
   python scripts/new_seq_lib.py --ip <ip> --bus <csr_bus_vip> --dv-root dv
   ```
   Then hand the filelist lines it prints to `dv-uvm-env`.

3. **Write the stimulus.** Write `body()` as the testplan's Test Flow: one numbered step comment per Test Flow
   step, each followed by one or a few helper calls or a named task (SEQ-07):
   ```systemverilog
   // VPlan: VP-0040  REQ-CTRL-007
   task body();
     // 1) Program a random legal configuration and enable the block
     configure(null);
     // 2) Start traffic, then issue a soft reset in the middle of it
     fork send_frames(txn_per_cfg); begin wait_cycles(reset_delay); field_write(regmodel.CTRL.SOFT_RST, 1); end join
     // 3) The block returns to IDLE and BUSY reads 0
     wait_for_signal(UART_SIG_STATE, UART_IDLE, max_wait_cycles);
     reg_read_check(regmodel.STATUS.BUSY, 0, "VP-0040");
   endtask
   ```
   * **No objections in sequences.** Never call `raise_objection` / `drop_objection`, and never use
     `starting_phase` / `get_starting_phase()`, in any child, L1 or item sequence, or in root sequences either. The base
     test holds the only run-phase objection around the root sequence. Background or reactive sequences run in
     `fork … join_none` with no objection. `check_seq_style.py` (step 4) fails on any of them.
   * Every randomize goes through `check_randomize(obj.randomize() with {…}, "obj")` (fatal with ID `RAND` on
     failure). Never use bare `void'(x.randomize())`.
   * Defaults are `soft` constraints and named `c_dist_*` blocks; scenario knobs are `rand` fields with soft
     defaults, plus a `cfg_override` handle. That way `dv-cov-closure` can steer edge cases without copying files.
   * Every wait is a helper (`wait_for_signal`, `poll_field`, `wait_cycles`), bounded by `max_wait_cycles`, failing with ID
     `SEQ_TIMEOUT`. No `#` delays, no `@(posedge …)`, no bare `wait (…)`.
   * Directed scenarios are the same sequence with tight constraints: a small sequence that extends or composes the
     general one, not a separate code path and not a test class.
   * **No nested loops over different settings** (configs × modes, start/stop inside a config loop). Make each
     setting a `rand` knob or a numbered step. One loop scanning one value (count down, sweep an offset) is fine.
   * **Race / priority items (SEQ-09, `Corner=RACE_PRIORITY`).** Align the two operations on the same cycle (wait on
     the precursor event with `wait_for_signal`, then `wait_cycles(distance + race_offset - bus_latency)`) and sweep
     `race_offset` (soft `c_dist_race` around 0). The SVA collision cover proves the exact cycle was hit. If the
     testplan item says `SPEC GAP` (spec gives no winner), don't check the outcome: report it with
     `spec_gap("REQ-RACE-NNN", …)` and **warn the user** in your hand-off. See
     `references/sequence_patterns.md` §10.
   * Header tag on **every** sequence class: `// VPlan: VP-0012, VP-0013  REQ-CTRL-001`.
   * Checking belongs to the checker the testplan names in `[Ref] Check=` (scoreboard, SVA, RAL). A sequence may add
     a quick check through `reg_read_check` / `expect_signal` / `expect_eq` (reported as
     `uvm_error("SEQ_CHECK", "VP-0040: expected … got …")`) to *supplement* it, never to replace it. If the behaviour
     can be a scoreboard prediction or an assertion, it goes there: write the hand-off (dv-uvm-env / dv-sva-checker).
     `SEQ_CHECK` is never an item's `Check=`.

4. **Verification gate: style, then multi-seed.** First the style lint (SEQ-04/06/07/08); it must PASS:
   ```bash
   python scripts/check_seq_style.py dv/seq --json dv/regress/seq_style_<date>.json
   ```
   Fix every error (or waive a single line with `// seq-style: allow <CODE> <reason>` for the documented exceptions)
   and treat warnings (long bodies without step comments, stray `uvm_error`) as review items. Then the seeds;
   `--tests` lists the root **sequences**:
   ```bash
   python scripts/run_seeds.py --tests <ip>_traffic_seq,<new sequences…> --seeds 20 \
       --cmd "frun test-test_c=<ip>_base_test-seq_c={seq} --ip <ip> --seed {seed}" --jobs 8 \
       --out dv/regress/seq_gate_<date>.json
   ```
   (Any runner works, as long as `{seq}` and `{seed}` reach `+SEQ=` and the simulator seed. dv-script-writer's
   `regress.py --suite <suite>` gives the same classification and JSON format from the project's regression YAML.) Gate = style PASS and every run
   PASS: **zero RANDOMIZE_FAIL** (solver failures or warnings anywhere in the log), **zero TIMEOUT** (UVM phase
   timeout, `SEQ_TIMEOUT`, watchdog, wall-clock kill), no UVM_ERROR/FATAL and no `SVA_FAIL`. Rule SEQ-06 requires
   at least 3 distinct seeds per new or changed root sequence. Use 20 by default, and at least 5 for long
   sequences (say so). The script groups failures by signature with a repro seed.
   * RANDOMIZE_FAIL or TIMEOUT: these are your bugs. Fix the constraints or waits and re-run.
   * UVM_ERROR (including `SEQ_CHECK`) or SVA_FAIL from the scoreboard, RAL, assertions or a quick check: the stimulus found something. Hand the seed and
     log to `dv-debug` for a verdict. Never weaken the stimulus to make it pass. Re-run the gate after the
     verdict and the fix.

   **File rules (FILE-01/02), part of the gate:** every `.sv` / `.svh` / `.f` file you created is named `ftel_…`
   (file names only; class, module and sequence names don't change) and every `.sv` / `.svh` is wrapped in its own
   guard, `` `ifndef FTEL_<FILE_NAME>_<EXT> `` … `` `endif ``, as the first and last code lines:
   ```bash
   python <skills>/dv-script-writer/scripts/check_sv_files.py dv/seq
   ```

## Handing off

Report: sequences added with their VPlan_IDs, **Spec gaps** (race items whose winner the spec doesn't define, with
the observed outcomes from the `SPEC_GAP` warnings), the style-lint result, the gate summary (`run_seeds.py` markdown), the failures sent to
`dv-debug`, and the hand-offs to `dv-uvm-env`. Ask `dv-testplan` to update the Test Command and Status of the items.
Consumer: `dv-cov-closure` (runs these sequences in regressions and steers their knobs).

## Files

* `scripts/run_seeds.py`: run or classify multi-seed regressions. The JSON output is also the
  regression input for `dv-cov-closure`'s gate.
* `scripts/check_seq_style.py`: style gate for SEQ-04/06/07/08 (raw RAL calls, delays, vif use, hand-written
  checks, project macros in sequences, missing VPlan IDs, objections, bare randomize, step comments, nested loops). Works on `dv/seq` or a whole env dir.
* `scripts/new_seq_lib.py`: scaffold the library.
* `assets/template/`: seq_lib pkg, seq_base (knobs + IP-level common tasks, `extern` style), cfg item + cfg
  sequence (RAL programming with `field_set` + `update_regs`), example root traffic sequence with numbered steps.
* `references/sequence_patterns.md`: patterns and anti-patterns.
