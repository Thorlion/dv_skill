// Master sequencer: plain. Slave sequencer: holds observed requests for reactive slave sequences.
`ifndef FTEL_{{PROTO}}_SEQUENCER_SVH
`define FTEL_{{PROTO}}_SEQUENCER_SVH

typedef uvm_sequencer #({{proto}}_item) {{proto}}_master_sequencer;

class {{proto}}_slave_sequencer extends uvm_sequencer #({{proto}}_item);
  `uvm_component_utils({{proto}}_slave_sequencer)

  // Filled by the monitor's req_ap when a new request appears on the bus.
  uvm_tlm_analysis_fifo #({{proto}}_item) req_fifo;

  function new(string name, uvm_component parent);
    super.new(name, parent);
    req_fifo = new("req_fifo", this);
  endfunction
endclass

`endif // FTEL_{{PROTO}}_SEQUENCER_SVH
