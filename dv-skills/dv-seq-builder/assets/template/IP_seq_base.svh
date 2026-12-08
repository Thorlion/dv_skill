// {{ip}}_seq_base : common knobs + helpers for all {{IP}} virtual sequences.
// Objection rule (SEQ-04): never raise or drop an objection, or use the starting phase, in any
// sequence. The base test holds the only run-phase objection around the root sequence.
class {{ip}}_seq_base extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_seq_base)

  // Bounded waiting: every wait in a sequence must have a timeout so failures are fast and
  // classified (TIMEOUT) instead of hitting the global test timeout.
  int unsigned max_wait_cycles = 10000;

  function new(string name = "{{ip}}_seq_base");
    super.new(name);
  endfunction

  task wait_clks(int unsigned n);
    repeat (n) @(posedge p_sequencer.cfg.csr_vif.clk);
  endtask

  // Poll a register field until it equals `value`, or fail with a [SEQ_TIMEOUT] fatal.
  task poll_field(uvm_reg_field f, uvm_reg_data_t value, int unsigned interval = 10);
    uvm_reg_data_t v;
    for (int unsigned i = 0; i < max_wait_cycles; i += interval) begin
      f.read(status, v, .parent(this));
      if (v == value) return;
      wait_clks(interval);
    end
    `uvm_fatal("SEQ_TIMEOUT", $sformatf("%s never became 0x%0h", f.get_full_name(), value))
  endtask
endclass
