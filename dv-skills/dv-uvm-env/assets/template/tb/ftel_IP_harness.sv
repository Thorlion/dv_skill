// {{ip}}_harness : bound INTO {{dut}} (see ftel_{{ip}}_harness_bind.sv). It owns every TB interface of the DUT,
// connects them to the DUT's signals by name, and registers all virtual interfaces in uvm_config_db (ENV-01),
// so no UVM class ever uses a hierarchical path and the env drops into an SoC unchanged.
// DUT inputs on a bus driven by the VIP are driven from here: tb_top leaves those DUT ports unconnected so
// this harness is their only driver (expect and review one port-coercion note per such port at elaboration).
// TODO({{IP}}): rename the ports to the real port/internal signal names of {{dut}}.
`ifndef FTEL_{{IP}}_HARNESS_SV
`define FTEL_{{IP}}_HARNESS_SV

`timescale 1ns/1ps
module {{ip}}_harness import {{bus}}_pkg::*; (
  input  logic              clk,          // {{dut}} clock
  input  logic              rst_n,        // {{dut}} reset
  // ---- CSR bus: DUT inputs (driven by the VIP master through this harness)
  output logic              valid,
  output logic              write,
  output logic [ADDR_W-1:0] addr,
  output logic [DATA_W-1:0] wdata,
  // ---- CSR bus: DUT outputs
  input  logic              ready,
  input  logic [DATA_W-1:0] rdata,
  input  logic              err,
  // ---- probe (ports or internals): env coverage + read-only sequence sync/expectations
  input  logic [7:0]        state_q,
  input  logic [15:0]       fifo_cnt_q
);
  import uvm_pkg::*;

  {{bus}}_if      csr_if   (.clk(clk), .rst_n(rst_n));
  {{ip}}_probe_if probe_if (.clk(clk), .rst_n(rst_n));

  assign valid = csr_if.valid;
  assign write = csr_if.write;
  assign addr  = csr_if.addr;
  assign wdata = csr_if.wdata;
  assign csr_if.ready = ready;
  assign csr_if.rdata = rdata;
  assign csr_if.err   = err;
  assign probe_if.state      = state_q;
  assign probe_if.fifo_level = fifo_cnt_q;

  // The probe is registered only through its read-only modport (mon_mp): UVM never gets a drivable handle.
  initial begin
    // IP bench: plain keys for the base test. SoC: the same vifs under this instance's path, so several
    // instances of {{dut}} stay distinct ("<path>.csr_vif").
    uvm_config_db #(virtual {{bus}}_if)::set(null, "uvm_test_top", "csr_vif", csr_if);
    uvm_config_db #(virtual {{ip}}_probe_if.mon_mp)::set(null, "uvm_test_top", "probe_vif", probe_if);
    uvm_config_db #(virtual {{bus}}_if)::set(null, "*", $sformatf("%m.csr_vif"), csr_if);
    uvm_config_db #(virtual {{ip}}_probe_if.mon_mp)::set(null, "*", $sformatf("%m.probe_vif"), probe_if);
  end
endmodule

`endif // FTEL_{{IP}}_HARNESS_SV
