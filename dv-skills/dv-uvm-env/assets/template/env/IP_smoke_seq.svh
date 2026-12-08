// {{ip}}_smoke_seq : proves the env end-to-end: every readable register mirrors its reset value,
// one RW register round-trips, and (TODO) one minimal data-path transfer reaches the scoreboard.
class {{ip}}_smoke_seq extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_smoke_seq)

  function new(string name = "{{ip}}_smoke_seq");
    super.new(name);
  endfunction

  task body();
    uvm_reg regs[$];
    uvm_reg rw_reg;
    regmodel.get_registers(regs);
    foreach (regs[i]) begin
      if (regs[i].get_rights() == "WO") continue;
      csr_rd_check(regs[i]);
      if (rw_reg == null && regs[i].get_rights() == "RW") rw_reg = regs[i];
    end
    if (rw_reg != null) begin
      uvm_reg_data_t v;
      if (!rw_reg.randomize()) `uvm_error("RAND", "smoke: register randomize() failed")
      v = rw_reg.get();
      csr_wr(rw_reg, v);
      csr_rd_check(rw_reg);
    end
    // TODO({{IP}}): enable the block via RAL and push one data-path transaction so the scoreboard
    // matches at least one item.
  endtask
endclass
