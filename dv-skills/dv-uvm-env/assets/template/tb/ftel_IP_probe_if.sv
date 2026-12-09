// {{ip}}_probe_if : passive view of internal white-box {{dut}} signals not carried on any port interface,
// filled by the bound harness. If all observed signals are already DUT ports on a sideband/port interface,
// do NOT create a second interface — add `modport mon_mp` alongside `drv_mp` on that single interface (ENV-01/07).
// Users: env coverage (white-box state bins) and the base-sequence helpers (wait_for_signal,
// expect_signal, wait_cycles). Never the scoreboard (ENV-05). Every class holds it only as
// `virtual {{ip}}_probe_if.mon_mp`, which exposes the sampled monitor clocking block and nothing that can
// be driven, so no sequence or component can disturb the DUT through it (ENV-07, SEQ-08).
// TODO({{IP}}): replace the example signals with what coverage and sequence synchronisation need, and keep
// {{ip}}_sig_e / sample_signal() in ftel_{{ip}}_env_base_seq.svh in step.
`ifndef FTEL_{{IP}}_PROBE_IF_SV
`define FTEL_{{IP}}_PROBE_IF_SV

`timescale 1ns/1ps
interface {{ip}}_probe_if (input logic clk, input logic rst_n);
  wire [7:0]  state;          // driven only by the harness `assign`
  wire [15:0] fifo_level;

  clocking mon_cb @(posedge clk);
    default input #1step;
    input state, fifo_level, rst_n;
  endclocking

  // The only view handed to UVM: read-only, sampled.
  modport mon_mp (clocking mon_cb, input clk, input rst_n);
endinterface

`endif // FTEL_{{IP}}_PROBE_IF_SV
