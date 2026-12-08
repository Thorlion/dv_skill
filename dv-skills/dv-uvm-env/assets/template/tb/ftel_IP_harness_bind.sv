// Bind the harness into every instance of {{dut}}. SVA binds live in dv/sva (owner: dv-sva-checker).
`ifndef FTEL_{{IP}}_HARNESS_BIND_SV
`define FTEL_{{IP}}_HARNESS_BIND_SV

bind {{dut}} {{ip}}_harness u_{{ip}}_harness (.*);

`endif // FTEL_{{IP}}_HARNESS_BIND_SV
