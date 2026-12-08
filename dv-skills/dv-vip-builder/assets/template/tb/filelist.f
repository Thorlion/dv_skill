// Run from <proto>_vip/tb/. Add +define+{{PROTO}}_ADDR_W=<n> / {{PROTO}}_DATA_W=<n> to override widths.
+define+ASSERT_ON
+incdir+..
+incdir+.
../{{proto}}_pkg.sv
{{proto}}_loopback_pkg.sv
{{proto}}_loopback_top.sv
