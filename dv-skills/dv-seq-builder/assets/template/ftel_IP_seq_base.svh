// {{ip}}_seq_base : knobs and IP-level common tasks for every {{IP}} sequence (owner: dv-seq-builder).
// Generic operations (register access, waiting, probe reads, quick checks, randomize checks) are the env base
// sequence's helper tasks ({{ip}}_env_base_seq, owner dv-uvm-env). This class adds the {{IP}}-specific steps
// that many sequences repeat (unlock, enable, wait for idle, ...), each one built ONLY from those helpers.
// Sequences call both sets directly as tasks and functions, never through macros (SEQ-07):
//     set_unlock(1'b1);
//     reg_write(regmodel.WD_CNT_LD, INIT_LD);
//     wait_cycles(10);
// A generic helper that is missing is a hand-off to dv-uvm-env, not a local copy here (SEQ-02).
// Prototypes are extern in the class; definitions follow the class.
// Objection rule (SEQ-04): never raise or drop an objection, or use the starting phase, in any sequence.
`ifndef FTEL_{{IP}}_SEQ_BASE_SVH
`define FTEL_{{IP}}_SEQ_BASE_SVH

class {{ip}}_seq_base extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_seq_base)

  // ---- knobs
  // Every wait is bounded: pass max_wait_cycles to wait_for_signal / poll_field so a hang fails fast as
  // SEQ_TIMEOUT instead of hitting the global test timeout. +SEQ_MAX_WAIT=<n> overrides.
  int unsigned max_wait_cycles = 10000;

  // ---- named DUT values used by the common tasks. TODO({{IP}}): from spec_summary.md / csr.json enums.
  localparam uvm_reg_data_t IDLE = 0;          // probe STATE encoding of the idle state

  function new(string name = "{{ip}}_seq_base");
    super.new(name);
  endfunction

  virtual task pre_start();
    super.pre_start();
    void'($value$plusargs("SEQ_MAX_WAIT=%d", max_wait_cycles));
  endtask

  // ---- {{IP}}-level common tasks. TODO({{IP}}): replace the examples with the IP's real repeated steps.
  extern task set_unlock(bit unlock);          // example: write-protection unlock before configuration
  extern task set_enable(bit en);              // example: block enable
  extern task wait_idle();                     // block back in IDLE (probe), bounded by max_wait_cycles
endclass

// =====================================================================================================
// Definitions: helper calls only (no direct uvm_reg calls, no delays, no vif)
// =====================================================================================================

task {{ip}}_seq_base::set_unlock(bit unlock);
  // TODO({{IP}}): e.g. reg_write(regmodel.LOCK, unlock ? UNLOCK_KEY : 0);
  `uvm_warning("TODO", $sformatf("%s: set_unlock(%0b) not mapped to a register yet", get_type_name(), unlock))
endtask

task {{ip}}_seq_base::set_enable(bit en);
  // TODO({{IP}}): e.g. field_write(regmodel.CTRL.EN, en);
  `uvm_warning("TODO", $sformatf("%s: set_enable(%0b) not mapped to a register yet", get_type_name(), en))
endtask

task {{ip}}_seq_base::wait_idle();
  wait_for_signal({{IP}}_SIG_STATE, IDLE, max_wait_cycles);
endtask

`endif // FTEL_{{IP}}_SEQ_BASE_SVH
