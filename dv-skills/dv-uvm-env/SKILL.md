---
name: dv-uvm-env
description: Wire a reusable UVM environment for an IP or SoC, covering VIP agent instantiation, a register model (RAL) generated from csr.json with the env-owned adapter and predictor, a black-box scoreboard with reference-model hook, virtual sequencer, a base sequence of extern helper tasks/functions (register access, bounded waits, read-only DUT signal sync and VPlan-tagged quick checks) made IP/SoC-portable by port macros inside it, a bind-based harness that owns and registers all virtual interfaces, config flags (is_active, has_scoreboard, has_coverage, has_ral), one base test that runs any sequence via +SEQ=, and the smoke and register bring-up sequences, proven by clean compile, uvm_reg_hw_reset_seq and a passing smoke sequence. Use whenever someone needs a testbench/env built or fixed around a DUT, a RAL model generated, an adapter/predictor hooked up, or a base test created, even if they just say "set up the testbench for this block".
---

# dv-uvm-env

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template
or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 4 of the DV pipeline. You assemble existing parts (VIPs, the register map, the DUT) into an
environment that sequences can drive and that checks the DUT's behaviour. You don't write protocol
logic (that's the VIP) or scenarios (that's `dv-seq-builder`). Your job is the structure they plug into.

## Ownership

* **Owns (write):** `dv/agent/**` (IP-specific `item`, `sequencer`, `driver`, `monitor`, and `agent`),
  `dv/env/<ip>_env/**` (env pkg, env_cfg, scoreboard + reference model, env-level coverage (`<ip>_env_cov`), virtual sequencer, `<ip>_env_base_seq` (sequence helpers), `ftel_<ip>_port_macros.svh`, generated RAL pkg / adapter if used, bring-up sequences),
  `dv/tb/**` (tb_top, harness, harness bind, interface/probe, filelist), and `dv/tests/ftel_<ip>_test_pkg.sv`
  (the single `<ip>_base_test`).
* **Reads:** `dv/spec/csr.json`, `dv/spec/spec_summary.md` (interfaces/clocks/resets), RTL
  port lists, `dv/vip/*_vip`.
* **Never writes:** VIP files (hand off to `dv-vip-builder`), csr.json (hand off to `dv-spec-reader`), scenario
  sequences (`dv-seq-builder`), SVA (`dv-sva-checker`). The RAL package is *generated*: fix csr.json upstream
  and regenerate, never hand-edit it.

## Workflow

1. **Gather the interface list.** From `spec_summary.md` §2 and the RTL top: every port group →
   protocol → VIP → active/passive → clock/reset (with polarity). Note internal signals that *coverage* will need
   (FSM state, FIFO level) and the signals sequences must synchronise on (e.g. "wait until IDLE"). They go
   through the harness probe. The scoreboard never uses them.

2. **Scaffold + generate the RAL.**
   ```bash
   python scripts/new_env.py --ip <ip> --bus <csr_bus_vip> --dut <dut_module> --dv-root dv \
       --csr dv/spec/csr.json
   ```
   This renders the templates and runs `gen_ral.py`, which turns csr.json into `ftel_<ip>_ral_pkg.sv` with access
   policies and resets. Class/handle names come from `sv_name`, and the exact `spec_name` is kept in comments.
   Volatile and non-readable fields get `UVM_NO_CHECK`, and write-only registers are excluded from hw_reset
   and bit_bash. `gen_ral.py` **refuses** while csr.json still has unresolved (`null`) values. Those need the
   designer's answer through dv-spec-reader, never a default. The script then lists the `TODO(<IP>)` markers you
   must resolve. Re-run `gen_ral.py` alone whenever csr.json changes.

3. **Resolve the TODOs**, keeping these design rules:
   * **Harness (ENV-01):** `<ip>_harness` is bound into the DUT module (`bind <dut> <ip>_harness … (.*)`). It
     instantiates **every** TB interface of the DUT, connects them to the DUT's signals by name, and registers
     **all** virtual interfaces with `uvm_config_db::set` (plain keys for the IP bench plus `<%m>.<name>` keys
     for multi-instance SoCs). DUT inputs driven by a VIP are driven from the harness, and tb_top leaves those
     ports unconnected. Classes never use hierarchical paths into RTL. **No duplicate interfaces:** use one
     interface per signal group with separate `drv_mp` / `mon_mp` modports instead of creating separate driver
     and monitor/probe interfaces for the same DUT ports.
   * **tb_top** contains only clocks, reset, the DUT instance (non-bus ports) and `run_test()`. It has no
     interfaces and no `config_db::set`.
   * **Topology from cfg (ENV-02):** `<ip>_env_cfg` holds each agent's cfg (with `is_active`), plus
     `has_scoreboard`, `has_coverage` and `has_ral`. The env builds and connects only from these flags
     (`make_passive()` for SoC observation). It has no plusargs and no test-name checks. `has_coverage` controls
     only the env-level coverage component `<ip>_env_cov` (DUT functional covergroups, one per testplan `Cov=`
     key). It is never passed to VIP agents, whose protocol coverage is always on.
   * **RAL wiring lives in the env (ENV-04):** the env builds or adopts the register model and connects
     the adapter and `uvm_reg_predictor` (explicit prediction, `set_auto_predict(0)`), so it stays
     self-contained when an SoC env instantiates it. The adapter is the only file that knows both RAL
     and the bus item. Multiple maps or buses get one adapter + predictor per map.
   * **Black-box scoreboard (ENV-05):** inputs come only from monitor analysis ports (and the RAL mirror for
     configuration), never from probe interfaces or hierarchical references. `predict()` is the reference model.
     Outputs are compared in order (or by key for out-of-order DUTs), and every non-empty expected queue fails in
     `check_phase`.
   * **Virtual sequencer:** handles to every active sub-sequencer + regmodel + cfg. It drives nothing.
   * **Base sequence (ENV-07):** `<ip>_env_base_seq` is the API every sequence calls directly, as tasks and
     functions (never through macros). The class body lists `extern` prototypes (default arguments only there);
     the definitions follow `endclass`. Helpers: `reg_write`, `reg_read`, `field_write`, `field_read`, `field_set` +
     `update_regs`, `poll_field`, `wait_cycles`, `wait_for_signal`, `sample_signal`, `reg_mirror_check`,
     `reg_read_check`, `expect_signal`, `expect_eq`, `spec_gap`, `check_randomize`. RAL helpers pass
     `reg_map`/`reg_path` and check status (`SEQ_CSR`); waits are bounded (`SEQ_TIMEOUT`); checks report
     `uvm_error("SEQ_CHECK", "<VPlan_ID>: expected … got …")`.
   * **IP → SoC port macros (ENV-07):** `ftel_<ip>_port_macros.svh` holds `ifndef`-guarded switches used only
     inside the base sequence: `<IP>_SEQ_CFG`, `<IP>_SEQ_REGMODEL`, `<IP>_SEQ_REG_MAP`, `<IP>_SEQ_REG_PATH`,
     `<IP>_SEQ_CLK`. **SoC port:** reuse the IP env inside the SoC env and predefine whichever macros differ (e.g.
     the SoC address map) in an SoC override file compiled before `ftel_<ip>_env_pkg.sv`. IP sequences don't change.
   * **Read-only modport (ENV-07):** reuse `modport mon_mp (clocking mon_cb, input clk, input rst_n)` on the
     existing sideband/port interface when all observed signals are DUT ports (do not duplicate the interface as
     a separate `*_probe_if`); use a separate `<ip>_probe_if` only for internal white-box RTL nets. The harness
     registers the read-only view, and cfg/base test/base sequence hold it, only as `virtual <if>.mon_mp`, so
     nothing in UVM can drive through it. It is mandatory. Each signal a sequence may name is an `<ip>_sig_e`
     literal mapped in `sample_signal()`; a new one (on dv-seq-builder's hand-off) means interface signal +
     harness connection + enum literal + case item.
   * **One base test (ENV-04):** `<ip>_base_test` builds cfg from the harness-registered vifs, offers the
     `configure_cfg()` hook for knobs, sets the global timeout (`+TEST_TIMEOUT_NS`), waits for reset, **owns the
     run-phase objection**, starts the root virtual sequence named by `+SEQ=<seq>` (default `<ip>_smoke_seq`) on
     `env.vseqr`, drains (`+DRAIN_NS`), and prints `TEST PASSED/FAILED`. There are no per-scenario test classes.
     The project runner's `frun test-test_c=<ip>_base_test-seq_c=<seq>` maps onto `+UVM_TESTNAME`/`+SEQ`. If it
     uses another plusarg name, change `SEQ_PLUSARG` in one place.
   * **Bring-up sequences (env-owned):** `<ip>_smoke_seq` mirrors every readable register against reset,
     round-trips one RW register, and pushes one minimal data-path transfer through to the scoreboard. It uses the
     helpers like any other sequence; run `dv-seq-builder/scripts/check_seq_style.py dv/env/<ip>_env` on it.
     `<ip>_hw_reset_seq`, `<ip>_bit_bash_seq` and `<ip>_aliasing_seq` wrap the UVM register sequences.

4. **Verification gate: all three must pass.**
   ```bash
   # a) clean compile + elaboration (zero errors; review every warning about ports/binds)
   xrun -uvm -sv -f dv/tb/ftel_<ip>_tb.f -elaborate -l comp.log      # or vcs/vlog equivalents
   python scripts/check_uvm_log.py comp.log --compile-only

   # b) register reset values
   <sim> +UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_hw_reset_seq -l hw_reset.log
   python scripts/check_uvm_log.py hw_reset.log --require "uvm_reg_hw_reset_seq done" --require "TEST PASSED"

   # c) smoke
   <sim> +UVM_TESTNAME=<ip>_base_test +SEQ=<ip>_smoke_seq -l smoke.log
   python scripts/check_uvm_log.py smoke.log --require "TEST PASSED" --require "matched=[1-9]"
   ```
   A hw_reset mismatch means one of three things: the RTL reset is wrong (RTL bug), csr.json is wrong
   (hand off to `dv-spec-reader`), or a field is really volatile (csr.json tag). Don't silence it in the env.
   If the cause isn't obvious, hand the log to `dv-debug`. Also run `+SEQ=<ip>_bit_bash_seq` and report its
   result. It isn't part of the gate, but its failures become testplan issues.

   **File rules (FILE-01/02), part of the gate:** every `.sv` / `.svh` / `.f` file you created is named `ftel_…`
   (file names only; class, module and sequence names don't change) and every `.sv` / `.svh` is wrapped in its own
   guard, `` `ifndef FTEL_<FILE_NAME>_<EXT> `` … `` `endif ``, as the first and last code lines:
   ```bash
   python <skills>/dv-script-writer/scripts/check_sv_files.py dv/env/<ip>_env dv/tb dv/tests
   ```

## Handing off

Report the env topology (`print_topology` excerpt), the three gate results with log paths, the open TODOs
(e.g. reference-model features not yet modelled), and any hand-offs raised. Consumers: `dv-seq-builder`
(extends `<ip>_env_base_seq`, runs via `+SEQ=` on `env.vseqr`), `dv-sva-checker` (adds its bind file to the filelist
through a hand-off to you), `dv-cov-closure`.

## Files

* `scripts/new_env.py`: scaffold env/tests/tb and call `gen_ral.py`.
* `scripts/gen_ral.py`: csr.json → UVM RAL package (regs, arrays, memories, exclusions, hdl paths); refuses on unresolved values.
* `scripts/check_uvm_log.py`: compile/sim log gate.
* `assets/template/env/ftel_IP_env_base_seq.svh`, `ftel_IP_port_macros.svh`: the sequence helper API and its IP/SoC
  port switches (ENV-07).
* `assets/template/`: `IP_*` templates with `{{ip}} {{IP}} {{bus}} {{BUS}} {{dut}}` placeholders.
