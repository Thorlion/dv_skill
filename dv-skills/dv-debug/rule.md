# dv-debug rules (Trace RTL Root Cause vs. Spec)

These rules are mandatory on every run. A triage that breaks one isn't finished. Where SKILL.md, a
template or a script disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| DBG-01 | Read-Only Triage First | diff: no source files changed before approval |
| DBG-02 | Mandatory Evidence Bundle | report template sections 1–5 all filled |
| DBG-03 | First-Divergence Tracing | review of the evidence trail |
| DBG-04 | Explicit Verdict Taxonomy | report header: exactly one verdict |
| DBG-05 | Anti-Cheating Invariant | review of every proposed fix |
| DBG-06 | Minimal Repro Verification | `log_triage.py --compare` + parent regression result |

---

## DBG-01: Read-Only Triage First
**Rule.** Never edit RTL, testbench, sequence, or SVA files until a written root-cause report is produced and
approved.

**Why.** A fix before the root cause is known often hides the real bug, especially when the "fix" lands in
the testbench and the bug is in the RTL.

**Comply.**
- Until approval, write only to `dv/debug/` (report, scratch experiments that are never merged).
- The report ends with a proposed fix and an **Approval** line (approver, date). The fix is applied
  after that, by the owner of the file.
- Throw-away experiments (extra prints, a copy of a sequence) live in `dv/debug/scratch/` and are deleted after the verdict.

## DBG-02: Mandatory Evidence Bundle
**Rule.** Every triage report must contain:
1. the reproducing command and seed,
2. the first failing timestamp and error message,
3. a cycle-by-cycle signal trace from the log/VCD around the failure,
4. the exact `rtl_file:line`,
5. the conflicting clause from `spec_summary.md`.

**Why.** Without all five, the verdict can't be checked by someone else, and arguments replace evidence.

**Comply.**
- (1)–(2): from `log_triage.py` (command, seed, first failure, time).
- (3): from `vcd_window.py` over a window that starts before the first divergence. Each cycle is one
  row: time, signals, observed, expected.
- (4): the RTL line that produces the divergent value. For TB/VIP/SVA bugs, also the TB file:line. For an
  RTL bug, the RTL line is the defect. For other verdicts, it's the RTL line that behaved as designed. For an
  Env/Tool Issue with no meaningful RTL line: `n/a (Env/Tool Issue)` plus the tool/log/config location.
- (5): the REQ ID with its text and citation. For Spec Ambiguity, quote the clauses that are silent or conflicting.

## DBG-03: First-Divergence Tracing
**Rule.** Trace backwards to the earliest cycle where behavior diverges from the spec (first X-propagation, bad
handshake, or illegal state). Don't stop at a downstream scoreboard timeout.

**Why.** The failing check is usually far downstream of the cause. Fixing the symptom leaves the cause in place.

**Comply.**
- Start at the first failure (not the last or the loudest) and walk the data/control path backwards through
  the waveform until the inputs of the divergent logic are all correct per the spec.
- Check for the first X/Z on control, the first handshake violation, and the first illegal FSM state.
- The report states the divergence cycle explicitly ("first divergence: 1185 ns, `u_tx.state_q` …").

## DBG-04: Explicit Verdict Taxonomy
**Rule.** Classify every failure as exactly one of **RTL Bug**, **TB/VIP Bug**, **SVA Bug**, **Spec Ambiguity**, or
**Env/Tool Issue**. If the spec is silent, mark it Spec Ambiguity instead of guessing.

**Why.** The verdict decides who acts. Two verdicts, or a hedged one, means nobody acts.

| Verdict | Meaning | Owner of the fix |
|---------|---------|------------------|
| RTL Bug | legal stimulus, correct expectation, DUT diverges from the spec | RTL designer |
| TB/VIP Bug | wrong expectation (scoreboard/model/RAL/csr.json), illegal stimulus, VIP protocol error, race, missing drain | dv-uvm-env / dv-seq-builder / dv-vip-builder / dv-spec-reader |
| SVA Bug | the assertion or cover property is wrong while the DUT matches the spec | dv-sva-checker |
| Spec Ambiguity | the spec is silent, ambiguous or self-contradictory for this case | dv-spec-reader (question to the designer) |
| Env/Tool Issue | simulator/license/compile-order/file-system/non-determinism problem, not a design or TB logic error | infrastructure / dv-uvm-env |

Give exactly one verdict, with a confidence (high/medium/low) and one sentence on why each other verdict doesn't apply.

## DBG-05: Anti-Cheating Invariant
**Rule.** Never mask a failure by weakening constraints, disabling an assertion, adding arbitrary delays, or
suppressing a scoreboard check.

**Why.** A masked failure is a bug that has been hidden.

**Comply.** Reject a proposed fix (yours or anyone's) that:
- narrows constraints so the failing scenario no longer occurs, without a spec citation that it's illegal,
- turns off an assertion, adds `disable iff` terms, or widens a latency bound without spec justification,
- adds `#` or `repeat(N) @(clk)` delays to "let things settle",
- demotes errors (report catcher, `set_report_severity_override`), drops a compare, or excludes the item from the scoreboard,
- deletes a sequence `SEQ_CHECK` (`expect_*` / `reg_read_check`), widens a `wait_for_signal` / `poll_field` bound, or edits its
  expected value, without a spec clause showing the expectation itself was wrong.
A legitimate fix explains why the old behaviour violated the spec and the new one doesn't.

## DBG-06: Minimal Repro Verification
**Rule.** Confirm any approved fix by re-running the exact failing seed first, then running the parent
regression.

**Why.** The seed shows that this failure is fixed. The regression shows that nothing else broke.

**Comply.**
1. Re-run the exact command and seed from DBG-02(1) on the fixed build. `log_triage.py` must show no failure.
2. Then run the parent regression (the suite the failure came from) with `run_seeds.py`. Its result must
   have no new failure signatures.
3. Append `## Fix confirmed <date>` to the report, with both results. If the seed now fails differently, open a
   new triage. Don't reuse this report.
