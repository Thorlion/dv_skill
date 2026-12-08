// ftel_{{ip}}_seq_macros.svh : the call-site vocabulary of every {{IP}} sequence (owner: dv-uvm-env, ENV-07).
// Sequences write `{{IP}}_REG_WR(CTRL, 'h1) instead of regmodel.CTRL.write(status, 'h1, ...), so that
//   * a sequence body reads like the testplan's Test Flow, and
//   * porting IP -> SoC changes this file's targets, never the sequences.
// Every macro is `ifndef-guarded. An SoC bench that needs a different route predefines the macro in its own
// override file, compiled BEFORE {{ip}}_env_pkg (e.g. `define {{IP}}_RM  soc_rm.{{ip}}0 ), and the IP
// sequences compile unchanged. Runtime routing (address map, frontdoor/backdoor) is set with the base
// sequence's reg_map / reg_path members, not here.
// Macros expand to one call without a trailing ';', so a call site ends with ';' like any statement:
//   `{{IP}}_FLD_WR(CTRL, EN, 1);
//
// REG = register name in the RAL block, FLD = field name, SIG = probe signal name ({{IP}}_SIG_<SIG> in
// {{ip}}_sig_e), VP = VPlan_ID string from the testplan "No." column, e.g. "VP-0007".
`ifndef FTEL_{{IP}}_SEQ_MACROS_SVH
`define FTEL_{{IP}}_SEQ_MACROS_SVH

// ---- handle indirection (the SoC override point)
`ifndef {{IP}}_RM
  `define {{IP}}_RM regmodel
`endif

// ---- register access (RAL only, SEQ-03)
`ifndef {{IP}}_REG_WR
  `define {{IP}}_REG_WR(REG, DATA)            reg_write(`{{IP}}_RM.REG, DATA)
`endif
`ifndef {{IP}}_REG_RD
  `define {{IP}}_REG_RD(REG, DATA)            reg_read(`{{IP}}_RM.REG, DATA)
`endif
`ifndef {{IP}}_FLD_WR
  `define {{IP}}_FLD_WR(REG, FLD, DATA)       field_write(`{{IP}}_RM.REG.FLD, DATA)
`endif
`ifndef {{IP}}_FLD_RD
  `define {{IP}}_FLD_RD(REG, FLD, DATA)       field_read(`{{IP}}_RM.REG.FLD, DATA)
`endif
`ifndef {{IP}}_FLD_SET
  `define {{IP}}_FLD_SET(REG, FLD, DATA)      field_set(`{{IP}}_RM.REG.FLD, DATA)
`endif
`ifndef {{IP}}_UPDATE
  `define {{IP}}_UPDATE                       update_regs()
`endif
`ifndef {{IP}}_POLL
  `define {{IP}}_POLL(REG, FLD, VAL, MAX)     poll_field(`{{IP}}_RM.REG.FLD, VAL, MAX)
`endif

// ---- checks (supplement the scoreboard/SVA/RAL check named in the testplan; never replace it, SEQ-08)
`ifndef {{IP}}_REG_MIRROR_CHK
  `define {{IP}}_REG_MIRROR_CHK(REG)          reg_mirror_check(`{{IP}}_RM.REG)
`endif
`ifndef {{IP}}_REG_CHK
  `define {{IP}}_REG_CHK(REG, FLD, EXP, VP)   reg_read_check(`{{IP}}_RM.REG.FLD, EXP, VP)
`endif
`ifndef {{IP}}_EXPECT_SIG
  `define {{IP}}_EXPECT_SIG(SIG, EXP, VP)     expect_signal({{IP}}_SIG_``SIG, EXP, VP)
`endif
`ifndef {{IP}}_EXPECT_EQ
  `define {{IP}}_EXPECT_EQ(WHAT, ACT, EXP, VP) void'(expect_eq(WHAT, ACT, EXP, VP))
`endif

// ---- race with no spec-defined winner: report the observed outcome as a SPEC_GAP warning (SEQ-09)
`ifndef {{IP}}_SPEC_GAP
  `define {{IP}}_SPEC_GAP(REQ, OBSERVED)      spec_gap(REQ, OBSERVED)
`endif

// ---- time and synchronisation (read-only probe, never drives)
`ifndef {{IP}}_WAIT_CYC
  `define {{IP}}_WAIT_CYC(N)                  wait_cycles(N)
`endif
`ifndef {{IP}}_WAIT_SIG
  `define {{IP}}_WAIT_SIG(SIG, VAL, MAX)      wait_for_signal({{IP}}_SIG_``SIG, VAL, MAX)
`endif

// ---- randomize-or-die: a solver failure is always a UVM_FATAL with ID RAND (run_seeds.py counts these)
`ifndef {{IP}}_RAND
  `define {{IP}}_RAND(OBJ, CONSTR = {}) \
    if (!(OBJ.randomize() with CONSTR)) \
      `uvm_fatal("RAND", $sformatf("%s: randomize() failed for %s", get_full_name(), `"OBJ`"))
`endif

`endif // FTEL_{{IP}}_SEQ_MACROS_SVH
