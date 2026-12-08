// ftel_{{ip}}_env_pkg.sv : environment for {{IP}} (DUT module {{dut}}).
// Owner: dv-uvm-env. Sequences beyond the smoke sequence live in dv/seq (owner: dv-seq-builder).
`ifndef FTEL_{{IP}}_ENV_PKG_SV
`define FTEL_{{IP}}_ENV_PKG_SV

package {{ip}}_env_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  import {{bus}}_pkg::*;
  import {{ip}}_ral_pkg::*;

  `include "ftel_{{ip}}_seq_macros.svh"      // sequence call-site macros (IP/SoC override point, ENV-07)
  `include "ftel_{{ip}}_env_cfg.svh"
  `include "ftel_{{ip}}_reg_adapter.svh"
  `include "ftel_{{ip}}_scoreboard.svh"
  `include "ftel_{{ip}}_env_cov.svh"
  `include "ftel_{{ip}}_vsequencer.svh"
  `include "ftel_{{ip}}_env.svh"
  `include "ftel_{{ip}}_env_base_seq.svh"
  `include "ftel_{{ip}}_smoke_seq.svh"
  `include "ftel_{{ip}}_csr_seqs.svh"
endpackage

`endif // FTEL_{{IP}}_ENV_PKG_SV
