// {{proto}}_master_driver : drives requests, returns read data / err in the same item.
// Reset-safe (VIP-05): a reset assertion kills the drive thread, completes the in-flight item exactly once
// with aborted=1, drives idle values, and restarts after reset is released.
`ifndef FTEL_{{PROTO}}_MASTER_DRIVER_SVH
`define FTEL_{{PROTO}}_MASTER_DRIVER_SVH

class {{proto}}_master_driver extends uvm_driver #({{proto}}_item);
  `uvm_component_utils({{proto}}_master_driver)

  {{proto}}_cfg        cfg;
  virtual {{proto}}_if vif;
  // Intent stream: what the master was asked to drive (used by loopback / debug, not by envs).
  uvm_analysis_port #({{proto}}_item) intent_ap;
  protected bit in_flight;

  function new(string name, uvm_component parent);
    super.new(name, parent);
    intent_ap = new("intent_ap", this);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    if (!uvm_config_db #({{proto}}_cfg)::get(this, "", "cfg", cfg))
      `uvm_fatal("NOCFG", "{{proto}}_cfg not set for master driver")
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
      if (in_flight) begin                       // abort the item that reset interrupted
        req.aborted = 1'b1;
        seq_item_port.item_done();
        in_flight = 0;
        `uvm_info("DRV", {"aborted by reset: ", req.convert2string()}, UVM_MEDIUM)
      end
    end
  endtask

  protected task drive_loop();
    forever begin
      seq_item_port.get_next_item(req);
      in_flight = 1;
      `uvm_info("DRV", {"start ", req.convert2string()}, UVM_HIGH)
      repeat (req.delay) @(vif.mst_cb);
      intent_ap.write(req);
      vif.mst_cb.valid <= 1'b1;
      vif.mst_cb.write <= req.write;
      vif.mst_cb.addr  <= req.addr;
      vif.mst_cb.wdata <= req.write ? req.data : '0;
      do @(vif.mst_cb); while (vif.mst_cb.ready !== 1'b1);
      if (!req.write) req.data = vif.mst_cb.rdata;
      req.err = vif.mst_cb.err;
      vif.mst_cb.valid <= 1'b0;   // overridden in the same timestep by a back-to-back request
      in_flight = 0;
      seq_item_port.item_done();
    end
  endtask

  // TODO({{PROTO}}): replace with the protocol's idle/reset values.
  task drive_idle();
    vif.mst_cb.valid <= 1'b0;
    vif.mst_cb.write <= 1'b0;
    vif.mst_cb.addr  <= '0;
    vif.mst_cb.wdata <= '0;
  endtask
endclass

`endif // FTEL_{{PROTO}}_MASTER_DRIVER_SVH
