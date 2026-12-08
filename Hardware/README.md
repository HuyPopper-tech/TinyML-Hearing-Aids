# TinyML Hearing-Aid Hardware

KiCad 9 design files for the custom Nuvoton `M55M1R2LJAE` hearing-aid prototype PCB. The board integrates the MCU, digital PDM microphone, stereo headphone audio DAC with 3.5 mm output jack, Li-Po battery charger and switching power rails, USB-C protection, and an E104-BT5010A UART-to-BLE bridge module.

The paired embedded application is documented in the [Firmware README](../Firmware/README.md). The hardware project retains the name `NuGestureAI` across its KiCad files and manufacturing exports.

---

## Design Files

```text
Hardware/
├── NuGestureAI.kicad_pro      KiCad project settings
├── NuGestureAI.kicad_sch      Root schematic and subsystem sheet hierarchy
├── NuGestureAI.kicad_pcb      4-layer PCB layout (F.Cu, In1.Cu, In2.Cu, B.Cu)
├── NuGestureAI.kicad_dru      Custom design rules
├── NuGestureAI.pdf            Exported full schematic reference
├── MCU.kicad_sch              M55M1R2LJAE MCU, 24 MHz crystal, decoupling, and SWD header J4
├── Power_Source.kicad_sch     USB-C input, TP4054 battery charger, and SY8089AAAC buck rails
├── Microphone.kicad_sch       ST MP34DT05TR-A digital PDM microphone
├── dac_i2s.kicad_sch          TI TLV320DAC3100 DAC, I2C0/I2S1 lines, and 3.5 mm headphone jack
├── ble-uart.kicad_sch         E104-BT5010A UART-to-BLE module
├── bom/                       Engineering and LCSC-sourced BOM snapshots
├── datasheets/                Local PCB component datasheets and pin/register notes
├── gerber-test/               Saved Gerber and drill fabrication outputs
├── production/                Saved assembly BOM, placement, IPC netlist, and Gerber archive
└── native_drc.json            Saved KiCad DRC report
```

Note: `Camera.kicad_sch`, `sd-card.kicad_sch`, `led_button.kicad_sch`, `uart.kicad_sch`, and `USBC.kicad_sch` contain no placed symbols and sit outside the active five-sheet hierarchy referenced by `NuGestureAI.kicad_sch`. Active USB-C circuitry lives inside `Power_Source.kicad_sch`.

---

## Main Components

| Reference | Component | Role |
| --- | --- | --- |
| `U3` | Nuvoton `M55M1R2LJAE` | Arm Cortex-M55 MCU + Ethos-U55 NPU |
| `U4` | ST `MP34DT05TR-A` | Digital PDM MEMS microphone |
| `U6` | TI `TLV320DAC3100` | Low-power stereo audio DAC and headphone driver |
| `U7` | EBYTE `E104-BT5010A` | UART-to-BLE bridge module |
| `U2` | `TP4054` | Single-cell Li-Po linear battery charger |
| `U1`, `U5` | `SY8089AAAC` | Step-down switching buck regulators |
| `U8` | `USBLC6-2SC6` | USB ESD protection array |
| `Y1` | `24 MHz` crystal | MCU external high-speed clock (`HXT`) |
| `J1` | 2-pin, 1.27 mm header | Battery input connector |
| `J2` | USB-C receptacle | USB power/data input in `Power_Source.kicad_sch` |
| `J3` | 3.5 mm audio jack | Headphone stereo output |
| `J4` | 5-pin, 2.54 mm header | SWD debug and reset access |

---

## Functional Blocks

### Power and Charging
`Power_Source.kicad_sch` provides USB-C input protection (`USBLC6-2SC6`), `TP4054` Li-Po charging, battery connector `J1`, and dual `SY8089AAAC` buck stages (`L1`, `L5` = `4.7 uH` switching inductors; ferrites used for supply filtering). Power rails include `+5V-USBC`, `+VBAT`, `VDD`, `VDD18`, and `VDD_MCU`.

### MCU and Clocking
`MCU.kicad_sch` integrates the `M55M1R2LJAE`, `24 MHz` `HXT` crystal `Y1`, power decoupling, and SWD header `J4`. Firmware configures the core clock to `220 MHz` (`APLL0`) and derives rate-locked audio clocks from `APLL1` (`73.728405 MHz` readback). See [Firmware Board Module Docs](../Firmware/docs/modules/board.md) and [Architecture Contract](../Firmware/docs/architecture_contract.md).

### Microphone and Headphone Output
- **Microphone (`Microphone.kicad_sch`):** `MP34DT05TR-A` (`L/R` low) feeds M55M1 `DMIC1` (`2.048 MHz` PDM clock, rising-edge data latch), decimated in hardware to signed PCM16 at `16 kHz` with `+36 dB` digital gain and hardware DC-removal HPF enabled.
- **Audio DAC (`dac_i2s.kicad_sch`):** `TLV320DAC3100` receives `I2S1` audio (`4.096 MHz` direct `MCLK`, `PRB_P7`, `DOSR=256`) and is configured over `I2C0` (`0x18` @ `400 kHz`), driving headphone jack `J3` in stereo (dual-mono duplication of the 16 kHz enhanced stream).

### BLE Bridge (`ble-uart.kicad_sch`)
The `E104-BT5010A` schematic connects via `UART2-RXD` and `UART2-TXD` nets. Because active firmware uses `UART2` (`PC5` TX / `PC4` RX) for Debug/diagnostic serial telemetry, verify jumper/module state before attaching an external USB-UART adapter. Production BLE configuration remains future work subject to the isolation rules in the [Architecture Contract](../Firmware/docs/architecture_contract.md#7-future-ble-configuration--persistent-settings-contract).

---

## Firmware Interface Map & `J4` Debug Pinout

| Signal Group | M55M1 Pin Assignment in Firmware |
| --- | --- |
| Microphone (`DMIC1`) | `PA1` (`DMIC1_CLK`), `PA2` (`DMIC1_DAT`) |
| DAC Audio (`I2S1`) | `PA8` (`DO`), `PA10` (`MCLK`), `PA11` (`BCLK`), `PB0` (`LRCK`) |
| DAC Control (`I2C0`) | `PA4` (`SDA`), `PA5` (`SCL`) |
| Debug `UART2` | `PC5` (`TX`), `PC4` (`RX`) — Debug / opt-in builds only |
| SWD Debug (`ICE`) | `PF0` (`SWDIO`), `PF1` (`SWCLK`) |

### `J4` Header Pad Mapping (from `NuGestureAI.kicad_pcb`)

| `J4` Pad | PCB Net | Notes |
| --- | --- | --- |
| 1 | `VDD` | Target reference voltage (`3V3`) |
| 2 | `ICE_CLK` | `PF1` (`SWCLK`) |
| 3 | `ICE_DAT` | `PF0` (`SWDIO`) |
| 4 | `Net-(U6-*RESET)` | Inspect reset net connectivity before wiring; CH549 probe lacks physical `nRESET` |
| 5 | `AVSS` | Ground reference (`GND`) |

Consult [Firmware OpenOCD Tooling & Recovery Guide](../Firmware/tools/openocd/README.md) before connecting a debugger or flashing the board.

---

## Opening and Editing in KiCad 9

1. Open [`NuGestureAI.kicad_pro`](NuGestureAI.kicad_pro) in KiCad 9 (DRC report indicates KiCad 9.0.7).
2. Navigate through [`NuGestureAI.kicad_sch`](NuGestureAI.kicad_sch) to inspect `MCU`, `Power_Source`, `Microphone`, `dac_i2s`, and `ble-uart`.
3. Inspect the 4-layer copper layout (`F.Cu`, `In1.Cu`, `In2.Cu`, `B.Cu`) and design rules in [`NuGestureAI.kicad_pcb`](NuGestureAI.kicad_pcb).
4. Note that custom symbol/footprint identifiers (`MCU_M55M1R2LJAE`, `MP34DT05TR-A`, `TLV320DAC3100`, `E104-BT5010A`) are embedded in the schematic/PCB without a project `sym-lib-table` or `fp-lib-table`.
5. After any schematic or PCB edit, re-run ERC and DRC and regenerate matching schematic PDF (`NuGestureAI.pdf`), BOM, placement, Gerber, and drill files.

---

## BOM, Datasheets, and Manufacturing Files

| Path | Contents |
| --- | --- |
| [bom/bom.csv](bom/bom.csv) | Engineering BOM with designators, values, footprints, and MPNs |
| [bom/bom_lcsc_sourced_20260728.csv](bom/bom_lcsc_sourced_20260728.csv) | LCSC small-quantity sourcing snapshot (2026-07-28) |
| [bom/lcsc_sourcing_review.md](bom/lcsc_sourcing_review.md) | Component sourcing notes, unresolved selections, and U6 footprint warning |
| [production/bom.csv](production/bom.csv) | Saved assembly BOM |
| [production/positions.csv](production/positions.csv) | Pick-and-place component positions |
| [production/designators.csv](production/designators.csv) | Reference designators export |
| [production/netlist.ipc](production/netlist.ipc) | IPC-D-356 netlist |
| [production/NuGestureAI.zip](production/NuGestureAI.zip) | Saved Gerber fabrication archive |
| [gerber-test/](gerber-test/) | Individual Gerber and Excellon drill files |
| [datasheets/](datasheets/) | Local PCB component datasheets (`M55M1`, `MP34DT05`, `TLV320DAC3100`, `E104-BT5010A`, `SY8089AAAC`, `TP4054`) and pin/register extracts; see also [Firmware Datasheets](../Firmware/docs/datasheets/) for the full M55M1 Technical Reference Manual and NuMaker reference files |

> **Important Assembly Notes:**
> - Stock/pricing in `bom/bom_lcsc_sourced_20260728.csv` reflect its snapshot date and must be re-verified before ordering.
> - [`bom/lcsc_sourcing_review.md`](bom/lcsc_sourcing_review.md) flags the custom `U6` (`TLV320DAC3100`) footprint for physical pad-geometry verification against the TI package drawing before assembly release.
> - Regenerate all manufacturing outputs from a single reviewed schematic/PCB revision before submitting to fabrication.

---

## Saved DRC & Verification Evidence

- [`native_drc.json`](native_drc.json) (dated 2026-08-01) records 27 DRC errors and 229 warnings (clearance, edge-clearance, copper, silkscreen) with an empty unconnected-items list. Re-run DRC on the current PCB before fabrication.
- Paired firmware architecture, build verification, and historical board logs are documented in [Firmware Architecture Contract](../Firmware/docs/architecture_contract.md) and [Firmware Pipeline Verification Record](../Firmware/docs/verification/2026-11-14-pipeline-cleanup.md).

## Licensing

`Hardware/` currently has no separate hardware license file. Firmware code is licensed under [Firmware/LICENSE](../Firmware/LICENSE), and vendor datasheets retain their original manufacturer copyrights.
