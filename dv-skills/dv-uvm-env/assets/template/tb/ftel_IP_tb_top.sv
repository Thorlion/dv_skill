// {{ip}}_tb_top : clocks, reset, DUT, run_test. No interfaces and no config_db here: the bound
// {{ip}}_harness owns and registers them (ENV-01).
`ifndef FTEL_{{IP}}_TB_TOP_SV
`define FTEL_{{IP}}_TB_TOP_SV

`timescale 1ns/1ps
`include "uvm_macros.svh"
module {{ip}}_tb_top;
  import uvm_pkg::*;
  import {{ip}}_test_pkg::*;

  logic clk = 1'b0;
  logic rst_n = 1'b0;
  real  clk_period_ns = 10.0;
  initial begin
    void'($value$plusargs("CLK_PERIOD_NS=%f", clk_period_ns));
    forever #(clk_period_ns / 2.0) clk = ~clk;
  end
  initial begin
    repeat (10) @(posedge clk);
    rst_n <= 1'b1;
  end

  // TODO({{IP}}): connect clocks, resets and non-bus ports (straps, test pins). Bus ports handled by the
  // harness stay unconnected here so the harness is their only driver.
  {{dut}} u_dut (
    .clk   (clk),
    .rst_n (rst_n),
    .valid (),
    .write (),
    .addr  (),
    .wdata (),
    .ready (),
    .rdata (),
    .err   ()
  );

  initial run_test();   // +UVM_TESTNAME={{ip}}_base_test +SEQ=<seq>

  initial begin
    if ($test$plusargs("DUMP")) begin
      $dumpfile("{{ip}}_tb.vcd");
      $dumpvars(0, {{ip}}_tb_top);
    end
  end
endmodule

`endif // FTEL_{{IP}}_TB_TOP_SV
