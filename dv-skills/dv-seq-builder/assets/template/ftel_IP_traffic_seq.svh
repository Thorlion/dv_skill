// VPlan: VP-XXXX   REQ-XXX-NNN      (TODO({{IP}}): the VPlan_IDs and REQ IDs this sequence implements)
// {{ip}}_traffic_seq : example ROOT virtual sequence. Run it with the single base test:
//   +UVM_TESTNAME={{ip}}_base_test +SEQ={{ip}}_traffic_seq
// The body is the testplan Test Flow, one numbered step per line group, every step a helper or macro call.
// Data checking is the scoreboard's job; the step-4 expectation only states what the step must leave behind.
// No objections here: the base test owns them.
`ifndef FTEL_{{IP}}_TRAFFIC_SEQ_SVH
`define FTEL_{{IP}}_TRAFFIC_SEQ_SVH

class {{ip}}_traffic_seq extends {{ip}}_seq_base;
  `uvm_object_utils({{ip}}_traffic_seq)

  rand int unsigned num_cfgs;        // reconfiguration rounds
  rand int unsigned txn_per_cfg;     // traffic per round
  {{ip}}_cfg_item   cfg_override;    // set by a targeted sequence to force an exact configuration
  constraint c_sizes { soft num_cfgs inside {[1:4]}; soft txn_per_cfg inside {[10:50]}; }

  // TODO({{IP}}): the IDLE encoding of the probe's state signal (from spec_summary.md)
  localparam uvm_reg_data_t IDLE = 0;

  function new(string name = "{{ip}}_traffic_seq");
    super.new(name);
  endfunction

  task body();
    repeat (num_cfgs) begin
      // 1) Configure the DUT through RAL (cfg_override, or a fresh legal random config)
      configure(cfg_override);

      // 2) Wait until the block is idle before sending traffic
      `{{IP}}_WAIT_SIG(STATE, IDLE, max_wait_cycles);

      // 3) Run traffic on the data path (scoreboard checks every item)
      run_traffic(txn_per_cfg);

      // 4) The block returns to idle once traffic drains
      `{{IP}}_WAIT_SIG(STATE, IDLE, max_wait_cycles);
      // TODO({{IP}}): a status expectation the testplan lists for this item, e.g.
      // `{{IP}}_REG_CHK(STATUS, TX_DONE, 1, "VP-XXXX");
    end
  endtask

  // Step 1: one configuration round. cfg = null randomizes a fresh legal config.
  task configure({{ip}}_cfg_item cfg);
    {{ip}}_cfg_seq cfg_seq = {{ip}}_cfg_seq::type_id::create("cfg_seq");
    cfg_seq.cfg_item = cfg;
    cfg_seq.start(p_sequencer, this);
  endtask

  // Step 3: traffic layer (L1) on the data-path agent sequencer(s).
  // TODO({{IP}}): start {{ip}}_<agent>_<feature>_seq on p_sequencer.<data_sqr>; independent streams in fork/join.
  // Never send raw bus items to register addresses here: register access goes through RAL (SEQ-03).
  virtual task run_traffic(int unsigned n);
    `uvm_warning("TODO", $sformatf("%s: run_traffic(%0d) not implemented yet", get_type_name(), n))
  endtask
endclass

`endif // FTEL_{{IP}}_TRAFFIC_SEQ_SVH
