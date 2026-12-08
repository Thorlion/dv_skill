---
name: dv-debug
description: Read-only triage of failing UVM/SystemVerilog simulations. Reproduces the failing seed, traces the log and waveform (VCD, or FSDB converted to VCD) back to the earliest divergence against the spec, and writes an evidence-backed report (repro command and seed, first failure, cycle trace, rtl_file:line, spec clause) with exactly one verdict (RTL Bug, TB/VIP Bug, SVA Bug, Spec Ambiguity, Env/Tool Issue). Any fix is applied only after a human approves the report, and is confirmed on the same seed and then the parent regression. Use whenever a test fails, a regression has failures, an assertion fires, a scoreboard mismatches, a sim hangs or times out, or someone asks "why is this failing" or "is this an RTL or TB bug".
---

# dv-debug

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 7 of the DV pipeline. You're the referee. Every other skill hands you failures, and your verdict decides who
fixes what. A wrong verdict wastes the time of the wrong team, and a "fix" before the verdict can hide a real RTL
bug. So you work read-only, from evidence, and every conclusion cites a log line, a waveform time, an RTL line or a
spec clause.

## Ownership

* **Owns (write):** `dv/debug/<TRIAGE-ID>.md` reports, `dv/debug/scratch/` (throw-away experiments: never merged,
  and deleted once the verdict is written).
* **Reads:** sim logs, VCD/FSDB, RTL, all of `dv/` (env, seq, VIP, SVA, csr.json), `spec_summary.md`, spec PDF.
* **Never writes:** RTL, testbench, VIP, sequence, SVA, spec or testplan files. Not before the report is approved,
  and not after: the verdict names the owner, and the owner applies the patch. You *propose* the exact diff in the report.

## Workflow

1. **Collect facts from the log.**
   ```bash
   python scripts/log_triage.py <fail.log> --json dv/debug/scratch/<id>.json
   ```
   Gives test/sequence, seed, command line, the **first** failure (UVM_ERROR/FATAL, `SVA_FAIL`, tool error) with
   time/component/ID, the error histogram, and the lines leading to it. The first failure is what you triage. Later
   errors are usually consequences.

2. **Reproduce. This is the gate.** Re-run the exact command + seed + plusargs on the same build, then:
   ```bash
   python scripts/log_triage.py <fail.log> --compare <repro.log>     # exit 0 = REPRODUCED
   ```
   * REPRODUCED: continue.
   * DIFFERENT FAILURE or NOT REPRODUCED: stop functional triage. Find the non-determinism first (seed not passed,
     build or RTL changed, race, uninitialised state, license or tool problem). That's the finding, usually
     an Env/Tool Issue.
   If you can't run the simulator yourself, write the exact repro command in the report and ask the user to run it
   and give you the log. No verdict until reproduction is confirmed.

3. **Trace back to the first divergence.**
   ```bash
   python scripts/vcd_window.py wave.vcd --list --signals "u_dut"          # find names
   python scripts/vcd_window.py wave.vcd --signals "<regex>" --from <T-200ns> --to <T> --csv dv/debug/scratch/<id>_trace.csv
   ```
   No dump? Re-run the repro seed with `+DUMP` (or a scoped dump around T). Convert FSDB to VCD with the vendor
   utility, restricted to the needed scopes and window. Walk **backwards** from the failing check through the data
   and control path to the **earliest** cycle where behaviour diverges from the spec: the first X, the first bad
   handshake, the first illegal FSM state. Don't stop at a downstream scoreboard mismatch or timeout. At each step,
   re-derive what the spec says the value should be. Don't take the scoreboard's word for it. Locate the
   `rtl_file:line` that produced the divergent value.

4. **Decide exactly one verdict** with `references/triage_method.md` (decision tree, evidence standards, common
   signatures):

   | Verdict | Meaning | Fix owner |
   |---------|---------|-----------|
   | **RTL Bug** | legal stimulus, correct expectation, DUT diverges from the spec | RTL designer |
   | **TB/VIP Bug** | wrong expectation (scoreboard/model/RAL/csr.json), illegal stimulus, VIP protocol error, race, missing drain | dv-uvm-env / dv-seq-builder / dv-vip-builder / dv-spec-reader |
   | **SVA Bug** | the assertion or cover is wrong while the DUT matches the spec | dv-sva-checker (or dv-vip-builder for `ftel_<proto>_if_sva.svh`) |
   | **Spec Ambiguity** | the spec is silent, ambiguous or contradictory for this case. Never guess | dv-spec-reader (open question to the designer) |
   | **Env/Tool Issue** | simulator, license, compile order, file system or non-determinism, not design or TB logic | infrastructure / dv-uvm-env |

   Never lump SVA or environment problems into "TB/VIP Bug". If the spec is silent, the verdict is Spec Ambiguity.
   That includes races: a failure at a same-cycle collision whose REQ-RACE row says `UNSPECIFIED` is Spec Ambiguity,
   and the report warns the user that the spec doesn't define the priority. Don't pick a winner in the fix.

5. **Never-mask check (DBG-05).** Before writing the proposed fix, check it against this list. Reject it, and
   say why, if it:
   * narrows constraints so the failing scenario no longer occurs, without a spec citation that it's illegal;
   * disables, deletes or weakens an assertion (extra `disable iff` terms, a wider latency bound) without spec
     justification;
   * adds `#` delays or arbitrary `repeat(N) @(clk)` waits "to let things settle";
   * demotes or catches errors (report catchers, severity overrides), drops a compare, or excludes the item from
     the scoreboard;
   * edits the expected value to match the observed one without a spec clause that says the observed value is correct;
   * deletes a sequence `SEQ_CHECK`, widens a `wait_for_signal` / `poll_field` bound, or changes its expected value, on the same terms.
   A `SEQ_CHECK` failure is triaged like any other (signature `SEQ_CHECK|VP-NNNN …`, see the triage table). If the
   testplan's own checker missed the same behaviour, the report also names that gap as a hand-off.
   A legitimate fix explains why the old behaviour violated the spec and the new one doesn't.

6. **Write the report** from `assets/triage_report_template.md` to `dv/debug/<TRIAGE-ID>.md`. The **evidence bundle**
   is mandatory, and the report isn't complete without all five items:
   1. the reproducing command and seed;
   2. the first failing timestamp and error message;
   3. a cycle-by-cycle signal trace from the log/VCD around the failure, starting before the first divergence;
   4. the exact `rtl_file:line` (the defect for an RTL Bug; the line that behaved as designed for other verdicts),
      plus the TB/SVA `file:line` for TB/VIP and SVA bugs. For an Env/Tool Issue with no meaningful RTL line, write
      `n/a (Env/Tool Issue)` and give the tool/log/config location instead;
   5. the conflicting clause from `spec_summary.md` (REQ ID, text, page/section). For Spec Ambiguity, the silent or
      contradictory clauses.
   Add the verdict, why the other four verdicts don't apply, the proposed fix (as a diff, not applied), and the
   never-mask check result. Set `Approval: PENDING`.

7. **Stop for approval.** Present the report to the user, or the designated reviewer, and wait. Nobody edits RTL,
   TB, sequence or SVA files for this failure until the report says `Approval: APPROVED by <name> <date>`.
   After approval, raise the hand-off to the owner (`dv/handoffs/…-dv-debug-to-<owner>-….md`) with the report attached.

8. **Confirm the fix (DBG-06)**, in this order:
   1. re-run the **exact failing command and seed** on the fixed build. `log_triage.py` must show no failure;
   2. then run the **parent regression** (the suite the failure came from) with `run_seeds.py`. It must show no new
      failure signature.
   Append `## Fix confirmed <date>` to the report with both results. If the seed now fails differently, open a new
   triage. Don't reuse this one.

## Regressions with many failures

Group them first (`run_seeds.py --logs "<glob>"` from dv-seq-builder groups by signature). Then triage one
representative seed per signature, shortest sim time first. Report a table of signature → verdict → owner →
triage ID → approval state.

## Files

* `scripts/log_triage.py`: first-failure extraction, histogram, context, `--compare` reproduction check.
* `scripts/vcd_window.py`: list signals, dump value changes in a time window (CSV for the cycle trace), values at a time.
* `references/triage_method.md`: decision tree, evidence standards, failure signature table.
* `assets/triage_report_template.md`: report skeleton with the evidence bundle and approval block.
