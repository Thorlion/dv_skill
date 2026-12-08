# Triage method: RTL Bug · TB/VIP Bug · SVA Bug · Spec Ambiguity · Env/Tool Issue

## The one question
**At the earliest cycle where something diverges, who is wrong compared with the spec?**
Work backwards from the first failure (not the last or the loudest) to the earliest divergence. Then
compare *that* event with spec_summary.md.

## Decision tree (exactly one verdict)
1. **Does the failure reproduce with the same seed and build?**
   No: non-determinism or infrastructure (seed not passed, build/RTL changed, uninitialised variables,
   `$urandom` outside the seeded RNG, races on signals not using clocking blocks, license/compile-order/file-system
   problems). Verdict **Env/Tool Issue**, unless the race is inside the RTL (then RTL Bug) or in TB code (TB/VIP Bug).
   Don't give a functional verdict on an unreproduced failure.
2. **Did an assertion fire?** Check the property against the spec clause it cites. If the property is wrong (wrong
   antecedent, bound, polarity or clock) while the DUT matches the spec, the verdict is **SVA Bug** (owner:
   dv-sva-checker, or dv-vip-builder for `ftel_<proto>_if_sva.svh`). If the property is right, continue at step 4.
3. **Is the check's expectation correct per the spec?** Re-derive the expected value yourself from the spec, the
   config (RAL mirror at that time) and the stimulus. Don't trust the scoreboard.
   * Expectation wrong (model, scoreboard, RAL or csr.json): **TB/VIP Bug**, owner = whoever owns that file.
   * Spec silent, ambiguous or self-contradictory for this case: **Spec Ambiguity**, owner = dv-spec-reader (open
     question to the designer). Record the interim DV decision. Never guess the intended behaviour.
4. **Was the stimulus legal per the spec?** Illegal stimulus (constraint too wide, protocol violation by a VIP
   driver, a config the spec forbids, reset applied wrongly) is a **TB/VIP Bug** (dv-seq-builder or dv-vip-builder).
   If the VIP interface assertions are silent while the stimulus is illegal, also file an SVA Bug against the missing check.
5. **Expectation right, stimulus legal, DUT output differs** → **RTL Bug**. Follow the data/control backwards through the
   waveform from the failing output to the earliest wrong register or FSM transition, and name the `rtl_file:line`.

## Evidence standards
* Every claim in the report has a source: a log line number, a waveform time and signal, or a spec page.
* Show expected and observed side by side at the divergence cycle.
* For the RTL Bug verdict, show that the stimulus was legal *and* the expectation was right.
* Every report carries the five-item evidence bundle: repro command + seed, first failure time + message,
  cycle-by-cycle trace, exact `rtl_file:line`, conflicting spec clause.
* Confidence: high = divergence cycle identified and spec explicit; medium = one of those inferred;
  low = hypothesis only. Low confidence needs a stated experiment (extra plusarg, debug print, a
  directed test) to confirm it.

## Common signatures
| Signature | Usual verdict | Look at |
|-----------|---------------|---------|
| SB_MISMATCH on first transaction after reconfig | TB (model uses old config) or RTL (config not applied) | RAL mirror vs DUT register at that time; predictor timing |
| SB_LEFTOVER at end of test | TB (drain too short) or RTL (output lost) | last outputs in wave; test drain time |
| RAL mirror mismatch on volatile field | TB (csr.json missing volatile) | spec: is the field HW-updated? |
| hw_reset mismatch | RTL or csr.json wrong | spec reset table vs RTL reset branch |
| SVA a_*_held / a_*_stable (VIP interface) | VIP driver (TB/VIP), DUT (RTL) if it drives the signal, or the property (SVA Bug) | who drives the signal; protocol spec clause |
| SVA a_VP_* in dv/sva fires, DUT matches spec | SVA Bug | property vs cited REQ |
| Fails only on one machine / license / compile order | Env/Tool Issue | tool logs, build reproducibility |
| PH_TIMEOUT / SEQ_TIMEOUT | DUT hang (RTL) or wait on wrong event (TB) | last activity in wave; FSM state |
| SEQ_CHECK `VP-NNNN: expected … got …` (sequence quick check) | RTL, or TB (the sequence's expectation is wrong). If the testplan's own checker (`[Ref] Check=`: scoreboard/SVA/RAL) stayed silent on the same behaviour, also report that checker gap as a hand-off: the SEQ_CHECK must never be the only check | `VP-NNNN` row in the testplan (Test Flow step + Check); spec clause for the expected value; did the primary checker see the same event? |
| SEQ_CSR (helper: RAL access returned an error status) | RTL (slave error / decode) or TB (wrong map, reserved address, VIP response) | bus transfer at that time; csr.json access for the register |
| SEQ_CFG (base sequence missing cfg / probe) | Env/Tool Issue (harness or vsequencer wiring) | harness config_db sets; vseqr.cfg |
| Failure at a same-cycle collision (RACE_PRIORITY item, `c_VP_*_race_*` cover hit at T) | RTL if the spec's §7 winner is violated; **Spec Ambiguity** if the REQ-RACE row is UNSPECIFIED (any check of a winner there is itself wrong: SVA Bug / TB Bug) | spec_summary §7 row + citation; which operation the RTL let win |
| `SPEC_GAP REQ-RACE-NNN: … observed …` warning | not a failure: report the observed outcome to the user with the open question | spec_summary §8 |
| X on outputs after reset | RTL (missing reset) or TB (input left undriven) | which X came first |
| Only fails on one simulator | TB/VIP race (not using clocking blocks), else Env/Tool Issue | sampling/driving code |

## Waveform workflow
1. `log_triage.py` gives the failure time T and component.
2. `vcd_window.py --list --signals <scope>` finds the names.
3. `vcd_window.py --signals <interface+FSM+key regs> --from T-<N cycles> --to T` shows the history.
4. Step back to the earliest wrong value and repeat on its inputs.
If there's no dump: re-run the repro seed with `+DUMP` (tb_top supports it) or a tool dump of the
relevant scopes only, over a window around T.

## Read-only discipline and approval
dv-debug never modifies RTL, testbench, sequence, SVA or spec files. It may create throw-away debug copies under
`dv/debug/scratch/` (e.g. a sequence with extra prints) to confirm a hypothesis. Those are never merged.
The report is presented with `Approval: PENDING`. Only after a human sets `APPROVED` does the fix owner apply the
patch. dv-debug then confirms it on the exact failing seed first, then on the parent regression.
