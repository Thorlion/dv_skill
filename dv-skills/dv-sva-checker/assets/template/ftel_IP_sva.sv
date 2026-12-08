// ftel_{{ip}}_sva.sv : white-box assertions for {{dut}} (owner: dv-sva-checker), bound by ftel_{{ip}}_bind.sv.
// DUT invariants only: FSM legality, FIFO overflow/underflow, latency bounds, CSR-to-output behaviour.
// Bus-protocol rules live in the VIP interface (ftel_<proto>_if_sva.svh); don't duplicate them here (SVA-04).
// Labels carry the VPlan_ID or Spec_Ref they verify (SVA-05):  a_VP_0004_<rule> / c_VP_0004_<rule>
// Every implication assertion has a companion cover c_<same suffix> (SVA-03).
// TODO({{IP}}): replace the example ports/properties with real ones from spec_summary.md + RTL.
`ifndef FTEL_{{IP}}_SVA_SV
`define FTEL_{{IP}}_SVA_SV

`ifndef SYNTHESIS
`ifdef ASSERT_ON
`include "ftel_sva_macros.svh"

module {{ip}}_sva #(
  parameter int DEPTH          = 4,
  parameter bit RST_ACTIVE_LOW = 1    // match {{dut}}'s reset polarity (spec_summary.md §2); never assume
) (
  input logic        clk,
  input logic        rst_n,        // DUT reset port (name as in RTL)
  input logic        valid,        // DUT port
  input logic        ready,        // DUT port
  input logic [7:0]  state_q,      // DUT internal (white-box)
  input logic [15:0] fifo_cnt_q    // DUT internal (white-box)
);
  wire rst_asserted = RST_ACTIVE_LOW ? !rst_n : rst_n;

  default clocking cb @(posedge clk); endclocking   // SVA-02: module-wide clock (DUT clock domain)
  default disable iff (rst_asserted);               // SVA-02: module-wide reset, polarity from the parameter

  // REQ-FIFO-001 VP-0006: FIFO level never exceeds DEPTH
  `SVA_ASSERT(a_VP_0006_fifo_le_depth, fifo_cnt_q <= DEPTH,
              $sformatf("fifo_cnt_q=%0d DEPTH=%0d", $sampled(fifo_cnt_q), DEPTH))
  `SVA_COVER(c_VP_0006_fifo_full, fifo_cnt_q == DEPTH)
  // REQ-FIFO-001 VP-0006: FIFO drains after being full
  `SVA_COVER(c_VP_0006_fifo_empty_after_full, fifo_cnt_q == DEPTH ##[1:$] fifo_cnt_q == 0)

  // REQ-CTRL-001 VP-0004: a request is accepted within 8 cycles
  `SVA_ASSERT(a_VP_0004_valid_gets_ready, valid && !ready |-> ##[1:8] ready,
              $sformatf("valid=%0b ready=%0b state_q=0x%0h", $sampled(valid), $sampled(ready), $sampled(state_q)))
  `SVA_COVER(c_VP_0004_valid_gets_ready, valid && !ready ##[1:8] ready)

  // REQ-RST-001 VP-0001: state is IDLE (0) in the first cycle after reset
  `SVA_ASSERT(a_VP_0001_idle_after_reset, $fell(rst_asserted) |-> state_q == 8'h0,
              $sformatf("state_q=0x%0h", $sampled(state_q)))
  `SVA_COVER(c_VP_0001_idle_after_reset, $fell(rst_asserted) ##0 state_q == 8'h0)

  // REQ-RST-001 VP-0001: no X on control state once out of reset
  `SVA_ASSERT(a_VP_0001_no_x_state, !$isunknown(state_q),
              $sformatf("state_q=%b", $sampled(state_q)))
endmodule

`endif
`endif

`endif // FTEL_{{IP}}_SVA_SV
