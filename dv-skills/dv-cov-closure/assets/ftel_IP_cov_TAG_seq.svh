// VPlan: VP-XXXX   (holes from dv/cov/holes_<date>.md: <group.item.bin>, …)
// Targeted closure sequence (owner: dv-cov-closure; file dv/cov/seq/ftel_{{ip}}_cov_{{tag}}_seq.svh, included by
// ftel_{{ip}}_cov_seq_pkg.sv; follows the
// dv-seq-builder rules SEQ-01..09: root sequence run by the single base test, soft knobs, check_randomize, no
// objections, no test class, base-sequence tasks/functions called directly (no macros), no interface driving,
// numbered steps if it adds a body).
// Run:  +UVM_TESTNAME={{ip}}_base_test +SEQ={{ip}}_cov_{{tag}}_seq
// It reuses the existing scenario and only steers its knobs. New sequence logic is a hand-off to dv-seq-builder.
`ifndef FTEL_{{IP}}_COV_{{TAG}}_SEQ_SVH
`define FTEL_{{IP}}_COV_{{TAG}}_SEQ_SVH

class {{ip}}_cov_{{tag}}_seq extends {{ip}}_traffic_seq;
  `uvm_object_utils({{ip}}_cov_{{tag}}_seq)

  constraint c_cov_rounds { num_cfgs inside {[4:8]}; }      // more reconfiguration rounds than the default

  function new(string name = "{{ip}}_cov_{{tag}}_seq");
    super.new(name);
  endfunction

  task pre_body();
    // Steer the configuration toward the cross / edge bins. Legality constraints stay on; only the default
    // distribution block is switched off.
    cfg_override = {{ip}}_cfg_item::type_id::create("cfg_override");
    cfg_override.c_dist_cfg.constraint_mode(0);
    check_randomize(cfg_override.randomize() with { parity == 2; baud_div inside {1, 16'hFFFF}; }, "cfg_override");
  endtask
endclass

`endif // FTEL_{{IP}}_COV_{{TAG}}_SEQ_SVH
