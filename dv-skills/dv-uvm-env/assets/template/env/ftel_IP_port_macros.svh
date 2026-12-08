// ftel_{{ip}}_port_macros.svh : IP -> SoC porting switches of the {{IP}} base sequence (owner: dv-uvm-env, ENV-07).
// These macros are used ONLY inside ftel_{{ip}}_env_base_seq.svh, to decide where the helper tasks get their
// handles and how they reach the DUT. Sequences never use them: they call the helper tasks and functions
// (reg_write, wait_cycles, wait_for_signal, reg_read_check, ...) directly (SEQ-07).
//
// IP bench: the defaults below. SoC bench: predefine any of them in an override file compiled BEFORE
// ftel_{{ip}}_env_pkg.sv (each one is `ifndef-guarded), e.g.
//   `define {{IP}}_SEQ_REG_MAP   regmodel.get_parent().get_map_by_name("soc_map")
// and every IP sequence ports unchanged, because only the helpers' bodies change.
`ifndef FTEL_{{IP}}_PORT_MACROS_SVH
`define FTEL_{{IP}}_PORT_MACROS_SVH

// Where the base sequence finds its env cfg (IP: the env's virtual sequencer).
`ifndef {{IP}}_SEQ_CFG
  `define {{IP}}_SEQ_CFG          p_sequencer.cfg
`endif

// Which register block the helpers use (IP: the env's own block; SoC: the sub-block inside the SoC model).
`ifndef {{IP}}_SEQ_REGMODEL
  `define {{IP}}_SEQ_REGMODEL     cfg.regmodel
`endif

// Address map for every RAL access (null = the block's default map; SoC: the map of the SoC CPU bus).
`ifndef {{IP}}_SEQ_REG_MAP
  `define {{IP}}_SEQ_REG_MAP      null
`endif

// Frontdoor or backdoor by default.
`ifndef {{IP}}_SEQ_REG_PATH
  `define {{IP}}_SEQ_REG_PATH     UVM_DEFAULT_PATH
`endif

// Clock edge wait_cycles / wait_for_signal count (IP: the probe's monitor clocking block).
`ifndef {{IP}}_SEQ_CLK
  `define {{IP}}_SEQ_CLK          probe_vif.mon_cb
`endif

`endif // FTEL_{{IP}}_PORT_MACROS_SVH
