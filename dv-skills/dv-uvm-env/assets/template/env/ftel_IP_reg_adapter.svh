// {{ip}}_reg_adapter : uvm_reg_bus_op <-> {{bus}}_item. The ONLY place that knows both RAL and the
// bus protocol. TODO({{IP}}): map the real {{BUS}} item fields (strobes, prot, burst=single…).
`ifndef FTEL_{{IP}}_REG_ADAPTER_SVH
`define FTEL_{{IP}}_REG_ADAPTER_SVH

class {{ip}}_reg_adapter extends uvm_reg_adapter;
  `uvm_object_utils({{ip}}_reg_adapter)

  function new(string name = "{{ip}}_reg_adapter");
    super.new(name);
    supports_byte_enable = 0;
    provides_responses   = 0;   // driver completes the request item in place
  endfunction

  virtual function uvm_sequence_item reg2bus(const ref uvm_reg_bus_op rw);
    {{bus}}_item   it = {{bus}}_item::type_id::create("reg_item");
    bit            is_wr = (rw.kind == UVM_WRITE);   // copy out of the ref arg before constraining
    uvm_reg_addr_t a     = rw.addr;
    if (!it.randomize() with { write == local::is_wr; addr == local::a; })
      `uvm_fatal("RAND", "reg2bus randomize() failed")
    if (rw.kind == UVM_WRITE) it.data = rw.data;
    return it;
  endfunction

  virtual function void bus2reg(uvm_sequence_item bus_item, ref uvm_reg_bus_op rw);
    {{bus}}_item it;
    if (!$cast(it, bus_item)) begin
      `uvm_fatal("CAST", "bus2reg: not a {{bus}}_item")
      return;
    end
    rw.kind   = it.write ? UVM_WRITE : UVM_READ;
    rw.addr   = it.addr;
    rw.data   = it.data;
    rw.status = it.err ? UVM_NOT_OK : UVM_IS_OK;
  endfunction
endclass

`endif // FTEL_{{IP}}_REG_ADAPTER_SVH
