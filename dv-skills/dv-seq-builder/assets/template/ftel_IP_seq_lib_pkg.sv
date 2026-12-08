// ftel_{{ip}}_seq_lib_pkg.sv : sequence library for {{IP}} (owner: dv-seq-builder).
// Layers:  L0 atomic VIP seqs (from dv/vip, reused, never copied)
//          L1 {{ip}}_<agent>_<feature>_seq : DUT-aware traffic on ONE agent sequencer
//          L2 {{ip}}_<feature>_seq : root scenarios on env.vseqr coordinating config (RAL) + traffic;
//                                 selected with +UVM_TESTNAME={{ip}}_base_test +SEQ=<seq> (no test classes)
// Every sequence header names the VPlan items it implements:  // VPlan: VP-0007  REQ-CTRL-001
// Bodies read as the testplan Test Flow: numbered "// 1) ..." steps, each a helper/macro call (SEQ-07).
// Sequences never drive interface signals; they read the DUT only through base-sequence helpers (SEQ-08).
// No sequence in this library raises or drops objections (only {{ip}}_base_test does).
// Style gate: python3 <skill>/scripts/check_seq_style.py dv/seq
`ifndef FTEL_{{IP}}_SEQ_LIB_PKG_SV
`define FTEL_{{IP}}_SEQ_LIB_PKG_SV

package {{ip}}_seq_lib_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  import {{bus}}_pkg::*;
  import {{ip}}_ral_pkg::*;
  import {{ip}}_env_pkg::*;

  // Call-site macros (`{{IP}}_REG_WR, `{{IP}}_WAIT_SIG, `{{IP}}_EXPECT_SIG, `{{IP}}_RAND, ...) come from the env
  // (dv-uvm-env owns them; an SoC may predefine overrides before this point). Guarded, so including twice is safe.
  `include "ftel_{{ip}}_seq_macros.svh"

  `include "ftel_{{ip}}_seq_base.svh"
  `include "ftel_{{ip}}_cfg_seq.svh"
  `include "ftel_{{ip}}_traffic_seq.svh"
endpackage

`endif // FTEL_{{IP}}_SEQ_LIB_PKG_SV
