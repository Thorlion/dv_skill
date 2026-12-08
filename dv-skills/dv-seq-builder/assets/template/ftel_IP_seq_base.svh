// {{ip}}_seq_base : library-wide KNOBS for every {{IP}} sequence (owner: dv-seq-builder). No helpers here:
// register access, waiting, probe reads and quick checks are the env base sequence's helpers
// ({{ip}}_env_base_seq, owner dv-uvm-env), called through `{{IP}}_* macros (SEQ-07). A helper that is
// missing is a hand-off to dv-uvm-env, not a local task (SEQ-02).
// Objection rule (SEQ-04): never raise or drop an objection, or use the starting phase, in any sequence.
`ifndef FTEL_{{IP}}_SEQ_BASE_SVH
`define FTEL_{{IP}}_SEQ_BASE_SVH

class {{ip}}_seq_base extends {{ip}}_env_base_seq;
  `uvm_object_utils({{ip}}_seq_base)

  // Every wait is bounded: pass max_wait_cycles as the MAX of `{{IP}}_WAIT_SIG / `{{IP}}_POLL so a hang
  // fails fast as SEQ_TIMEOUT instead of hitting the global test timeout. +SEQ_MAX_WAIT=<n> overrides.
  int unsigned max_wait_cycles = 10000;

  function new(string name = "{{ip}}_seq_base");
    super.new(name);
  endfunction

  virtual task pre_start();
    super.pre_start();
    void'($value$plusargs("SEQ_MAX_WAIT=%d", max_wait_cycles));
  endtask
endclass

`endif // FTEL_{{IP}}_SEQ_BASE_SVH
