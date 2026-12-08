# dv-uvm-env rules (Reusable IP & SoC Environment)

These rules are mandatory on every run. An env that breaks one isn't finished, even if the
bring-up gate passes. Where SKILL.md or a template disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| ENV-01 | Harness-Based Wiring | review: no hierarchical paths in classes; config_db sets only in harness |
| ENV-02 | Config-Driven Topology | review of `<ip>_env_cfg` and `build_phase` |
| ENV-03 | Generated RAL Only | `gen_ral.py` header in the RAL file; no hand edits |
| ENV-04 | Thin Base Test | review of `<ip>_base_test` (single test, `+SEQ=`) and env RAL wiring |
| ENV-05 | Black-Box Scoreboard & Drain Check | review + smoke run |
| ENV-06 | Bring-Up Gate | `check_uvm_log.py` ×3 (gate) |

---

## ENV-01: Harness-Based Wiring
**Rule.** Register all virtual interfaces into `uvm_config_db` through a bind-based harness (`*_harness.sv`).
Never hardcode hierarchical DUT paths inside UVM classes, so the env drops cleanly into an SoC.

**Why.** Hierarchical paths in classes tie the env to one top level. A bound harness travels with the DUT
module to wherever it is instantiated.

**Comply.**
- `<ip>_harness` is bound into the DUT module (`bind <dut> <ip>_harness u_harness (.*);`). It instantiates
  the interfaces, connects them to the DUT's signals by name, and calls `uvm_config_db#(virtual …)::set` for
  each one, using an instance-specific scope (`$sformatf("%m")`) so multiple DUT instances stay distinct.
- `tb_top` only generates clocks/resets, instantiates the DUT and calls `run_test()`. It doesn't `set` vifs.
- No string or path like `tb_top.u_dut.` anywhere in UVM classes, and no `$root` or `uvm_hdl_*` for checking.

## ENV-02: Config-Driven Topology
**Rule.** Control sub-agent `is_active`, `has_scoreboard`, `has_coverage`, and `has_ral` flags strictly through
a top `env_cfg` object. `has_coverage` controls only the env's own coverage; VIP protocol coverage is always on.

**Why.** The same env must build as a full active IP bench or as a passive SoC monitor, with no code change.

**Comply.**
- `<ip>_env_cfg` holds one agent cfg per interface (each with `is_active`) plus `has_scoreboard`,
  `has_coverage` and `has_ral`. The env reads only these to decide what to build and connect.
- `has_coverage` builds or skips the env-level coverage component (`<ip>_env_cov`). It is never passed to VIP
  agents: their protocol coverage stays on (VIP-02).
- No `if (test_name == …)`, no plusarg parsing and no `#ifdef` topology switches inside the env.
- With `has_ral = 0` the env builds and runs without a register model (SoC passive use).

## ENV-03: Generated RAL Only
**Rule.** Build `uvm_reg_block` from `csr.json` or SystemRDL with a script. Never hand-type register offsets,
reset values, or bit-field masks.

**Why.** Hand-typed RAL drifts from the spec on the first revision and produces false reset/bit-bash failures.

**Comply.**
- `<ip>_ral_pkg.sv` is produced by `scripts/gen_ral.py` (or a SystemRDL generator) and carries the
  "GENERATED … do not edit" header.
- Wrong values are fixed in `csr.json` (via dv-spec-reader) and regenerated.
- Hand-written code may wrap the generated block (callbacks, custom frontdoors) but must not
  duplicate offsets, resets or masks.

## ENV-04: Thin Base Test
**Rule.** `base_test` owns topology construction (env_cfg + env) and top-level objection control. The env
wires the RAL adapter and predictor itself, so it stays self-contained at SoC level. Never embed scenario stimulus
inside `uvm_test`. One base test runs every scenario sequence.

**Why.** Stimulus in tests can't be reused, composed, or run at SoC level. Sequences can. An env that wires its own
register prediction can be dropped into a larger env without the SoC test knowing its internals.

**Comply.**
- `<ip>_base_test`: creates `env_cfg` from the harness-registered vifs, applies `configure_cfg()` knobs, creates
  the env, sets the global timeout, raises and drops the run-phase objection, and starts the root virtual
  sequence selected by `+SEQ=<seq>` (factory, by name) on `env.vseqr`.
- `<ip>_env`: builds (or adopts) the register model and connects adapter + `uvm_reg_predictor` to the map,
  with explicit prediction, under `has_ral`.
- No other `uvm_test` classes for scenarios. Derived tests may only change cfg knobs or factory overrides, and
  never contain `start_item`, register writes, `#` delays or loops.

## ENV-05: Black-Box Scoreboard & Drain Check
**Rule.** Scoreboards must verify end-to-end transactions from monitor `analysis_port`s without peeking
at internal RTL nets, and must fail in `check_phase` if expected queues are non-empty.

**Why.** A scoreboard that reads internal state checks the RTL against itself. A scoreboard that ignores
leftovers misses lost transactions.

**Comply.**
- Inputs come only from monitor analysis ports (and the RAL mirror for configuration). No probe
  interfaces, no hierarchical references, no `uvm_hdl_read`.
- `check_phase` reports `uvm_error` for every non-empty expected queue, with the first leftover item.
- Tests must drain (wait for in-flight traffic to complete) before dropping the objection.

## ENV-06: Bring-Up Gate
**Rule.** Environment setup finishes only after clean compile/elaboration, a passing
`uvm_reg_hw_reset_seq`, and one passing smoke sequence.

**Why.** Every later skill builds on this env. Starting on a broken env multiplies the debug cost.

**Comply.**
1. Compile/elaborate: `check_uvm_log.py comp.log --compile-only` → GATE PASS. Bind and port warnings
   are reviewed, and unconnected `.*` ports are fixed.
2. `+UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_hw_reset_seq` (wrapping `uvm_reg_hw_reset_seq`): zero
   UVM_ERROR/FATAL, `TEST PASSED`.
3. `+UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_smoke_seq`: zero UVM_ERROR/FATAL, `TEST PASSED`, at least one
   scoreboard match.
Report all three results with log paths. Mismatches are triaged (dv-debug), never silenced.
