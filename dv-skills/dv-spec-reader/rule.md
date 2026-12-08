# dv-spec-reader rules (PDF → CSR & Functions)

These rules are mandatory on every run. A run that breaks one isn't finished, even if
`check_csr.py` passes. Where SKILL.md or a script disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| SPEC-01 | Mandatory Citation | `check_csr.py` (page + section format, csr.json and REQ rows) |
| SPEC-02 | No Guessing | `check_csr.py` (every `null` named in Open questions) + review |
| SPEC-03 | Identifier Fidelity | `check_csr.py` (`spec_name` present, `sv_name` legal) + review against the PDF |
| SPEC-04 | Bit-Field Integrity | `check_csr.py` (gate) |
| SPEC-05 | Access Semantics | `check_csr.py` (policy list, `volatile` tag on every field) + review |
| SPEC-06 | Downstream Handoff | presence of `csr.json` + `spec_summary.md` |
| SPEC-07 | Concurrency & Priority | `check_csr.py --summary` (race row per SW+HW field, UNSPECIFIED in Open questions) + review |

---

## SPEC-01: Mandatory Citation
**Rule.** Every extracted functional requirement, timing constraint, and register field must cite its
exact PDF page and section (`p.42 §4.3.2`).

**Why.** Downstream skills and reviewers must be able to verify every fact without re-reading the spec.
A value without a citation can't be checked, so it can't be trusted.

**Comply.**
- `csr.json`: every register *and* every field has `"source": "p.<page> §<section>"` (a table reference may
  follow, e.g. `"p.42 §4.3.2 Table 4-7"`). A register-level source alone doesn't cover its fields.
- `spec_summary.md`: the Source column of every REQ row and every timing/interface/parameter row uses the
  same `p.<page> §<section>` form.
- If the PDF has no section numbers, cite the page plus the nearest heading text: `p.42 "TX Control"`.

**Violations.** `"source": "Table 5-2"` (no page/section) · `"source": "p.41"` (no section) · a REQ row
with an empty Source cell.

## SPEC-02: No Guessing
**Rule.** Never invent missing reset values, access policies, or error behaviors. Mark them unresolved
(`null` in `csr.json`) and list them in the *Open questions* section of `spec_summary.md`.

**Why.** A guessed value becomes a "fact" in the RAL, testplan and scoreboard, and the eventual
mismatch gets debugged as an RTL bug.

**Comply.**
- Spec silent on a value: `"reset": null` / `"access": null`, with a `notes` entry saying what was searched.
- **Spec contradicts itself** (table says RO, text says W1C; two different reset values): also `null`. Don't
  pick the "more specific" or "more likely" statement. Quote both, with citations, in `notes`.
- Every `null` gets a numbered item in the *Open questions* section of `spec_summary.md` that names the item
  by its `spec_name`, quotes the spec, and asks the designer. Missing error behaviour goes there too, with
  `UNSPECIFIED:` at the start of the related REQ row.
- Inferring from "typical" IP, from RTL, or from a previous project counts as guessing. RTL is not the spec.
- `gen_ral.py` refuses to generate while any `null` remains, so the answer must come from the designer.

**Violations.** Filling a missing reset with `0x0` · assuming `RW` because the table omits access · choosing
the register table's value over a contradicting paragraph · writing "error is ignored" when the spec doesn't say.

## SPEC-03: Identifier Fidelity
**Rule.** Preserve exact register, field, and signal names from the spec without renaming or
normalizing capitalization.

**Why.** Names are the join key between the spec, RTL, RAL, testplan and debug reports. A renamed field
breaks traceability and grep.

**Comply.**
- Every block, register, field and memory stores **both** names: `spec_name` is the name copied character for
  character from the spec (`"TX-CTRL"`, `"TxEn"`), and `sv_name` is a legal SystemVerilog identifier derived from it
  (`"TX_CTRL"`, `"TxEn"`). Derive `sv_name` mechanically (illegal characters → `_`), keep the case, and change
  nothing else.
- Requirement text, open questions and testplan references use `spec_name`. Generated code uses `sv_name`.
- Typos in the spec are preserved in `spec_name` and noted as an open question.

**Violations.** Upper-casing `TxCtrl` to `TXCTRL` in `spec_name` · expanding `CFG` to `CONFIG` · dropping a
`_REG` suffix · storing only a "cleaned" name.

## SPEC-04: Bit-Field Integrity
**Rule.** Run the Python CSR validator on `csr.json`. Fail if any fields overlap, exceed the register
width, or have mismatched reset value widths.

**Why.** A structurally invalid register map produces a RAL that compiles but checks the wrong bits.

**Comply.**
- `python scripts/check_csr.py dv/spec/csr.json --summary dv/spec/spec_summary.md` must report `GATE PASS`
  before hand-off. Paste the final line into the hand-off message.
- Fix errors by going back to the cited PDF page, not by editing values until the checker is quiet.
- If the spec itself is inconsistent (e.g. two fields claim the same bit), record it under SPEC-02 and
  stop. Don't choose one.

## SPEC-05: Access Semantics
**Rule.** Explicitly preserve access types (RW, RO, W1C, W1S, WO, RC) and flag hardware-updated
(volatile) fields so RAL checks do not false-fail later.

**Why.** A W1C field recorded as RW, or a status field not marked volatile, makes `uvm_reg_hw_reset_seq` and
bit-bash fail on correct RTL.

**Comply.**
- Map spec wording to the UVM policy exactly (see `references/csr_schema.md`). Never simplify W1C, W1S
  or RC to RW/RO.
- Every field carries an explicit `"volatile"` tag (`true`/`false`). A missing tag is a review finding.
- Set `"volatile": true` on every field that hardware can change: status, counters, interrupt flags,
  FIFO levels, self-clearing bits.
- If the access type is missing or contradictory, use `null` (SPEC-02), not a default.

## SPEC-06: Downstream Handoff
**Rule.** Output machine-readable `csr.json` (or `.rdl`) plus a concise `spec_summary.md`, so downstream
skills never re-open the raw PDF.

**Why.** Each re-read of the PDF is a chance for a different interpretation. One extraction, one source of truth.

**Comply.**
- Deliverables: `dv/spec/csr.json` (or `.rdl` generated from it) and `dv/spec/spec_summary.md`, whose
  *Open questions* section holds every unresolved item.
- `spec_summary.md` contains everything downstream needs: REQ table, interfaces/clocks/resets,
  parameters, FSMs, and error/corner behaviour, each cited.
- If a downstream skill has to open the PDF, that's a defect in this skill's output. Fix the summary.

## SPEC-07: Concurrency & Priority
**Rule.** For corner cases, identify every pair of operations that can act on the same state in the same cycle,
and record which one the spec says is prioritized. If the spec does not specify it, always warn the user.

**Why.** Same-cycle collisions (a hardware set and a software clear, a push and a pop at full) are where RTL
quietly picks a winner nobody agreed on. A race that isn't written down is never targeted by stimulus, so the
first time it happens is in silicon.

**Comply.**
- `spec_summary.md` §7 has one `REQ-RACE-NNN` row per pair: Operation A, Operation B, Shared state (by exact
  `spec_name`, `REG.FIELD` for fields), Winner/outcome, Source (page + section).
- Every field software and hardware can both change (volatile and not RO, or access unresolved) is named in some
  row's Shared state. Also look for FIFO push/pop at the boundaries, enable/disable, start/stop/abort,
  back-to-back commands, soft reset or clear vs activity, config change mid-transfer, interrupt set vs clear/mask,
  arbitration.
- The winner is taken only from the spec, with a citation. When the spec is silent or contradictory, Winner is
  `UNSPECIFIED`, the ID is listed in Open questions, and the hand-off message warns the user with the checker's
  SPEC GAPS list. This is SPEC-02 applied to priorities: never infer a winner from RTL or habit.

