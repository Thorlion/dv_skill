// {{proto}}_cfg : per-agent configuration. Set by the env/test, read by the agent.
// Bus widths are compile-time parameters of the VIP (ADDR_W / DATA_W in {{proto}}_pkg, set through the
// `{{PROTO}}_ADDR_W / `{{PROTO}}_DATA_W defines). Everything that can change at run time is a field here.
// Protocol coverage has no on/off knob: it is always built, in active and passive mode (VIP-02).
`ifndef FTEL_{{PROTO}}_CFG_SVH
`define FTEL_{{PROTO}}_CFG_SVH

class {{proto}}_cfg extends uvm_object;
  `uvm_object_utils({{proto}}_cfg)

  uvm_active_passive_enum is_active    = UVM_ACTIVE;
  {{proto}}_role_e        role         = {{PROTO}}_MASTER;
  virtual {{proto}}_if    vif;
  bit                     checks_enable = 1;     // transaction-level protocol checks in the monitor
  int unsigned            max_wait_cycles = 256; // monitor flags a hung transfer beyond this

  function new(string name = "{{proto}}_cfg");
    super.new(name);
  endfunction

  function string convert2string();
    return $sformatf("active=%s role=%s checks=%0b max_wait=%0d",
                     is_active.name(), role.name(), checks_enable, max_wait_cycles);
  endfunction
endclass

`endif // FTEL_{{PROTO}}_CFG_SVH
