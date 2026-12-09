# dv-seq-builder rules (Layered & Virtual Sequences)

These rules are mandatory on every run. Stimulus that breaks one isn't finished, even if the
seed regression passes. Where SKILL.md or a template disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| SEQ-01 | Sequences Over Tests | review: no new `uvm_test` classes for scenarios |
| SEQ-02 | Read-Only Environment Boundary | diff: only `dv/seq/**` changed |
| SEQ-03 | RAL-First CSR Access | review: no raw bus items to register addresses |
| SEQ-04 | Objection Discipline | `check_seq_style.py` (SEQ04-OBJ): no objection calls in any sequence |
| SEQ-05 | Soft Constraints & Knobs | review of constraint blocks |
| SEQ-06 | Traceability & Multi-Seed Gate | header tags + `run_seeds.py` (gate) |
| SEQ-07 | Common Tasks/Functions (No Macros) & Readable Bodies | `check_seq_style.py` (gate) + review |
| SEQ-08 | Zero Virtual Interfaces in Sequences; Pure TLM Only | `check_seq_style.py` (gate, incl. base sequences) + review against the testplan Check |
| SEQ-09 | Race & Priority Scenarios | review against RACE_PRIORITY items + collision cover hit (`check_sva_cover.py`) |
| FILE-01 | `ftel_` File Names (project-wide) | `dv-script-writer/scripts/check_sv_files.py` `dv/seq` (NAME) |
| FILE-02 | Include Guard in Every SV File (project-wide) | `dv-script-writer/scripts/check_sv_files.py` `dv/seq` (GUARD) |
| FILE-03 | One Class Per File; Typedefs/Defines in Lib File | `dv-script-writer/scripts/check_sv_files.py` `dv/seq` (ONECLS, TYPEDEF) |
| FILE-04 | Extern Method Declarations (project-wide) | `dv-script-writer/scripts/check_sv_files.py` `dv/seq` (EXTERN) |

---

## SEQ-01: Sequences Over Tests
**Rule.** Implement new scenarios as composable sequences or virtual sequences selectable via `+SEQ=` or
factory overrides. Never clone new `uvm_test` classes for routine scenarios.

**Why.** Test classes multiply and drift. Sequences compose, nest, and run unchanged at SoC level.

**Comply.**
- Each scenario is a root (virtual) sequence named `<ip>_<feature>_seq`, exactly as in the testplan's Test
  Command, registered with the factory and run as
  `+UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_<feature>_seq` (testplan Test Command:
  `frun test-test_c=<ip>_base_test-seq_c=<ip>_<feature>_seq …`).
- Variants are knobs on the sequence (plusargs read in the sequence, or factory type/instance overrides),
  not new test classes.
- A new `uvm_test` is justified only by a topology/config change that `env_cfg` knobs can't express. That
  change is a hand-off to dv-uvm-env.

## SEQ-02: Read-Only Environment Boundary
**Rule.** Do not modify VIP drivers, monitors, scoreboards, or env wiring from this skill. If a required hook
is missing, stop and escalate to dv-uvm-env.

**Why.** Many sequence authors share one env. A local env patch breaks everyone else's tests.

**Comply.**
- Writes are limited to `dv/seq/**`. No test classes.
- Missing sequencer handle, cfg knob, scoreboard feature, reset hook or VIP capability: write a hand-off
  (`dv/handoffs/…-dv-seq-builder-to-dv-uvm-env-….md` or `…-to-dv-vip-builder-…`) and stop that scenario.
  Don't work around it in the sequence.

## SEQ-03: RAL-First CSR Access
**Rule.** Perform all register configuration through `uvm_reg` (`write`/`read`/`mirror`) rather than raw bus
transactions, so IP sequences run unchanged at SoC level.

**Why.** At SoC level, the CSR bus, address base and protocol change, and only the register model abstracts that.
Raw writes also leave the mirror stale.

**Comply.**
- Call the base-sequence RAL helpers (`field_set` + `update_regs`, `reg_write`, `field_write`, `reg_read`,
  `reg_mirror_check`, `poll_field`), never `uvm_reg` calls directly (SEQ-07).
- No `<bus>_item` with a register address, no hard-coded offsets, no `regmodel.default_map` address math.
- Negative tests that need illegal bus accesses (reserved addresses, bad strobes) use the VIP atomic
  sequences on purpose and are commented as such. They aren't configuration.

## SEQ-04: Objection Discipline
**Rule.** Forbid `raise_objection` / `drop_objection` inside child or item sequences. Objections belong only
at the `base_test` or root virtual sequence boundary, so sequences compose cleanly in `fork … join`.

**Why.** Objections scattered across child sequences cause end-of-test hangs and early exits once sequences are nested.

**Comply.**
- Child sequences, L1 sequences and item sequences: no objection calls, no `starting_phase` use. Checked with
  `check_seq_style.py dv/seq` (code `SEQ04-OBJ`) before the gate.
- `<ip>_base_test` holds the run-phase objection around the root sequence (the rule allows the root sequence to hold it
  instead; this project keeps it in the base test only).
- Background/reactive sequences run in `fork … join_none` without objections.

## SEQ-05: Soft Constraints & Knobs
**Rule.** Write default distributions with `soft` constraints and config knobs, so dv-cov-closure can steer edge
cases without duplicating sequence files.

**Why.** Hard default distributions force closure to copy the whole sequence to change one weight.

**Comply.**
- Hard constraints encode only spec legality (and cite the REQ). Everything else (sizes, delays,
  distributions, modes) is `soft` or lives in a named `c_dist_*` block that can be turned off with `constraint_mode(0)`.
- Expose scenario knobs as `rand` fields with soft defaults, plus an override handle for exact
  configurations (`cfg_override`).
- Every `randomize()` is checked: `check_randomize(obj.randomize() with {…}, "obj")`. A failure is a `uvm_fatal`
  with ID `RAND`.

## SEQ-06: Traceability & Multi-Seed Gate
**Rule.** Tag every sequence header with its target `VPlan_ID`(s), and pass **at least 3 distinct random
seeds** with zero `randomize()` failures and zero watchdog timeouts.

**Why.** Untagged sequences can't be traced to the plan. A single passing seed proves very little about random stimulus.

**Comply.**
- Header comment on every sequence class: `// VPlan: VP-0012, VP-0013  REQ-CTRL-001` (VPlan_IDs from the
  testplan's "No." column).
- `run_seeds.py --tests <root sequences> --seeds N` with N ≥ 3 distinct seeds per new or changed root sequence
  (20 by default). Gate: every run PASS, so zero `RANDOMIZE_FAIL` and zero `TIMEOUT`.
- Failures from checkers (scoreboard/SVA/RAL) go to dv-debug with the seed. Stimulus isn't weakened to pass.

## SEQ-07: Common Tasks/Functions (No Macros) & Readable Bodies
**Rule.** Sequences do register access, waiting, quick checks and randomization only by calling the common tasks
and functions of the base sequences, directly. Never through macros. Write sequence bodies for a human reader: the
body reads as the testplan's Test Flow.

**Why.** Helpers check bus status, bound every wait and carry the SoC routing, so a sequence that uses them is
correct by construction and ports unchanged. Calling them as tasks keeps argument types checked, compile errors
pointing at the real line, and every step visible in a debugger; a macro layer hides all three. A body that reads
like the Test Flow can be reviewed against the testplan line by line, by someone who didn't write it.

**Comply.**
- No direct `uvm_reg` / `uvm_reg_field` calls (`.write/.read/.mirror/.update/.poke/.peek/.predict`), no `#`
  delays, no `@(posedge …)`, no bare `wait (…)` in `dv/seq`. Call `reg_write`, `field_write`, `field_set` +
  `update_regs`, `reg_read`, `field_read`, `poll_field`, `wait_cycles`, `wait_for_signal`, `check_randomize`.
- **No project macros in sequences.** `` `WDT_TEST_REG_WR(WD_CNT_LD, INIT_LD); `` is not allowed; write
  `reg_write(regmodel.WD_CNT_LD, INIT_LD);`. UVM's own macros (`` `uvm_object_utils ``, `` `uvm_info ``) are fine.
  Macros for IP/SoC porting live only inside the env base sequence (`ftel_<ip>_port_macros.svh`, ENV-07).
- `body()` is a list of numbered steps, `// 1) <Test Flow step>`, each one or a few helper calls or a call
  to a named task (`configure()`, `send_frames()`) that hides `create`/`start` plumbing. Over ~12 statement
  lines needs step comments; over ~60 is split into tasks.
- Values have names: `localparam`, enums or `rand` knobs, not magic numbers in the body.
- **No nested loops over different settings.** One loop that scans the values of one quantity is fine (count a
  value down, sweep a threshold, step a race offset). A loop nested in another to combine settings (every config ×
  every mode, start/stop inside a reconfiguration loop) is not: it hides which combination ran and reads badly.
  Instead make each setting a `rand` knob (random combinations across seeds, closed by coverage), write the
  combinations as consecutive numbered steps, or split them into separate named sequences. `check_seq_style.py`
  warns `SEQ07-NEST` on every nested loop; keep one only with
  `// seq-style: allow SEQ07-NEST <reason>` when the inner loop is a plain value scan.
- `<ip>_seq_base` holds library-wide knobs (e.g. `max_wait_cycles`) and the IP-level common tasks that several
  sequences repeat (`set_unlock`, `set_enable`, `wait_idle`, …), declared `extern` in the class and defined below
  it, built only from the generic helpers. A missing *generic* helper (register, wait, signal, check) is a
  hand-off to dv-uvm-env (ENV-07), never a local copy in `dv/seq`.
- Exception: wrappers of the UVM register test sequences (`ftel_<ip>_csr_seqs.svh`) and negative tests that use VIP
  atomic sequences on purpose (SEQ-03), with a `// seq-style: allow <CODE> <reason>` waiver on the line.

## SEQ-08: Zero Virtual Interfaces in Sequences; Pure TLM Only
**Rule.** **No sequence — including the base sequence — may hold or call a virtual interface (`vif`, `_if`, clocking
blocks, or `@(...)`/`wait(...)`).** All DUT interaction (driving pins, waiting clock cycles, waiting on or sampling
DUT signals) must go through **standard UVM TLM** (`start_item`/`finish_item` → agent sequencer → driver, or RAL).
Only drivers and monitors access virtual interfaces (through `drv_mp` / `mon_mp` modports).
Sequences may check DUT outputs only through `expect_*` / `reg_read_check`, which report
`uvm_error("SEQ_CHECK", "<VPlan_ID>: expected … got …")`. A sequence check supplements, and never replaces, the
scoreboard, SVA or RAL check named in the testplan. If a behaviour can be expressed as a scoreboard prediction or
an assertion, it goes there.

**Why.** Keeping virtual interfaces completely out of sequences makes every sequence 100% transaction-level, race-free,
and SoC-portable (at SoC level, swapping the sequencer/driver behind the same TLM item requires zero sequence edits).
A check that lives only in a sequence runs only in that sequence; putting reusable checks in scoreboard/SVA covers
every test.

**Comply.**
- Zero `vif`, zero `virtual … _if`, zero clocking-block references, and zero `@(...)`/`wait(...)`/`#` anywhere in
  `dv/seq` — **including `<ip>_seq_base`** (`check_seq_style.py` checks base sequences too).
- Base-sequence helpers (`wait_cycles`, `wait_for_signal`, `expect_signal`, `set_unlock`, `do_core_reset`,
  `do_apb_reset`, `do_both_reset`, etc.) send a TLM sequence item to the appropriate agent sequencer
  (`p_sequencer.<agent>_seqr`); the driver executes the clocking-block wait/drive/sample on its virtual interface
  and returns results in the item before calling `item_done()`.
- **Concurrent multi-domain resets:** when an IP has multiple reset domains, exercise independent per-domain resets
  and a concurrent multi-domain reset via the base sequence's combined reset helper (e.g. `do_both_reset()`, ENV-07)
  or separate per-domain reset sequencers — never assume `fork`ing two reset calls on one shared control sequencer
  drives them simultaneously.
- Every quick check passes the testplan VPlan_ID as a literal (`"VP-0012"`) and uses the helper, never a
  hand-written `` `uvm_error("SEQ_CHECK", …) ``.
- Before adding a quick check, look at the item's `[Ref] Check=`. The named checker must cover the behaviour on its
  own. If it doesn't, write the hand-off (scoreboard → dv-uvm-env, assertion → dv-sva-checker) in addition to,
  or instead of, the quick check. `SEQ_CHECK` is never listed as the item's `Check=` (VPLAN-03).
- Good quick checks: a status bit after a step ("BUSY reads 0 after soft reset"), an FSM state reached before the
  next step. Bad: per-transaction data compares, protocol timing (scoreboard / SVA territory).

## SEQ-09: Race & Priority Scenarios
**Rule.** For every testplan item tagged `Corner=RACE_PRIORITY`, drive the two operations so they collide in the
same cycle, and check which one won. If the spec does not specify the winner, report the observed outcome as a
spec gap and never encode a winner.

**Why.** Random traffic almost never lands two operations on the exact same cycle. Without a sequence that aims
at the collision, the priority logic is never exercised.

**Comply.**
- Align on the event that precedes one operation (`wait_for_signal` on the probe), then start the other one
  `race_offset` cycles later, accounting for the bus latency of a RAL access. `race_offset` is a `rand` knob
  (`c_dist_race`, soft range around 0 that includes the exact collision), or a single directed scan over the
  offsets. The SVA collision cover (`c_VP_NNNN_race_*`, SVA-07) proves the same cycle was hit; an unhit cover is a
  stimulus bug.
- Spec winner given: the item's checker (SVA/scoreboard/RAL) checks it; a quick `reg_read_check` / `expect_signal` on the
  outcome may supplement it (SEQ-08).
- Winner `UNSPECIFIED`: no `SEQ_CHECK` on the outcome. Read the outcome and report it with
  `spec_gap("REQ-RACE-NNN", $sformatf("…", v))` (`uvm_warning` ID `SPEC_GAP`), and list the gap in the
  hand-off message to the user.

## FILE-01: `ftel_` File Names (project-wide)
**Rule.** Every `.sv`, `.svh` and `.f` file this skill creates is named `ftel_<rest>`, e.g. `ftel_uart_env_cfg.svh`,
`ftel_apb_if.sv`, `ftel_uart_tb.f`. Only file names carry the prefix: classes, modules, interfaces, packages,
sequence names (`+SEQ=`) and Test Commands keep their names (`ftel_uart_traffic_seq.svh` holds `uart_traffic_seq`).

**Why.** One project prefix keeps DV sources apart from RTL and third-party files in filelists, searches and
tool outputs, and makes a file's ownership visible at a glance.

**Comply.** Templates and generators already produce `ftel_` names. A new file you add by hand follows the same
pattern, and every `` `include `` and filelist entry uses the full `ftel_` name. RTL, VIP sources from outside the
project and `uvm_macros.svh` keep their own names.

## FILE-02: Include Guard in Every SV File (project-wide)
**Rule.** Wrap every `.sv` and `.svh` file in an include guard named from its file name, upper-case, with
non-alphanumerics as `_`:
```systemverilog
// ftel_uart_env_cfg.svh : header comments first
`ifndef FTEL_UART_ENV_CFG_SVH
`define FTEL_UART_ENV_CFG_SVH
...
`endif // FTEL_UART_ENV_CFG_SVH
```

**Why.** A file compiled twice (included from two packages, listed twice in a filelist, pulled in at SoC level)
then fails cleanly or is skipped, instead of redefining classes, modules or macros.

**Comply.** The guard is the first code line after the header comments and its `` `endif `` is the last line.
Other guards (`SYNTHESIS` / `ASSERT_ON`, per-macro `ifndef`) go inside it. Gate: `dv-script-writer/scripts/check_sv_files.py dv/seq`
must PASS (`--fix-guards` inserts or renames a guard; review the diff).

## FILE-03: One Class Per File; Typedefs & Defines in Dedicated Lib File (project-wide)
**Rule.** Put at most **one `class`** in each `.sv` / `.svh` file, and place shared top-level `typedef`s and
non-guard `` `define ``s in a dedicated lib/types/defs file (e.g. `ftel_<ip>_lib.svh`), never mixed into a class file.

**Comply.** Each sequence and config item gets its own file; shared enums/structs/macros go in `ftel_<ip>_lib.svh`.
Gate: `dv-script-writer/scripts/check_sv_files.py dv/seq` (`ONECLS`, `TYPEDEF`) must PASS.

## FILE-04: Extern Method Declarations (project-wide)
**Rule.** Declare every `function` and `task` inside a sequence class with `extern` (including `new` and `body`),
and define its implementation out-of-class below `endclass`. Gate: `dv-script-writer/scripts/check_sv_files.py dv/seq` (`EXTERN`).
