// {{ip}}_scoreboard : predicts DUT outputs from DUT inputs + register state, compares in order.
// TODO({{IP}}): set the in/out types to the real data-path items and implement predict().
`ifndef FTEL_{{IP}}_SCOREBOARD_SVH
`define FTEL_{{IP}}_SCOREBOARD_SVH

`uvm_analysis_imp_decl(_in)
`uvm_analysis_imp_decl(_out)

class {{ip}}_scoreboard extends uvm_scoreboard;
  `uvm_component_utils({{ip}}_scoreboard)

  typedef {{bus}}_item in_t;    // TODO: stimulus-side item type
  typedef {{bus}}_item out_t;   // TODO: response/output-side item type

  uvm_analysis_imp_in  #(in_t,  {{ip}}_scoreboard) in_imp;
  uvm_analysis_imp_out #(out_t, {{ip}}_scoreboard) out_imp;
  {{ip}}_reg_block regmodel;     // read mirrored config here; never write through it
  out_t exp_q[$];
  int unsigned n_match, n_mismatch;

  function new(string name, uvm_component parent);
    super.new(name, parent);
    in_imp  = new("in_imp", this);
    out_imp = new("out_imp", this);
  endfunction

  // Reference model hook: push zero or more expected outputs for each input.
  virtual function void predict(in_t t);
    // TODO({{IP}}): model the data path. Example: exp_q.push_back(transform(t, regmodel.CTRL...));
  endfunction

  function void write_in(in_t t);
    predict(t);
  endfunction

  function void write_out(out_t t);
    out_t e;
    if (exp_q.size() == 0) begin
      `uvm_error("SB_UNEXP", {"unexpected DUT output: ", t.convert2string()})
      n_mismatch++;
      return;
    end
    e = exp_q.pop_front();
    if (!e.compare(t)) begin
      `uvm_error("SB_MISMATCH", $sformatf("\n  exp: %s\n  act: %s", e.convert2string(), t.convert2string()))
      n_mismatch++;
    end else n_match++;
  endfunction

  function void check_phase(uvm_phase phase);
    if (exp_q.size())
      `uvm_error("SB_LEFTOVER", $sformatf("%0d expected outputs never seen; first: %s",
                                          exp_q.size(), exp_q[0].convert2string()))
  endfunction

  function void report_phase(uvm_phase phase);
    `uvm_info("SB", $sformatf("matched=%0d mismatched=%0d", n_match, n_mismatch), UVM_LOW)
  endfunction
endclass

`endif // FTEL_{{IP}}_SCOREBOARD_SVH
