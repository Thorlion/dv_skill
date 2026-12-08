// ftel_{{proto}}_if_sva.svh : protocol assertions + covers, included INSIDE {{proto}}_if (owner: dv-vip-builder;
// dv-sva-checker may modify this file). Protocol rules only: handshake, stability, legal encodings,
// X-checks while valid. No DUT-specific behaviour (VIP-04).
// Active in every agent mode (active or passive), because they live in the interface, not the agent (VIP-02).
// TODO({{PROTO}}): one assertion (+ companion cover) per rule listed in the header of ftel_{{proto}}_if.sv.
`ifndef FTEL_{{PROTO}}_IF_SVA_SVH
`define FTEL_{{PROTO}}_IF_SVA_SVH

`ifndef SYNTHESIS
`ifdef ASSERT_ON
  clocking sva_cb @(posedge clk); endclocking
  default clocking sva_cb;
  default disable iff (rst_active);

  // SPEC: {{PROTO}} spec §<x.y> valid stays high until ready
  `SVA_ASSERT(a_valid_held, valid && !ready |=> valid,
              $sformatf("valid dropped before ready (addr=0x%0h)", $sampled(addr)))
  `SVA_COVER(c_valid_held, valid && !ready ##1 valid)

  // SPEC: {{PROTO}} spec §<x.y> request payload stable while waiting for ready
  `SVA_ASSERT(a_payload_stable, valid && !ready |=> $stable({write, addr, wdata}),
              $sformatf("write=%0b addr=0x%0h wdata=0x%0h changed while waiting", $sampled(write), $sampled(addr), $sampled(wdata)))
  `SVA_COVER(c_payload_stable, valid && !ready ##1 valid && $stable({write, addr, wdata}))

  // SPEC: {{PROTO}} spec §<x.y> ready only in response to valid
  `SVA_ASSERT(a_ready_needs_valid, ready |-> valid,
              $sformatf("ready=%0b valid=%0b", $sampled(ready), $sampled(valid)))
  `SVA_COVER(c_ready_needs_valid, ready ##0 valid)

  // SPEC: {{PROTO}} spec §<x.y> no X/Z on control while valid
  `SVA_ASSERT(a_no_x_ctrl, valid |-> !$isunknown({write, addr}),
              $sformatf("write=%b addr=%h", $sampled(write), $sampled(addr)))
  `SVA_COVER(c_no_x_ctrl, valid ##0 !$isunknown({write, addr}))

  // SPEC: {{PROTO}} spec §<x.y> back-to-back transfers are legal
  `SVA_COVER(c_back_to_back, valid && ready ##1 valid && ready)
`endif
`endif

`endif // FTEL_{{PROTO}}_IF_SVA_SVH
