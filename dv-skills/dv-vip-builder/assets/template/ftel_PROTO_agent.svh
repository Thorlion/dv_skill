// {{proto}}_agent : one agent per bus port. Role (master/slave) and activity come from cfg.
`ifndef FTEL_{{PROTO}}_AGENT_SVH
`define FTEL_{{PROTO}}_AGENT_SVH

class {{proto}}_agent extends uvm_agent;
  `uvm_component_utils({{proto}}_agent)

  {{proto}}_cfg                cfg;
  {{proto}}_monitor            mon;
  {{proto}}_cov                cov;
  {{proto}}_master_driver      mdrv;
  {{proto}}_master_sequencer   msqr;
  {{proto}}_slave_driver       sdrv;
  {{proto}}_slave_sequencer    ssqr;
  uvm_analysis_port #({{proto}}_item) ap;   // = mon.ap, for env convenience

  function new(string name, uvm_component parent);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    if (!uvm_config_db #({{proto}}_cfg)::get(this, "", "cfg", cfg))
      `uvm_fatal("NOCFG", "{{proto}}_cfg not set: uvm_config_db#({{proto}}_cfg)::set(this, \"<agent>\", \"cfg\", cfg)")
    if (cfg.vif == null && !uvm_config_db #(virtual {{proto}}_if)::get(this, "", "vif", cfg.vif))
      `uvm_fatal("NOVIF", "virtual {{proto}}_if not set in cfg or config_db key \"vif\"")
    uvm_config_db #({{proto}}_cfg)::set(this, "*", "cfg", cfg);
    mon = {{proto}}_monitor::type_id::create("mon", this);
    cov = {{proto}}_cov::type_id::create("cov", this);      // always on, active or passive (VIP-02)
    if (cfg.is_active == UVM_ACTIVE) begin
      if (cfg.role == {{PROTO}}_MASTER) begin
        msqr = {{proto}}_master_sequencer::type_id::create("msqr", this);
        mdrv = {{proto}}_master_driver::type_id::create("mdrv", this);
      end else begin
        ssqr = {{proto}}_slave_sequencer::type_id::create("ssqr", this);
        sdrv = {{proto}}_slave_driver::type_id::create("sdrv", this);
      end
    end
  endfunction

  function void connect_phase(uvm_phase phase);
    ap = mon.ap;
    mon.ap.connect(cov.analysis_export);
    if (mdrv != null) mdrv.seq_item_port.connect(msqr.seq_item_export);
    if (sdrv != null) begin
      sdrv.seq_item_port.connect(ssqr.seq_item_export);
      mon.req_ap.connect(ssqr.req_fifo.analysis_export);
    end
  endfunction

  // VIP-05: requests observed before a reset must not be answered after it.
  task run_phase(uvm_phase phase);
    if (ssqr == null) return;
    forever begin
      wait (cfg.vif.rst_active === 1'b1);
      ssqr.req_fifo.flush();
      wait (cfg.vif.rst_active === 1'b0);
    end
  endtask

  // The sequencer to start sequences on, whatever the role.
  function uvm_sequencer_base get_sequencer();
    return (cfg.role == {{PROTO}}_MASTER) ? uvm_sequencer_base'(msqr) : uvm_sequencer_base'(ssqr);
  endfunction
endclass

`endif // FTEL_{{PROTO}}_AGENT_SVH
