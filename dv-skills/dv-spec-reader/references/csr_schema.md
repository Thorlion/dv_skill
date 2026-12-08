# csr.json schema (v1.1)

`csr.json` is the single source of truth for registers in the DV pipeline. `dv-uvm-env` generates the
UVM RAL from it, and `dv-testplan` traces every register to testplan rows.

## Names: `spec_name` + `sv_name` (SPEC-03)

Every block, register, field and memory carries two names:

| Key | Content | Used by |
|-----|---------|---------|
| `spec_name` | the name **exactly** as written in the spec: case, hyphens, typos and all (`"TX-CTRL"`, `"TxEn"`) | testplan references, reports, debug, open questions |
| `sv_name` | a legal SystemVerilog identifier derived from it (`"TX_CTRL"`, `"TxEn"`) | generated RAL classes/handles, SVA labels |

Derive `sv_name` mechanically: replace each illegal character with `_`, prefix `_` if it starts with a
digit, and append `_r`/`_f` if it collides with an SV keyword. Keep the case. If `spec_name` is already legal, both are identical.
Never "clean up" `spec_name`.

## Top level

```json
{
  "schema_version": "1.1",
  "block": {
    "spec_name": "UART", "sv_name": "uart",
    "base_address": "0x40001000",   // informational; RAL map uses offsets
    "addr_width": 12,               // bits of byte address decoded by the block
    "data_width": 32,               // bus/register width in bits (8, 16, 32, 64)
    "endianness": "little",         // "little" | "big"
    "spec": "UART IP Spec rev 1.3",
    "source": "p.40 §5"
  },
  "registers": [ ... ],
  "memories": [ ... ]               // optional
}
```

## Register

```json
{
  "spec_name": "TX-CTRL", "sv_name": "TX_CTRL",
  "offset": "0x000",            // byte offset, hex string, aligned to data_width/8
  "width": 32,                  // optional; defaults to block.data_width
  "reset": "0x00000004",        // optional; if present must equal field composition
  "desc": "Transmit control",
  "spec_ref": ["REQ-CTRL-001"],  // optional list (or single string) of REQ IDs
  "source": "p.41 §5.2 Table 5-2",
  "array": {"count": 4, "stride": "0x4"},  // optional: replicated register
  "notes": "",
  "fields": [ ... ]
}
```

## Field

```json
{
  "spec_name": "En", "sv_name": "En",
  "lsb": 0,
  "width": 1,
  "access": "RW",         // UVM access policy, or null if the spec is silent/contradictory
  "reset": "0x0",         // hex string <= width bits, or null if the spec is silent/contradictory
  "volatile": false,      // REQUIRED tag: true if hardware can change the value
  "enum": {"IDLE": 0, "BUSY": 1},   // optional encoding
  "desc": "Enable",
  "spec_ref": "REQ-CTRL-001",
  "source": "p.41 §5.2",
  "notes": ""
}
```

Reserved bits are omitted. Never create fields named RSVD/RESERVED.

## Citations (SPEC-01)

`source` on every block, register, field and memory, with **page and section**:
`"p.42 §4.3.2"`, optionally followed by a table/figure (`"p.42 §4.3.2 Table 4-7"`). If the document has no
section numbers, cite the nearest heading in quotes: `'p.42 "TX Control"'`. A field inherits nothing: give it
its own `source` (it may repeat the register's).

## Unknown or contradictory values (SPEC-02)

* The spec doesn't give the value → `null`.
* The spec gives two different values (the table says RO, the text says W1C) → `null`. Don't pick one.
* Every `null` gets a `notes` entry quoting what the spec says (with citations), and an item in the
  *Open questions* section of `spec_summary.md` that names the field by its `spec_name`.
* `check_csr.py` fails if a `null` field isn't named in the Open questions section. `gen_ral.py` refuses to
  generate until it is resolved, so the designer's answer is needed before RAL bring-up.

## The `volatile` tag (SPEC-05, critical for RAL)

Tag **every** field with `"volatile": true/false`. True for anything hardware can change: status bits,
counters, FIFO levels, interrupt flags (W1C/RC/RS), self-clearing command bits, and values sampled from pins.
The RAL generator turns `volatile: true` into a field the RAL mirror doesn't compare, so `uvm_reg_hw_reset_seq`
and `uvm_reg_bit_bash_seq` don't false-fail on correct RTL. A missing tag is a warning, and a
W1C/RC field without `volatile: true` is a warning too.

## Allowed access policies (UVM 1.2 / IEEE 1800.2)

`RO RW RC RS WRC WRS WC WS WSRC WCRS W1C W1S W1T W0C W0S W0T W1SRC W1CRS W0SRC W0CRS WO WOC WOS W1 WO1 NOACCESS`

| Spec says | Policy |
|-----------|--------|
| read/write | RW |
| read-only, status | RO (+ `volatile: true` if HW-updated) |
| write-1-to-clear, sticky interrupt status | W1C (+ `volatile: true`) |
| write-1-to-set | W1S |
| clear-on-read | RC (+ `volatile: true`) |
| write-only, reads return 0 | WO |
| self-clearing command bit | WO or W1S with `volatile: true`; describe in `notes` |
| write-once | W1 |
| nothing said / contradictory | `null` + open question |

## Memories (optional)

```json
{"spec_name": "RXBUF", "sv_name": "RXBUF", "offset": "0x800", "size": 256, "width": 32, "access": "RW", "source": "p.50 §5.6"}
```
`size` is the number of entries; span = size × width/8 bytes.

## Rules enforced by check_csr.py

1. `schema_version`, block `sv_name`, `data_width`, `addr_width` present.
2. `spec_name` present; `sv_name` a legal SV identifier, not a keyword; both unique per scope.
3. `offset % (data_width/8) == 0`; arrays: stride ≥ register byte size and aligned.
4. Register byte ranges (arrays expanded, memories included) do not overlap and fit in `2**addr_width`.
5. Every field: `lsb ≥ 0`, `width ≥ 1`, `lsb + width ≤ register width`; no two fields share a bit.
6. Field reset fits in `width` bits; register `reset` (if given) equals the OR of `field.reset << lsb`.
7. Access policy is in the allowed list, or `null`.
8. `source` cites page and section (fields, registers, memories) and REQ rows in spec_summary.md do too.
9. Every `null` access/reset is named in the Open questions section; every `spec_ref` exists; REQ IDs are unique.

Warnings: missing `volatile` tag, W1C/RC not volatile, RW marked volatile, register without `spec_ref`,
unresolved values (listed so the hand-off shows them), legacy single `name` keys.
