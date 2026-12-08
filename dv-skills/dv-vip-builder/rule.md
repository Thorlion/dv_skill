# dv-vip-builder rules (Reusable Protocol VIP)

These rules are mandatory on every run. A VIP that breaks one isn't finished, even if the loopback
passes. Where SKILL.md or a template disagrees with a rule, follow the rule and report the mismatch.

| ID | Rule | Checked by |
|----|------|------------|
| VIP-01 | Zero DUT Coupling | review: imports, literals |
| VIP-02 | Active/Passive Support | loopback in both modes + review |
| VIP-03 | Clocking-Block Discipline | review: no `#` in drivers/monitors |
| VIP-04 | Protocol-Only Scope | review of SVA + coverage |
| VIP-05 | Mid-Sim Reset Safety | loopback with reset asserted mid-traffic |
| VIP-06 | Loopback Sign-Off | `check_uvm_log.py` (gate) |

---

## VIP-01: Zero DUT Coupling
**Rule.** Never import DUT packages or register maps, and never hardcode bus widths in VIP code. Bus widths are
compile-time `parameter`s of the VIP. Run-time knobs (timing, wait states, timeouts, roles) live in `*_cfg`.

**Why.** A VIP that knows one DUT has to be forked for the next one, and the forks drift apart. Signal widths
must be compile-time constants, because SystemVerilog port and vector widths can't come from a run-time cfg object.

**Comply.**
- No `import <ip>_*`, no RAL classes or adapters, no DUT addresses/data patterns in any VIP file.
- Widths are package parameters (`ADDR_W`, `DATA_W`, ID/strobe widths) set from overridable defines
  (`` `<PROTO>_ADDR_W `` …). Interfaces, items, drivers and monitors use only those names, never numeric literals
  like `[31:0]` or `32'h…`.
- Everything that may change per test or per instance without recompiling is a `*_cfg` field.

## VIP-02: Active/Passive Support
**Rule.** Every `uvm_agent` must inspect `cfg.is_active`. In `UVM_PASSIVE` mode, skip creating the driver and
sequencer while keeping the monitor, protocol SVA, and protocol coverage active for SoC reuse.

**Why.** At SoC level, the same interface is usually driven by real RTL, and the VIP must observe and check it.

**Comply.**
- `build_phase`: monitor, coverage and protocol checks are always built. Driver and sequencer only if
  `cfg.is_active == UVM_ACTIVE`.
- Protocol coverage has no on/off knob in `*_cfg`, and the env's `has_coverage` flag doesn't reach it: it is
  always on, at IP and SoC level.
- Protocol SVA is part of the interface (`<proto>_if_sva.svh`), not the agent, so it runs in both modes.
- Loopback proves both modes: a third, passive agent on the same bus must see the same transfer count
  and coverage as the active monitors.

## VIP-03: Clocking-Block Discipline
**Rule.** Forbid `#delay` timing in drivers and monitors. Drive and sample strictly through clocking blocks on
virtual interfaces.

**Why.** `#` delays and direct signal access create races that pass on one simulator and fail on another.

**Comply.**
- Every drive is `vif.<cb>.sig <= value`. Every sample reads `vif.<cb>.sig`. Every wait is
  `@(vif.<cb>)` or `@(vif.<cb> iff …)`.
- Asynchronous signals (reset) may be read directly from `vif`, and only for reset detection.
- No `#` anywhere in driver/monitor/sequencer/agent code. Timing knobs are counted in clock cycles.

## VIP-04: Protocol-Only Scope
**Rule.** Keep interface assertions and coverage strictly protocol-level (handshake stability, legal encodings,
X-checks when valid). Never add DUT-specific datapath logic.

**Why.** Protocol checks are reusable on every instance of the bus. DUT behaviour belongs to dv-uvm-env
(scoreboard) and dv-sva-checker (IP assertions).

**Comply.**
- Bus assertions are owned by this skill and live in the VIP's interface (`<proto>_if_sva.svh`, included in
  `<proto>_if`). dv-sva-checker may modify that file. This skill never modifies IP assertions in `dv/sva/`.
- Allowed: valid/ready stability, payload stable until handshake, legal opcode/burst/size encodings, ordering
  rules, X/Z on control or payload while valid, response timing bounds from the protocol spec.
- Not allowed: expected data values, address maps, register semantics, latency bounds specific to one DUT.
- Coverage: protocol features only (directions, burst types/lengths, responses, wait states, back-to-back).
- Assertion labels are protocol labels (`a_<rule>` / `c_<rule>`) with a `// SPEC: <protocol doc> §x.y` comment and a
  `$sampled()` value message; the VPlan_ID/Spec_Ref prefix of SVA-05 applies to IP assertions only.

## VIP-05: Mid-Sim Reset Safety
**Rule.** Drivers and monitors must abort in-flight transactions cleanly on reset assertion without
leaking processes or hanging `get_next_item()`.

**Why.** Reset-during-traffic tests are common, and a VIP that hangs or leaves an orphaned thread corrupts
every test after the reset.

**Comply.**
- Drivers run the drive loop in a process that a reset watcher kills on reset assertion. Then they drive idle
  values, complete or drop the current item (`item_done()` exactly once, with a status flag set), and
  restart after reset deasserts.
- Monitors discard partially observed transactions on reset, without publishing them.
- Reactive slave sequencers flush their request FIFOs on reset.
- No `fork … join_none` without a handle or `disable fork` path. After reset, the process count returns to its pre-traffic level.
- Loopback includes a test that asserts reset mid-traffic at least twice and still passes.

## VIP-06: Loopback Sign-Off
**Rule.** A VIP isn't complete until a standalone master-to-slave loopback simulation compiles clean and
passes with **zero UVM_ERROR and zero UVM_WARNING**.

**Why.** Loopback is the only proof that the driver, monitor and interface agree before a DUT adds
its own bugs to the picture.

**Comply.**
- Compile: zero errors (`check_uvm_log.py comp.log --compile-only`).
- Each loopback variant (default, `+B2B`, `+ERR_PCT`, `+RESET_MID`; the passive observer runs in all of them):
  `check_uvm_log.py loopback.log --require "LOOPBACK PASSED" --max-uvm-warnings 0`. The filelist defines
  `ASSERT_ON`, so interface assertions run, and any `SVA_FAIL` fails the gate.
- Warnings aren't suppressed with report catchers or verbosity tricks. Each one is fixed at its source.
