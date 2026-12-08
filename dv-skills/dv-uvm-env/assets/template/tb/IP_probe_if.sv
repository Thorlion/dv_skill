// {{ip}}_probe_if : passive white-box view of {{dut}} internals, filled by the bound harness.
// TODO({{IP}}): replace with the internal signals scoreboards/coverage need (FSM state, FIFO level…).
`timescale 1ns/1ps
interface {{ip}}_probe_if (input logic clk, input logic rst_n);
  logic [7:0]  state;
  logic [15:0] fifo_level;
  clocking mon_cb @(posedge clk);
    default input #1step;
    input state, fifo_level;
  endclocking
endinterface
