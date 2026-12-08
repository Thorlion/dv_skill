// VPlan: VP-0001 (reset values) + env bring-up (ENV-06)   TODO({{IP}}): the smoke item's VPlan_ID
// {{ip}}_smoke_seq : proves the env end-to-end: every readable register mirrors its reset value,
// one RW register round-trips, and (TODO) one minimal data-path transfer reaches the scoreboard.
`ifndef FTEL_{{IP}}_SMOKE_SEQ_SVH
`define FTEL_{{IP}}_SMOKE_SEQ_SVH

class {{ip}}_smoke_seq extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_smoke_seq)

  function new(string name = "{{ip}}_smoke_seq");
    super.new(name);
  endfunction

  task body();
    uvm_reg rw_reg;

    // 1) Every readable register reads back its reset value (RAL mirror compare)
    check_reset_values(rw_reg);

    // 2) One RW register round-trips a random value
    if (rw_reg != null) round_trip(rw_reg);

    // 3) Wait a few cycles so the probe and monitors see an idle bus
    wait_cycles(10);

    // 4) TODO({{IP}}): enable the block and push one data-path transaction so the scoreboard matches
    //    at least one item, e.g.  field_write(regmodel.CTRL.EN, 1);  then start one L1 traffic sequence.
  endtask

  // Mirror-checks every readable register; returns the first RW register for step 2.
  task check_reset_values(output uvm_reg rw_reg);
    uvm_reg regs[$];
    rw_reg = null;
    regmodel.get_registers(regs);
    foreach (regs[i]) begin
      if (regs[i].get_rights() == "WO") continue;
      reg_mirror_check(regs[i]);
      if (rw_reg == null && regs[i].get_rights() == "RW") rw_reg = regs[i];
    end
  endtask

  task round_trip(uvm_reg rg);
    check_randomize(rg.randomize(), rg.get_name());
    reg_write(rg, rg.get());
    reg_mirror_check(rg);
  endtask
endclass

`endif // FTEL_{{IP}}_SMOKE_SEQ_SVH
