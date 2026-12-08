// VPlan: VP-XXXX   REQ-XXX-NNN      (TODO({{IP}}): the VPlan_IDs and REQ IDs this sequence implements)
// {{ip}}_traffic_seq : example ROOT virtual sequence. Run it with the single base test:
//   +UVM_TESTNAME={{ip}}_base_test +SEQ={{ip}}_traffic_seq
// Configure (through RAL), run traffic, check status, repeat. No objections here: the base test owns them.
class {{ip}}_traffic_seq extends {{ip}}_seq_base;
  `uvm_object_utils({{ip}}_traffic_seq)

  rand int unsigned num_cfgs;        // reconfiguration rounds
  rand int unsigned txn_per_cfg;     // traffic per round
  {{ip}}_cfg_item   cfg_override;    // set by a targeted sequence to force an exact configuration
  constraint c_sizes { soft num_cfgs inside {[1:4]}; soft txn_per_cfg inside {[10:50]}; }

  function new(string name = "{{ip}}_traffic_seq");
    super.new(name);
  endfunction

  task body();
    repeat (num_cfgs) begin
      {{ip}}_cfg_seq cfg_seq = {{ip}}_cfg_seq::type_id::create("cfg_seq");
      cfg_seq.cfg_item = cfg_override;   // null -> cfg_seq randomizes a fresh legal config
      cfg_seq.start(p_sequencer, this);
      run_traffic(txn_per_cfg);
      // Self-check hook: e.g. poll_field(regmodel.STATUS.TX_DONE, 1);
    end
  endtask

  // Traffic layer (L1): DUT data-path sequences on the data-path agent sequencer(s).
  // TODO({{IP}}): start <ip>_<feature>_seq on p_sequencer.<data_sqr>; run independent streams in fork/join.
  // Never send raw bus items to register addresses here: register access goes through RAL (SEQ-03).
  virtual task run_traffic(int unsigned n);
    `uvm_warning("TODO", $sformatf("%s: run_traffic(%0d) not implemented yet", get_type_name(), n))
  endtask
endclass
