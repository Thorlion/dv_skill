# dv-cov-closure rules (Edge Cases & Coverage Closure)

These rules are mandatory on every run. A closure step that breaks one isn't finished, even if
`cov_gate.py` passes. Where SKILL.md or a script disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| COV-01 | Script-Filtered Input | `rank_holes.py` output used as the plan input |
| COV-02 | No Silent Exclusions | waiver file DRAFT until engineer approval; scripts apply APPROVED only |
| COV-03 | No Bin Gaming | diff of covergroup files (none changed by this skill) |
| COV-04 | Knob Tuning Before Cloning | review of new files: no copied sequences |
| COV-05 | Delta & Non-Regression Gate | `cov_gate.py` (gate) |
| COV-06 | VPlan Sync | `cov_gate.py --sync-out` + `build_testplan.py cov-sync` |

---

## COV-01: Script-Filtered Input
**Rule.** Parse merged coverage databases with a script to strip 100%-covered items and rank the top uncovered
coverpoints, cross bins, FSM arcs, and branches before planning actions.

**Why.** Raw coverage reports are too large to read reliably by hand, and holes that matter get buried among
covered items.

**Comply.**
- Convert the merged database to the normalised CSV (`ucis_to_csv.py` or a tool-report converter),
  including functional coverage (coverpoints, crosses, cover properties) and code coverage of
  FSM arcs/states and branches where available (`kind` = `fsm` / `branch`).
- `rank_holes.py` drops fully covered items and ranks the rest (code holes carry their `rtl_file:line`). Plan
  actions only from its output, never from scrolling the tool GUI or report.
- Check the converter's per-group totals against the tool's summary before trusting the ranking.

## COV-02: No Silent Exclusions
**Rule.** Never auto-apply waivers or exclusions. Write candidate exclusions to a review file citing the exact
`rtl_file:line` and why the state/branch is architecturally unreachable, requiring engineer approval.

**Why.** An exclusion removes a check permanently. Only an engineer who owns the design may accept that risk.

**Comply.**
- Candidates go to `dv/cov/waivers.yaml` with `status: DRAFT`, plus `rtl_ref: <file>:<line>`, a reachability
  argument (and the spec citation or formal result if available), the owning `vplan_id`, and an empty `reviewer`.
- Never set `status: APPROVED`, never write exclusion commands into tool scripts, never add
  `ignore_bins`/`illegal_bins` yourself or ask another skill to add them before approval. After approval, those
  changes are made by their owners and cite the waiver id. Only APPROVED entries count in any coverage number you
  report (`rank_holes.py` and `cov_gate.py` apply nothing else, and `cov_gate.py` rejects an APPROVED entry without
  `rtl_ref`, justification or reviewer).
- Report DRAFT waivers separately as "awaiting approval", not as closed.

## COV-03: No Bin Gaming
**Rule.** Never delete valid covergroup bins, loosen ranges, or add `ignore_bins` merely to inflate coverage
numbers.

**Why.** Coverage measures the stimulus. Changing the coverage model to match weak stimulus makes the number meaningless.

**Comply.**
- This skill doesn't edit covergroups. If a bin is genuinely wrong (it doesn't match the spec), raise a hand-off to
  dv-uvm-env with the spec citation. The fix goes through that skill and is reported as a model fix, not as closure.
- A total for the coverage model that shrinks between baseline and new is flagged by `cov_gate.py` and must be explained.

## COV-04: Knob Tuning Before Cloning
**Rule.** Close stimulus holes by adjusting sequence constraint weights or adding targeted edge-case sequences
that follow dv-seq-builder rules. Avoid duplicating large test files.

**Why.** Copies of sequences diverge and double maintenance. Knobs keep one code path.

**Comply, in order of preference:**
1. Re-weight a `c_dist_*` block or set existing knobs (soft constraints, `cfg_override`) from a small targeted root sequence.
2. Add a small targeted edge-case **sequence** (`dv/cov/seq/`, from `assets/targeted_seq_template.sv`) that extends or
   composes existing ones. It follows SEQ-01…SEQ-06: run by `<ip>_base_test` via `+SEQ=`, VPlan tag, ≥ 3 seeds,
   and no test class.
3. Missing knob or new scenario logic: hand off to dv-seq-builder.
Never copy an existing sequence or test file to change a few constraints.

## COV-05: Delta & Non-Regression Gate
**Rule.** After adding stimulus, re-run the regression and re-merge coverage. Require a verified positive coverage
delta with zero new errors and zero regressions in previously covered bins.

**Why.** Closure that breaks tests or loses other coverage is a regression, not progress.

**Comply.**
- Same regression (tests and seed count) as the baseline, plus the new targeted sequences. Merge, convert, then
  run `cov_gate.py --base-cov … --new-cov … --base-regress … --new-regress …`.
- GATE PASS requires all of: coverage strictly up (approved waivers only), no bin that was hit is now unhit, no new
  failure signature, and no baseline test missing.
- New failures go to dv-debug. The gate stays red until the verdict and fix.

## COV-06: VPlan Sync
**Rule.** Map every closed hole or approved exclusion back to its `VPlan_ID` in `testplan.xlsx`.

**Why.** Sign-off is judged per plan row. Coverage progress that isn't tied to rows is invisible at review.

**Comply.**
- `cov_gate.py --sync-out dv/cov/vplan_sync_<date>.yaml` lists each closed hole (through the plan's `[Ref] Cov=`
  keys) and each APPROVED exclusion (through the waiver's `vplan_id`) under its VPlan_ID.
- Hand that file to dv-testplan, which owns the testplan, to apply with `build_testplan.py cov-sync` and re-render.
  Closed bins and coverage items with no VPlan_ID are reported as untraced and raised to dv-testplan.
