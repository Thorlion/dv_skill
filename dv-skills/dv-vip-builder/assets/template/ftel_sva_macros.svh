// ftel_sva_macros.svh : assertion/cover macros shared by VIP interface checks and dv/sva IP checkers.
// Master copy: dv/sva/ftel_sva_macros.svh (owner: dv-sva-checker). Each VIP keeps an identical copy
// (same include guard), so whichever is compiled first defines the macros.
// Fixed log tags make results simulator-independent:
//   SVA_FAIL <label> <scope> t=<time> <values>   on any assertion/assumption failure (gates treat it as an error)
//   SVA_COVER_HIT <label> <scope>                on the FIRST non-vacuous match of each cover
// MSG is a string expression with the failing signal values, built from $sampled() values, e.g.
//   $sformatf("valid=%0b ready=%0b", $sampled(valid), $sampled(ready))
`ifndef FTEL_SVA_MACROS_SVH
`define FTEL_SVA_MACROS_SVH

`define SVA_ASSERT(NAME, PROP, MSG) \
  NAME: assert property (PROP) else $error("SVA_FAIL %s %m t=%0t %s", `"NAME`", $time, MSG);

`define SVA_ASSUME(NAME, PROP, MSG) \
  NAME: assume property (PROP) else $error("SVA_FAIL %s %m t=%0t %s", `"NAME`", $time, MSG);

// Write covers as sequences (antecedent ##0 consequent), never with |-> / |=>, so a hit is a real occurrence.
`define SVA_COVER(NAME, PROP) \
  bit NAME``__hit = 1'b0; \
  NAME: cover property (PROP) begin \
    if (!NAME``__hit) $display("SVA_COVER_HIT %s %m", `"NAME`"); \
    NAME``__hit = 1'b1; \
  end

`endif // FTEL_SVA_MACROS_SVH
