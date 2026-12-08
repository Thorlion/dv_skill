# <IP NAME> — Spec Summary

- **Spec:** <document title>, rev <X>, <date>
- **Extracted by:** dv-spec-reader on <YYYY-MM-DD>
- **CSR file:** `dv/spec/csr.json` (<N> registers, <M> fields)

## 1. Overview
<3–6 sentences: what the block does, where it sits, main data paths.>

## 2. Interfaces, clocks and resets

| Interface | Protocol | Role (DUT is) | Width / params | Clock | Reset (name, polarity, sync/async) | Source |
|-----------|----------|---------------|----------------|-------|-------|--------|
| s_apb | APB4 | slave | 12-bit addr, 32-bit data | pclk | presetn (active-low, async) | p.8 §2.1 |

## 3. Parameters / configurations

| Parameter | Values | Default | Effect | Source |
|-----------|--------|---------|--------|--------|

## 4. Requirements

ID format `REQ-<AREA>-<NNN>`. One testable behaviour per row. IDs are never renumbered.
Removed requirements stay struck through.

| ID | Requirement | Type | Source |
|----|-------------|------|--------|
| REQ-CTRL-001 | Writing CTRL.EN=1 enables the transmitter; TX starts on the next baud tick. | Functional | p.12 §4.2 |
| REQ-RST-001 | All registers take their documented reset values after presetn deasserts. | Reset | p.9 §3.1 |

Type ∈ Functional · Register · Interface · Timing · Reset · Error · Performance · Config · LowPower

## 5. State machines / sequencing
<Each FSM: states, transitions with REQ IDs, illegal transitions.>

## 6. Error and corner behaviour
<Overflow, underflow, illegal access, mid-transaction reconfig, reset during activity.>

## 7. Concurrency and priority (race conditions)
Every pair of operations that can hit the same state in the same cycle, and which one wins. Rows use
`REQ-RACE-NNN` IDs, so they are requirements like any other and the testplan must cover each one (Corner
RACE_PRIORITY). Look for at least these pairs, wherever they apply:
* software write/clear vs hardware set/update of the same field (W1C vs HW set, RW vs HW load, RC read vs HW set);
* FIFO push and pop in the same cycle (at empty, at full, at one entry);
* enable vs disable, start vs stop/abort, a command issued while the previous one is still running;
* soft reset or clear vs ongoing activity; configuration change during a transfer;
* interrupt set vs interrupt clear/mask; two masters or two requesters for one resource (arbitration).
`check_csr.py --summary` requires a row for every field that both software and hardware can change.
**If the spec does not say who wins, write `UNSPECIFIED` in Winner, add the ID to §8, and tell the user.** Never
infer the winner from the RTL, another IP or "usual practice".

| ID | Operation A | Operation B (same cycle) | Shared state | Winner / outcome | Source |
|----|-------------|--------------------------|--------------|------------------|--------|
| REQ-RACE-001 | HW sets STATUS.TX_DONE (frame complete) | SW writes 1 to STATUS.TX_DONE (W1C clear) | STATUS.TX_DONE | HW set wins: TX_DONE stays 1 | p.42 §5.3 |
| REQ-RACE-003 | HW sets STATUS.ERR (error detected) | SW clears STATUS.ERR | STATUS.ERR | UNSPECIFIED (access of ERR itself is an open question) | p.42 §5.3 |
| REQ-RACE-002 | TX FIFO push (DATA write) | TX FIFO pop (shifter load) at FIFO full | STATUS.FIFO_LVL, TX FIFO | UNSPECIFIED (§5.4 describes push and pop separately) | p.43 §5.4 |

## 8. Open questions for the designer
Every `null` in csr.json, every `UNSPECIFIED:` requirement and every `UNSPECIFIED` race winner appears here, named
by its exact spec_name or REQ-RACE ID.
1. <spec_name> <register/field/REQ>: <what is missing or contradictory> (p.X §a.b says "…"; p.Y §c.d says "…").
   Question: <what the designer must decide>.
2. REQ-RACE-002: which wins when a DATA write (push) and a shifter load (pop) happen in the same cycle with the FIFO
   full: is the write accepted, dropped, or flagged as overflow? Question: define the outcome.
3. REQ-RACE-003: STATUS.ERR set by hardware and cleared by software in the same cycle: which wins? (Depends on
   the unresolved access of ERR, question 1.)
