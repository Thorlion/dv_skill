// {{proto}}_loopback_pkg : back-to-back master <-> slave self-test for the {{PROTO}} VIP.
// Gate for dv-vip-builder: this must pass before the VIP is handed to dv-uvm-env.
`ifndef FTEL_{{PROTO}}_LOOPBACK_PKG_SV
`define FTEL_{{PROTO}}_LOOPBACK_PKG_SV

package {{proto}}_loopback_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  import {{proto}}_pkg::*;

  `uvm_analysis_imp_decl(_mst)
  `uvm_analysis_imp_decl(_slv)
  `uvm_analysis_imp_decl(_obs)

  // Checks that what the bus carried == what the master meant to send (request side) and
  // == what the slave meant to return (response side), in order, with nothing left over.
  class {{proto}}_loopback_sb extends uvm_scoreboard;
    `uvm_component_utils({{proto}}_loopback_sb)
    uvm_analysis_imp_mst #({{proto}}_item, {{proto}}_loopback_sb) mst_imp;
    uvm_analysis_imp_slv #({{proto}}_item, {{proto}}_loopback_sb) slv_imp;
    uvm_analysis_imp_obs #({{proto}}_item, {{proto}}_loopback_sb) obs_imp;
    {{proto}}_item mst_q[$], slv_q[$];
    int unsigned n_ok, n_bad, n_resets, n_flushed;
    virtual {{proto}}_if vif;

    function new(string name, uvm_component parent);
      super.new(name, parent);
      mst_imp = new("mst_imp", this);
      slv_imp = new("slv_imp", this);
      obs_imp = new("obs_imp", this);
    endfunction

    // Snapshot with clone(): the drivers keep modifying their item after publishing it.
    function void write_mst({{proto}}_item t);
      {{proto}}_item c;
      if (!$cast(c, t.clone())) `uvm_fatal("CAST", "clone failed")
      mst_q.push_back(c);
    endfunction
    function void write_slv({{proto}}_item t);
      {{proto}}_item c;
      if (!$cast(c, t.clone())) `uvm_fatal("CAST", "clone failed")
      slv_q.push_back(c);
    endfunction

    function void write_obs({{proto}}_item t);
      {{proto}}_item m, s;
      bit ok = 1;
      if (mst_q.size() == 0 || slv_q.size() == 0) begin
        `uvm_error("LB_SB", {"observed transfer with no matching intent: ", t.convert2string()})
        n_bad++;
        return;
      end
      m = mst_q.pop_front();
      s = slv_q.pop_front();
      if (t.write != m.write || t.addr != m.addr || (t.write && t.data != m.data)) begin
        `uvm_error("LB_SB", $sformatf("request mismatch\n  master intent: %s\n  bus observed : %s",
                                      m.convert2string(), t.convert2string()))
        ok = 0;
      end
      if (t.err != s.err || (!t.write && t.data != s.data) || t.wait_cycles != s.wait_cycles) begin
        `uvm_error("LB_SB", $sformatf("response mismatch\n  slave intent : %s\n  bus observed : %s",
                                      s.convert2string(), t.convert2string()))
        ok = 0;
      end
      if (ok) n_ok++; else n_bad++;
    endfunction

    // Intents of transfers aborted by reset never appear on the bus: drop them at each reset.
    task run_phase(uvm_phase phase);
      forever begin
        wait (vif.rst_active === 1'b1);
        if (mst_q.size() || slv_q.size()) begin
          n_flushed += mst_q.size();
          mst_q.delete();
          slv_q.delete();
        end
        n_resets++;
        wait (vif.rst_active === 1'b0);
      end
    endtask

    function void check_phase(uvm_phase phase);
      if (mst_q.size() || slv_q.size())
        `uvm_error("LB_SB", $sformatf("%0d master / %0d slave intents never appeared on the bus",
                                      mst_q.size(), slv_q.size()))
      if (n_ok == 0) `uvm_error("LB_SB", "no transfers checked")
    endfunction

    function void report_phase(uvm_phase phase);
      `uvm_info("LB_SB", $sformatf("LOOPBACK %s: %0d transfers matched, %0d mismatched, %0d reset(s), %0d aborted",
                (n_bad == 0 && n_ok > 0) ? "PASSED" : "FAILED", n_ok, n_bad, n_resets, n_flushed), UVM_NONE)
    endfunction
  endclass

  class {{proto}}_loopback_env extends uvm_env;
    `uvm_component_utils({{proto}}_loopback_env)
    {{proto}}_agent         mst, slv, obs;
    {{proto}}_cfg           mst_cfg, slv_cfg, obs_cfg;
    {{proto}}_loopback_sb   sb;
    function new(string name, uvm_component parent); super.new(name, parent); endfunction
    function void build_phase(uvm_phase phase);
      virtual {{proto}}_if vif;
      if (!uvm_config_db #(virtual {{proto}}_if)::get(this, "", "vif", vif))
        `uvm_fatal("NOVIF", "loopback vif not set")
      mst_cfg = {{proto}}_cfg::type_id::create("mst_cfg");
      mst_cfg.role = {{PROTO}}_MASTER; mst_cfg.vif = vif;
      slv_cfg = {{proto}}_cfg::type_id::create("slv_cfg");
      slv_cfg.role = {{PROTO}}_SLAVE;  slv_cfg.vif = vif;
      // VIP-02: a passive observer on the same bus must see exactly what the active agents see.
      obs_cfg = {{proto}}_cfg::type_id::create("obs_cfg");
      obs_cfg.is_active = UVM_PASSIVE; obs_cfg.vif = vif;
      uvm_config_db #({{proto}}_cfg)::set(this, "mst", "cfg", mst_cfg);
      uvm_config_db #({{proto}}_cfg)::set(this, "slv", "cfg", slv_cfg);
      uvm_config_db #({{proto}}_cfg)::set(this, "obs", "cfg", obs_cfg);
      mst = {{proto}}_agent::type_id::create("mst", this);
      slv = {{proto}}_agent::type_id::create("slv", this);
      obs = {{proto}}_agent::type_id::create("obs", this);
      sb  = {{proto}}_loopback_sb::type_id::create("sb", this);
    endfunction
    function void connect_phase(uvm_phase phase);
      mst.mdrv.intent_ap.connect(sb.mst_imp);
      slv.sdrv.intent_ap.connect(sb.slv_imp);
      mst.mon.ap.connect(sb.obs_imp);
      sb.vif = mst_cfg.vif;
    endfunction

    function void check_phase(uvm_phase phase);
      if (obs.mdrv != null || obs.msqr != null || obs.sdrv != null || obs.ssqr != null)
        `uvm_error("LB_PASSIVE", "passive agent built a driver or sequencer")
      if (obs.mon.num_transfers != mst.mon.num_transfers)
        `uvm_error("LB_PASSIVE", $sformatf("passive observer saw %0d transfers, active monitor %0d",
                                           obs.mon.num_transfers, mst.mon.num_transfers))
      if (obs.cov.cg_{{proto}}_xfer.get_inst_coverage() != mst.cov.cg_{{proto}}_xfer.get_inst_coverage())
        `uvm_error("LB_PASSIVE", $sformatf("passive observer coverage %0.2f%% != active monitor coverage %0.2f%%",
                   obs.cov.cg_{{proto}}_xfer.get_inst_coverage(), mst.cov.cg_{{proto}}_xfer.get_inst_coverage()))
    endfunction
  endclass

  // +NUM_TXN=<n> (default 500), +B2B back-to-back requests, +ERR_PCT=<0..100> error responses,
  // +RESET_MID two resets in the middle of traffic (driven by the top)
  class {{proto}}_loopback_test extends uvm_test;
    `uvm_component_utils({{proto}}_loopback_test)
    {{proto}}_loopback_env env;
    function new(string name, uvm_component parent); super.new(name, parent); endfunction
    function void build_phase(uvm_phase phase);
      env = {{proto}}_loopback_env::type_id::create("env", this);
    endfunction
    task run_phase(uvm_phase phase);
      {{proto}}_rand_seq       mseq = {{proto}}_rand_seq::type_id::create("mseq");
      {{proto}}_slave_mem_seq  sseq = {{proto}}_slave_mem_seq::type_id::create("sseq");
      int unsigned n = 500;
      process      sproc;                             // VIP-05: keep a handle on every forked process
      void'($value$plusargs("NUM_TXN=%d", n));
      void'($value$plusargs("ERR_PCT=%d", sseq.err_pct));
      mseq.b2b = $test$plusargs("B2B");
      phase.raise_objection(this);
      fork
        begin
          sproc = process::self();
          sseq.start(env.slv.ssqr);                     // reactive responder: runs until killed below
        end
      join_none
      if (!mseq.randomize() with { num_txn == n; }) `uvm_fatal("RAND", "mseq randomize() failed")
      mseq.start(env.mst.msqr);
      repeat (20) @(posedge env.mst_cfg.vif.clk);   // drain
      if (sproc != null) sproc.kill();                // no process outlives the test
      phase.drop_objection(this);
    endtask
  endclass
endpackage

`endif // FTEL_{{PROTO}}_LOOPBACK_PKG_SV
