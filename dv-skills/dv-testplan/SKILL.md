---
name: dv-testplan
description: Build or update the traceable IP verification plan in the project's FU3 testplan workbook format (one sheet per IP; No., Main/Sub category, HW Feature Description, Cover bins, Check Criteria, Test Flow, Test Command, Status, Note, Owner, Total, Covered, Priority), generated from a YAML source so every spec requirement ID and every CSR maps to a VPlan_ID with a concrete check method and scope. Use whenever someone asks for a testplan, vPlan, verification plan, test list, traceability matrix, or to update the plan after a spec revision, even if they just say "what do we need to test".
---

# dv-testplan

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 2 of the DV pipeline. The testplan is the contract that every later stage traces back to.
Sequences, SVA labels and covergroups each cite a **VPlan_ID**, and coverage closure ranks holes by the item's
Priority. Your job is to make it **complete** (nothing in the spec goes unplanned) and **useful** (each item
says how the behaviour is proven), in the project's existing workbook format.

## Ownership

* **Owns (write):** `dv/plan/<ip>_testplan.yaml` (source of truth) and the rendered `dv/plan/testplan_<IP>.xlsx`.
* **Reads:** `dv/spec/spec_summary.md`, `dv/spec/csr.json`, the project master workbook (read-only),
  coverage sync files from `dv-cov-closure`.
* **Never writes:** the master project workbook (copying the rendered sheet into it is the engineer's step),
  spec files (ask `dv-spec-reader` via `dv/handoffs/`), sequences, tests or SV of any kind.

## The format (exactly the project template)

`assets/ip_testplan_template.xlsx` is a blank copy of the project's UART template sheet. Each IP has one
sheet named exactly like the IP in the Summary sheet (column B). Rows 1–2 hold notes, rows 4–8 the status
summary block (formulas in row 8 that feed the Summary sheet), row 9 the header, and items start at row 10.
Between main categories there's a separator row, and Main category is merged over its group.

| Col | Header | Content (provisional, pending the field-writing guide) |
|-----|--------|-------------------------------------------------------|
| A | No. | **VPlan_ID**, `VP-0001`, permanent |
| B | Main category | feature group (merged per group) |
| C | Sub category | item title |
| D | HW Feature Description | the behaviour from the spec, then a final **`[Ref]` line** (see below) |
| E | Cover bins | `* ` bullets: the stimulus/configuration dimensions to cover |
| F | Check Criteria | `* ` bullets: what is checked and by which checker (scoreboard, SVA label, RAL, covergroup) |
| G | Test Flow | `1) 2) 3)` steps |
| H | Test Command | `frun test-test_c=<ip>_base_test-seq_c=<seq> --ip <ip> --fsdb`, one line per sequence |
| I | Status | PASS · FAIL · TODO · WIP · WAIVE |
| J | Note | failure notes; `OBSOLETE: <reason>`; `N/A: <reason>`; open-question refs; coverage sync lines |
| K | Owner | engineer |
| L / M | Total / Covered | test-number counts used by the summary block |
| N | Priority | HIGH · LOW |

**`[Ref]` line**: the machine-readable trace, one line at the end of column D:

```
[Ref] Spec=REQ-CTRL-001, REQ-CTRL-002; CSR=TX-CTRL, STATUS.TX_DONE; Check=Scoreboard, SVA; Scope=IP; Cov=cg_ctrl.cp_en; Corner=RESET_DEFAULT
```

| Key | Values | Required |
|-----|--------|----------|
| Spec | REQ IDs from spec_summary.md, or `ASSUMED` | yes (or CSR) |
| CSR | register/field `spec_name`s (`TX-CTRL`, `STATUS.TX_DONE`, `TXDATA[*]`) | when registers are involved |
| Check | Scoreboard · SVA · RAL · Covergroup | yes |
| Scope | IP · SoC · Both | yes |
| Cov | covergroup.coverpoint / cross / cover-property names | when known |
| Corner | RESET_DEFAULT · INVALID_ADDR · ILLEGAL_STROBE_BURST · B2B_SATURATION · ERROR_RECOVERY · RACE_PRIORITY | on the mandatory corner items |

The user will provide detailed guidance on how to write each field. Until then, follow the style of the
existing project sheets (UART is the reference): short bullet phrases, concrete values, the checker in
parentheses.

## Workflow

1. **Start from the source of truth.**
   * New IP: generate the skeleton YAML from the spec:
     ```bash
     python scripts/build_testplan.py skeleton --summary dv/spec/spec_summary.md --csr dv/spec/csr.json \
         --yaml dv/plan/<ip>_testplan.yaml --ip <IP>
     ```
     This adds one item per unmapped REQ ID and register, a RAL reset-defaults item, and a placeholder item for each
     missing mandatory corner category.
   * IP that already has a hand-written sheet in the master workbook: import it first (read-only on the master):
     ```bash
     python scripts/build_testplan.py import --xlsx <master.xlsx> --sheet <IP> --yaml dv/plan/<ip>_testplan.yaml
     ```
     Rows without a No. get new VPlan_IDs, and rows without a `[Ref]` line are listed so you can add one. Then run
     `skeleton` to add what is still unmapped.
   * Spec revision: re-run `skeleton`. It appends items for new REQs/CSRs and marks items whose references all
     disappeared as obsolete (`obsolete: <reason>` → Status WAIVE + `OBSOLETE:` note). It never deletes or
     renumbers. Replace the generic reason with the spec revision and section.

2. **Engineer the items in the YAML.** The skeleton is a starting point. For each item:
   * Rewrite the description so it is observable and pass/fail-able. "FIFO works" is not acceptable; "Writing
     5 bytes to a 4-deep TX FIFO sets LSR.OE and drops byte 5" is.
   * Set `check` deliberately. Cycle-level timing and handshakes → SVA. Data integrity → Scoreboard. Register
     values and access → RAL. Configuration spaces → Covergroup. Name the concrete checker in Check Criteria.
   * Set `scope`: IP, SoC (only meaningful in integration: top-level clocks, reset sequencing, address decode),
     or Both.
   * Fill cover bins, check criteria and test flow, and name the sequence(s) in `seq`. One base test runs every
     sequence (`test_c=<ip>_base_test`). Sequence names follow `<ip>_<feature>_seq`.
   * Mandatory corner items (rule VPLAN-04): link each to the governing REQ. If a category can't apply, set
     Status WAIVE with Note `N/A: <reason>`. Every item, N/A and obsolete ones included, still declares Check and Scope.
   * **Race / priority (RACE_PRIORITY).** `skeleton` adds one item per `REQ-RACE-NNN` row of spec_summary §7. For
     each: Test Flow sweeps the offset between the two operations across a window that includes the exact same
     cycle; Cover bins include the same-cycle collision (an SVA cover); Check Criteria states the spec's winner. If
     the winner is `UNSPECIFIED`, keep the item, keep the Note `SPEC GAP: priority unspecified, see open question
     REQ-RACE-NNN`, write "cover + report observed outcome; no winner asserted" in Check Criteria, and **warn the
     user** (skeleton and the checker both print the SPEC GAPS). Never pick a winner yourself.
   * Items for behaviour absent from spec_summary.md: `spec: [ASSUMED]` and a Note naming the open question
     (raise it with `dv-spec-reader`).
   * Priority HIGH for core features (ML0–ML2 in the INFO sheet), LOW otherwise.

3. **Render** the IP sheet (a standalone workbook with INFO + the IP sheet):
   ```bash
   python scripts/build_testplan.py render --yaml dv/plan/<ip>_testplan.yaml --out dv/plan/testplan_<IP>.xlsx
   ```
   The engineer copies the sheet into the master workbook in Excel (right-click tab → Move or Copy). **Never
   save the master workbook with openpyxl or any script**: it silently drops the Summary charts and sheet images.

4. **Keep runtime fields in sync.** Engineers update Status/Note/Owner/Total/Covered in the master workbook
   as tests run. Pull those back before the next render so nothing is lost:
   ```bash
   python scripts/build_testplan.py import --xlsx <master.xlsx> --sheet <IP> --yaml dv/plan/<ip>_testplan.yaml --merge
   ```
   Coverage closure results arrive as a sync file from `dv-cov-closure`:
   `build_testplan.py cov-sync --yaml … --sync dv/cov/vplan_sync_<date>.yaml` appends `COV <date>: …` lines
   to the Notes of the listed VPlan_IDs.

5. **Verification gate. Do not hand off until it passes.**
   ```bash
   python scripts/check_testplan.py dv/plan/testplan_<IP>.xlsx --summary dv/spec/spec_summary.md --csr dv/spec/csr.json
   ```
   Passes only when the header matches the template, **100% of REQ IDs and 100% of CSRs** are referenced by
   an active item, all 6 corner categories are tagged, every race REQ is covered by a RACE_PRIORITY item (with
`SPEC GAP` in its Note when the winner is unspecified), every active item has a VPlan_ID, `Check` and `Scope`,
   Status/Priority values are legal, WAIVE items carry a reason, and ASSUMED items cite an open question. The same
   script also runs read-only on the master workbook (`--sheet <IP>`). Use `--require-seq` at sign-off milestones
   (every active item names a sequence run by `<ip>_base_test`).

## Handing off

Report: item count by Priority and Status, the gate lines (`spec IDs mapped N/N | CSRs mapped M/M | corner
categories 6/6`), items marked OBSOLETE or ASSUMED, **the SPEC GAPS list (race priorities the spec leaves
undefined) as an explicit warning to the user**, and the hand-offs you raised. Consumers: `dv-seq-builder`
(implements the sequences named in Test Command), `dv-sva-checker` (items with Check=SVA), `dv-cov-closure`
(Cov key + Priority).

## Files

* `scripts/build_testplan.py`: `skeleton` / `import` / `render` / `cov-sync`.
* `scripts/check_testplan.py`: the gate (rendered file or master workbook, read-only).
* `scripts/tp_common.py`: format constants, `[Ref]` line parsing, sheet reading. Change the format here only.
* `assets/ip_testplan_template.xlsx`: blank project template sheet (INFO + IP_TEMPLATE).
