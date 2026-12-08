// {{ip}}_env_pkg.sv : environment for {{IP}} (DUT module {{dut}}).
// Owner: dv-uvm-env. Sequences beyond the smoke sequence live in dv/seq (owner: dv-seq-builder).
`ifndef {{IP}}_ENV_PKG_SV
`define {{IP}}_ENV_PKG_SV

package {{ip}}_env_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  import {{bus}}_pkg::*;
  import {{ip}}_ral_pkg::*;

  `include "{{ip}}_env_cfg.svh"
  `include "{{ip}}_reg_adapter.svh"
  `include "{{ip}}_scoreboard.svh"
  `include "{{ip}}_env_cov.svh"
  `include "{{ip}}_vsequencer.svh"
  `include "{{ip}}_env.svh"
  `include "{{ip}}_env_base_seq.svh"
  `include "{{ip}}_smoke_seq.svh"
  `include "{{ip}}_csr_seqs.svh"
endpackage

`endif
