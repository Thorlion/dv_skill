// {{ip}} testbench file list. Paths relative to dv/. Order matters: interfaces, VIP, RAL, env, tests, tb.
+incdir+vip/{{bus}}_vip
+incdir+env/{{ip}}_env
+incdir+tests
+incdir+tb
// ---- RTL (TODO: point at the real RTL file list) ----
-f ../rtl/{{ip}}.f
// ---- VIP (interface assertions active with ASSERT_ON) ----
+define+ASSERT_ON
vip/{{bus}}_vip/ftel_{{bus}}_pkg.sv
// ---- TB interfaces + harness ----
tb/ftel_{{ip}}_probe_if.sv
tb/ftel_{{ip}}_harness.sv
tb/ftel_{{ip}}_harness_bind.sv
// ---- RAL + env + tests ----
env/{{ip}}_env/ftel_{{ip}}_ral_pkg.sv
env/{{ip}}_env/ftel_{{ip}}_env_pkg.sv
tests/ftel_{{ip}}_test_pkg.sv
// ---- SVA (owner: dv-sva-checker; uncomment when present) ----
// -f sva/ftel_{{ip}}_sva.f
tb/ftel_{{ip}}_tb_top.sv
