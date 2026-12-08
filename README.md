# TinyML Hearing Aids

An embedded speech-enhancement research prototype combining a custom Nuvoton `M55M1R2LJAE` PCB with on-device DeepFIR R2 neural inference. The repository contains the complete KiCad hardware design, bare-metal real-time audio firmware, quantized model artifacts, build/debug tooling, and verification records.

The real-time audio pipeline captures a digital PDM microphone, normalizes 16 kHz / 16-sample hops, predicts adaptive FIR gain/phase spectra with a quantized neural controller accelerated on the Arm Ethos-U55 NPU, reconstructs and crossfades a 128-tap FIR filter on Cortex-M55 Helium MVE, and streams enhanced PCM16 audio to a headphone DAC.

## Repository Layout

```text
TinyML-Hearing-Aids/
├── Firmware/                   Bare-metal M55M1 firmware, DeepFIR R2 model, tools, tests, and docs
│   ├── app/                    Boot composition and foreground superloop
│   ├── services/               Real-time audio pipeline & DeepFIR inference/DSP service
│   ├── drivers/                Audio transport, TLV320DAC3100 codec, Ethos-U55 runtime, debug UART
│   ├── board/                  M55M1 clocks, pins, DMA, power gating, timebase, stack monitor
│   ├── common/                 Dependency-free ring, SHA-256, wrapping counter, trace types
│   ├── models/deepfir/         Immutable deployed R2 model artifacts and DSP contract
│   ├── cmake/                  Arm Compiler 6 toolchain, scatter linker layout, TFLM/model CMake
│   ├── tools/                  OpenOCD setup/recovery, model import, compiled replay, UART capture
│   ├── tests/                  Python unittest suite (contracts, numerics, mocked drivers)
│   └── docs/                   Architecture contract, coding conventions, datasheets, module docs
├── Hardware/                   KiCad 9 schematics, 4-layer PCB, BOMs, datasheets, fabrication files
└── README.md                   Project overview and navigation
```

## Documentation Map

| Topic | Start Here |
| --- | --- |
| Firmware Overview & Build Guide | [Firmware README](Firmware/README.md) |
| Hardware Schematics, PCB & BOM | [Hardware README](Hardware/README.md) |
| Normative Firmware Architecture Contract | [Architecture Contract](Firmware/docs/architecture_contract.md) |
| Project C/C++ Coding Conventions | [C/C++ Style Guide](Firmware/docs/c_style_guide.md) |
| Module Reference Documentation | [App](Firmware/docs/modules/app.md) · [Audio Pipeline](Firmware/docs/modules/audio_pipeline.md) · [DeepFIR](Firmware/docs/modules/deepfir.md) · [Audio Transport](Firmware/docs/modules/audio_transport.md) · [TLV320DAC3100](Firmware/docs/modules/tlv320dac3100.md) · [Ethos-U Runtime](Firmware/docs/modules/ethosu_runtime.md) · [Debug UART](Firmware/docs/modules/debug_uart_tx.md) · [Board](Firmware/docs/modules/board.md) · [Common](Firmware/docs/modules/common.md) · [Models & Tools](Firmware/docs/modules/models_and_tools.md) |
| Component Datasheets & Reference Manuals | [Firmware Datasheets](Firmware/docs/datasheets/) · [Hardware Datasheets](Hardware/datasheets/) |
| DeepFIR R2 Mathematical & ABI Contract | [R2 DSP Contract](Firmware/models/deepfir/DSP_CONTRACT.md) |
| OpenOCD Programming, Debugging & Recovery | [OpenOCD Tooling Guide](Firmware/tools/openocd/README.md) |
| Verification Records & Evidence | [Pipeline Verification Record](Firmware/docs/verification/2026-11-14-pipeline-cleanup.md) · [Continuous Product Verification](Firmware/docs/verification/2026-11-09-continuous-product/README.md) |

## System Overview

```text
MP34DT05TR-A digital PDM microphone (2.048 MHz PDM clock)
    │ PDM stream (L/R tied low, rising-edge latch)
    ▼
M55M1 DMIC0 CH2 (+36 dB digital gain, hardware HPF enabled, OSR=128, FIFO16) + LPPDMA0 ch0
    │ signed PCM16 at 16 kHz (16-sample / 1 ms hop)
    ▼
PCM16 normalization by 32768 (Cortex-M55 Helium MVE)
    ├──► Causal 256-pt Hamming STFT + Complex3 features ──► DeepFIR R2 on Ethos-U55 + Q31 state carry
    │                                                              │ gain[65] / phase[65]
    │                                                              ▼
    └──────────────────────────────────────────────────────► IDFT128 + roll64 + taper + 128-tap Hann crossfade FIR
                                                                   │ PCM16
                                                                   ▼
                                                          I2S1 TX + PDMA0 ch0 ──► TLV320DAC3100 ──► 3.5 mm Headphones
```

| Subsystem | Implementation |
| --- | --- |
| Main Processor | Nuvoton `M55M1R2LJAE` (Arm Cortex-M55 @ 220 MHz `APLL0`, TrustZone disabled / secure-only) |
| Neural Accelerator | Arm Ethos-U55 through TensorFlow Lite Micro (`ethosu_runtime` + `ethosu_tflm_bridge`) |
| CPU DSP Acceleration | Cortex-M55 Helium MVE (`armclang` hard-float) & CMSIS-DSP/NN |
| Microphone | ST `MP34DT05TR-A` digital PDM microphone (`DMIC1` on `PA1`/`PA2`) |
| Audio Output | TI `TLV320DAC3100` stereo DAC over `I2S1` (`PA8`/`PA10`/`PA11`/`PB0`) + `I2C0` (`PA4`/`PA5`) |
| Processing Format | Mono, 16,000 samples/s, 16-sample hop (`1 ms` interval, `b+2` / `2 ms` scheduling shift) |
| Execution Model | Bare-metal foreground event loop with non-cacheable DMA rings, bounded ISRs, and shallow `WFI` idle |
| Hardware Design | KiCad 9 four-layer PCB ([`Hardware/NuGestureAI.kicad_pro`](Hardware/NuGestureAI.kicad_pro)) |

A 16-sample hop at 16 kHz defines a 1 ms processing interval (`b+2` = 2 ms buffer scheduling shift). End-to-end acoustic latency also depends on FIR group delay and DAC/analog circuitry and must be measured physically on the board.

## Getting Started

### Build and Test the Firmware

On Windows (requires CMake 3.20+, Ninja, Python 3, and licensed Arm Compiler for Embedded 6):

```powershell
cd Firmware
.\build.bat debug build
.\build.bat release build
python -m unittest discover -s tests -v
git diff --check
```

On POSIX hosts with the same toolchain available:

```bash
cd Firmware
./build.sh debug build
./build.sh release build
python3 -m unittest discover -s tests -v
```

Build outputs are generated in `Firmware/build-debug/` and `Firmware/build/`. See the [Firmware README](Firmware/README.md) for toolchain setup, CMake gain options, editor configuration, and OpenOCD flashing instructions.

### Open the Hardware Project

Open [Hardware/NuGestureAI.kicad_pro](Hardware/NuGestureAI.kicad_pro) in KiCad 9 (see [Hardware/NuGestureAI.pdf](Hardware/NuGestureAI.pdf) for a quick schematic reference). Use the root schematic to navigate the five connected subsystem sheets (`MCU`, `Power_Source`, `Microphone`, `dac_i2s`, `ble-uart`). Consult the [Hardware README](Hardware/README.md) for BOMs, pin mappings, saved DRC findings, and manufacturing exports.

## Architecture & Verification Status

- Firmware modules follow strict acyclic layering: `app -> services -> drivers -> board -> libs`. Only `services/deepfir/` accesses `models/deepfir/`, and `common/` has zero project or vendor dependencies. See the [Architecture Contract](Firmware/docs/architecture_contract.md).
- The active model manifest ([`Firmware/models/deepfir/integration_manifest.json`](Firmware/models/deepfir/integration_manifest.json)) records `deployment_approved=false`. Host unit tests, target builds, and historical probe logs must be distinguished from physical acoustic, latency, and power validation on the target PCB revision.

## Licenses

Firmware code uses the [Apache License 2.0](Firmware/LICENSE). Third-party libraries under `Firmware/libs/` retain their respective licenses. `Hardware/` currently contains no separate hardware license file.
