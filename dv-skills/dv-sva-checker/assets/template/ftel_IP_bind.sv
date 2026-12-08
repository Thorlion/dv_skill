// ftel_{{ip}}_bind.sv : binds the IP checkers (owner: dv-sva-checker). Compile after RTL, with +define+ASSERT_ON.
// Bus-protocol assertions are inside the VIP interfaces and need no bind.
`ifndef FTEL_{{IP}}_BIND_SV
`define FTEL_{{IP}}_BIND_SV

`ifndef SYNTHESIS
`ifdef ASSERT_ON
bind {{dut}} {{ip}}_sva #(.DEPTH(4), .RST_ACTIVE_LOW(1)) u_{{ip}}_sva (.*);
`endif
`endif

`endif // FTEL_{{IP}}_BIND_SV
