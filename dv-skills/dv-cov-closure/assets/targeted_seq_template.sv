// VPlan: VP-XXXX   (holes from dv/cov/holes_<date>.md: <group.item.bin>, …)
// Targeted closure sequence (owner: dv-cov-closure; lives in dv/cov/seq/{{ip}}_cov_seq_pkg.sv and follows the
// dv-seq-builder rules: root sequence run by the single base test, soft knobs, RAND macro, no objections, no test class).
// Run:  +UVM_TESTNAME={{ip}}_base_test +SEQ={{ip}}_cov_{{tag}}_seq
// It reuses the existing scenario and only steers its knobs. New sequence logic is a hand-off to dv-seq-builder.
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
    `{{IP}}_RAND(cfg_override, { parity == 2; baud_div inside {1, 16'hFFFF}; })
  endtask
endclass
