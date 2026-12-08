// {{ip}}_env_cfg : the ONLY place topology is decided (ENV-02). The env reads these flags; nothing else.
`ifndef FTEL_{{IP}}_ENV_CFG_SVH
`define FTEL_{{IP}}_ENV_CFG_SVH

class {{ip}}_env_cfg extends uvm_object;
  `uvm_object_utils({{ip}}_env_cfg)

  // CSR bus agent (DUT is the slave; the env drives as master). is_active lives in csr_agent_cfg.
  {{bus}}_cfg          csr_agent_cfg;
  virtual {{bus}}_if   csr_vif;            // from the bound harness via config_db (ENV-01)
  // TODO({{IP}}): add one agent cfg + vif per additional DUT interface (data path, IRQ, …)
  virtual {{ip}}_probe_if.mon_mp probe_vif; // probe from the harness, read-only modport (mandatory).
                                           // Used by env coverage and base-sequence helpers; never by
                                           // the scoreboard (ENV-05, ENV-07).

  bit                  has_scoreboard = 1;
  bit                  has_coverage   = 1; // env-level coverage ({{ip}}_env_cov) only; VIP protocol
                                           // coverage is always on and is not controlled here
  bit                  has_ral        = 1; // register model, adapter, predictor (0 = SoC passive use)
  bit                  has_reg_coverage = 0; // uvm_reg field coverage (only with has_ral)
  {{ip}}_reg_block     regmodel;           // created by env if null (an SoC env may pass its sub-block)
  time                 reset_timeout = 10us;

  function new(string name = "{{ip}}_env_cfg");
    super.new(name);
    csr_agent_cfg = {{bus}}_cfg::type_id::create("csr_agent_cfg");
    csr_agent_cfg.role = {{BUS}}_MASTER;
  endfunction

  // Passive SoC reuse: observe and check only.
  function void make_passive();
    csr_agent_cfg.is_active = UVM_PASSIVE;
  endfunction
endclass

`endif // FTEL_{{IP}}_ENV_CFG_SVH
