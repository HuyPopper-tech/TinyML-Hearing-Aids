# TinyML Hearing-Aid Hardware

KiCad design files for the custom M55M1 hearing-aid prototype. The board combines the MCU, digital microphone, audio DAC, headphone connector, battery charging and regulation, and an E104-BT5010A UART-to-BLE module.

The paired embedded application is documented in the [Firmware README](../Firmware/README.md). The project retains the name `NuGestureAI` in its KiCad files and exported outputs.

## Design files

```text
Hardware/
├── NuGestureAI.kicad_pro      KiCad project settings
├── NuGestureAI.kicad_sch      Root schematic and subsystem hierarchy
├── NuGestureAI.kicad_pcb      PCB layout with four copper layers
├── NuGestureAI.kicad_dru      Custom design rules
├── NuGestureAI.pdf            Exported schematic reference
├── MCU.kicad_sch              MCU, clock, decoupling, and debug connections
├── Power_Source.kicad_sch     USB input, battery charger, and regulators
├── Microphone.kicad_sch       Digital microphone
├── dac_i2s.kicad_sch          DAC, control interface, and headphone output
├── ble-uart.kicad_sch         E104 UART-to-BLE module
├── bom/                      Engineering and sourcing BOM records
├── datasheets/               Local component references and extracted text
├── gerber-test/              Saved Gerber and drill exports
├── production/               Saved fabrication and assembly package
└── native_drc.json           Saved KiCad DRC report
```

The directory also contains `Camera.kicad_sch`, `sd-card.kicad_sch`, `led_button.kicad_sch`, `uart.kicad_sch`, and `USBC.kicad_sch`. These files currently contain no placed symbols and are outside the five-sheet hierarchy referenced by the root schematic. USB-C circuitry is present in `Power_Source.kicad_sch`.

## Main components

| Reference | Component | Role |
| --- | --- | --- |
| U3 | Nuvoton M55M1R2LJAE | Cortex-M55 MCU with Ethos-U55 acceleration |
| U4 | ST MP34DT05TR-A | Digital PDM microphone |
| U6 | TI TLV320DAC3100 | Audio DAC and headphone output |
| U7 | EBYTE E104-BT5010A | UART-to-BLE bridge |
| U2 | TP4054 | Battery charging circuit |
| U1, U5 | SY8089AAAC | Buck regulation |
| U8 | USBLC6-2SC6 | USB-line protection |
| Y1 | 24 MHz crystal | MCU external clock reference |
| J1 | Two-pin, 1.27 mm header | Battery connection |
| J2 | USB-C receptacle | USB input connection in the power sheet |
| J3 | 3.5 mm audio jack | Headphone connection |
| J4 | Five-pin, 2.54 mm header | Debug and board control access |

Component values and references are recorded in the editable schematics and PCB. The BOM files provide additional purchasing and assembly fields.

## Functional blocks

### Power and charging

The power sheet contains the USB-C input, battery connector, TP4054 charger, and two SY8089AAAC switching regulators. Rail labels include `+5V-USBC`, `+VBAT`, `VDD`, `VDD18`, and `VDD_MCU`. Follow the schematic nets when identifying test points or measuring individual rails.

L1 and L5 are specified as 4.7 µH switching inductors. Other components labelled as ferrites serve filtering roles. Component selection for the switching stages depends on the regulator circuit and its current requirements.

### MCU and clock

The MCU sheet contains the M55M1R2LJAE, a 24 MHz crystal, local supply decoupling, and the debug interface. The current firmware configures the CPU for 220 MHz and derives the audio clocks through its board initialization code. Firmware clock values describe runtime configuration and should be checked against the exact image used during board measurements.

### Microphone and audio output

The MP34DT05TR-A feeds the M55M1 DMIC interface. The firmware captures and decimates the microphone stream into signed PCM24 samples at 16 kHz.

The TLV320DAC3100 receives I2S data and is configured over I2C0. Its output circuit connects to the audio jack. The current firmware processes a mono stream and renders PCM16 samples. Output routing and volume are set by the DAC driver.

### BLE module

The E104-BT5010A is connected as a UART-to-BLE bridge. Its sheet uses `UART2-RXD` and `UART2-TXD` labels, and the current firmware uses UART2 for debugging. Check the shared connection and module state before connecting an external serial adapter or attempting simultaneous BLE and debug traffic.

The current firmware README describes the implemented audio application and diagnostic UART behavior. The module's presence on the schematic alone does not establish an operational phone configuration protocol.

## Firmware interface map

| Signal group | MCU connection used by firmware |
| --- | --- |
| Microphone clock | PA1, DMIC1 clock |
| Microphone data | PA2, DMIC1 data |
| DAC serial audio data | PA8, I2S1 data out |
| DAC master clock | PA10, I2S1 MCLK |
| DAC bit clock | PA11, I2S1 BCLK |
| DAC frame clock | PB0, I2S1 LRCK |
| DAC control data | PA4, I2C0 SDA |
| DAC control clock | PA5, I2C0 SCL |
| UART2 transmit / receive | PC5 TX / PC4 RX |
| SWD data / clock | PF0 SWDIO / PF1 SWCLK |

These bindings come from the current firmware board layer. Review both the board revision and firmware configuration when changing peripheral assignments.

### J4 connections

The current PCB file records the following pad-to-net mapping:

| J4 pad | PCB net |
| --- | --- |
| 1 | `VDD` |
| 2 | `ICE_CLK` |
| 3 | `ICE_DAT` |
| 4 | `Net-(U6-*RESET)` |
| 5 | `AVSS` |

Inspect the reset network and schematic connectivity before wiring a probe to pad 4. The documented CH549 setup has no physical nRESET output. The [programming and recovery guide](../Firmware/docs/M55M1_OPENOCD_DEBUG.md) describes its reset limitations and SWD procedure.

## Opening and editing

1. Open [NuGestureAI.kicad_pro](NuGestureAI.kicad_pro) in KiCad 9. The saved native DRC report identifies KiCad 9.0.7.
2. Open Schematic Editor and navigate through the root sheet to MCU, power, microphone, DAC, and BLE.
3. Open PCB Editor to inspect placement, routing, copper zones, and the `F.Cu`, `In1.Cu`, `In2.Cu`, and `B.Cu` layers.
4. Check symbol and footprint availability before replacing components or updating the board from the schematic.
5. After design edits, run ERC and DRC, inspect the resulting messages, and regenerate matching schematic, BOM, placement, Gerber, and drill exports.

The PCB stores placed footprint geometry, and the schematics include embedded symbol definitions. Several footprints use custom library identifiers, including `MCU_M55M1R2LJAE`, `MP34DT05TR-A`, `TLV320DAC3100`, and `E104-BT5010A`. This directory currently has no project `sym-lib-table` or `fp-lib-table`. Restoring external custom libraries may be necessary for library-based updates and new placements.

The [schematic PDF](NuGestureAI.pdf) provides a convenient viewing copy. Generate a fresh export after changing the editable schematic.

## BOM and manufacturing files

| Path | Contents and intended use |
| --- | --- |
| [bom/bom.csv](bom/bom.csv) | Engineering BOM with reference, value, footprint, MPN, distributor, and validation fields |
| [Sourced BOM snapshot](bom/bom_lcsc_sourced_20260728.csv) | Saved small-quantity sourcing selections dated 2026-07-28 |
| [Sourcing review](bom/lcsc_sourcing_review.md) | Rationale, unresolved selections, and historical availability |
| [production/bom.csv](production/bom.csv) | Saved assembly BOM |
| [production/positions.csv](production/positions.csv) | Component placement export |
| [production/designators.csv](production/designators.csv) | Designator export |
| [production/netlist.ipc](production/netlist.ipc) | IPC netlist export |
| [production/NuGestureAI.zip](production/NuGestureAI.zip) | Saved fabrication archive |
| [gerber-test/](gerber-test/) | Individual copper, solder-mask, paste, silkscreen, outline, and drill outputs |
| [datasheets/](datasheets/) | Local component reference files |

The sourcing review documents the state of the BOM at its snapshot date. Stock, prices, and unresolved selections need a fresh check for an actual order. Existing BOMs and production exports may represent different design revisions. Regenerate the manufacturing set from one reviewed schematic/PCB revision before submitting it to a fabricator or assembler.

The saved sourcing review flags U6's custom footprint designation for comparison with the selected package. Resolve that recorded footprint concern against the actual pad geometry and manufacturer drawing when preparing an assembly release.

## Saved checks and board validation

[The native DRC report](native_drc.json) is dated 2026-08-01. It contains 27 errors and 229 warnings, including clearance, edge-clearance, copper, and silkscreen findings. Its unconnected-items list is empty. These are historical report contents, and a fresh DRC run is needed to assess the present layout.

For a reproducible board evaluation, retain the schematic/PCB revision, manufacturing export identity, assembled component choices, firmware image hashes, power arrangement, headphone load, and measured results. The [firmware input trial](../Firmware/docs/INPUT_LONG_TRIAL.md) and [integration record](../Firmware/docs/r2_custom_integration.md) describe the corresponding audio and runtime checks.

## Local files and licensing

KiCad preference files such as `*.kicad_prl` and automatic `*-backups/` archives are Git-ignored local state. Editable design files, datasheets, and selected manufacturing exports are tracked.

This directory currently has no separate hardware license file. The firmware license is available under [Firmware/LICENSE](../Firmware/LICENSE), and supplied component references retain their original rights notices.
