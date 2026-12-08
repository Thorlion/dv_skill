---
name: dv-vip-builder
description: Build protocol-pure, reusable UVM verification IP (interface with built-in protocol assertions, item, reset-safe master/slave drivers, monitor, sequencers, active/passive agent, atomic sequences, protocol coverage) for APB, AXI/AXI-Lite, AHB, SPI, I2C, UART or a custom bus, proven by a back-to-back master↔slave loopback simulation with zero errors and warnings. Use whenever someone needs a UVM agent/VIP/BFM for a bus or serial protocol, or wants to fix or extend an existing VIP, even if they only say "I need an APB agent" or "write a driver and monitor for this interface".
---

# dv-vip-builder

**Read `rule.md` in this folder before starting.** Its rules are mandatory. Where this file, a template or a script disagrees with a rule, follow the rule and report the mismatch.

Stage 3 of the DV pipeline. A VIP knows a **protocol** and nothing else. It must work against
any DUT, any register model and any env. It is ready when its own master and slave talk to each
other back-to-back and every transfer is accounted for.

## Ownership

* **Owns (write):** `dv/vip/<proto>_vip/**`, including its `tb/` loopback bench and the bus/protocol
  assertions in `ftel_<proto>_if_sva.svh`. (dv-sva-checker may also modify that one file.)
* **Reads:** the protocol specification (AMBA, I2C-bus spec, vendor SPI timing, custom doc).
* **Never writes:** env, RAL, reg adapter, scoreboards for a DUT, DUT-aware sequences, or anything in `dv/sva/`
  (IP assertions belong to dv-sva-checker). If an env needs a VIP change, it arrives as a hand-off in `dv/handoffs/`.

"Protocol-pure" means:

* No `import <ip>_*`, no RAL classes, no register adapter. `dv-uvm-env` writes `reg2bus/bus2reg`.
* No DUT names, addresses or data patterns in the VIP.
* **Bus assertions live in the VIP's interface.** `ftel_<proto>_if_sva.svh` is included at the end of `<proto>_if`
  and guarded by `` `ifndef SYNTHESIS `` / `` `ifdef ASSERT_ON ``. Because they're part of the interface, they
  run in active and passive mode, at IP and SoC level. They hold protocol rules only: handshake, stability, legal
  encodings, X on control while valid. Transaction-level checks in the monitor (`uvm_error` ID `<PROTO>_PROTO`)
  complement them.
* Bus widths are compile-time parameters (`ADDR_W`/`DATA_W` in `<proto>_pkg`, set from the
  `` `<PROTO>_ADDR_W `` / `` `<PROTO>_DATA_W `` defines). SystemVerilog port widths can't be runtime values.
  Everything run-time configurable is in `<proto>_cfg` (role, active/passive, timeouts, check enables). Never
  put literal widths in driver, monitor or item code.
* **Protocol coverage is always on.** The agent builds `<proto>_cov` in every mode; there is no cfg knob for it,
  and an env's `has_coverage` flag doesn't reach it.

## Architecture (what every VIP contains)

```
<proto>_vip/
├── ftel_<proto>_if.sv            signals + clocking blocks (mst_cb / slv_cb / mon_cb) + modports + rst_active
├── ftel_<proto>_if_sva.svh       protocol assertions + covers, included inside the interface
├── ftel_sva_macros.svh           SVA_ASSERT / SVA_COVER macros (identical copy of dv/sva/ftel_sva_macros.svh)
├── ftel_<proto>_pkg.sv           package; includes everything below
├── ftel_<proto>_cfg.svh          is_active, role, vif, checks_enable, timeouts (no coverage knob)
├── ftel_<proto>_item.svh         rand content + timing knobs; do_copy/do_compare/convert2string
├── ftel_<proto>_sequencer.svh    master sqr (typedef) + slave sqr with req_fifo (reactive)
├── ftel_<proto>_master_driver.svh
├── ftel_<proto>_slave_driver.svh reactive responder
├── ftel_<proto>_monitor.svh      ap (completed xfers) + req_ap (request phase) + protocol checks
├── ftel_<proto>_cov.svh          protocol coverage (direction, response, wait states, bursts…)
├── ftel_<proto>_agent.svh        builds by cfg.role / cfg.is_active (passive: monitor + coverage only)
├── ftel_<proto>_seq_lib.svh      ATOMIC sequences only: write, read, rand, slave responders
└── tb/                      loopback: ftel_<proto>_loopback_pkg.sv, _top.sv, ftel_<proto>_loopback.f
```

The reactive slave works like this: the monitor publishes each new request on `req_ap`, which
goes into the slave sequencer's `req_fifo`. The slave sequence (`<proto>_slave_base_seq`,
`<proto>_slave_mem_seq`) pulls the request, builds a response item, and the slave driver drives
it. Response behaviour is therefore a *sequence*, so tests can swap error-injection or latency
responders without touching the driver.

## Workflow

1. **Read the protocol spec and list the rules.** Write the signal table (name, width,
   driver side, reset value), the handshake/phase rules, legal response codes, ordering
   rules, and timing knobs (wait states, back-pressure, clock stretching). Put this list in a
   comment at the top of `ftel_<proto>_if.sv`. It is also the checklist for monitor checks and coverage.
   `references/protocol_notes.md` has the key rules for APB, AXI4/AXI-Lite, AHB-Lite, SPI and I2C.

2. **Scaffold** from the working generic valid/ready template:
   ```bash
   python scripts/new_vip.py --proto apb --out dv/vip
   ```
   The scaffold is a complete VIP that already passes loopback with the generic handshake. Run
   the loopback once *before* editing (step 4) so you know the toolchain works.

3. **Adapt the template to the real protocol**, in this order. Re-run loopback after each step:
   1. `_if.sv`: real signals, widths, clocking-block directions per side, and the protocol's reset polarity
      in `rst_active` (drivers, monitor and assertions all use it).
   2. `_item.svh`: real fields (burst length, size, prot, strobes, IDs…), legal-value
      constraints as hard constraints, distributions as `soft` constraints.
   3. Drivers: phase-by-phase drive. Every wait on the bus goes through the clocking block, with no `#` delays.
      Keep the template's reset scheme: a reset kills the drive thread, completes the in-flight item exactly once
      with `aborted = 1`, drives idle values and restarts after reset. The agent flushes the reactive slave's
      request FIFO on reset.
      Pipelined/out-of-order protocols (AXI) need separate threads per channel and an ID-keyed
      outstanding table.
   4. Monitor: rebuild the transfer from the bus alone (never from driver variables), fill in measured timing
      (wait cycles), and discard partially observed transfers on reset. Add one `<PROTO>_PROTO` check per
      transaction-level rule from step 1.
   5. Assertions in `ftel_<proto>_if_sva.svh`: one `` `SVA_ASSERT `` per cycle-level protocol rule, each with a
      `$sampled()` value message and a companion `` `SVA_COVER `` (antecedent `##0` consequent). Cite the protocol
      spec section in the comment above (`// SPEC: AMBA APB §3.1`).
   6. Coverage: every rule and every knob from step 1 gets a coverpoint, plus crosses that matter
      (direction × response, burst type × length, wait × back-to-back).
   7. Atomic sequences: single read/write (+ burst forms), random N, back-to-back stress, and
      slave responders (memory, random latency, error injection).

4. **Verification gate: loopback must pass with zero UVM_ERROR and zero UVM_WARNING.**
   ```bash
   cd dv/vip/<proto>_vip/tb
   # Xcelium
   xrun -uvm -sv -f ftel_<proto>_loopback.f +UVM_TESTNAME=<proto>_loopback_test -svseed random +NUM_TXN=500 -l loopback.log
   # VCS
   vcs -sverilog -ntb_opts uvm-1.2 -timescale=1ns/1ps -f ftel_<proto>_loopback.f -l comp.log && \
     ./simv +UVM_TESTNAME=<proto>_loopback_test +ntb_random_seed_automatic +NUM_TXN=500 -l loopback.log
   # Questa
   vlog -sv -f ftel_<proto>_loopback.f -l comp.log && \
     vsim -c <proto>_loopback_top -sv_seed random +UVM_TESTNAME=<proto>_loopback_test +NUM_TXN=500 \
          -do "run -all; quit -f" -l loopback.log

   python <this-skill>/scripts/check_uvm_log.py comp.log --compile-only
   python <this-skill>/scripts/check_uvm_log.py loopback.log --max-uvm-warnings 0 \
       --require "LOOPBACK PASSED" --min-count "LOOPBACK PASSED: (\d+)=500"
   ```
   The filelist defines `ASSERT_ON`, so the interface assertions are active, and any `SVA_FAIL` fails the gate.
   Run **four variants**, each with a fresh seed: default, `+B2B` (zero idle cycles), `+ERR_PCT=20` (error
   responses) and `+RESET_MID` (two resets during traffic; use a lower `--min-count`, since aborted transfers
   are reported separately). All must pass with zero warnings. Fix each warning at its source, never with report
   catchers or verbosity.

   What a pass proves: the loopback scoreboard compares the bus observation with *master intent* (request side)
   and *slave intent* (response data, error, wait cycles), in order, and fails on leftovers (intents aborted by
   reset are dropped). A passive observer agent on the same bus must build no driver/sequencer and see the same
   transfer count and the same protocol coverage as the active monitor. Together, these prove that the drivers, monitor, interface and passive mode agree. Check
   that every `c_*` cover in `ftel_<proto>_if_sva.svh` printed `SVA_COVER_HIT` in at least one variant.

   When the protocol has variants the template doesn't exercise (bursts, IDs, narrow transfers,
   clock stretching), extend `<proto>_loopback_test` so each variant is randomized. Loopback
   coverage from `<proto>_cov` should reach every bin that a master↔slave pair can reach.

## Common mistakes to avoid

* Sampling or driving outside the clocking block causes races that show up only on other simulators.
* A monitor that reads `req` from the driver hides driver bugs, and loopback then proves nothing.
* `randomize()` without checking the return value. Always `if (!x.randomize()) `uvm_fatal(...)`.
* Starting the reactive slave sequence with an objection: it runs forever, so `fork … join_none`.
* Putting the responder memory in the driver: responders are sequences.

   **File rules (FILE-01/02), part of the gate:** every `.sv` / `.svh` / `.f` file you created is named `ftel_…`
   (file names only; class, module and sequence names don't change) and every `.sv` / `.svh` is wrapped in its own
   guard, `` `ifndef FTEL_<FILE_NAME>_<EXT> `` … `` `endif ``, as the first and last code lines:
   ```bash
   python <skills>/dv-script-writer/scripts/check_sv_files.py dv/vip/<proto>_vip
   ```

## Handing off

Report: files, supported features vs the spec (and what is not supported yet), the loopback
results for each variant (seed + transfer count), and coverage of `<proto>_cov` in loopback.
Consumer: `dv-uvm-env` (instantiates agents, writes the reg adapter).

## Files

* `scripts/new_vip.py`: scaffold a VIP from `assets/template/`.
* `scripts/check_uvm_log.py`: log gate (UVM summary, tool errors, required/forbidden patterns).
* `assets/template/`: generic valid/ready VIP (with interface assertions) + loopback bench
  (`PROTO` / `{{proto}}` placeholders).
* `references/protocol_notes.md`: protocol rules and coverage checklists.
