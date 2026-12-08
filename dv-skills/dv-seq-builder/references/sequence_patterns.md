# Sequence patterns

## Contents
1. Constraint design that doesn't fail
2. Configuration objects
3. Virtual sequence skeletons (serial, parallel streams, reactive)
4. Bounded waiting, reading the DUT, quick checks
5. Reset in flight
6. Directed tests as constrained random
7. Hooks for coverage closure
8. Anti-patterns
9. Helper reference
10. Race / priority scenarios

---

## 1. Constraint design that doesn't fail
* **Hard constraints = legality only** (spec rules). Everything else is `soft` so tests and
  closure can override without contradictions.
* Before adding a `with {}`, check it against the hard constraints of the object. A contradiction is a
  RANDOMIZE_FAIL on *every* seed, while a narrow constraint fails only on some, which is worse.
* Use `solve a before b` when a small-domain variable controls a large one (e.g. `mode` before
  `len`), otherwise the rare mode is almost never picked.
* Prefer `inside` / `dist` over `$urandom_range` in procedural code. Procedural randomness
  isn't controlled by constraints, isn't recorded, and can't be targeted.
* Never randomize an object whose constraints reference values that are uninitialized at that moment
  (e.g. `regmodel` fields before reset). Get them first and pass them with `local::`.
* `rand` arrays: always constrain `size()` first (`arr.size() inside {[1:16]};`).
* Watch for implicit 32-bit math overflow: `a + b < 100` with large unsigned `a` wraps. Cast or
  bound each term.

## 2. Configuration objects
```systemverilog
class uart_cfg_item extends uvm_object;
  rand parity_e parity;  rand bit [15:0] baud_div;  rand bit loopback;
  constraint c_legal { baud_div != 0; }                         // REQ-CTRL-004
  constraint c_mode  { soft loopback == 0; }
  constraint c_dist_div { baud_div dist {1:=5, [2:15]:=40, [16:16'hFFFE]:=45, 16'hFFFF:=10}; }
endclass
```
Program with RAL through the helpers: `field_set(regmodel.CTRL.PARITY, c.parity); … update_regs();`
(`field_set` on the mirror, then `update_regs()` writes only changed registers).
Read back with `reg_mirror_check(regmodel.STATUS)` only for registers the scoreboard does not track.

## 3. Virtual sequence skeletons
Serial (configure → traffic → check). The body is the testplan's Test Flow, one numbered step each:
```systemverilog
// VPlan: VP-0012  REQ-TX-003
task body();
  // 1) Enable the transmitter with a random legal configuration
  configure(null);
  // 2) Send a burst of frames (the scoreboard checks every frame)
  send_frames(txn_per_cfg);
  // 3) TX_DONE is set once the FIFO drains
  poll_field(regmodel.STATUS.TX_DONE, 1, max_wait_cycles);
endtask
```
Each step is one or a few helper calls (tasks/functions, never macros) or one named task (`configure`, `send_frames`) that hides the
`create`/`start` plumbing. Someone reading only `body()` should be able to tick off the Test Flow column.

Parallel independent streams:
```systemverilog
rand int unsigned reconfig_delay;  constraint c_dist_delay { soft reconfig_delay inside {[100:2000]}; }
…
// 2) Run TX and RX streams while reconfiguring once mid-traffic
fork
  tx_seq.start(p_sequencer.tx_sqr, this);
  rx_seq.start(p_sequencer.rx_sqr, this);
  begin wait_cycles(reconfig_delay); configure(null); end
join
```
Background traffic that must stop when the scenario ends: `fork … join_none`, then
`disable fork` or a stop flag *after* the foreground work, and drain (`wait_cycles(N)`) so in-flight
transfers finish before the scoreboard's check_phase.

Reactive responders (slave side) are started by the root sequence with `fork … join_none`, without
objections.

## 4. Bounded waiting, reading the DUT, quick checks
**Waiting.** Every wait has an upper bound derived from the spec (latency × margin) and fails as
`SEQ_TIMEOUT`. The helpers already do this, so a sequence never writes its own `fork … join_any` guard:
```systemverilog
// 2) Wait for the block to return to IDLE (probe state, read-only)
wait_for_signal(UART_SIG_STATE, UART_IDLE, max_wait_cycles);
// 3) Wait for TX_DONE through RAL (polls every 10 cycles)
poll_field(regmodel.STATUS.TX_DONE, 1, max_wait_cycles);
```
The global timeout (`+TEST_TIMEOUT_NS`) is the last line of defence, not the mechanism.

**Reading the DUT (SEQ-08).** Only drivers drive interface signals. A sequence sees DUT signals only through
`wait_for_signal` / `expect_signal` / `sample_signal`, which read the probe's monitor clocking block through the
read-only modport `<ip>_probe_if.mon_mp`. Use it to *synchronise* stimulus (start the next step when the FSM
is idle, the FIFO is half full) or to state a quick expectation. A signal the probe doesn't carry yet is a
hand-off to dv-uvm-env (probe signal + `<ip>_sig_e` literal + `sample_signal` case), never a
hierarchical path.

**Quick checks.** `reg_read_check` / `expect_signal` / `expect_eq` report `uvm_error("SEQ_CHECK", "VP-0012: expected … got …")`. They **supplement** the check the
testplan names in `[Ref] Check=` (scoreboard, SVA or RAL); they never replace it. Before writing one, ask: can
this be a scoreboard prediction or an assertion? If yes, it goes there (hand-off to dv-uvm-env or
dv-sva-checker), because a sequence check only runs in the sequence that wrote it, while a scoreboard or
assertion checks every test.
Good: "after the soft reset step, STATUS.BUSY reads 0" (`VP-0040` lists Check=RAL + this step).
Bad: comparing every received byte against the sent byte in the sequence (scoreboard's job).

## 5. Reset in flight
If the testplan has reset-during-activity rows: the sequence asserts reset through a hand-off-provided
`env.cfg` reset knob or a reset agent (never by forcing signals), kills its own sub-sequences
(`disable fork` + `sqr.stop_sequences()`), waits for reset release, calls `regmodel.reset()`,
then re-configures. The scoreboard must flush on reset. If it doesn't, hand off to `dv-uvm-env`.

## 6. Directed scenarios as constrained random
```systemverilog
// VPlan: VP-0031  REQ-CTRL-004
class uart_max_baud_seq extends uart_traffic_seq;        // run: +SEQ=uart_max_baud_seq
  `uvm_object_utils(uart_max_baud_seq)
  constraint c_dir { num_cfgs == 1; txn_per_cfg == 200; }
  function new(string name = "uart_max_baud_seq"); super.new(name); endfunction
  task pre_body();
    cfg_override = uart_cfg_item::type_id::create("cfg_override");
    check_randomize(cfg_override.randomize() with { baud_div == 1; parity == EVEN; }, "cfg_override");
  endtask
endclass
```
Same code path as the random scenario, so a fix in the parent sequence fixes both. No test class: the base test
randomizes and starts it by name.

## 7. Hooks for coverage closure
* Expose knobs as `rand` fields with soft defaults on the sequence and the cfg item.
* Keep weights in `dist` constraints with named constraint blocks (`c_dist_*`) so closure can
  `constraint_mode(0)` one block and add its own in an extension class.
* Provide a `cfg_override` handle so a test can inject an exact configuration.

## 8. Anti-patterns
* `void'(obj.randomize());`: hides solver failures. Use `check_randomize(obj.randomize() with {…}, "obj");`.
* Project macros as sequence steps (`` `WDT_TEST_REG_WR(WD_CNT_LD, INIT_LD); `WDT_TEST_WAIT_CYC(10); ``): call the
  tasks instead (`reg_write(regmodel.WD_CNT_LD, INIT_LD); wait_cycles(10);`). Macros hide argument types,
  give poor compile errors and can't be stepped in a debugger; the IP/SoC switch lives inside the helpers.
* Raw `bus_write(addr, data)` to registers: bypasses RAL prediction, so the mirror goes stale.
* Sequences reading DUT internals by hierarchical path, or touching any `vif`: use the base-sequence
  helpers (`wait_for_signal`, `expect_signal`), which read the probe's read-only modport.
* Driving an interface signal from a sequence, in any way: only drivers drive.
* Direct `regmodel.X.write(status, …)` / `.read` / `.mirror` / `.update` in a sequence body: call the helper
  tasks (`reg_write(regmodel.X, d)`) so status is checked and the SoC route (map, path) is applied.
* `#delay`, `@(posedge …)` or bare `wait (…)` in sequences: use `wait_cycles`, `wait_for_signal`, `poll_field`.
* A hand-written `` `uvm_error("SEQ_CHECK", …) `` or `if (got != exp) `uvm_error`: use `expect_eq` /
  `reg_read_check` so every check carries its VPlan_ID in the same format.
* A sequence check that duplicates or replaces the scoreboard/SVA/RAL check in the testplan.
* A `body()` of 60 lines with no step comments: split into named local tasks and number the steps.
* Nested loops that combine settings:
  ```systemverilog
  foreach (modes[m]) foreach (parities[p]) begin configure(modes[m], parities[p]); start_stop(); end   // no
  ```
  Make `mode` and `parity` `rand` knobs (seeds and coverage give the combinations), or write the few required
  combinations as numbered steps. A single scan over one value is fine:
  ```systemverilog
  // 3) Count the threshold down from max to 1; each step must raise the IRQ at the new level
  for (int t = MAX_THR; t >= 1; t--) begin field_write(regmodel.CTRL.THR, t); send_until_irq(t); end
  ```
* Objections raised or dropped in any sequence, or `starting_phase` use: the base test owns the only objection.
* A new `uvm_test` class per scenario: scenarios are sequences selected with `+SEQ=`.
* Copying VIP sequences into the library: extend or compose them instead.

## 9. Helper reference
Sequences call these directly; there is no macro layer at the call site.
* **Generic helpers** live in `<ip>_env_base_seq` (owner dv-uvm-env; `extern` prototypes in the class,
  definitions below it).
* **IP-level common tasks** (`set_unlock`, `set_enable`, `wait_idle`, …) live in `<ip>_seq_base` (owner
  dv-seq-builder), built only from the generic helpers, same `extern` style.
* **IP → SoC:** the helpers' bodies read their cfg, register block, address map, access path and clock from the
  `<IP>_SEQ_*` port macros in `ftel_<ip>_port_macros.svh` (env-owned, used only inside the base sequence). An SoC
  bench predefines those macros; no sequence changes.

| Helper | Use |
|---|---|
| `reg_write(regmodel.REG, data)` | write a whole register |
| `reg_read(regmodel.REG, v)` | read a register into a variable |
| `field_write(regmodel.REG.FLD, data)` | write one field (read-modify-write per the map) |
| `field_read(regmodel.REG.FLD, v)` | read one field |
| `field_set(regmodel.REG.FLD, data)` + `update_regs()` | stage a configuration, then write only changed registers |
| `poll_field(regmodel.REG.FLD, val, max_wait_cycles)` | bounded RAL poll (`SEQ_TIMEOUT`) |
| `wait_cycles(n)` | n probe clock cycles |
| `wait_for_signal(<IP>_SIG_<NAME>, val, max_wait_cycles)` | bounded wait on a probe signal (`SEQ_TIMEOUT`) |
| `reg_mirror_check(regmodel.REG)` | RAL mirror compare (UVM `RegModel` error on mismatch) |
| `reg_read_check(regmodel.REG.FLD, exp, "VP-…")` | `SEQ_CHECK` on a field value |
| `expect_signal(<IP>_SIG_<NAME>, exp, "VP-…")` | `SEQ_CHECK` on a probe signal |
| `void'(expect_eq("what", act, exp, "VP-…"))` | `SEQ_CHECK` on any computed value |
| `spec_gap("REQ-RACE-NNN", observed)` | `uvm_warning("SPEC_GAP")`: outcome of a race the spec leaves undefined |
| `check_randomize(obj.randomize() with {…}, "obj")` | randomize-or-`uvm_fatal("RAND")` |

Every RAL helper checks the bus status (`SEQ_CSR` error) and uses `reg_map` / `reg_path`.

## 10. Race / priority scenarios
One sequence per `Corner=RACE_PRIORITY` item (SEQ-09). Aim the two operations at the same cycle and sweep the
offset so the exact collision, and both orders around it, happen:
```systemverilog
// VPlan: VP-0005  REQ-RACE-001
// HW sets STATUS.TX_DONE (frame complete) vs SW W1C clear in the same cycle. Spec: HW set wins (p.42 §5.3).
class uart_tx_done_race_seq extends uart_traffic_seq;
  `uvm_object_utils(uart_tx_done_race_seq)
  rand int race_offset;                                 // cycles between the HW set and the clear reaching the DUT
  constraint c_dist_race { soft race_offset inside {[-2:2]}; }
  localparam int APB_WR_LATENCY = 2;                    // cycles from start of a RAL write to the register update
  localparam int LAST_BIT_TO_DONE = 3;                  // spec: TX_DONE sets 3 cycles after the last bit (p.42)

  task body();
    // 1) Configure and send one frame
    configure(null);
    send_frames(1);
    // 2) Wait for the last bit, then time the W1C clear so it lands race_offset cycles from the HW set
    wait_for_signal(UART_SIG_TX_LAST_BIT, 1, max_wait_cycles);
    wait_cycles(LAST_BIT_TO_DONE + race_offset - APB_WR_LATENCY);
    field_write(regmodel.STATUS.TX_DONE, 1);
    // 3) The spec's winner: HW set wins, so TX_DONE reads 1 when they collided (SVA a_VP_0005_race_* checks it)
    if (race_offset == 0) reg_read_check(regmodel.STATUS.TX_DONE, 1, "VP-0005");
  endtask
endclass
```
* The offset arithmetic must keep the wait ≥ 0: choose a precursor event far enough ahead.
* The SVA collision cover `c_VP_0005_race_*` is the proof the same cycle was hit; check it in the cover report
  (dv-sva-checker) after the seed run. Unhit means the offset arithmetic is wrong.
* **Unspecified winner** (`REQ-RACE-NNN | … | UNSPECIFIED`): same stimulus, no expectation. Report what happened:
```systemverilog
    // 3) SPEC GAP: the spec doesn't define which wins; report the observed outcome
    field_read(regmodel.STATUS.ERR, err_v);
    spec_gap("REQ-RACE-003", $sformatf("race_offset=%0d STATUS.ERR=%0d", race_offset, err_v));
```
  Then list the gap in the hand-off to the user. Never turn the observed value into an expectation.

