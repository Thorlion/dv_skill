// {{ip}}_seq_lib_pkg.sv : sequence library for {{IP}} (owner: dv-seq-builder).
// Layers:  L0 atomic VIP seqs (from dv/vip, reused, never copied)
//          L1 {{ip}}_<agent>_<feature>_seq : DUT-aware traffic on ONE agent sequencer
//          L2 {{ip}}_<feature>_seq : root scenarios on env.vseqr coordinating config (RAL) + traffic;
//                                 selected with +UVM_TESTNAME={{ip}}_base_test +SEQ=<seq> (no test classes)
// Every sequence header names the VPlan items it implements:  // VPlan: VP-0007  REQ-CTRL-001
// No sequence in this library raises or drops objections (only {{ip}}_base_test does).
`ifndef {{IP}}_SEQ_LIB_PKG_SV
`define {{IP}}_SEQ_LIB_PKG_SV

package {{ip}}_seq_lib_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  import {{bus}}_pkg::*;
  import {{ip}}_ral_pkg::*;
  import {{ip}}_env_pkg::*;

  // Randomize-or-die: every randomize() in this library goes through this macro so a solver failure
  // is always a UVM_FATAL with the [RAND] ID (run_seeds.py counts these).
  `define {{IP}}_RAND(OBJ, CONSTR = {}) \
    if (!(OBJ.randomize() with CONSTR)) \
      `uvm_fatal("RAND", $sformatf("%s: randomize() failed for %s", get_full_name(), `"OBJ`"))

  `include "{{ip}}_seq_base.svh"
  `include "{{ip}}_cfg_seq.svh"
  `include "{{ip}}_traffic_seq.svh"
endpackage

`endif
