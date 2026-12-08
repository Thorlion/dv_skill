// {{proto}}_slave_driver : reactive responder. Each item from the slave sequencer is the response
// to the request the monitor just published (see {{proto}}_slave_base_seq).
// Reset-safe (VIP-05): same abort/idle/restart scheme as the master driver.
`ifndef FTEL_{{PROTO}}_SLAVE_DRIVER_SVH
`define FTEL_{{PROTO}}_SLAVE_DRIVER_SVH

class {{proto}}_slave_driver extends uvm_driver #({{proto}}_item);
  `uvm_component_utils({{proto}}_slave_driver)

  {{proto}}_cfg        cfg;
  virtual {{proto}}_if vif;
  uvm_analysis_port #({{proto}}_item) intent_ap;   // responses the slave chose to return
  protected bit in_flight;

  function new(string name, uvm_component parent);
    super.new(name, parent);
    intent_ap = new("intent_ap", this);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    if (!uvm_config_db #({{proto}}_cfg)::get(this, "", "cfg", cfg))
      `uvm_fatal("NOCFG", "{{proto}}_cfg not set for slave driver")
    vif = cfg.vif;
  endfunction

  task run_phase(uvm_phase phase);
    forever begin
      drive_idle();
      wait (vif.rst_active === 1'b0);
      fork
        drive_loop();
        wait (vif.rst_active === 1'b1);
      join_any
      disable fork;
      if (in_flight) begin
        req.aborted = 1'b1;
        seq_item_port.item_done();
        in_flight = 0;
      end
    end
  endtask

  protected task drive_loop();
    forever begin
      seq_item_port.get_next_item(req);       // arrives in the cycle the request was observed
      in_flight = 1;
      repeat (req.wait_cycles) @(vif.slv_cb);
      intent_ap.write(req);
      vif.slv_cb.ready <= 1'b1;
      vif.slv_cb.rdata <= req.write ? '0 : req.data;
      vif.slv_cb.err   <= req.err;
      @(vif.slv_cb);                          // transfer completes on this edge
      vif.slv_cb.ready <= 1'b0;
      vif.slv_cb.err   <= 1'b0;
      in_flight = 0;
      seq_item_port.item_done();
    end
  endtask

  task drive_idle();
    vif.slv_cb.ready <= 1'b0;
    vif.slv_cb.rdata <= '0;
    vif.slv_cb.err   <= 1'b0;
  endtask
endclass

`endif // FTEL_{{PROTO}}_SLAVE_DRIVER_SVH
