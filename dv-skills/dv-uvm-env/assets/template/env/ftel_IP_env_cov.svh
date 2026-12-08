// {{ip}}_env_cov : env-level (DUT functional) coverage, built only when env_cfg.has_coverage = 1.
// VIP protocol coverage is separate and always on inside each VIP agent; has_coverage never touches it.
// Inputs: monitor analysis ports + the RAL mirror (configuration). Never the probe for checking, but the
// harness probe (cfg.probe_vif, read-only mon_mp: sample probe_vif.mon_cb.<sig>) may be sampled here for
// white-box state coverage (FSM states, FIFO levels).
// TODO({{IP}}): one covergroup per testplan Cov= key (cg_<feature>), sampled on the relevant transactions.
`ifndef FTEL_{{IP}}_ENV_COV_SVH
`define FTEL_{{IP}}_ENV_COV_SVH

class {{ip}}_env_cov extends uvm_subscriber #({{bus}}_item);
  `uvm_component_utils({{ip}}_env_cov)

  {{ip}}_reg_block regmodel;      // may be null when has_ral = 0
  {{bus}}_item     tr;

  covergroup cg_csr_access;        // example: which registers are accessed, and how
    option.per_instance = 1;
    cp_dir  : coverpoint tr.write { bins rd = {0}; bins wr = {1}; }
    cp_err  : coverpoint tr.err   { bins ok = {0}; bins err = {1}; }
  endgroup

  function new(string name, uvm_component parent);
    super.new(name, parent);
    cg_csr_access = new();
  endfunction

  function void write({{bus}}_item t);
    tr = t;
    cg_csr_access.sample();
  endfunction
endclass

`endif // FTEL_{{IP}}_ENV_COV_SVH
