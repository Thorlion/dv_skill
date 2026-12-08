// {{ip}}_vsequencer : the only sequencer scenario sequences run on. Holds handles, drives nothing.
`ifndef FTEL_{{IP}}_VSEQUENCER_SVH
`define FTEL_{{IP}}_VSEQUENCER_SVH

class {{ip}}_vsequencer extends uvm_sequencer;
  `uvm_component_utils({{ip}}_vsequencer)

  {{bus}}_master_sequencer csr_sqr;
  // TODO({{IP}}): one handle per active agent sequencer
  {{ip}}_reg_block         regmodel;
  {{ip}}_env_cfg           cfg;

  function new(string name, uvm_component parent);
    super.new(name, parent);
  endfunction
endclass

`endif // FTEL_{{IP}}_VSEQUENCER_SVH
