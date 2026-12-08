// Run from <proto>_vip/tb/. Add +define+{{PROTO}}_ADDR_W=<n> / {{PROTO}}_DATA_W=<n> to override widths.
+define+ASSERT_ON
+incdir+..
+incdir+.
../ftel_{{proto}}_pkg.sv
ftel_{{proto}}_loopback_pkg.sv
ftel_{{proto}}_loopback_top.sv
