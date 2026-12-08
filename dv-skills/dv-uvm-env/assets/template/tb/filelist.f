// {{ip}} testbench file list. Paths relative to dv/. Order matters: interfaces, VIP, RAL, env, tests, tb.
+incdir+vip/{{bus}}_vip
+incdir+env/{{ip}}_env
+incdir+tests
+incdir+tb
// ---- RTL (TODO: point at the real RTL file list) ----
-f ../rtl/{{ip}}.f
// ---- VIP (interface assertions active with ASSERT_ON) ----
+define+ASSERT_ON
vip/{{bus}}_vip/{{bus}}_pkg.sv
// ---- TB interfaces + harness ----
tb/{{ip}}_probe_if.sv
tb/{{ip}}_harness.sv
tb/{{ip}}_harness_bind.sv
// ---- RAL + env + tests ----
env/{{ip}}_env/{{ip}}_ral_pkg.sv
env/{{ip}}_env/{{ip}}_env_pkg.sv
tests/{{ip}}_test_pkg.sv
// ---- SVA (owner: dv-sva-checker; uncomment when present) ----
// -f sva/{{ip}}_sva.f
tb/{{ip}}_tb_top.sv
