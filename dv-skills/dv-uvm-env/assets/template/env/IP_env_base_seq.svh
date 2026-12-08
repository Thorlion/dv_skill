// {{ip}}_env_base_seq : thin base for every virtual sequence (env-owned). dv-seq-builder extends it.
// Root sequences are started by {{ip}}_base_test (+SEQ=<name>), which owns the objection. Sequences never
// raise or drop objections themselves.
class {{ip}}_env_base_seq extends uvm_sequence;
  `uvm_object_utils({{ip}}_env_base_seq)
  `uvm_declare_p_sequencer({{ip}}_vsequencer)

  {{ip}}_reg_block regmodel;
  uvm_status_e     status;

  function new(string name = "{{ip}}_env_base_seq");
    super.new(name);
  endfunction

  virtual task pre_start();
    regmodel = p_sequencer.regmodel;
  endtask

  // Checked register helpers: fail loudly on bus errors.
  task csr_wr(uvm_reg r, uvm_reg_data_t v);
    r.write(status, v, .parent(this));
    if (status != UVM_IS_OK) `uvm_error("CSR", $sformatf("write %s=0x%0h status=%s", r.get_name(), v, status.name()))
  endtask

  task csr_rd_check(uvm_reg r);
    r.mirror(status, UVM_CHECK, .parent(this));
    if (status != UVM_IS_OK) `uvm_error("CSR", $sformatf("read %s status=%s", r.get_name(), status.name()))
  endtask
endclass
