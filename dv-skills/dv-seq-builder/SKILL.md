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
Register programming goes through RAL (`set()` + `update()`, `write`, `read`, `mirror`), never raw bus items to
register addresses, so IP sequences run unchanged at SoC level. Read `references/sequence_patterns.md` before
writing non-trivial stimulus. It covers constraint design, randomize-failure avoidance, bounded waits,
reset-in-flight, and parallel streams.

## Workflow

1. **Select the items.** From the testplan, take active items whose Check involves Scoreboard or Covergroup
   (and the stimulus for SVA/RAL items), HIGH priority first. Use the sequence names already written in the Test
   Command column. Group items that share configuration and traffic so that one sequence with knobs covers several.

2. **Scaffold once per IP** (skip if the library exists):
   ```bash
   python scripts/new_seq_lib.py --ip <ip> --bus <csr_bus_vip> --dv-root dv
   ```
   Then hand the filelist lines it prints to `dv-uvm-env`.

3. **Write the stimulus.**
   * **No objections in sequences.** Never call `raise_objection` / `drop_objection`, and never use
     `starting_phase` / `get_starting_phase()`, in any child, L1 or item sequence, or in root sequences either. The base
     test holds the only run-phase objection around the root sequence. Background or reactive sequences run in
     `fork … join_none` with no objection. Before the gate, grep your files:
     `grep -nE "raise_objection|drop_objection|starting_phase" dv/seq -r` must print nothing.
   * Every randomize goes through `` `<IP>_RAND(obj, {constraints}) `` (fatal with ID `RAND` on failure). Never
     use bare `void'(x.randomize())`.
   * Defaults are `soft` constraints and named `c_dist_*` blocks; scenario knobs are `rand` fields with soft
     defaults, plus a `cfg_override` handle. That way `dv-cov-closure` can steer edge cases without copying files.
   * Every wait is bounded (`poll_field`, `fork … join_any` with a timeout) and fails with ID `SEQ_TIMEOUT`.
   * Directed scenarios are the same sequence with tight constraints: a small sequence that extends or composes the
     general one, not a separate code path and not a test class.
   * Header tag on **every** sequence class: `// VPlan: VP-0012, VP-0013  REQ-CTRL-001`.
   * Checking belongs to the env (scoreboard, RAL mirror, SVA). Sequences may add *expectations*
     (e.g. `poll_field(STATUS.TX_DONE, 1)`), but reusable checks go to the scoreboard via a hand-off.

4. **Verification gate: multi-seed, clean.** `--tests` lists the root **sequences**:
   ```bash
   python scripts/run_seeds.py --tests <ip>_traffic_seq,<new sequences…> --seeds 20 \
       --cmd "frun test-test_c=<ip>_base_test-seq_c={seq} --ip <ip> --seed {seed}" --jobs 8 \
       --out dv/regress/seq_gate_<date>.json
   ```
   (Any runner works, as long as `{seq}` and `{seed}` reach `+SEQ=` and the simulator seed. dv-script-writer's
   `regress.py --suite <suite>` gives the same classification and JSON format from the project's regression YAML.) Gate = every run
   PASS: **zero RANDOMIZE_FAIL** (solver failures or warnings anywhere in the log), **zero TIMEOUT** (UVM phase
   timeout, `SEQ_TIMEOUT`, watchdog, wall-clock kill), no UVM_ERROR/FATAL and no `SVA_FAIL`. Rule SEQ-06 requires
   at least 3 distinct seeds per new or changed root sequence. Use 20 by default, and at least 5 for long
   sequences (say so). The script groups failures by signature with a repro seed.
   * RANDOMIZE_FAIL or TIMEOUT: these are your bugs. Fix the constraints or waits and re-run.
   * UVM_ERROR or SVA_FAIL from the scoreboard, RAL or assertions: the stimulus found something. Hand the seed and
     log to `dv-debug` for a verdict. Never weaken the stimulus to make it pass. Re-run the gate after the
     verdict and the fix.

## Handing off

Report: sequences added with their VPlan_IDs, the gate summary (`run_seeds.py` markdown), the failures sent to
`dv-debug`, and the hand-offs to `dv-uvm-env`. Ask `dv-testplan` to update the Test Command and Status of the items.
Consumer: `dv-cov-closure` (runs these sequences in regressions and steers their knobs).

## Files

* `scripts/run_seeds.py`: run or classify multi-seed regressions. The JSON output is also the
  regression input for `dv-cov-closure`'s gate.
* `scripts/new_seq_lib.py`: scaffold the library.
* `assets/template/`: seq_lib pkg (with `RAND` macro), seq_base (bounded waits), cfg item +
  cfg sequence (RAL programming), example root traffic sequence.
* `references/sequence_patterns.md`: patterns and anti-patterns.
