# Protocol notes: rules to implement, check and cover

Always defer to the protocol spec the user provides (revision matters). These are the rules
most often missed. Each bullet should become a monitor check and/or a coverpoint.

## Contents
1. APB (APB3 / APB4)
2. AXI4 / AXI4-Lite
3. AHB-Lite
4. SPI
5. I2C
6. Custom protocols

---

## 1. APB (AMBA APB3/APB4)
Signals: PCLK, PRESETn, PADDR, PSEL, PENABLE, PWRITE, PWDATA, PRDATA, PREADY (APB3+), PSLVERR (APB3+), PPROT[2:0], PSTRB (APB4).
* SETUP phase: PSEL=1, PENABLE=0 for exactly one cycle. ACCESS phase: PENABLE=1 until PREADY=1.
* PADDR, PWRITE, PWDATA, PSEL, PPROT, PSTRB stable from SETUP until the end of ACCESS.
* After the transfer: PENABLE→0. PSEL may stay high for a back-to-back transfer (goes straight to a new SETUP).
* PSLVERR is only meaningful when PSEL && PENABLE && PREADY.
* PSTRB must be 0 for reads (APB4).
Coverage: rd/wr × wait states (0, 1, N) × PSLVERR; back-to-back vs idle-separated; PSTRB patterns; PPROT values.
Template mapping: valid→PSEL, phase FSM in drivers; monitor measures wait states in ACCESS.

## 2. AXI4 / AXI4-Lite
Five independent channels (AW, W, B, AR, R), each valid/ready.
* VALID must not depend on READY (source must not wait for READY before asserting VALID).
* Once VALID is high, the payload is stable until the handshake. VALID cannot drop without a handshake.
* W data may arrive before AW (AXI4). The slave must accept it. A B response comes only after both the AW and the last W.
* WLAST on the final beat. RLAST on the final read beat. Beat count = AxLEN+1.
* Bursts: FIXED/INCR/WRAP; WRAP length ∈ {2,4,8,16} and address aligned to size; 4 KB boundary must not be crossed.
* AxSIZE ≤ data bus width; narrow transfers use WSTRB lanes by address.
* IDs: same-ID responses in order; different IDs may reorder. Exclusive access (AxLOCK) → EXOKAY rules.
* AXI4-Lite: no bursts (len=0), no IDs required, full-width only, WSTRB still used.
Driver structure: one thread per channel; outstanding-transaction table keyed by ID; configurable max outstanding.
Coverage: burst type × len × size; aligned/unaligned; WSTRB patterns; response codes per channel; outstanding depth; W-before-AW; reorder across IDs; back-pressure on each channel.

## 3. AHB-Lite
* Pipelined: address phase of N+1 overlaps data phase of N.
* HTRANS IDLE/BUSY/NONSEQ/SEQ; bursts SINGLE/INCRx/WRAPx; 1 KB boundary.
* HREADY low extends the data phase *and* holds the next address phase.
* ERROR response is two cycles (HRESP=1 with HREADY=0, then HRESP=1 with HREADY=1).
Coverage: HTRANS transitions incl. BUSY in bursts, burst × size, wait states, error in mid-burst.

## 4. SPI
Knobs: CPOL, CPHA (modes 0–3), bit order MSB/LSB first, word size, CS polarity, CS-to-SCLK setup/hold, inter-word gap, SCLK frequency.
* Data is sampled on the leading or trailing edge depending on CPHA; changes on the opposite edge.
* CS deassertion between words (or not) is often device-specific; make it a cfg knob.
* Multiple slaves: one CS per slave; MISO tristated when not selected.
* Usually no protocol clock in the TB: the master driver generates SCLK from a timing cfg; the monitor samples on SCLK edges, not on a system clock.
Coverage: mode × word size × bit order; back-to-back words; CS toggling; min/max SCLK; MISO X/Z when CS inactive.

## 5. I2C
* Open-drain SDA/SCL with pull-ups: model with `wire` + `pullup` and drive with `1'bz`/`0`. Never drive 1.
* START: SDA falls while SCL high. STOP: SDA rises while SCL high. Repeated START.
* SDA changes only while SCL low (except START/STOP).
* 7-bit and 10-bit addressing; R/W bit; ACK/NACK on the 9th clock; master NACKs the last read byte.
* Clock stretching: the slave holds SCL low. The master must wait (and may have a timeout).
* Arbitration loss in multi-master setups. General call address 0x00.
Coverage: rd/wr × addr mode × ACK/NACK at each byte position; repeated start; clock stretching lengths; speed modes (100k/400k/1M).

## 6. Custom protocols
Before writing code, write a one-page protocol definition in `ftel_<proto>_if.sv`'s header: signals and
drivers, a phase/state diagram, stability rules, response encoding, reset behaviour, and timing
knobs. Then treat each line as a check + coverpoint, just like the standard protocols above.
If the spec is silent on something the VIP must decide (e.g. can valid drop?), choose the stricter
rule, make it a cfg knob, and list it as an open question.
