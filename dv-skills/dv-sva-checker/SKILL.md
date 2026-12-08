---
name: dv-sva-checker
description: Write SystemVerilog Assertions for IP behaviour (FSM legality, FIFO overflow/underflow, latency bounds, CSR-to-output behaviour) as separate checker modules attached with bind files (never edited into RTL), labelled with the VPlan_ID or Spec_Ref they verify, guarded for synthesis, with a companion cover for every implication, proven by a clean compile with zero warnings and every cover hit non-vacuously. Can also fix or extend the bus-protocol assertions inside a VIP interface. Use whenever someone asks for assertions, SVA, checkers, bind files, cover properties, formal-ready properties, or "check that X always happens within N cycles".
---

# dv-sva-checker

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 6 of the DV pipeline. Assertions check cycle-level rules that a scoreboard can't see and point at the
exact cycle of the bug. Covers prove the rules were actually exercised. An assertion that never fires because its
antecedent never happens is worse than no assertion, because it reports a pass for something never tested.

## Ownership

* **Owns (write):** `dv/sva/**`: `ftel_<ip>_sva.sv` (IP checker modules), `ftel_<ip>_bind.sv`, `ftel_<ip>_sva.f`, and the master
  copy of `ftel_sva_macros.svh`.
* **May modify:** the bus-protocol assertions inside a VIP interface, `dv/vip/<proto>_vip/ftel_<proto>_if_sva.svh`
  (owned by dv-vip-builder), to fix or extend a protocol rule. Change only that file, never other VIP files, and keep
  its protocol label style (`a_<rule>` / `c_<rule>` with a `// SPEC: <protocol doc> §x.y` comment; the VPlan/REQ
  label prefix is for IP assertions only). Report the change to dv-vip-builder so it re-runs its loopback gate.
* **Reads:** `dv/spec/spec_summary.md` (requirements, timing, FSMs, reset polarity), RTL (port and internal
  signal names), testplan items with Check=SVA, VIP interface definitions.
* **Never writes:** RTL, other VIP files, env, tb filelist. To get `ftel_<ip>_sva.f` compiled, send a hand-off
  to `dv-uvm-env`.

**Split of work:** bus-protocol rules (handshake, stability, legal encodings) live in the VIP interface and
are not duplicated in `dv/sva`. IP checkers cover DUT invariants: FSM legality, FIFO overflow/underflow, latency
bounds, CSR field → output behaviour, mutual exclusion, and X on DUT control.

## Rules

* **Bind, don't embed.** One checker module per DUT module (or concern). Ports are named exactly like the
  target's signals so `bind <dut> <checker> u_x (.*);` connects them. Internal RTL signals are reached by name
  through the bind, never by hierarchical path, and RTL files are never edited.
* **Macros only:** `` `SVA_ASSERT(a_<REF>_<rule>, prop, msg) ``, `` `SVA_ASSUME(m_<REF>_<rule>, prop, msg) ``,
  `` `SVA_COVER(c_<REF>_<rule>, seq) `` from `ftel_sva_macros.svh`. `<REF>` is the VPlan_ID (`VP_0004`) or Spec_Ref
  (`REQ_CTRL_001`) with `-` replaced by `_`. `msg` is a `$sformatf` with the failing **`$sampled()`** signal
  values. The macro prints `SVA_FAIL <label> <scope> t=<time> <values>` (or `SVA_COVER_HIT <label> <scope>`),
  which `check_uvm_log.py`, `run_seeds.py` and `log_triage.py` all detect.
* **Clock and reset (SVA-02):** module-wide `default clocking` and `default disable iff (...)` are fine and
  preferred. The reset condition must match the DUT's reset polarity and clock domain from `spec_summary.md` §2:
  derive it from a parameter (`RST_ACTIVE_LOW`, as in the template), never a hard-coded `!rst_n`. For several clock
  domains, use one checker module per domain, or explicit `@(posedge clk_b) disable iff (…)` on the properties
  that need it. A property that must hold *during* reset goes in its own module without a disable.
* **Companion covers (SVA-03):** every implication assertion `a_X: A |-> B` gets `c_X: A ##0 B` (or `A ##1 B` for
  `|=>`), with the same suffix. Other non-trivial assertions get a cover of their interesting condition. Covers
  never use `|->` or `|=>`, so a hit is always a real occurrence.
* **Compile guard (SVA-06):** every `*_sva.sv`, `*_bind.sv` (and VIP `*_if_sva.svh`) body is wrapped in
  `` `ifndef SYNTHESIS `` / `` `ifdef ASSERT_ON ``. Simulation compiles with `+define+ASSERT_ON` (in `ftel_<ip>_sva.f`).
* Prefer simple, bounded properties: `##[1:N]` with N from the spec, not `##[1:$]` in assertions (unbounded
  liveness never fails in simulation). Avoid `$past` depth > a few cycles. Use an auxiliary register in the
  checker instead. Keep assertions formal-friendly: no `$urandom`, no class references, no `#` delays.

## Workflow

1. **List the properties.** From spec_summary.md (Timing, Reset, Error, FSM sections) and the testplan's
   Check=SVA items, write a table: label · VPlan_ID/REQ · type (assert/cover) · signals · bound in. For each FSM:
   legal transitions only, plus a cover per state. Check the VIP's `ftel_<proto>_if_sva.svh` first, so bus rules
   aren't duplicated.
   **Race / priority items (SVA-07):** for every `Corner=RACE_PRIORITY` item, a cover of the exact same-cycle
   collision (`c_VP_NNNN_race_<what>`, both operations true in one cycle) and, only when spec_summary §7 names the
   winner, an assertion of the winner's outcome (`a_VP_NNNN_race_<what>`, e.g. `hw_set && sw_w1c |=> tx_done`).
   If the winner is `UNSPECIFIED`, write the cover only with a `// SPEC GAP: REQ-RACE-NNN` comment, and warn the
   user in the hand-off. Never choose a winner from the RTL.
2. **Copy templates** from `assets/template/` into `dv/sva/` (rename `IP`, fill placeholders):
   `ftel_sva_macros.svh`, `ftel_IP_sva.sv`, `ftel_IP_bind.sv`, `ftel_IP_sva.f`. Set `RST_ACTIVE_LOW` to the DUT's polarity.
3. **Write the checkers**, then lint (IP checkers plus any VIP interface file you touched):
   ```bash
   python scripts/lint_sva.py "dv/sva/*_sva.sv" "dv/vip/*/*_if_sva.svh" --bind "dv/sva/*_bind.sv"
   ```
   Fix every error: missing guard, missing value message, label without VPlan/REQ prefix, missing clock or
   reset, implication without a companion cover, cover using implication, unbound module.
4. **Verification gate. All parts must pass.**
   * **Compile clean with zero warnings in assertion sources** (full testbench + `ftel_<ip>_sva.f`):
     ```bash
     python <dv-uvm-env>/scripts/check_uvm_log.py comp.log --compile-only
     python scripts/check_compile_warnings.py comp.log --paths dv/sva dv/vip/<proto>_vip/ftel_<proto>_if_sva.svh
     ```
     Fix each warning at its source (port-width mismatch, implicit net, unconnected `.*` port), never with tool
     waivers.
   * **All covers non-vacuously hit, zero `SVA_FAIL`**, across the regression (dv-seq-builder's sequences, many seeds):
     ```bash
     python scripts/check_sva_cover.py --sva "dv/sva/*_sva.sv" "dv/vip/*/*_if_sva.svh" --logs "dv/regress/logs/*.log"
     ```
     For formal or raw covers, export the tool's cover report to CSV (`name,hits[,vacuous]`) and pass `--report-csv`.
   * **Unhit cover = UNVERIFIED.** Never delete or weaken it. List it, with its assertion, as UNVERIFIED in the
     hand-off. Then either hand off for stimulus (`dv-seq-builder` / `dv-cov-closure`, with the cover name and
     VPlan_ID), or, if it is unreachable by design, send it to `dv-cov-closure`'s exclusion review with the exact
     `rtl_file:line` reasoning. An exclusion counts only after an engineer approves it. Until then the gate stays red.
   * **An `SVA_FAIL`**: hand the log and seed to `dv-debug`. The verdict decides whether the assertion (SVA Bug), the
     RTL, or the spec gets fixed.

   **File rules (FILE-01/02), part of the gate:** every `.sv` / `.svh` / `.f` file you created is named `ftel_…`
   (file names only; class, module and sequence names don't change) and every `.sv` / `.svh` is wrapped in its own
   guard, `` `ifndef FTEL_<FILE_NAME>_<EXT> `` … `` `endif ``, as the first and last code lines:
   ```bash
   python <skills>/dv-script-writer/scripts/check_sv_files.py dv/sva   # plus the VIP ftel_<proto>_if_sva.svh if you changed it
   ```

## Handing off

List **Spec gaps** first when there are any: every RACE_PRIORITY item checked by a cover only because the spec
doesn't define the winner (REQ-RACE ID, the two operations, the cover label).

Report: property counts (assert/assume/cover) per module, lint result, compile and warning-gate results, the cover
hit table (from `check_sva_cover.py --per-instance`), UNVERIFIED covers, assertion failures sent to dv-debug, any
change made to a VIP `*_if_sva.svh`, and the hand-offs (filelist inclusion, unhit covers needing stimulus).

## Files

* `scripts/lint_sva.py`: static gate (guards, labels, value messages, clock/reset, companions, binds).
* `scripts/check_compile_warnings.py`: zero-warning gate for assertion sources.
* `scripts/check_sva_cover.py`: cover-hit + assertion-failure gate over logs or a CSV report.
* `scripts/sva_parse.py`: shared source scanner.
* `assets/template/`: `ftel_sva_macros.svh` (master copy), IP checker, bind, filelist.
