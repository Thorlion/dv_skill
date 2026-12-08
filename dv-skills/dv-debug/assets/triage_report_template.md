# Triage <TRIAGE-YYYYMMDD-NN>: <one-line symptom>

| Field | Value |
|-------|-------|
| Verdict | exactly one of **RTL Bug** / **TB/VIP Bug** / **SVA Bug** / **Spec Ambiguity** / **Env/Tool Issue** (confidence: high / medium / low) |
| Fix owner | RTL designer / dv-uvm-env / dv-seq-builder / dv-vip-builder / dv-sva-checker / dv-spec-reader / infrastructure |
| VPlan / REQ | VP-…, REQ-… |
| Build / RTL rev | `<git sha or tag of RTL and dv/>` |
| Approval | **PENDING**  (→ `APPROVED by <name> <YYYY-MM-DD>` or `REJECTED by <name>: <reason>`) |

## Evidence bundle (all five required)

### 1. Reproduce
- Command: `<exact command incl. +UVM_TESTNAME, +SEQ, plusargs>`
- Seed: `<seed>`. Reproduced: yes (`log_triage.py --compare` → REPRODUCED, log `<path>`)

### 2. First failure
- Time: `<sim time>`
- Message: `<UVM_ERROR/SVA_FAIL [ID] component: message>` (log line N)

### 3. Cycle-by-cycle trace (from before the first divergence to the failure)
| Cycle / time | Signal / transaction | Observed | Expected per spec | Source |
|--------------|----------------------|----------|-------------------|--------|
| 1180 ns | u_dut.state_q | TX_START | TX_START | wave |
| **1185 ns** | **u_dut.state_q** | **IDLE** | **TX_DATA** ← first divergence | wave (vcd_window.py) |
| 1205 ns | scoreboard | mismatch | | log line N |

### 4. Code location
- RTL: `<rtl_file>:<line>`: what this line does at the divergence cycle (Env/Tool Issue with no RTL line:
  `n/a (Env/Tool Issue)` + the tool/log/config location)
- TB / SVA (for TB/VIP or SVA verdicts): `<file>:<line>`

### 5. Spec clause
- `<REQ-ID>`: "<requirement text>" (spec p.X §a.b). For Spec Ambiguity: the silent/contradictory clauses.

## Root cause
The earliest point where behaviour diverges from the spec, and why the later symptoms follow from it.

## Why not the other verdicts
- RTL Bug: …
- TB/VIP Bug: …
- SVA Bug: …
- Spec Ambiguity: …
- Env/Tool Issue: …

## Proposed fix (NOT applied until approved; applied by the fix owner)
```diff
<minimal diff>
```
Expected effect on the failing check. For Spec Ambiguity: the question for the designer and the interim DV decision.

### Never-mask check (DBG-05)
- [ ] does not narrow constraints without a spec citation
- [ ] does not disable/weaken/delete an assertion or widen a bound without spec justification
- [ ] adds no `#` delays or arbitrary waits
- [ ] demotes/catches no errors, drops no compare, excludes nothing from the scoreboard
- [ ] does not change an expected value without a spec clause

## Fix confirmation (after approval and patch)
1. Same command + seed on the fixed build: `log_triage.py` clean (log `<path>`)
2. Parent regression `<suite>`: `run_seeds.py` result `<path>`, no new failure signature
