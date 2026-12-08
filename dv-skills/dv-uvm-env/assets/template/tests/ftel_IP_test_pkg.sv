// ftel_{{ip}}_test_pkg.sv : ONE base test for every scenario (ENV-04, SEQ-01). Owner: dv-uvm-env.
//   +UVM_TESTNAME={{ip}}_base_test +SEQ=<root virtual sequence>     (default: {{ip}}_smoke_seq)
// The project runner maps "frun test-test_c={{ip}}_base_test-seq_c=<seq>" onto these plusargs; if it uses a
// different plusarg name, change SEQ_PLUSARG below (one place).
// Derived tests are allowed only to change cfg knobs (configure_cfg) or factory overrides: never stimulus.
`ifndef FTEL_{{IP}}_TEST_PKG_SV
`define FTEL_{{IP}}_TEST_PKG_SV

package {{ip}}_test_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  import {{bus}}_pkg::*;
  import {{ip}}_ral_pkg::*;
  import {{ip}}_env_pkg::*;

  class {{ip}}_base_test extends uvm_test;
    `uvm_component_utils({{ip}}_base_test)
    localparam string SEQ_PLUSARG = "SEQ";
    {{ip}}_env     env;
    {{ip}}_env_cfg cfg;
    string         seq_name = "{{ip}}_smoke_seq";
    time           test_timeout = 1ms;     // +TEST_TIMEOUT_NS=<n>
    time           drain_time   = 1us;     // +DRAIN_NS=<n>: let in-flight traffic reach the scoreboard

    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction

    // Topology construction (ENV-04): cfg from the harness-registered vifs, then the env.
    virtual function void build_phase(uvm_phase phase);
      int unsigned ns;
      super.build_phase(phase);
      cfg = {{ip}}_env_cfg::type_id::create("cfg");
      if (!uvm_config_db #(virtual {{bus}}_if)::get(this, "", "csr_vif", cfg.csr_vif))
        `uvm_fatal("NOVIF", "csr_vif not in config_db (registered by {{ip}}_harness, ENV-01)")
      if (!uvm_config_db #(virtual {{ip}}_probe_if.mon_mp)::get(this, "", "probe_vif", cfg.probe_vif))
        `uvm_fatal("NOVIF", "probe_vif not in config_db (registered by {{ip}}_harness, ENV-01/ENV-07)")
      configure_cfg(cfg);
      uvm_config_db #({{ip}}_env_cfg)::set(this, "env", "cfg", cfg);
      env = {{ip}}_env::type_id::create("env", this);
      void'($value$plusargs({SEQ_PLUSARG, "=%s"}, seq_name));
      if ($value$plusargs("TEST_TIMEOUT_NS=%d", ns)) test_timeout = ns * 1ns;
      if ($value$plusargs("DRAIN_NS=%d", ns)) drain_time = ns * 1ns;
      uvm_top.set_timeout(test_timeout, 1);
    endfunction

    // Knob hook for derived tests (cfg only).
    virtual function void configure_cfg({{ip}}_env_cfg cfg);
    endfunction

    function void end_of_elaboration_phase(uvm_phase phase);
      if (uvm_report_enabled(UVM_MEDIUM)) uvm_top.print_topology();
    endfunction

    // Top-level objection control (ENV-04, SEQ-04): the only place the run-phase objection is held.
    task run_phase(uvm_phase phase);
      uvm_object        obj;
      uvm_sequence_base seq;
      phase.raise_objection(this, {"running ", seq_name});
      wait_reset_done();
      obj = uvm_factory::get().create_object_by_name(seq_name, get_full_name(), seq_name);
      if (obj == null || !$cast(seq, obj))
        `uvm_fatal("NOSEQ", $sformatf("+%s=%s is not a registered sequence", SEQ_PLUSARG, seq_name))
      if (!seq.randomize()) `uvm_fatal("RAND", $sformatf("%s randomize() failed", seq_name))
      `uvm_info("SEQ", $sformatf("starting %s on %s", seq_name, env.vseqr.get_full_name()), UVM_LOW)
      seq.start(env.vseqr);
      #(drain_time);
      phase.drop_objection(this);
    endtask

    virtual task wait_reset_done();
      fork
        wait (cfg.csr_vif.rst_active === 1'b0);
        begin #(cfg.reset_timeout); `uvm_fatal("RESET", "reset never released") end
      join_any
      disable fork;
      repeat (2) @(posedge cfg.csr_vif.clk);
    endtask

    function void report_phase(uvm_phase phase);
      uvm_report_server svr = uvm_report_server::get_server();
      if (svr.get_severity_count(UVM_FATAL) + svr.get_severity_count(UVM_ERROR) == 0)
        `uvm_info("RESULT", "TEST PASSED", UVM_NONE)
      else
        `uvm_info("RESULT", "TEST FAILED", UVM_NONE)
    endfunction
  endclass
endpackage

`endif // FTEL_{{IP}}_TEST_PKG_SV
