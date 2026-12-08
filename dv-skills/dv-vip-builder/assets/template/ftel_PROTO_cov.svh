// {{proto}}_cov : protocol-level functional coverage (DUT-independent).
`ifndef FTEL_{{PROTO}}_COV_SVH
`define FTEL_{{PROTO}}_COV_SVH

class {{proto}}_cov extends uvm_subscriber #({{proto}}_item);
  `uvm_component_utils({{proto}}_cov)

  {{proto}}_item tr;

  covergroup cg_{{proto}}_xfer;
    option.per_instance = 1;
    cp_dir  : coverpoint tr.write { bins rd = {0}; bins wr = {1}; }
    cp_err  : coverpoint tr.err   { bins ok = {0}; bins err = {1}; }
    cp_wait : coverpoint tr.wait_cycles { bins zero = {0}; bins short_w = {[1:3]}; bins long_w = {[4:$]}; }
    cp_addr : coverpoint tr.addr  { bins low = {0}; bins high = {ADDR_MAX}; bins mid = default; }
    x_dir_wait : cross cp_dir, cp_wait;
    x_dir_err  : cross cp_dir, cp_err;
  endgroup

  function new(string name, uvm_component parent);
    super.new(name, parent);
    cg_{{proto}}_xfer = new();
  endfunction

  function void write({{proto}}_item t);
    tr = t;
    cg_{{proto}}_xfer.sample();
  endfunction
endclass

`endif // FTEL_{{PROTO}}_COV_SVH
