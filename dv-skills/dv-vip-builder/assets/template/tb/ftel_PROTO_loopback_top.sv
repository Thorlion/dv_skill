`ifndef FTEL_{{PROTO}}_LOOPBACK_TOP_SV
`define FTEL_{{PROTO}}_LOOPBACK_TOP_SV

`timescale 1ns/1ps
`include "uvm_macros.svh"
module {{proto}}_loopback_top;
  import uvm_pkg::*;
  import {{proto}}_loopback_pkg::*;

  logic clk = 1'b0;
  logic rst_n = 1'b0;
  always #5 clk = ~clk;
  initial begin
    repeat (5) @(posedge clk);
    rst_n <= 1'b1;
    if ($test$plusargs("RESET_MID")) begin      // VIP-05: reset while traffic is in flight
      repeat (2) begin
        repeat ($urandom_range(200, 2000)) @(posedge clk);
        rst_n <= 1'b0;
        repeat ($urandom_range(2, 10)) @(posedge clk);
        rst_n <= 1'b1;
      end
    end
  end

  {{proto}}_if bus (.clk(clk), .rst_n(rst_n));

  initial begin
    uvm_config_db #(virtual {{proto}}_if)::set(null, "uvm_test_top.env", "vif", bus);
    run_test("{{proto}}_loopback_test");
  end

  initial begin   // hard watchdog so a hung handshake cannot stall regressions
    #10ms;
    `uvm_fatal("WATCHDOG", "loopback did not finish in 10 ms")
  end
endmodule

`endif // FTEL_{{PROTO}}_LOOPBACK_TOP_SV
