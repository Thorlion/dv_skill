# dv-uvm-env rules (Reusable IP & SoC Environment)

These rules are mandatory on every run. An env that breaks one isn't finished, even if the
bring-up gate passes. Where SKILL.md or a template disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| ENV-01 | Harness-Based Wiring | review: no hierarchical paths in classes; config_db sets only in harness |
| ENV-02 | Config-Driven Topology | review of `<ip>_env_cfg` and `build_phase` |
| ENV-03 | Generated RAL Only | `gen_ral.py` header in the RAL file; no hand edits |
| ENV-04 | Thin Base Test | review of `<ip>_base_test` (single test, `+SEQ=`) and env RAL wiring |
| ENV-05 | Black-Box Scoreboard & Drain Check | review + smoke run |
| ENV-06 | Bring-Up Gate | `check_uvm_log.py` ×3 (gate) |
| ENV-07 | Pure-TLM Base Sequence & Modport Interfaces | review of base sequence (zero `vif`), `drv_mp`/`mon_mp` modports; `check_seq_style.py` |
| FILE-01 | `ftel_` File Names (project-wide) | `dv-script-writer/scripts/check_sv_files.py` `dv/env/<ip>_env dv/tb dv/tests` (NAME) |
| FILE-02 | Include Guard in Every SV File (project-wide) | `dv-script-writer/scripts/check_sv_files.py` `dv/env/<ip>_env dv/tb dv/tests` (GUARD) |
| FILE-03 | One Class Per File; Typedefs/Defines in Lib File | `dv-script-writer/scripts/check_sv_files.py` `dv/env/<ip>_env dv/tb dv/tests` (ONECLS, TYPEDEF) |
| FILE-04 | Extern Method Declarations (project-wide) | `dv-script-writer/scripts/check_sv_files.py` (EXTERN) |

---

## ENV-01: Harness-Based Wiring
**Rule.** Register all virtual interfaces into `uvm_config_db` through a bind-based harness (`*_harness.sv`).
Never hardcode hierarchical DUT paths inside UVM classes, so the env drops cleanly into an SoC.

**Why.** Hierarchical paths in classes tie the env to one top level. A bound harness travels with the DUT
module to wherever it is instantiated.

**Comply.**
- `<ip>_harness` is bound into the DUT module (`bind <dut> <ip>_harness u_harness (.*);`). It instantiates
  the interfaces, connects them to the DUT's signals by name, and calls `uvm_config_db#(virtual …)::set` for
  each one, using an instance-specific scope (`$sformatf("%m")`) so multiple DUT instances stay distinct.
- **One interface per signal group (use modports, no duplicates):** never split the same DUT ports across two
  interfaces (e.g. a driver interface and a separate monitor/probe interface carrying the same signals). Define
  one interface with separate modports (`drv_mp` for the driver, `mon_mp` for monitors, coverage, and the base
  sequence's read-only view), and register each view in `uvm_config_db` through its modport. Create a separate
  `<ip>_probe_if` only for internal white-box RTL nets that no port-level interface carries.
- `tb_top` only generates clocks/resets, instantiates the DUT and calls `run_test()`. It doesn't `set` vifs.
- No string or path like `tb_top.u_dut.` anywhere in UVM classes, and no `$root` or `uvm_hdl_*` for checking.

## ENV-02: Config-Driven Topology
**Rule.** Control sub-agent `is_active`, `has_scoreboard`, `has_coverage`, and `has_ral` flags strictly through
a top `env_cfg` object. `has_coverage` controls only the env's own coverage; VIP protocol coverage is always on.

**Why.** The same env must build as a full active IP bench or as a passive SoC monitor, with no code change.

**Comply.**
- `<ip>_env_cfg` holds one agent cfg per interface (each with `is_active`, and optional `has_monitor` when the
  agent includes a monitor) plus `has_scoreboard`, `has_coverage` and `has_ral`. The env reads only these to
  decide what to build and connect.
- **Monitor is optional for IP-specific agents:** an IP-specific control/sideband agent (`agent/`) may omit a
  monitor (or gate it behind `has_monitor`) when passive checking and coverage are already covered by protocol
  VIP monitors and SVA. When a monitor is present and `has_monitor == 1`, it is built in both `UVM_ACTIVE` and
  `UVM_PASSIVE` modes.
- `has_coverage` builds or skips the env-level coverage component (`<ip>_env_cov`). It is never passed to VIP
  agents: their protocol coverage stays on (VIP-02).
- No `if (test_name == …)`, no plusarg parsing and no `#ifdef` topology switches inside the env.
- With `has_ral = 0` the env builds and runs without a register model (SoC passive use).

## ENV-03: Generated RAL Only
**Rule.** Build `uvm_reg_block` from `csr.json` or SystemRDL with a script. Never hand-type register offsets,
reset values, or bit-field masks.

**Why.** Hand-typed RAL drifts from the spec on the first revision and produces false reset/bit-bash failures.

**Comply.**
- `ftel_<ip>_ral_pkg.sv` is produced by `scripts/gen_ral.py` (or a SystemRDL generator) and carries the
  "GENERATED … do not edit" header.
- Wrong values are fixed in `csr.json` (via dv-spec-reader) and regenerated.
- Hand-written code may wrap the generated block (callbacks, custom frontdoors) but must not
  duplicate offsets, resets or masks.

## ENV-04: Thin Base Test
**Rule.** `base_test` owns topology construction (env_cfg + env) and top-level objection control. The env
wires the RAL adapter and predictor itself, so it stays self-contained at SoC level. Never embed scenario stimulus
inside `uvm_test`. One base test runs every scenario sequence.

**Why.** Stimulus in tests can't be reused, composed, or run at SoC level. Sequences can. An env that wires its own
register prediction can be dropped into a larger env without the SoC test knowing its internals.

**Comply.**
- `<ip>_base_test`: creates `env_cfg` from the harness-registered vifs, applies `configure_cfg()` knobs, creates
  the env, sets the global timeout, raises and drops the run-phase objection, and starts the root virtual
  sequence selected by `+SEQ=<seq>` (factory, by name) on `env.vseqr`.
- `<ip>_env`: builds (or adopts) the register model and connects adapter + `uvm_reg_predictor` to the map,
  with explicit prediction, under `has_ral`.
- No other `uvm_test` classes for scenarios. Derived tests may only change cfg knobs or factory overrides, and
  never contain `start_item`, register writes, `#` delays or loops.

## ENV-05: Black-Box Scoreboard & Drain Check
**Rule.** Scoreboards must verify end-to-end transactions from monitor `analysis_port`s without peeking
at internal RTL nets, and must fail in `check_phase` if expected queues are non-empty.

**Why.** A scoreboard that reads internal state checks the RTL against itself. A scoreboard that ignores
leftovers misses lost transactions.

**Comply.**
- Inputs come only from monitor analysis ports (and the RAL mirror for configuration). No probe
  interfaces, no hierarchical references, no `uvm_hdl_read`.
- `check_phase` reports `uvm_error` for every non-empty expected queue, with the first leftover item.
- Tests must drain (wait for in-flight traffic to complete) before dropping the objection.

## ENV-06: Bring-Up Gate
**Rule.** Environment setup finishes only after clean compile/elaboration, a passing
`uvm_reg_hw_reset_seq`, and one passing smoke sequence.

**Why.** Every later skill builds on this env. Starting on a broken env multiplies the debug cost.

**Comply.**
1. Compile/elaborate: `check_uvm_log.py comp.log --compile-only` → GATE PASS. Bind and port warnings
   are reviewed, and unconnected `.*` ports are fixed.
2. `+UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_hw_reset_seq` (wrapping `uvm_reg_hw_reset_seq`): zero
   UVM_ERROR/FATAL, `TEST PASSED`.
3. `+UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_smoke_seq`: zero UVM_ERROR/FATAL, `TEST PASSED`, at least one
   scoreboard match.
Report all three results with log paths. Mismatches are triaged (dv-debug), never silenced.

## ENV-07: Pure-TLM Base Sequence & Modport Interfaces
**Rule.** Put common sequence operations (register write/read, polling, wait cycles, waiting on and checking DUT
signals, sideband control) in the base sequence as `extern` tasks and functions, defined below the class, backed
**strictly by TLM** (sequencer → driver, or RAL). **No sequence (not even the base sequence) may hold or call a
virtual interface (`vif`).** Only drivers (`drv_mp`) and monitors / env coverage (`mon_mp`) touch interfaces.

**Why.** Keeping virtual interfaces exclusively in drivers and monitors makes every sequence 100% transaction-level,
eliminates sequence-vs-driver races, and lets IP sequences port to SoC by swapping the sequencer/driver behind the
same TLM item without editing any sequence.

**Comply.**
- The base sequence declares every helper as an `extern` prototype (default argument values only in the prototype)
  and defines it after `endclass`. Common helpers: `reg_write`, `reg_read`, `poll_reg` (or RAL equivalents),
  `wait_cycles`, `wait_for_signal`, `expect_signal`, `expect_eq`, `spec_gap` (`uvm_warning("SPEC_GAP", …)`),
  `check_randomize(int ok, string what)` (`uvm_fatal("RAND", …)`).
- Every bus/sideband wait, drive, and sample helper (`wait_cycles`, `wait_for_signal`, `expect_signal`, reset/unlock)
  sends a TLM sequence item to its agent sequencer (`p_sequencer.<agent>_seqr`); the driver performs the
  clocking-block operation on `virtual <ip>_if.drv_mp` and returns results in the item before calling `item_done()`.
- **Multi-domain & concurrent resets:** when an IP has multiple reset domains (e.g. bus reset + core reset), the
  control agent and base sequence must support asserting each reset domain independently **and concurrently**
  (e.g. a combined `*_BOTH_RESET` TLM op + `do_both_reset()` helper that triggers all reset requests together and
  joins their completions, or separate per-domain reset agents). Do not rely on `fork`ing two items onto the same
  single control sequencer — a single sequencer serializes them instead of asserting both resets simultaneously.
- Every wait is bounded and fails with `uvm_fatal` ID `SEQ_TIMEOUT`. Every check reports
  `uvm_error("SEQ_CHECK", "<VPlan_ID>: expected … got …")`.
- **Single interface with modports (`drv_mp` / `mon_mp`):** expose `modport drv_mp` (driver-only) and
  `modport mon_mp` (monitors, env coverage, base_test initial-reset sync) on one interface per signal group — do
  **not** duplicate interfaces. Create a separate `<ip>_probe_if` only for internal white-box RTL nets needed by
  env coverage.
- The scoreboard still never reads a probe interface (ENV-05); it consumes only monitor analysis ports.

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
Other guards (`SYNTHESIS` / `ASSERT_ON`, per-macro `ifndef`) go inside it. Gate: `dv-script-writer/scripts/check_sv_files.py dv/env/<ip>_env dv/tb dv/tests`
must PASS (`--fix-guards` inserts or renames a guard; review the diff).

## FILE-03: One Class Per File; Typedefs & Defines in Dedicated Lib File (project-wide)
**Rule.** Put at most **one `class`** in each `.sv` / `.svh` file, and place shared top-level `typedef`s (enums,
structs, type aliases) and non-guard `` `define ``s in a dedicated lib/types/defs file (e.g. `ftel_<ip>_lib.svh`,
`ftel_<ip>_types.svh`, `ftel_<ip>_defs.svh`), never mixed into a class file.

**Why.** Bundling `item`, `sequencer`, `driver`, `monitor`, and `agent` (or shared enums and macros) into one file
breaks discoverability, makes diffs noisy, and creates include-order traps when another component needs a shared type.

**Comply.**
- Every UVM class gets its own file (`ftel_<ip>_ctrl_item.svh`, `ftel_<ip>_ctrl_sequencer.svh`,
  `ftel_<ip>_ctrl_driver.svh`, `ftel_<ip>_ctrl_monitor.svh`, `ftel_<ip>_ctrl_agent.svh`, `ftel_<ip>_scoreboard.svh`).
  Generated `*_ral_pkg.sv` is exempted.
- **Folder placement (`agent/` vs `env/`):** put IP-specific `item`, `sequencer`, `driver`, optional `monitor`,
  and `agent` files in a dedicated `agent/` folder (with `+incdir+.../agent` in the DV filelist). Keep
  `scoreboard`, `env`, `env_cfg`, `env_cov`, `vsequencer`, `lib`, and `env_pkg` in `env/`.
- Put shared `typedef`s (like `<ip>_sig_e`, `<ip>_ctrl_op_e`) and `` `define ``s in `ftel_<ip>_lib.svh` (included
  first in the package). Class-local `typedef`s inside `class ... endclass` remain allowed.
- Gate: `dv-script-writer/scripts/check_sv_files.py` (`ONECLS`, `TYPEDEF`) must PASS.

## FILE-04: Extern Method Declarations (project-wide)
**Rule.** Declare every `function` and `task` inside a class body with `extern` (including `new`), and define its
implementation out-of-class below `endclass` (`function <cls>::<name>(...); ... endfunction`).

**Why.** Keeping class bodies to fields, constraints, and `extern` prototypes makes every class readable as a compact
header/API at the top of the file, matching `fpt_verification` conventions.

**Comply.** Default argument values appear only in the `extern` prototype inside the class, never repeated in the
out-of-class definition. Generated `*_ral_pkg.sv` and `pure virtual` prototypes are exempted. Gate:
`dv-script-writer/scripts/check_sv_files.py` (`EXTERN`) must PASS.

