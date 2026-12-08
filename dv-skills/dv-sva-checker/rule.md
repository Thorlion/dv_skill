# dv-sva-checker rules (SystemVerilog Assertions)

These rules are mandatory on every run. Checkers that break one aren't finished, even if the cover
gate passes. Where SKILL.md, a template or a script disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| SVA-01 | Strict RTL Isolation | diff: no RTL file changed |
| SVA-02 | Clock & Reset Gating | `lint_sva.py` (clock/reset present, hard-coded polarity warning) + review of domain |
| SVA-03 | Anti-Vacuity | `lint_sva.py` (companion covers) + `check_sva_cover.py` (gate) |
| SVA-04 | No VIP Duplication | review against the VIP's `<proto>_if_sva.svh` |
| SVA-05 | Traceable Error Reporting | `lint_sva.py` (label prefix, value-message argument) |
| SVA-06 | Compile Guard | `lint_sva.py` (guards) + `check_compile_warnings.py` (zero warnings) |

---

## SVA-01: Strict RTL Isolation
**Rule.** Never edit RTL files to insert assertions. Place all checkers in `*_sva.sv` and connect them via
`*_bind.sv`.

**Why.** RTL belongs to design. Edits there change what gets synthesized and reviewed, and get lost on the next RTL drop.

**Comply.**
- One checker module per DUT module (or per concern) in `dv/sva/<name>_sva.sv`, attached by
  `bind <dut_module> <name>_sva u_<name>_sva (.*);` in `dv/sva/<ip>_bind.sv`.
- Internal signals are reached through the bind's port list, never by editing RTL or by hierarchical
  paths inside the checker.

## SVA-02: Clock & Reset Gating
**Rule.** Every concurrent property must be sampled on the right clock and disabled by the right reset: the
DUT's clock domain and reset polarity. A module-wide `default clocking` and `default disable iff (<reset_cond>)`
satisfy this for every property in the module. A property may also specify its own clock and `disable iff`.

**Why.** A property on the wrong clock or reset polarity either never fires or fires constantly during reset.

**Comply.**
- Each checker module declares `default clocking` and `default disable iff (<reset_cond>)`, or each property names
  its own `@(…)` and `disable iff (…)`.
- `<reset_cond>` matches the DUT's reset polarity from `spec_summary.md` §2 (Interfaces, clocks and resets) and is
  derived from a parameter (`RST_ACTIVE_LOW`). Never hard-code `!rst_n` on the assumption that resets are active-low.
- One checker module per clock domain (or explicit clocks on the properties of another domain).
- Properties that must hold *during* reset (e.g. outputs idle) are written without `disable iff`, in their own
  module, and commented as reset-phase checks.

## SVA-03: Anti-Vacuity
**Rule.** Pair every non-trivial `assert property` with a `cover property` that proves the antecedent triggers
in simulation. Flag any zero-hit cover as unverified.

**Why.** An implication whose antecedent never happens passes vacuously and gives false confidence.

**Comply.**
- For `a_X: A |-> B`, write `c_X: A ##0 B` (or at least `A`). Covers never use `|->` or `|=>`.
- `lint_sva.py` must report no missing companions. `check_sva_cover.py` over the regression logs must
  report every cover hit.
- Each zero-hit cover is listed as **UNVERIFIED** in the hand-off, together with its assertion, and is never
  deleted or weakened. It goes to dv-seq-builder/dv-cov-closure for stimulus or, if unreachable by design, to
  dv-cov-closure's exclusion review with `rtl_file:line` evidence; it counts as closed only after engineer approval.

## SVA-04: No VIP Duplication
**Rule.** Do not duplicate bus-protocol assertions owned by dv-vip-builder. Focus on DUT invariants (FSM legality,
FIFO overflow/underflow, latency bounds, CSR-to-output behavior). This skill may modify the VIP's interface
assertions; dv-vip-builder never modifies IP assertions.

**Why.** Duplicate protocol checks fail twice for one bug and drift apart when the VIP is updated. One owner per
check keeps them consistent.

**Comply.**
- Bus-protocol assertions live in the VIP interface (`dv/vip/<proto>_vip/<proto>_if_sva.svh`). Before writing an
  interface-level property, check there. If the rule is missing or wrong, fix or extend it **in that file**
  (allowed), re-run `lint_sva.py` on it, and tell dv-vip-builder to re-run its loopback gate. Never copy it into `dv/sva`.
- `dv/sva` holds DUT-specific properties: legal FSM states and transitions, no FIFO overflow or underflow, bounded
  request-to-response latency from the spec, CSR field → output behaviour, mutual exclusion, and X on DUT control.

## SVA-05: Traceable Error Reporting
**Rule.** Name every IP assertion with a `Spec_Ref` or `VPlan_ID` prefix, and emit `$error` with the failing
signal values and timestamp. Bus-protocol assertions in a VIP interface (owned by dv-vip-builder) use protocol
labels (`a_<rule>`) with a `// SPEC: <protocol doc> §x.y` comment instead, also when this skill edits them.

**Why.** A failure message must say which requirement broke and what the signals were, without a waveform.

**Comply.**
- Labels: `a_<REF>_<rule>` / `c_<REF>_<rule>`, where `<REF>` is the Spec_Ref or VPlan_ID with `-` replaced by
  `_` (e.g. `a_REQ_FIFO_001_no_overflow`, `c_VP_0012_req_gets_ack`).
- Use the macros: `` `SVA_ASSERT(<label>, <prop>, $sformatf("<sig>=%0h …", $sampled(<sig>), …)) ``. The macro emits
  `$error("SVA_FAIL <label> <scope> t=<time> <values>")`. `$sampled()` prints the values the property evaluated,
  and the `SVA_FAIL <label>` tag is what the log gates detect.

## SVA-06: Compile Guard
**Rule.** Guard bind/SVA code behind a standard macro (e.g. `` `ifndef SYNTHESIS `` / `` `ifdef ASSERT_ON ``) and
verify zero compile warnings.

**Why.** Checker code must never reach synthesis or lint flows, and warnings in checkers often mean
unconnected ports, which silently check nothing.

**Comply.**
- Every `*_sva.sv`, `*_bind.sv` and VIP `*_if_sva.svh` body is wrapped:
  ```systemverilog
  `ifndef SYNTHESIS
  `ifdef ASSERT_ON
    … checker module / bind statements …
  `endif
  `endif
  ```
- Simulation compiles with `+define+ASSERT_ON`. The compile log has zero errors and **zero warnings**
  attributable to assertion sources (`check_compile_warnings.py --paths dv/sva …`): bind port mismatches,
  implicit nets, width truncation.
