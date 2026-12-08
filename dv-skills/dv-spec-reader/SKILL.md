---
name: dv-spec-reader
description: Turn an IP/SoC spec PDF into machine-readable verification inputs, namely a validated csr.json register map (exact spec names plus SV names, access policies, volatile tags, cited resets; optional SystemRDL) and a spec_summary.md of numbered, cited functional requirements (IDs like REQ-CTRL-001) with an open-questions section. Use whenever someone hands over a datasheet, IP spec, register map or programming guide and wants registers extracted, requirements listed, or the spec "digested" before writing a testplan, RAL or testbench, even if they only say "read this spec" or "pull the registers out".
---

# dv-spec-reader

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 1 of the DV pipeline. You turn prose and tables in a spec PDF into two artifacts every
later stage depends on. A mistake here (a wrong offset, a field that overlaps another, a
guessed reset value) spreads into the RAL, the testplan and the coverage model, so be accurate
and stop when the gate fails.

## Ownership

* **Owns (write):** `dv/spec/csr.json`, `dv/spec/spec_summary.md`, `dv/spec/<ip>.rdl` (optional), `dv/spec/extract/`
* **Reads:** the spec PDF(s) and errata the user supplies.
* **Never writes:** the testplan, the RAL SV package, or any SV/RTL. If someone asks for a RAL, produce `csr.json`
  and hand off to `dv-uvm-env` (its `gen_ral.py` consumes this file).

## Workflow

### 1. Extract raw text and tables, keeping page numbers

```bash
python scripts/extract_pdf.py <spec.pdf> dv/spec/extract/
```

This writes `pages/p0001.txt …`, `tables.json` (every table pdfplumber finds, with page number;
line-less tables are retried by text alignment) and `register_candidates.txt` (pages that look like register
descriptions). Read the candidates first. Then read the functional chapters in full: a register table alone
doesn't give side effects such as W1C or clear-on-read, which are usually in the surrounding text.
Note the section number of every page you take facts from. You need it for citations.

Large specs: work chapter by chapter and keep a running list of open questions.

### 2. Build `csr.json`

Schema and every rule are in `references/csr_schema.md`. Read it before writing the file. The key points:

* **Two names for everything:** `spec_name` is the name exactly as the spec writes it (`"TX-CTRL"`), and
  `sv_name` is a legal SystemVerilog identifier derived from it (`"TX_CTRL"`). Never rename or re-case `spec_name`.
* Offsets are **byte offsets** relative to the block base, as hex strings.
* Fields have `lsb` + `width` (not `msb:lsb` strings) and a UVM access policy (`RW`, `RO`, `W1C`, `W1S`, `RC`, `WO`, …).
  Never simplify W1C/W1S/RC to RW/RO.
* **Tag `volatile` on every field.** It's critical for RAL. `"volatile": true` for anything hardware can change:
  status, counters, FIFO levels, interrupt flags, self-clearing bits, sampled pins. Otherwise `false`. An
  untagged HW-updated field makes `uvm_reg_hw_reset_seq` and bit-bash fail on correct RTL.
* Reset values are hex strings sized to the field.
* **No guessing.** If the spec doesn't give a reset value or access policy, use `null`. If two places in
  the spec disagree (the table says RO, the text says "write 1 to clear"), also use `null`. Don't pick the
  "more likely" one. Quote both statements with citations in `notes`, and add the field to the *Open questions*
  section of `spec_summary.md`. Never fill a gap from RTL, a previous project or "typical" IP.
* Reserved bits are **not** listed as fields. Gaps between fields are reserved bits.
* Register arrays use `"array": {"count": N, "stride": "0x4"}` and are not expanded by hand.
* Every register, field and memory carries a `source` with page **and section**: `"p.42 §5.3 Table 5-3"`
  (or `'p.42 "TX Control"'` when the spec has no section numbers).
* `spec_ref` links a register to a requirement in `spec_summary.md` when its behaviour is described there.

### 3. Build `spec_summary.md`

Use `assets/spec_summary_template.md`. Each verifiable statement in the spec becomes one row:

| ID | Requirement (one testable sentence) | Type | Source |
|----|-------------------------------------|------|--------|
| REQ-CTRL-001 | Setting TX-CTRL.En=1 starts the transmitter within 2 clk cycles. | Functional | p.12 §4.2 |

* One behaviour per ID, written so a test or assertion could pass/fail on it. Split
  "X and Y" into two IDs.
* `Type` ∈ {Functional, Register, Interface, Timing, Reset, Error, Performance, Config, LowPower}.
* `AREA` is a short upper-case tag for the spec chapter or block (CTRL, FIFO, IRQ, APB, …).
* Inside requirement text, use registers, fields and signals by their exact `spec_name`.
* IDs are stable. When re-reading an updated spec, keep existing IDs, append new ones, and
  mark removed ones `~~REQ-X-NNN~~ (removed rev C)` rather than renumbering. The testplan relies on these IDs.
* Also fill: *Interfaces & clocks/resets* (with reset polarity), *Parameters/configurations*, FSMs, error
  behaviour, and **Open questions**: numbered, each naming the item by `spec_name`, quoting what the spec says
  with citations, and stating the question for the designer. Every `null` in csr.json must appear here.
  The open questions stay in this section of `spec_summary.md`. There is no separate file.

### 3b. Concurrency and priority (race conditions)

Fill §7 of the summary: every pair of operations that can reach the same state in the same cycle, and which one
wins, one `REQ-RACE-NNN` row per pair:

| ID | Operation A | Operation B (same cycle) | Shared state | Winner / outcome | Source |
|----|-------------|--------------------------|--------------|------------------|--------|
| REQ-RACE-001 | HW sets STATUS.TX_DONE | SW writes 1 to STATUS.TX_DONE (W1C) | STATUS.TX_DONE | HW set wins: stays 1 | p.42 §5.3 |

* Start from csr.json: every field software and hardware can both change (volatile and not RO, or access still
  `null`) needs a row whose Shared state names it as `REG.FIELD`. The gate enforces this.
* Then the spec's operations: FIFO push/pop at empty/full, enable vs disable, start vs stop/abort, a new command while
  one is running, soft reset or clear vs activity, config change mid-transfer, interrupt set vs clear/mask,
  arbitration between requesters.
* The winner comes only from the spec text, with its citation. **If the spec is silent, write `UNSPECIFIED`,
  put the ID in Open questions, and warn the user in your hand-off** ("SPEC GAP REQ-RACE-002: …"). Never take the
  winner from the RTL, another IP or common practice: the RTL is what's under test.

### 4. (Optional) SystemRDL

If the user asks for `.rdl`, generate it from `csr.json` (not from the PDF again) so the two
can't drift. `csr.json` remains the source of truth for the pipeline.

### 5. Verification gate. Do not hand off until it passes.

```bash
python scripts/check_csr.py dv/spec/csr.json --summary dv/spec/spec_summary.md
```

The checker fails (exit 1) on:
overlapping bit fields · field outside register width · reset value wider than its field ·
register reset ≠ composition of field resets · unaligned offset · overlapping registers
(arrays expanded) · address beyond `addr_width` · bad access policy · missing `spec_name` / illegal `sv_name` /
duplicates · citation without page+section · a `null` value not named in Open questions ·
`spec_ref` to an unknown REQ ID · duplicate REQ IDs · a SW+HW-modifiable field with no `REQ-RACE` row (SPEC-07) ·
an incomplete race row · an `UNSPECIFIED` race winner missing from Open questions.

Warnings (missing `volatile` tag, W1C/RC not volatile, unresolved `null` values, registers without `spec_ref`)
don't fail the gate, but list them in your hand-off message. Use `--strict` to make warnings fatal.

When the checker reports an error, go back to the cited PDF page and fix the extraction. Don't "fix" it
by editing values until the checker is quiet. If the spec itself is inconsistent (two registers on one
offset), record it as an open question and stop.

## Handing off

Finish with a short message: register/field/REQ counts, the gate result, warnings, the number of
unresolved (`null`) values, and the open questions. **Always list the SPEC GAPS block the checker prints** (race
pairs whose winner the spec doesn't define) as a separate, clearly marked warning to the user, even when the gate
passes: those races will be exercised and covered downstream, but nothing can assert the outcome until the designer
answers. Unresolved values block RAL generation in `dv-uvm-env`
until the designer answers. The next consumers are `dv-testplan` (needs both files) and `dv-uvm-env`
(needs `csr.json`).

## Files

* `scripts/extract_pdf.py`: PDF → per-page text, tables, register-candidate pages.
* `scripts/check_csr.py`: the gate.
* `references/csr_schema.md`: full csr.json schema, naming, citations, nulls, volatile, access policies.
* `assets/spec_summary_template.md`: summary skeleton.
* `assets/csr_example.json`: a small valid example (includes a `null` field raised as an open question).
