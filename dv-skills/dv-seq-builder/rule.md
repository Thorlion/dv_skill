# dv-seq-builder rules (Layered & Virtual Sequences)

These rules are mandatory on every run. Stimulus that breaks one isn't finished, even if the
seed regression passes. Where SKILL.md or a template disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| SEQ-01 | Sequences Over Tests | review: no new `uvm_test` classes for scenarios |
| SEQ-02 | Read-Only Environment Boundary | diff: only `dv/seq/**` changed |
| SEQ-03 | RAL-First CSR Access | review: no raw bus items to register addresses |
| SEQ-04 | Objection Discipline | grep: no `raise_objection` in child/item sequences |
| SEQ-05 | Soft Constraints & Knobs | review of constraint blocks |
| SEQ-06 | Traceability & Multi-Seed Gate | header tags + `run_seeds.py` (gate) |

---

## SEQ-01: Sequences Over Tests
**Rule.** Implement new scenarios as composable sequences or virtual sequences selectable via `+SEQ=` or
factory overrides. Never clone new `uvm_test` classes for routine scenarios.

**Why.** Test classes multiply and drift. Sequences compose, nest, and run unchanged at SoC level.

**Comply.**
- Each scenario is a root (virtual) sequence named `<ip>_<feature>_seq`, exactly as in the testplan's Test
  Command, registered with the factory and run as
  `+UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_<feature>_seq` (testplan Test Command:
  `frun test-test_c=<ip>_base_test-seq_c=<ip>_<feature>_seq …`).
- Variants are knobs on the sequence (plusargs read in the sequence, or factory type/instance overrides),
  not new test classes.
- A new `uvm_test` is justified only by a topology/config change that `env_cfg` knobs can't express. That
  change is a hand-off to dv-uvm-env.

## SEQ-02: Read-Only Environment Boundary
**Rule.** Do not modify VIP drivers, monitors, scoreboards, or env wiring from this skill. If a required hook
is missing, stop and escalate to dv-uvm-env.

**Why.** Many sequence authors share one env. A local env patch breaks everyone else's tests.

**Comply.**
- Writes are limited to `dv/seq/**`. No test classes.
- Missing sequencer handle, cfg knob, scoreboard feature, reset hook or VIP capability: write a hand-off
  (`dv/handoffs/…-dv-seq-builder-to-dv-uvm-env-….md` or `…-to-dv-vip-builder-…`) and stop that scenario.
  Don't work around it in the sequence.

## SEQ-03: RAL-First CSR Access
**Rule.** Perform all register configuration through `uvm_reg` (`write`/`read`/`mirror`) rather than raw bus
transactions, so IP sequences run unchanged at SoC level.

**Why.** At SoC level, the CSR bus, address base and protocol change, and only the register model abstracts that.
Raw writes also leave the mirror stale.

**Comply.**
- Use `set()` + `update()`, `write()`, `read()`, `mirror(UVM_CHECK)`, `poll` helpers on `uvm_reg_field`.
- No `<bus>_item` with a register address, no hard-coded offsets, no `regmodel.default_map` address math.
- Negative tests that need illegal bus accesses (reserved addresses, bad strobes) use the VIP atomic
  sequences on purpose and are commented as such. They aren't configuration.

## SEQ-04: Objection Discipline
**Rule.** Forbid `raise_objection` / `drop_objection` inside child or item sequences. Objections belong only
at the `base_test` or root virtual sequence boundary, so sequences compose cleanly in `fork … join`.

**Why.** Objections scattered across child sequences cause end-of-test hangs and early exits once sequences are nested.

**Comply.**
- Child sequences, L1 sequences and item sequences: no objection calls, no `starting_phase` use. Checked with
  `grep -nE "raise_objection|drop_objection|starting_phase" dv/seq -r` before the gate.
- `<ip>_base_test` holds the run-phase objection around the root sequence (the rule allows the root sequence to hold it
  instead; this project keeps it in the base test only).
- Background/reactive sequences run in `fork … join_none` without objections.

## SEQ-05: Soft Constraints & Knobs
**Rule.** Write default distributions with `soft` constraints and config knobs, so dv-cov-closure can steer edge
cases without duplicating sequence files.

**Why.** Hard default distributions force closure to copy the whole sequence to change one weight.

**Comply.**
- Hard constraints encode only spec legality (and cite the REQ). Everything else (sizes, delays,
  distributions, modes) is `soft` or lives in a named `c_dist_*` block that can be turned off with `constraint_mode(0)`.
- Expose scenario knobs as `rand` fields with soft defaults, plus an override handle for exact
  configurations (`cfg_override`).
- Every `randomize()` is checked (`` `<IP>_RAND `` macro). A failure is a `uvm_fatal` with ID `RAND`.

## SEQ-06: Traceability & Multi-Seed Gate
**Rule.** Tag every sequence header with its target `VPlan_ID`(s), and pass **at least 3 distinct random
seeds** with zero `randomize()` failures and zero watchdog timeouts.

**Why.** Untagged sequences can't be traced to the plan. A single passing seed proves very little about random stimulus.

**Comply.**
- Header comment on every sequence class: `// VPlan: VP-0012, VP-0013  REQ-CTRL-001` (VPlan_IDs from the
  testplan's "No." column).
- `run_seeds.py --tests <root sequences> --seeds N` with N ≥ 3 distinct seeds per new or changed root sequence
  (20 by default). Gate: every run PASS, so zero `RANDOMIZE_FAIL` and zero `TIMEOUT`.
- Failures from checkers (scoreboard/SVA/RAL) go to dv-debug with the seed. Stimulus isn't weakened to pass.
