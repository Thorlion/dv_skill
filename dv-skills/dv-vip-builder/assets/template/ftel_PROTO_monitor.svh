// {{proto}}_monitor : passive. Publishes
//   req_ap : request phase (first cycle valid seen)  -> slave sequencer (reactive slave)
//   ap     : completed transfers (valid && ready)    -> scoreboards / coverage
// and performs transaction-level protocol checks (IDs "{{PROTO}}_PROTO").
`ifndef FTEL_{{PROTO}}_MONITOR_SVH
`define FTEL_{{PROTO}}_MONITOR_SVH

class {{proto}}_monitor extends uvm_monitor;
  `uvm_component_utils({{proto}}_monitor)

  {{proto}}_cfg        cfg;
  virtual {{proto}}_if vif;
  uvm_analysis_port #({{proto}}_item) ap;
  uvm_analysis_port #({{proto}}_item) req_ap;
  int unsigned num_transfers;

  function new(string name, uvm_component parent);
    super.new(name, parent);
    ap     = new("ap", this);
    req_ap = new("req_ap", this);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    if (!uvm_config_db #({{proto}}_cfg)::get(this, "", "cfg", cfg))
      `uvm_fatal("NOCFG", "{{proto}}_cfg not set for monitor")
    vif = cfg.vif;
  endfunction

  task run_phase(uvm_phase phase);
    {{proto}}_item cur;
    bit in_req = 0;
    int unsigned waits;
    forever begin
      @(vif.mon_cb);
      if (vif.rst_active !== 1'b0) begin     // VIP-05: discard a partially observed transfer
        if (in_req) `uvm_info("MON", {"transfer discarded by reset: ", cur.convert2string()}, UVM_MEDIUM)
        in_req = 0;
        continue;
      end
      if (vif.mon_cb.valid === 1'b1) begin
        if (!in_req) begin
          cur = {{proto}}_item::type_id::create("cur");
          cur.write = vif.mon_cb.write;
          cur.addr  = vif.mon_cb.addr;
          cur.data  = vif.mon_cb.write ? vif.mon_cb.wdata : '0;
          waits     = 0;
          in_req    = 1;
          if (cfg.checks_enable && $isunknown({vif.mon_cb.write, vif.mon_cb.addr}))
            `uvm_error("{{PROTO}}_PROTO", "X/Z on request control while valid=1")
          req_ap.write(cur);
        end else if (cfg.checks_enable) begin
          if (vif.mon_cb.write !== cur.write || vif.mon_cb.addr !== cur.addr ||
              (cur.write && vif.mon_cb.wdata !== cur.data))
            `uvm_error("{{PROTO}}_PROTO", $sformatf("request changed while valid && !ready (was %s)",
                                                      cur.convert2string()))
        end
        if (vif.mon_cb.ready === 1'b1) begin
          {{proto}}_item done = {{proto}}_item::type_id::create("done");
          done.copy(cur);
          if (!cur.write) done.data = vif.mon_cb.rdata;
          done.err         = vif.mon_cb.err;
          done.wait_cycles = waits;
          num_transfers++;
          `uvm_info("MON", done.convert2string(), UVM_HIGH)
          ap.write(done);
          in_req = 0;
        end else begin
          waits++;
          if (cfg.checks_enable && waits == cfg.max_wait_cycles)
            `uvm_error("{{PROTO}}_PROTO", $sformatf("no ready after %0d cycles: %s", waits, cur.convert2string()))
        end
      end else if (in_req && cfg.checks_enable) begin
        `uvm_error("{{PROTO}}_PROTO", "valid deasserted before ready")
        in_req = 0;
      end
    end
  endtask

  function void report_phase(uvm_phase phase);
    `uvm_info("MON", $sformatf("%0d transfers observed", num_transfers), UVM_LOW)
  endfunction
endclass

`endif // FTEL_{{PROTO}}_MONITOR_SVH
