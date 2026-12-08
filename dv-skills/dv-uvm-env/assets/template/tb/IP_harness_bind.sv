// Bind the harness into every instance of {{dut}}. SVA binds live in dv/sva (owner: dv-sva-checker).
bind {{dut}} {{ip}}_harness u_{{ip}}_harness (.*);
