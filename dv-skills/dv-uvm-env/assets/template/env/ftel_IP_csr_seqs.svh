// Register bring-up sequences (owner: dv-uvm-env). Run with one base test:
//   +UVM_TESTNAME={{ip}}_base_test +SEQ={{ip}}_hw_reset_seq   (also _bit_bash_seq, _aliasing_seq)
// They wrap the UVM register test sequences, which use the model's default map and frontdoor; that is the
// one place sequences do not go through the base-sequence helpers (check_seq_style.py exempts this file).
// VPlan: TODO({{IP}}) reset-value item (testplan skeleton: {{ip}}_hw_reset_seq)
`ifndef FTEL_{{IP}}_CSR_SEQS_SVH
`define FTEL_{{IP}}_CSR_SEQS_SVH

class {{ip}}_hw_reset_seq extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_hw_reset_seq)
  function new(string name = "{{ip}}_hw_reset_seq"); super.new(name); endfunction
  task body();
    uvm_reg_hw_reset_seq seq = uvm_reg_hw_reset_seq::type_id::create("hw_reset_seq");
    seq.model = regmodel;
    `uvm_info("HW_RESET", "starting uvm_reg_hw_reset_seq", UVM_LOW)
    seq.start(null, this);
    `uvm_info("HW_RESET", "uvm_reg_hw_reset_seq done", UVM_LOW)
  endtask
endclass

// VPlan: TODO({{IP}}) register access item
class {{ip}}_bit_bash_seq extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_bit_bash_seq)
  function new(string name = "{{ip}}_bit_bash_seq"); super.new(name); endfunction
  task body();
    uvm_reg_bit_bash_seq seq = uvm_reg_bit_bash_seq::type_id::create("bit_bash_seq");
    seq.model = regmodel;
    seq.start(null, this);
  endtask
endclass

// VPlan: TODO({{IP}}) register aliasing item
class {{ip}}_aliasing_seq extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_aliasing_seq)
  function new(string name = "{{ip}}_aliasing_seq"); super.new(name); endfunction
  task body();
    uvm_reg_aliasing_seq seq = uvm_reg_aliasing_seq::type_id::create("aliasing_seq");
    seq.model = regmodel;
    seq.start(null, this);
  endtask
endclass

`endif // FTEL_{{IP}}_CSR_SEQS_SVH
