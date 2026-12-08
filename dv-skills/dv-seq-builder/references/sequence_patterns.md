# Sequence patterns

## Contents
1. Constraint design that doesn't fail
2. Configuration objects
3. Virtual sequence skeletons (serial, parallel streams, reactive)
4. Bounded waiting & timeouts
5. Reset in flight
6. Directed tests as constrained random
7. Hooks for coverage closure
8. Anti-patterns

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
Program with RAL: `regmodel.CTRL.PARITY.set(c.parity); … regmodel.update(status);`.
Read back status with `mirror(UVM_CHECK)` only for registers the scoreboard does not track.

## 3. Virtual sequence skeletons
Serial (configure → traffic → check):
```systemverilog
task body();
  cfg_seq.start(p_sequencer, this);
  traffic.start(p_sequencer.tx_sqr, this);
  poll_field(regmodel.STATUS.TX_DONE, 1);
endtask
```
Parallel independent streams:
```systemverilog
fork
  tx_seq.start(p_sequencer.tx_sqr, this);
  rx_seq.start(p_sequencer.rx_sqr, this);
  begin wait_clks($urandom_range(100, 2000)); reconfig_seq.start(p_sequencer, this); end
join
```
Background traffic that must stop when the scenario ends: `fork … join_none`, then
`disable fork` or a stop flag *after* the foreground work, and drain (`wait_clks(N)`) so in-flight
transfers finish before the scoreboard's check_phase.

Reactive responders (slave side) are started by the root sequence with `fork … join_none`, without
objections.

## 4. Bounded waiting & timeouts
* Every `wait`, `@`, or polling loop has an upper bound derived from the spec (latency × margin).
* Pattern:
```systemverilog
fork : guard
  begin wait (p_sequencer.cfg.probe_vif.state == IDLE); end
  begin wait_clks(max_wait_cycles); `uvm_fatal("SEQ_TIMEOUT", "DUT never returned to IDLE") end
join_any
disable guard;
```
* The global timeout (`+TEST_TIMEOUT_NS`) is the last line of defence, not the mechanism.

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
    `UART_RAND(cfg_override, { baud_div == 1; parity == EVEN; })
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
* `void'(obj.randomize());`: hides solver failures. Use the macro.
* Raw `bus_write(addr, data)` to registers: bypasses RAL prediction, so the mirror goes stale.
* Sequences reading DUT internals by hierarchical path: use `probe_vif` from the harness.
* `#delay` in sequences: use clock-based waits.
* Objections raised or dropped in any sequence, or `starting_phase` use: the base test owns the only objection.
* A new `uvm_test` class per scenario: scenarios are sequences selected with `+SEQ=`.
* Copying VIP sequences into the library: extend or compose them instead.
