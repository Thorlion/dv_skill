// {{proto}}_item : one {{PROTO}} transfer. Used by master (request), slave (response) and monitor.
`ifndef FTEL_{{PROTO}}_ITEM_SVH
`define FTEL_{{PROTO}}_ITEM_SVH

class {{proto}}_item extends uvm_sequence_item;
  `uvm_object_utils({{proto}}_item)

  // ---- transfer content ----
  rand bit                 write;
  rand bit [ADDR_W-1:0]    addr;
  rand bit [DATA_W-1:0]    data;        // wdata for writes, rdata for reads
  rand bit                 err;         // slave response error
  // ---- timing knobs (not compared) ----
  rand int unsigned        delay;       // master: idle cycles before asserting valid
  rand int unsigned        wait_cycles; // slave: cycles between seeing valid and asserting ready
                                        // monitor: measured wait cycles
  bit                      aborted;     // set by a driver when reset interrupted this item (not compared)

  constraint c_delay_soft { soft delay       dist {0 := 60, [1:3] := 30, [4:16] := 10}; }
  constraint c_wait_soft  { soft wait_cycles dist {0 := 60, [1:3] := 30, [4:16] := 10}; }
  constraint c_err_soft   { soft err == 1'b0; }

  function new(string name = "{{proto}}_item");
    super.new(name);
  endfunction

  virtual function void do_copy(uvm_object rhs);
    {{proto}}_item r;
    if (!$cast(r, rhs)) `uvm_fatal("CAST", "do_copy: wrong type")
    super.do_copy(rhs);
    write = r.write; addr = r.addr; data = r.data; err = r.err;
    delay = r.delay; wait_cycles = r.wait_cycles; aborted = r.aborted;
  endfunction

  // Compares protocol content only; timing knobs are intentionally excluded.
  virtual function bit do_compare(uvm_object rhs, uvm_comparer comparer);
    {{proto}}_item r;
    if (!$cast(r, rhs)) return 0;
    return super.do_compare(rhs, comparer) &&
           write == r.write && addr == r.addr && data == r.data && err == r.err;
  endfunction

  virtual function string convert2string();
    return $sformatf("%s addr=0x%0h data=0x%0h err=%0b delay=%0d wait=%0d%s",
                     write ? "WR" : "RD", addr, data, err, delay, wait_cycles, aborted ? " ABORTED" : "");
  endfunction
endclass

`endif // FTEL_{{PROTO}}_ITEM_SVH
