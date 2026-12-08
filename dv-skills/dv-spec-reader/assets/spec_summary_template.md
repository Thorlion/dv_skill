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

## 7. Open questions for the designer
Every `null` in csr.json and every `UNSPECIFIED:` requirement appears here, named by its exact spec_name.
1. <spec_name> <register/field/REQ>: <what is missing or contradictory> (p.X §a.b says "…"; p.Y §c.d says "…").
   Question: <what the designer must decide>.
