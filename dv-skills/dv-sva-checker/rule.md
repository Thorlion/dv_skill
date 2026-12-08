# dv-sva-checker rules (SystemVerilog Assertions)

These rules are mandatory on every run. Checkers that break one aren't finished, even if the cover
gate passes. Where SKILL.md, a template or a script disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| SVA-01 | Strict RTL Isolation | diff: no RTL file changed |
| SVA-02 | Clock & Reset Gating | `lint_sva.py` (clock/reset present, hard-coded polarity warning) + review of domain |
| SVA-03 | Anti-Vacuity | `lint_sva.py` (companion covers) + `check_sva_cover.py` (gate) |
| SVA-04 | No VIP Duplication | review against the VIP's `ftel_<proto>_if_sva.svh` |
| SVA-05 | Traceable Error Reporting | `lint_sva.py` (label prefix, value-message argument) |
| SVA-06 | Compile Guard | `lint_sva.py` (guards) + `check_compile_warnings.py` (zero warnings) |
| SVA-07 | Race & Priority Checkers | review against testplan RACE_PRIORITY items + `check_sva_cover.py` (collision covers hit) |
| FILE-01 | `ftel_` File Names (project-wide) | `dv-script-writer/scripts/check_sv_files.py` `dv/sva dv/vip/<proto>_vip/ftel_<proto>_if_sva.svh` (NAME) |
| FILE-02 | Include Guard in Every SV File (project-wide) | `dv-script-writer/scripts/check_sv_files.py` `dv/sva dv/vip/<proto>_vip/ftel_<proto>_if_sva.svh` (GUARD) |

---

## SVA-01: Strict RTL Isolation
**Rule.** Never edit RTL files to insert assertions. Place all checkers in `*_sva.sv` and connect them via
`*_bind.sv`.

**Why.** RTL belongs to design. Edits there change what gets synthesized and reviewed, and get lost on the next RTL drop.

**Comply.**
- One checker module per DUT module (or per concern) in `dv/sva/ftel_<name>_sva.sv`, attached by
  `bind <dut_module> <name>_sva u_<name>_sva (.*);` in `dv/sva/ftel_<ip>_bind.sv`.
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
- Bus-protocol assertions live in the VIP interface (`dv/vip/<proto>_vip/ftel_<proto>_if_sva.svh`). Before writing an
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

## SVA-07: Race & Priority Checkers
**Rule.** For every testplan item tagged `Corner=RACE_PRIORITY`, cover the exact same-cycle collision of the two
operations, and assert the outcome only when the spec names the winner. Where the spec leaves the priority
undefined, never assert a winner: cover the collision and warn the user.

**Why.** A race is verified only if the collision really happened (the cover) and the result was checked (the
assertion). An assertion of an unspecified winner encodes a guess, which either fails correct RTL or freezes the
RTL's accidental choice into the checker.

**Comply.**
- `` `SVA_COVER(c_VP_NNNN_race_<what>, opA && opB) ``: both operations in the same cycle (sequence form, no implication).
- Spec winner given: `` `SVA_ASSERT(a_VP_NNNN_race_<what>, opA && opB |=> <winner's outcome>, <values>) `` with a
  `// SPEC: REQ-RACE-NNN p.x §y` comment. Its companion cover is the collision cover above.
- Winner `UNSPECIFIED`: the collision cover only, with the comment `// SPEC GAP: REQ-RACE-NNN priority unspecified;
  no assertion until the designer answers`. List it under **Spec gaps** in the hand-off message.
- An unhit collision cover is reported as UNVERIFIED like any other (SVA-03) and handed to dv-seq-builder /
  dv-cov-closure for stimulus.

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
Other guards (`SYNTHESIS` / `ASSERT_ON`, per-macro `ifndef`) go inside it. Gate: `dv-script-writer/scripts/check_sv_files.py dv/sva dv/vip/<proto>_vip/ftel_<proto>_if_sva.svh`
must PASS (`--fix-guards` inserts or renames a guard; review the diff).

