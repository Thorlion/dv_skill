// Atomic sequences only. Scenario / DUT-aware sequences belong to dv-seq-builder.
`ifndef FTEL_{{PROTO}}_SEQ_LIB_SVH
`define FTEL_{{PROTO}}_SEQ_LIB_SVH

// ----------------------------------------------------------------- master side
class {{proto}}_master_base_seq extends uvm_sequence #({{proto}}_item);
  `uvm_object_utils({{proto}}_master_base_seq)
  function new(string name = "{{proto}}_master_base_seq"); super.new(name); endfunction
endclass

// Single write. Set addr/data before start(), or randomize.
class {{proto}}_write_seq extends {{proto}}_master_base_seq;
  `uvm_object_utils({{proto}}_write_seq)
  rand bit [ADDR_W-1:0] addr;
  rand bit [DATA_W-1:0] data;
  bit                   err;   // response
  function new(string name = "{{proto}}_write_seq"); super.new(name); endfunction
  task body();
    req = {{proto}}_item::type_id::create("req");
    start_item(req);
    if (!req.randomize() with { write == 1; addr == local::addr; data == local::data; })
      `uvm_fatal("RAND", "write_seq item randomize() failed")
    finish_item(req);
    err = req.err;
  endtask
endclass

// Single read; result in .data / .err after start() returns.
class {{proto}}_read_seq extends {{proto}}_master_base_seq;
  `uvm_object_utils({{proto}}_read_seq)
  rand bit [ADDR_W-1:0] addr;
  bit  [DATA_W-1:0]     data;
  bit                   err;
  function new(string name = "{{proto}}_read_seq"); super.new(name); endfunction
  task body();
    req = {{proto}}_item::type_id::create("req");
    start_item(req);
    if (!req.randomize() with { write == 0; addr == local::addr; })
      `uvm_fatal("RAND", "read_seq item randomize() failed")
    finish_item(req);
    data = req.data;
    err  = req.err;
  endtask
endclass

// N random transfers; b2b=1 forces zero idle cycles (back-to-back stress).
class {{proto}}_rand_seq extends {{proto}}_master_base_seq;
  `uvm_object_utils({{proto}}_rand_seq)
  rand int unsigned num_txn;
  bit               b2b;
  constraint c_num { soft num_txn inside {[20:100]}; }
  function new(string name = "{{proto}}_rand_seq"); super.new(name); endfunction
  task body();
    repeat (num_txn) begin
      req = {{proto}}_item::type_id::create("req");
      start_item(req);
      if (!req.randomize() with { b2b -> delay == 0; })
        `uvm_fatal("RAND", "rand_seq item randomize() failed")
      finish_item(req);
    end
  endtask
endclass

// ----------------------------------------------------------------- slave side
// Reactive base: waits for each observed request, builds a response, sends it to the slave driver.
// Runs forever: start it with fork/join_none and no objection.
class {{proto}}_slave_base_seq extends uvm_sequence #({{proto}}_item);
  `uvm_object_utils({{proto}}_slave_base_seq)
  `uvm_declare_p_sequencer({{proto}}_slave_sequencer)
  function new(string name = "{{proto}}_slave_base_seq"); super.new(name); endfunction

  task body();
    {{proto}}_item obs, rsp;
    forever begin
      p_sequencer.req_fifo.get(obs);
      rsp = {{proto}}_item::type_id::create("rsp");
      start_item(rsp);
      build_response(obs, rsp);
      finish_item(rsp);
    end
  endtask

  // Override to model a different responder. Default: random data, no error.
  virtual function void build_response({{proto}}_item obs, {{proto}}_item rsp);
    if (!rsp.randomize() with { write == obs.write; addr == obs.addr; })
      `uvm_fatal("RAND", "slave response randomize() failed")
    if (obs.write) rsp.data = obs.data;
  endfunction
endclass

// Memory responder: writes are stored, reads return stored data (random for unwritten addresses).
class {{proto}}_slave_mem_seq extends {{proto}}_slave_base_seq;
  `uvm_object_utils({{proto}}_slave_mem_seq)
  bit [DATA_W-1:0] mem [bit [ADDR_W-1:0]];
  int unsigned     err_pct = 0;   // % of responses flagged err
  function new(string name = "{{proto}}_slave_mem_seq"); super.new(name); endfunction

  virtual function void build_response({{proto}}_item obs, {{proto}}_item rsp);
    super.build_response(obs, rsp);
    rsp.err = ($urandom_range(99) < err_pct);
    if (obs.write) begin
      if (!rsp.err) mem[obs.addr] = obs.data;
    end else if (mem.exists(obs.addr)) begin
      rsp.data = mem[obs.addr];
    end
  endfunction
endclass

`endif // FTEL_{{PROTO}}_SEQ_LIB_SVH
