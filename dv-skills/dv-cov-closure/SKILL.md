---
name: dv-cov-closure
description: Drive coverage to closure. Script-filters merged functional and code coverage (covergroups, crosses, cover properties, FSM arcs, branches), ranks holes by testplan priority and cost, closes them by tuning sequence knobs or adding targeted sequences, drafts exclusions with rtl_file:line evidence for engineer approval (never auto-applied, never ignore_bins on its own), and syncs closed holes and approved exclusions back to VPlan_IDs, proven by merged coverage increasing with zero regressions. Use whenever someone asks about coverage holes, coverage closure, why coverage is stuck, how to hit a bin, cross, FSM arc or branch, waivers or exclusions, or sign-off coverage numbers.
---

# dv-cov-closure

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 8 of the DV pipeline. Coverage is how you show the plan was executed. Closing coverage means making the
*stimulus* reach the missing behaviour, or proving the behaviour unreachable and getting an engineer to approve the
exclusion. It never means editing the coverage model until the number looks good.

## Ownership

* **Owns (write):** `dv/cov/**`: hole rankings, gate results, `waivers.yaml` (the exclusion review file, entries
  in DRAFT), `dv/cov/vplan_sync_<date>.yaml`, and `dv/cov/seq/` (targeted root sequences, one `ftel_<ip>_cov_<tag>_seq.svh` each, included by
  `ftel_<ip>_cov_seq_pkg.sv`
  that follow the dv-seq-builder rules).
* **May edit (scoped exception):** weights inside named `c_dist_*` constraint blocks of `dv/seq/<ip>_seq_lib` cfg
  items and sequences. Distribution changes only. Legality constraints are off-limits. Log each edit in the gate report.
* **Reads:** merged coverage (UCIS XML or tool report → normalised CSV), the testplan (VPlan_IDs, Priority,
  `[Ref] Cov=` keys), regression JSONs from `run_seeds.py`, spec_summary.md, RTL (for reachability arguments).
* **Never writes:** covergroups, `ignore_bins`/`illegal_bins`, tool exclusion files or the env (all changes after
  approval go through their owners), new sequence logic (`dv-seq-builder`), SVA (`dv-sva-checker`), the testplan
  (`dv-testplan` applies the sync file), or RTL. Never sets a waiver to APPROVED.

## Workflow

1. **Get a baseline.** A full regression with coverage merged across all sequences and seeds:
   * regression results: `run_seeds.py … --out dv/regress/base.json` (dv-seq-builder), or dv-script-writer's
     `regress.py --suite nightly --merge-cov` (same JSON format, plus the urg merge)
   * coverage → normalised CSV (`group,item,bin,hits,at_least[,weight][,kind][,rtl_ref]`, kinds `bin cross cover
     fsm branch line cond toggle`):
     ```bash
     python scripts/ucis_to_csv.py merged.xml -o dv/cov/base_cov.csv --debug
     ```
     Code coverage (FSM arcs, branches, conditions, lines) is included, and `rtl_ref` carries its `rtl_file:line`.
     Compare the per-group totals with the tool's own summary before going further, because vendor exports differ. If
     your tool's report isn't UCIS (e.g. URG text/HTML from a `.vdb`), write the CSV with a small adapter. The CSV
     header is all the other scripts need.
   * SVA covers can be added as rows of kind `cover` (from `check_sva_cover.py --json`).

2. **Rank the holes (script-filtered, COV-01).** Never plan from the tool GUI or raw report.
   ```bash
   python scripts/rank_holes.py dv/cov/base_cov.csv --testplan dv/plan/testplan_<IP>.xlsx \
       --waivers dv/cov/waivers.yaml --out dv/cov/holes_<date>
   ```
   Fully covered items are stripped. Each hole gets a class, a score (Priority HIGH/LOW × weight × closeness to done)
   and a suggested action. Only APPROVED waivers remove bins; DRAFT waivers are listed as "awaiting approval".
   Functional items not referenced by any testplan `Cov=` key are listed: raise them to `dv-testplan`.

3. **Close by class**, highest score first. Prefer the cheapest change that can work (COV-04):

   | Class | Typical cause | Your move |
   |-------|---------------|-----------|
   | ZERO_ITEM | scenario never generated, or covergroup never sampled | Check sampling first: any hits in any run? A broken sample point is a hand-off to dv-uvm-env. Otherwise hand off to dv-seq-builder for new stimulus, with the item and VPlan_ID |
   | EDGE_BIN | extreme values starved by uniform randomization | Re-weight the `c_dist_*` block, or a targeted sequence |
   | CROSS_HOLE | independent randomization rarely combines the values | Targeted sequence constraining the pair (`cfg_override`, `with {}`) |
   | TARGET | partly hit, needs a nudge | Targeted sequence on the existing sequence with tighter knobs |
   | CODE_HOLE | FSM arc, branch, condition or line never reached | Read the RTL at `rtl_ref`, find the stimulus that reaches it, then targeted sequence or hand-off; if it's architecturally unreachable → exclusion candidate |
   | (race cover) `c_VP_*_race_*` unhit | the two operations never landed in the same cycle | Narrow the race sequence's `race_offset` knob (`c_dist_race`) around the collision, or fix its offset arithmetic (hand-off to dv-seq-builder). Never waive a race cover: if the collision is truly impossible, that's a spec question (REQ-RACE row) |
   | EXCLUSION_CANDIDATE | unreachable by design or excluded by spec | Prove it (spec clause + exact `rtl_file:line` + formal result if available), add a **DRAFT** entry to `waivers.yaml` (`assets/waivers_template.yaml`) and ask an engineer to review |

   **Targeted sequences, not tests.** Use `assets/ftel_IP_cov_TAG_seq.svh`: a root sequence that extends an existing
   scenario and only steers its knobs, saved as `dv/cov/seq/ftel_<ip>_cov_<tag>_seq.svh` (fill `{{ip}} {{IP}} {{tag}}
   {{TAG}}`) and included by `dv/cov/seq/ftel_<ip>_cov_seq_pkg.sv` (from `assets/ftel_IP_cov_seq_pkg.sv`). It follows every dv-seq-builder rule:
   run by `<ip>_base_test` via `+SEQ=`, `// VPlan:` header, `check_randomize`, no objections, ≥ 3 seeds, and SEQ-07/08:
   any added step calls the base-sequence tasks directly (`wait_for_signal`, `field_write`, …, never macros) with
   numbered step comments, and
   never touches a vif. Run `dv-seq-builder/scripts/check_seq_style.py dv/cov/seq` before the gate. Never copy a
   sequence or test file to change a few constraints.

   **Exclusions are never applied by you (COV-02).** A waiver counts only after an engineer sets `status: APPROVED`
   with a reviewer. `ignore_bins`/`illegal_bins` or tool exclusion files (e.g. URG `.el`) are created only after approval,
   by their owners, citing the waiver id. **No bin gaming (COV-03):** never delete or loosen a bin, and never waive
   something just because it's hard to hit. Don't add random seeds as the only fix: if 500 seeds didn't hit it,
   1000 won't reliably either. Steer instead.

4. **Verification gate (COV-05).** Re-run the *same* regression plus the new targeted sequences, merge, convert, then:
   ```bash
   python scripts/cov_gate.py --base-cov dv/cov/base_cov.csv --new-cov dv/cov/new_cov.csv \
       --base-regress dv/regress/base.json --new-regress dv/regress/new.json \
       --waivers dv/cov/waivers.yaml --testplan dv/plan/testplan_<IP>.xlsx \
       --sync-out dv/cov/vplan_sync_<date>.yaml --json dv/cov/gate_<date>.json
   ```
   Passes only if merged coverage **strictly increased** (approved waivers only), **no bin that was hit is now
   unhit**, there are **zero regressions** (no failure signature that didn't exist in the base regression, no base
   sequence missing, none run with fewer seeds than the baseline), and every APPROVED waiver has `rtl_ref`, a justification and a reviewer. New failures go to
   `dv-debug`. A targeted sequence that finds an RTL bug is a success, but the gate stays red until the verdict and fix.

5. **Sync to the plan (COV-06).** The gate writes `vplan_sync_<date>.yaml`: per VPlan_ID, the bins closed since the
   baseline and the approved exclusions (each waiver carries `vplan_id`). Hand it to `dv-testplan`, which applies
   it with `build_testplan.py cov-sync` and re-renders the sheet. List closed bins that trace to no VPlan_ID as
   untraced.

   **File rules (FILE-01/02), part of the gate:** every `.sv` / `.svh` / `.f` file you created is named `ftel_…`
   (file names only; class, module and sequence names don't change) and every `.sv` / `.svh` is wrapped in its own
   guard, `` `ifndef FTEL_<FILE_NAME>_<EXT> `` … `` `endif ``, as the first and last code lines:
   ```bash
   python <skills>/dv-script-writer/scripts/check_sv_files.py dv/cov/seq
   ```

## Handing off

Report: base → new coverage (Δ, functional and code), holes closed by class, remaining ranked holes with their owner
(seq-builder / env / exclusion review), DRAFT waivers awaiting engineer approval, `c_dist_*` edits made, the
targeted sequences added, the gate result and the sync file.

## Files

* `scripts/rank_holes.py`: strip covered items, classify and rank holes (functional + code), list drafts.
* `scripts/cov_gate.py`: coverage increase + no lost bins + zero regressions + waiver completeness + VPlan sync file.
* `scripts/ucis_to_csv.py`: best-effort UCIS XML → normalised CSV (functional + code coverage).
* `scripts/cov_common.py`: CSV/waiver/testplan helpers (also documents the CSV format).
* `assets/waivers_template.yaml`, `assets/ftel_IP_cov_TAG_seq.svh` (one targeted sequence),
  `assets/ftel_IP_cov_seq_pkg.sv` (the package that includes them).
