# TinyML Hearing Aids

An embedded speech-enhancement research prototype combining a custom Nuvoton M55M1 PCB with on-device DeepFIR R2 inference. The project brings together the electronics, real-time audio firmware, deployed model artifacts, and engineering evidence used to develop the hearing-aid prototype.

The audio pipeline captures a digital microphone, conditions the input, predicts adaptive FIR parameters with a quantized neural controller, and plays the filtered waveform through a headphone DAC.

## Repository layout

```text
TinyML-Hearing-Aids/
├── Firmware/       Embedded application, model, build tools, tests, and documentation
├── Hardware/       KiCad schematics, PCB, BOMs, datasheets, and manufacturing exports
└── README.md       Project overview and entry points
```

Local Git, editor, and agent metadata may also appear as hidden files or directories.

| Area | Start here |
| --- | --- |
| Firmware development | [Firmware README](Firmware/README.md) |
| Electronics and PCB | [Hardware README](Hardware/README.md) |
| Editable hardware project | [NuGestureAI KiCad project](Hardware/NuGestureAI.kicad_pro) |
| Schematic reference | [Schematic PDF](Hardware/NuGestureAI.pdf) |
| Audio gain configuration | [Build-time gain guide](Firmware/docs/AUDIO_GAIN_CONFIGURATION.md) |
| Programming and recovery | [Nuvoton OpenOCD guide](Firmware/docs/M55M1_OPENOCD_DEBUG.md) |

## System overview

```text
MP34DT05 digital microphone
    │ PDM
    ▼
M55M1 DMIC capture and DMA
    │ signed PCM24 at 16 kHz
    ▼
Input gain, compressor, and limiter
    ├──► Causal spectral features ──► DeepFIR R2 controller on Ethos-U55
    │                                      │ gain / phase
    │                                      ▼
    └──────────────────────────────► FIR reconstruction and filtering
                                           │ PCM16
                                           ▼
                                  I2S1 DMA → TLV320DAC3100 → Headphones
```

| Element | Current implementation |
| --- | --- |
| Main processor | Nuvoton M55M1R2LJAE, Arm Cortex-M55 |
| Neural acceleration | Ethos-U55 through TensorFlow Lite Micro |
| CPU DSP acceleration | Cortex-M55 Helium/MVE and CMSIS-DSP |
| Microphone | ST MP34DT05TR-A digital PDM microphone |
| Audio output | TI TLV320DAC3100 DAC and 3.5 mm audio connector |
| Processing format | Mono, 16,000 samples/s, 16-sample hops |
| Capture / playback | Signed PCM24 in 32-bit capture storage / PCM16 playback |
| Scheduling | Bare-metal foreground loop with DMA and bounded interrupt work |
| Hardware design | KiCad 9 project with four copper layers |

A 16-sample hop at 16 kHz provides a 1 ms processing interval. Microphone-to-output latency also depends on buffering, filtering, and physical playback. End-to-end latency requires a separate measurement.

## Getting started

### Build the firmware

On Windows, start at the repository root with CMake, Ninja, and a licensed Arm Compiler for Embedded 6 installation available:

```powershell
cd Firmware
.\build.bat debug build
.\build.bat release build
```

On a POSIX host with the same compiler toolchain available:

```bash
cd Firmware
./build.sh debug build
./build.sh release build
```

Build outputs are written under `Firmware/build-debug/` and `Firmware/build/`. Follow the firmware README for toolchain setup, tests, editor configuration, and model details.

### Open the hardware

Open `Hardware/NuGestureAI.kicad_pro` in KiCad 9. Use the root schematic to navigate the five connected subsystem sheets and PCB Editor to inspect the layout. The hardware README describes the design files, interfaces, library dependencies, and saved fabrication data.

## Development and verification

Firmware dependencies follow `app → services → drivers → board → libs`. The inference service owns access to model artifacts. The board layer owns physical peripheral bindings, and audio processing uses fixed-capacity buffers.

The repository contains host tests, target build evidence, and historical board observations. Debug and Release builds completed after the repository reorganization. The complete host test run encountered a local MinGW/GCC startup failure, while the focused repository, build configuration, and linker-placement checks passed.

The model integration manifest records `deployment_approved=false`. Existing timing observations and build receipts apply to their recorded configurations. Physical audio quality, acoustic latency, power consumption, and sustained operation need evaluation against the exact board revision and firmware image. See the [integration record](Firmware/docs/r2_custom_integration.md) and [pipeline verification record](Firmware/docs/verification/2026-11-14-pipeline-cleanup.md).

## Licenses

The existing firmware license is [Apache License 2.0](Firmware/LICENSE). Third-party components under `Firmware/libs/` retain their own license terms. The hardware directory currently has no separate hardware license file.
