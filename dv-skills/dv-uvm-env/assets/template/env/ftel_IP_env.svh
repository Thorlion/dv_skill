// {{ip}}_env : built strictly from {{ip}}_env_cfg flags (ENV-02). The env wires the RAL adapter and
// predictor itself, so it stays self-contained when an SoC env instantiates it (ENV-04).
`ifndef FTEL_{{IP}}_ENV_SVH
`define FTEL_{{IP}}_ENV_SVH

class {{ip}}_env extends uvm_env;
  `uvm_component_utils({{ip}}_env)

  {{ip}}_env_cfg       cfg;
  {{bus}}_agent        csr_agent;
  {{ip}}_reg_block     regmodel;
  {{ip}}_reg_adapter   adapter;
  uvm_reg_predictor #({{bus}}_item) predictor;
  {{ip}}_scoreboard    sb;
  {{ip}}_env_cov       cov;            // env-level coverage (has_coverage)
  {{ip}}_vsequencer    vseqr;

  function new(string name, uvm_component parent);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    if (!uvm_config_db #({{ip}}_env_cfg)::get(this, "", "cfg", cfg))
      `uvm_fatal("NOCFG", "{{ip}}_env_cfg not set")

    cfg.csr_agent_cfg.vif = cfg.csr_vif;
    uvm_config_db #({{bus}}_cfg)::set(this, "csr_agent", "cfg", cfg.csr_agent_cfg);
    csr_agent = {{bus}}_agent::type_id::create("csr_agent", this);

    if (cfg.has_ral) begin
      if (cfg.regmodel == null) begin
        if (cfg.has_reg_coverage) uvm_reg::include_coverage("*", UVM_CVR_ALL);
        cfg.regmodel = {{ip}}_reg_block::type_id::create("regmodel");
        cfg.regmodel.configure(null, "");
        cfg.regmodel.build();
        cfg.regmodel.lock_model();
        cfg.regmodel.reset();
      end
      regmodel  = cfg.regmodel;
      adapter   = {{ip}}_reg_adapter::type_id::create("adapter");
      predictor = uvm_reg_predictor #({{bus}}_item)::type_id::create("predictor", this);
    end
    if (cfg.has_scoreboard) sb = {{ip}}_scoreboard::type_id::create("sb", this);
    if (cfg.has_coverage)   cov = {{ip}}_env_cov::type_id::create("cov", this);
    vseqr = {{ip}}_vsequencer::type_id::create("vseqr", this);
  endfunction

  function void connect_phase(uvm_phase phase);
    if (cfg.has_ral) begin
      // Explicit prediction: the mirror follows what the monitor saw, not what the sequence asked for.
      if (cfg.csr_agent_cfg.is_active == UVM_ACTIVE)
        regmodel.default_map.set_sequencer(csr_agent.msqr, adapter);
      regmodel.default_map.set_auto_predict(0);
      predictor.map     = regmodel.default_map;
      predictor.adapter = adapter;
      csr_agent.mon.ap.connect(predictor.bus_in);
    end
    if (sb != null) begin
      sb.regmodel = regmodel;   // configuration only (may be null when has_ral = 0)
      // TODO({{IP}}): connect data-path monitors: <in_agent>.mon.ap -> sb.in_imp, <out_agent>.mon.ap -> sb.out_imp
    end
    if (cov != null) begin
      cov.regmodel = regmodel;
      csr_agent.mon.ap.connect(cov.analysis_export);
      // TODO({{IP}}): connect data-path monitors to cov (or to one subscriber per interface)
    end
    vseqr.csr_sqr  = csr_agent.msqr;
    vseqr.regmodel = regmodel;
    vseqr.cfg      = cfg;
  endfunction
endclass

`endif // FTEL_{{IP}}_ENV_SVH
