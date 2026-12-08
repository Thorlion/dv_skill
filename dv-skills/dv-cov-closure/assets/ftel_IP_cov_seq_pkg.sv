// ftel_{{ip}}_cov_seq_pkg.sv : targeted coverage-closure sequences for {{IP}} (owner: dv-cov-closure).
// One `include per ftel_{{ip}}_cov_<tag>_seq.svh. Compile after ftel_{{ip}}_seq_lib_pkg.sv (hand the filelist line
// "+incdir+cov/seq  cov/seq/ftel_{{ip}}_cov_seq_pkg.sv" to dv-uvm-env).
`ifndef FTEL_{{IP}}_COV_SEQ_PKG_SV
`define FTEL_{{IP}}_COV_SEQ_PKG_SV

package {{ip}}_cov_seq_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  import {{ip}}_ral_pkg::*;
  import {{ip}}_env_pkg::*;
  import {{ip}}_seq_lib_pkg::*;
  `include "ftel_{{ip}}_seq_macros.svh"

  // `include "ftel_{{ip}}_cov_<tag>_seq.svh"   (one line per targeted sequence)
endpackage

`endif // FTEL_{{IP}}_COV_SEQ_PKG_SV
