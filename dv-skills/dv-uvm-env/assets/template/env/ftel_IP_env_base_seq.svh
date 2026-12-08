// {{ip}}_env_base_seq : base of every {{IP}} sequence (owner: dv-uvm-env, ENV-07). dv-seq-builder extends it
// through {{ip}}_seq_base and calls ONLY these helper tasks and functions, directly (no macros), for:
//   register access ... reg_write / reg_read / field_write / field_read / field_set + update_regs / poll_field
//   waiting ........... wait_cycles / wait_for_signal                       (bounded, fail as SEQ_TIMEOUT)
//   quick checks ...... reg_read_check / reg_mirror_check / expect_signal / expect_eq   (fail as SEQ_CHECK)
//   spec gaps ......... spec_gap: report the observed outcome of a race whose winner the spec leaves undefined
//   randomize ......... check_randomize(obj.randomize() with {...}, "obj")              (fail as RAND)
// The class body holds extern prototypes only, so it reads as the helper API; definitions follow the class.
//
// Rules carried by this file:
//   * Sequences never drive interface signals. The only DUT signals they can see are the probe's monitor
//     clocking block, through the read-only modport {{ip}}_probe_if.mon_mp (no driver is reachable here).
//   * A SEQ_CHECK supplements the scoreboard/SVA/RAL check named in the testplan; it never replaces it.
//   * Root sequences are started by {{ip}}_base_test (+SEQ=<name>), which owns the objection. No sequence
//     raises or drops objections.
//   * IP -> SoC: nothing here uses a hierarchical path. Where the helpers get their cfg, register block, address
//     map, access path and clock is set by the `{{IP}}_SEQ_* macros in ftel_{{ip}}_port_macros.svh, used only in
//     this file. An SoC bench predefines them (or overrides resolve_handles()); sequences don't change.
`ifndef FTEL_{{IP}}_ENV_BASE_SEQ_SVH
`define FTEL_{{IP}}_ENV_BASE_SEQ_SVH

// Probe signals a sequence may wait on or expect. One literal per signal of {{ip}}_probe_if (mon_cb inputs).
// TODO({{IP}}): keep in step with {{ip}}_probe_if and sample_signal() below.
typedef enum {
  {{IP}}_SIG_STATE,
  {{IP}}_SIG_FIFO_LEVEL
} {{ip}}_sig_e;

class {{ip}}_env_base_seq extends uvm_sequence;
  `uvm_object_utils({{ip}}_env_base_seq)
  `uvm_declare_p_sequencer({{ip}}_vsequencer)

  // ---- handles, resolved in pre_start() by resolve_handles()
  {{ip}}_env_cfg               cfg;
  {{ip}}_reg_block             regmodel;
  virtual {{ip}}_probe_if.mon_mp probe_vif;   // read-only: monitor clocking block only

  // ---- routing (defaults from the port macros; a test or SoC sequence may still set them before start())
  uvm_reg_map                  reg_map;                      // null after resolve = the block's default map
  uvm_path_e                   reg_path = `{{IP}}_SEQ_REG_PATH;
  uvm_status_e                 status;

  function new(string name = "{{ip}}_env_base_seq");
    super.new(name);
  endfunction

  extern virtual task     pre_start();
  extern virtual function void resolve_handles();

  // ---- register access (RAL only; every call checks the bus status)
  extern task reg_write       (uvm_reg rg, uvm_reg_data_t data);
  extern task reg_read        (uvm_reg rg, output uvm_reg_data_t data);
  extern task field_write     (uvm_reg_field fld, uvm_reg_data_t data);
  extern task field_read      (uvm_reg_field fld, output uvm_reg_data_t data);
  extern function void field_set(uvm_reg_field fld, uvm_reg_data_t data);   // mirror only; then update_regs()
  extern task update_regs     ();                                            // writes only changed registers
  extern task poll_field      (uvm_reg_field fld, uvm_reg_data_t value,
                               int unsigned max_cycles = 10000, int unsigned interval = 10);

  // ---- waiting (bounded; timeout = uvm_fatal SEQ_TIMEOUT)
  extern task wait_cycles     (int unsigned n);
  extern task wait_for_signal ({{ip}}_sig_e sig, uvm_reg_data_t value, int unsigned max_cycles = 10000);

  // ---- read-only DUT view (probe monitor clocking block)
  extern virtual function uvm_reg_data_t sample_signal({{ip}}_sig_e sig);

  // ---- quick checks (uvm_error SEQ_CHECK "<VPlan_ID>: expected ... got ...")
  extern task reg_mirror_check(uvm_reg rg);                                  // RAL mirror compare (ID RAL_CHECK)
  extern task reg_read_check  (uvm_reg_field fld, uvm_reg_data_t exp, string vplan_id);
  extern task expect_signal   ({{ip}}_sig_e sig, uvm_reg_data_t exp, string vplan_id);
  extern function bit expect_eq(string what, uvm_reg_data_t actual, uvm_reg_data_t exp, string vplan_id);

  // ---- race whose priority the spec does not define (REQ-RACE-NNN = UNSPECIFIED): report, never judge
  extern function void spec_gap(string req_id, string observed);

  // ---- randomize-or-die: check_randomize(cfg_item.randomize() with { parity == 2; }, "cfg_item");
  extern function void check_randomize(int ok, string what);

  // ---- internal
  extern protected function void check_status(string op, string what);
endclass

// =====================================================================================================
// Definitions
// =====================================================================================================

task {{ip}}_env_base_seq::pre_start();
  super.pre_start();
  resolve_handles();
endtask

// Handles come from the port macros (IP default: the env's vsequencer cfg). An SoC bench predefines the macros,
// or overrides this function, instead of editing sequences.
function void {{ip}}_env_base_seq::resolve_handles();
  if (cfg == null) cfg = `{{IP}}_SEQ_CFG;
  if (cfg == null) `uvm_fatal("SEQ_CFG", "no {{ip}}_env_cfg on the vsequencer")
  if (regmodel == null) regmodel = `{{IP}}_SEQ_REGMODEL;
  if (regmodel == null) `uvm_fatal("SEQ_CFG", "no register model (cfg.has_ral = 0?)")
  if (reg_map == null) reg_map = `{{IP}}_SEQ_REG_MAP;
  probe_vif = cfg.probe_vif;
  if (probe_vif == null) `uvm_fatal("SEQ_CFG", "cfg.probe_vif is null (registered by {{ip}}_harness, ENV-01)")
endfunction

function void {{ip}}_env_base_seq::check_status(string op, string what);
  if (status != UVM_IS_OK)
    `uvm_error("SEQ_CSR", $sformatf("%s %s returned %s", op, what, status.name()))
endfunction

// ---- register access ---------------------------------------------------------------------------------
task {{ip}}_env_base_seq::reg_write(uvm_reg rg, uvm_reg_data_t data);
  rg.write(status, data, .path(reg_path), .map(reg_map), .parent(this));
  check_status("write", $sformatf("%s=0x%0h", rg.get_full_name(), data));
endtask

task {{ip}}_env_base_seq::reg_read(uvm_reg rg, output uvm_reg_data_t data);
  rg.read(status, data, .path(reg_path), .map(reg_map), .parent(this));
  check_status("read", rg.get_full_name());
endtask

task {{ip}}_env_base_seq::field_write(uvm_reg_field fld, uvm_reg_data_t data);
  fld.write(status, data, .path(reg_path), .map(reg_map), .parent(this));
  check_status("write", $sformatf("%s=0x%0h", fld.get_full_name(), data));
endtask

task {{ip}}_env_base_seq::field_read(uvm_reg_field fld, output uvm_reg_data_t data);
  fld.read(status, data, .path(reg_path), .map(reg_map), .parent(this));
  check_status("read", fld.get_full_name());
endtask

function void {{ip}}_env_base_seq::field_set(uvm_reg_field fld, uvm_reg_data_t data);
  fld.set(data);
endfunction

// Per register (uvm_reg_block::update has no map argument), so reg_map is honoured at SoC level too.
task {{ip}}_env_base_seq::update_regs();
  uvm_reg regs[$];
  regmodel.get_registers(regs);
  foreach (regs[i]) begin
    if (!regs[i].needs_update()) continue;
    regs[i].update(status, .path(reg_path), .map(reg_map), .parent(this));
    check_status("update", regs[i].get_full_name());
  end
endtask

task {{ip}}_env_base_seq::poll_field(uvm_reg_field fld, uvm_reg_data_t value,
                                     int unsigned max_cycles, int unsigned interval);
  uvm_reg_data_t v;
  if (interval == 0) interval = 1;
  for (int unsigned waited = 0; waited <= max_cycles; waited += interval) begin
    field_read(fld, v);
    if (v == value) return;
    wait_cycles(interval);
  end
  `uvm_fatal("SEQ_TIMEOUT", $sformatf("%s never became 0x%0h within %0d cycles (last 0x%0h)",
                                      fld.get_full_name(), value, max_cycles, v))
endtask

// ---- waiting ------------------------------------------------------------------------------------------
task {{ip}}_env_base_seq::wait_cycles(int unsigned n);
  repeat (n) @(`{{IP}}_SEQ_CLK);
endtask

task {{ip}}_env_base_seq::wait_for_signal({{ip}}_sig_e sig, uvm_reg_data_t value, int unsigned max_cycles);
  for (int unsigned i = 0; i <= max_cycles; i++) begin
    if (sample_signal(sig) == value) return;
    @(`{{IP}}_SEQ_CLK);
  end
  `uvm_fatal("SEQ_TIMEOUT", $sformatf("%s never became 0x%0h within %0d cycles (last 0x%0h)",
                                      sig.name(), value, max_cycles, sample_signal(sig)))
endtask

// ---- read-only DUT view -------------------------------------------------------------------------------
// The one place a probe signal name maps to the interface. Reads the monitor clocking block (sampled
// values), so there is no race with the DUT and nothing here can drive.
function uvm_reg_data_t {{ip}}_env_base_seq::sample_signal({{ip}}_sig_e sig);
  case (sig)
    {{IP}}_SIG_STATE:      return probe_vif.mon_cb.state;
    {{IP}}_SIG_FIFO_LEVEL: return probe_vif.mon_cb.fifo_level;
    default: `uvm_fatal("SEQ_CFG", $sformatf("sample_signal: %s has no probe mapping", sig.name()))
  endcase
  return '0;
endfunction

// ---- quick checks -------------------------------------------------------------------------------------
task {{ip}}_env_base_seq::reg_mirror_check(uvm_reg rg);
  rg.mirror(status, UVM_CHECK, .path(reg_path), .map(reg_map), .parent(this));
  check_status("mirror", rg.get_full_name());
endtask

task {{ip}}_env_base_seq::reg_read_check(uvm_reg_field fld, uvm_reg_data_t exp, string vplan_id);
  uvm_reg_data_t v;
  field_read(fld, v);
  void'(expect_eq(fld.get_full_name(), v, exp, vplan_id));
endtask

task {{ip}}_env_base_seq::expect_signal({{ip}}_sig_e sig, uvm_reg_data_t exp, string vplan_id);
  @(`{{IP}}_SEQ_CLK);                       // compare a freshly sampled value
  void'(expect_eq(sig.name(), sample_signal(sig), exp, vplan_id));
endtask

function bit {{ip}}_env_base_seq::expect_eq(string what, uvm_reg_data_t actual, uvm_reg_data_t exp,
                                            string vplan_id);
  if (actual == exp) begin
    `uvm_info("SEQ_CHECK", $sformatf("%s: %s == 0x%0h ok", vplan_id, what, exp), UVM_HIGH)
    return 1;
  end
  `uvm_error("SEQ_CHECK", $sformatf("%s: expected %s=0x%0h got 0x%0h", vplan_id, what, exp, actual))
  return 0;
endfunction

function void {{ip}}_env_base_seq::spec_gap(string req_id, string observed);
  `uvm_warning("SPEC_GAP", $sformatf("%s: the spec does not define which operation wins; observed %s",
                                     req_id, observed))
endfunction

function void {{ip}}_env_base_seq::check_randomize(int ok, string what);
  if (!ok) `uvm_fatal("RAND", $sformatf("%s: randomize() failed for %s", get_full_name(), what))
endfunction

`endif // FTEL_{{IP}}_ENV_BASE_SEQ_SVH
