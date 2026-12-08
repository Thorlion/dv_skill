// Register bring-up sequences (owner: dv-uvm-env). Run with one base test:
//   +UVM_TESTNAME={{ip}}_base_test +SEQ={{ip}}_hw_reset_seq   (also _bit_bash_seq, _aliasing_seq)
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

class {{ip}}_bit_bash_seq extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_bit_bash_seq)
  function new(string name = "{{ip}}_bit_bash_seq"); super.new(name); endfunction
  task body();
    uvm_reg_bit_bash_seq seq = uvm_reg_bit_bash_seq::type_id::create("bit_bash_seq");
    seq.model = regmodel;
    seq.start(null, this);
  endtask
endclass

class {{ip}}_aliasing_seq extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_aliasing_seq)
  function new(string name = "{{ip}}_aliasing_seq"); super.new(name); endfunction
  task body();
    uvm_reg_aliasing_seq seq = uvm_reg_aliasing_seq::type_id::create("aliasing_seq");
    seq.model = regmodel;
    seq.start(null, this);
  endtask
endclass
