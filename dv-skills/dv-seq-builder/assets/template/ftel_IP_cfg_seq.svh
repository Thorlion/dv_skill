// {{ip}}_cfg_item : the DUT configuration space as one randomizable object. Constraints encode the
// spec's legal-configuration rules (hard) and the interesting distributions (soft), so tests and
// coverage closure steer configs with `with {}` instead of new code.
// TODO({{IP}}): replace the example knobs with the real fields from csr.json / spec_summary.md.
`ifndef FTEL_{{IP}}_CFG_SEQ_SVH
`define FTEL_{{IP}}_CFG_SEQ_SVH

class {{ip}}_cfg_item extends uvm_object;
  `uvm_object_utils({{ip}}_cfg_item)

  rand bit          enable;
  rand bit [1:0]    parity;      // example: csr.json CTRL.PARITY enum NONE/ODD/EVEN
  rand bit [15:0]   baud_div;

  constraint c_legal  { parity inside {0, 1, 2};  baud_div != 0; }          // REQ-CTRL-00x
  constraint c_dist_cfg { soft enable == 1;
                        baud_div dist { 1 := 5, [2:15] := 40, [16:16'hFFFE] := 45, 16'hFFFF := 10 }; }

  function new(string name = "{{ip}}_cfg_item");
    super.new(name);
  endfunction

  function string convert2string();
    return $sformatf("enable=%0b parity=%0d baud_div=%0d", enable, parity, baud_div);
  endfunction
endclass

// VPlan: (shared: used by every scenario that configures the DUT)
// {{ip}}_cfg_seq : programs a {{ip}}_cfg_item into the DUT through RAL: field_set on the mirror, then
// update_regs() writes only the registers that changed. Pass `cfg_item` in, or let it randomize one.
class {{ip}}_cfg_seq extends {{ip}}_seq_base;
  `uvm_object_utils({{ip}}_cfg_seq)
  {{ip}}_cfg_item cfg_item;

  function new(string name = "{{ip}}_cfg_seq");
    super.new(name);
  endfunction

  task body();
    // 1) Pick the configuration: the one handed in, or a fresh legal random one
    if (cfg_item == null) begin
      cfg_item = {{ip}}_cfg_item::type_id::create("cfg_item");
      check_randomize(cfg_item.randomize(), "cfg_item");
    end
    `uvm_info("CFG", cfg_item.convert2string(), UVM_MEDIUM)

    // 2) Stage every field in the RAL mirror
    // TODO({{IP}}): map item fields to RAL fields (csr.json sv_name), e.g.
    // field_set(regmodel.CTRL.PARITY,   cfg_item.parity);
    // field_set(regmodel.CTRL.BAUD_DIV, cfg_item.baud_div);
    // field_set(regmodel.CTRL.EN,       cfg_item.enable);

    // 3) Write only the registers that changed
    update_regs();
  endtask
endclass

`endif // FTEL_{{IP}}_CFG_SEQ_SVH
