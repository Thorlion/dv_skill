# dv-testplan rules (Spec → Excel Test Plan)

These rules are mandatory on every run. A run that breaks one isn't finished, even if
`check_testplan.py` passes. Where SKILL.md or a script disagrees with a rule, follow the rule and report the mismatch.

The plan uses the project's FU3 IP testplan format (see SKILL.md). The rules map onto it like this
(provisional until the field-writing guide is provided):

| Rule concept | Where it lives in the format |
|--------------|------------------------------|
| VPlan_ID | column A "No.", `VP-0001` |
| Spec / CSR trace, Check_Method, Scope, corner tag | the `[Ref]` line at the end of "HW Feature Description" (`Spec=`, `CSR=`, `Check=`, `Scope=`, `Corner=`) |
| OBSOLETE | Status `WAIVE` + Note starting `OBSOLETE: <reason>` (the template's summary formulas exclude WAIVE) |
| ASSUMED | `Spec=ASSUMED` + Note naming the open question |

| ID | Rule | Checked by |
|----|------|------------|
| VPLAN-01 | 100% Spec Traceability | `check_testplan.py` (gate) |
| VPLAN-02 | Scripted Excel Only | `build_testplan.py render` from the YAML; master never script-saved |
| VPLAN-03 | Concrete Checking Mechanism | `check_testplan.py` (Check, Scope) + review of Check Criteria |
| VPLAN-04 | Mandatory Negative & Corner Rows | `check_testplan.py` (Corner tags) + review |
| VPLAN-05 | Stable IDs | `build_testplan.py skeleton` (append-only) + diff against the previous plan |
| VPLAN-06 | No Phantom Features | `check_testplan.py` (Spec or ASSUMED + open question) |

---

## VPLAN-01: 100% Spec Traceability
**Rule.** Every `REQ-xxx` in `spec_summary.md` and every register in `csr.json` must map to at least one
`VPlan_ID`. Verify this with the script before delivery.

**Why.** A requirement with no plan item is never tested, and nobody notices until silicon.

**Comply.**
- Each item's `[Ref]` line lists the REQ IDs (`Spec=`) and registers/fields by exact `spec_name` (`CSR=`) it verifies.
- Run `check_testplan.py` against the current `spec_summary.md` and `csr.json`, and deliver only on `GATE PASS`
  (100% REQ IDs, 100% registers). Register arrays count once (`NAME[*]`). Memories count as registers.
- Report the gate line in the hand-off.

## VPLAN-02: Scripted Excel Only
**Rule.** Generate the testplan sheet with the bundled openpyxl script from structured JSON/YAML. Never manually
hack the raw XML or dump unformatted CSVs.

**Why.** Hand-edited workbooks drift: broken validation lists, merged cells, lost columns. Scripted output is
reproducible and diffable.

**Comply.**
- The source of truth is `dv/plan/<ip>_testplan.yaml`. `build_testplan.py render` produces the IP sheet in the
  exact template layout (header, summary formulas, validations, separators, merges).
- Runtime fields edited in Excel (Status, Note, Owner, Total, Covered) are pulled back with `import --merge`
  before the next render. Structural content is changed in the YAML only.
- The master project workbook is never saved by a script, because openpyxl drops its charts and images. The
  rendered sheet is copied in through Excel.

## VPLAN-03: Concrete Checking Mechanism
**Rule.** Every item must declare `Check_Method` (Scoreboard, SVA, RAL, or Covergroup) and `Scope` (IP, SoC, or
Both). Vague checks like "manual waveform inspection" are forbidden.

**Why.** An item is verified only when an automatic checker can fail. If no checker is named, the item can't fail.

**Comply.**
- `[Ref]` `Check=` ⊆ {Scoreboard, SVA, RAL, Covergroup}, at least one. `Scope=` one of {IP, SoC, Both}. This applies
  to every item, including `N/A` corner items (how it would be checked) and OBSOLETE items (how it was checked).
- Check Criteria names the concrete checker for each bullet (e.g. `(scoreboard)`, `SVA: a_VP_0004_tx_start`,
  `RAL mirror`, `cg_fifo.cp_level`).

- A sequence quick check (`SEQ_CHECK` from `expect_*` / `reg_read_check`, dv-seq-builder SEQ-08) is never a
  `Check=` value. It may be mentioned in Check Criteria as a step expectation ("BUSY reads 0 after step 3, SEQ_CHECK"),
  but the item still names the scoreboard, SVA, RAL or covergroup that verifies the behaviour.

**Violations.** "check waveform", "visual", "TBD", "Sequence"/"SEQ_CHECK" as the Check, or an empty Check.

## VPLAN-04: Mandatory Negative & Corner Rows
**Rule.** Every block test plan must include dedicated items for reset defaults, reserved/invalid address accesses,
illegal strobes/bursts, back-to-back saturation, error recovery, and race/priority between simultaneous operations.

**Why.** These are the scenarios most often skipped and most often broken.

**Comply.** At least one item is tagged with each `Corner=` value:

| Corner tag | Typical intent | Usual Check |
|------------|----------------|-------------|
| RESET_DEFAULT | every register reads its reset value; outputs idle after reset | RAL, SVA |
| INVALID_ADDR | reads/writes to unmapped or reserved offsets return the specified response and change nothing | Scoreboard, RAL |
| ILLEGAL_STROBE_BURST | partial strobes, unsupported burst types/lengths and sizes are rejected or handled as specified | Scoreboard, SVA |
| B2B_SATURATION | zero-idle traffic at max rate; FIFOs full; back-pressure | Scoreboard, Covergroup |
| ERROR_RECOVERY | after an error/overflow/abort the block returns to normal operation | Scoreboard, SVA |
| RACE_PRIORITY | two operations hit the same state in the same cycle (SW clear vs HW set, push vs pop at full, start vs abort…); the spec's winner holds | SVA (+ cover of the exact collision), Scoreboard |

**Race / priority items.** Every `REQ-RACE-NNN` row in `spec_summary.md` §7 gets an active item tagged
`Corner=RACE_PRIORITY` that cites it. Its Test Flow sweeps the relative timing of the two operations across the
window that contains the exact same cycle, and its Cover bins include that same-cycle collision. When the
spec names the winner, Check Criteria states it and the checker asserts it. **When the winner is `UNSPECIFIED`,
the item still exists**, its Note starts `SPEC GAP: priority unspecified, see open question REQ-RACE-NNN`, the
checker covers the collision and reports the observed outcome without asserting one, and the hand-off message
warns the user with the checker's SPEC GAPS list.

If a category can't apply (e.g. the bus has no strobes), keep the item with Status `WAIVE` and Note
`N/A: <cited reason>`. If the spec doesn't define the expected behaviour, the item cites the open question.

## VPLAN-05: Stable IDs
**Rule.** On spec revisions, never renumber or delete existing VPlan_IDs. Mark removed items OBSOLETE with a reason
to preserve coverage history.

**Why.** Sequences, SVA labels and coverage reports reference VPlan_IDs. Renumbering silently re-links history to
the wrong items.

**Comply.**
- New items get the next unused ID. IDs are never reused, even after OBSOLETE.
- A removed or superseded item keeps its row with Status `WAIVE` and Note
  `OBSOLETE: REQ-FIFO-004 removed in spec rev C p.31 §5.2` (YAML: `obsolete: <reason>`).

## VPLAN-06: No Phantom Features
**Rule.** Do not add test items for features absent from `spec_summary.md` without flagging them as ASSUMED.

**Why.** Items for invented features waste effort and look like confirmed requirements to the next reader.

**Comply.**
- Every item cites at least one REQ ID (or, for pure register items, a CSR). Otherwise it is `Spec=ASSUMED` with
  a Note naming the open question raised in the *Open questions* section of `spec_summary.md` (via dv-spec-reader).
- Engineering corner cases that refine an existing REQ (e.g. back-to-back for a REQ about throughput) cite that
  REQ and aren't phantom.
