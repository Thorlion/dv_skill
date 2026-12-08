// ftel_{{proto}}_pkg.sv : protocol-pure UVM VIP for {{PROTO}}.
// Contains NO knowledge of any DUT, register model or scoreboard (those belong to dv-uvm-env).
`ifndef FTEL_{{PROTO}}_PKG_SV
`define FTEL_{{PROTO}}_PKG_SV

`include "ftel_{{proto}}_if.sv"

package {{proto}}_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  localparam int ADDR_W = `{{PROTO}}_ADDR_W;
  localparam int DATA_W = `{{PROTO}}_DATA_W;
  localparam bit [ADDR_W-1:0] ADDR_MAX = '1;

  typedef enum bit { {{PROTO}}_MASTER = 1'b0, {{PROTO}}_SLAVE = 1'b1 } {{proto}}_role_e;

  `include "ftel_{{proto}}_cfg.svh"
  `include "ftel_{{proto}}_item.svh"
  `include "ftel_{{proto}}_sequencer.svh"
  `include "ftel_{{proto}}_master_driver.svh"
  `include "ftel_{{proto}}_slave_driver.svh"
  `include "ftel_{{proto}}_monitor.svh"
  `include "ftel_{{proto}}_cov.svh"
  `include "ftel_{{proto}}_agent.svh"
  `include "ftel_{{proto}}_seq_lib.svh"
endpackage

`endif // FTEL_{{PROTO}}_PKG_SV
