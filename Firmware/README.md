# TinyML Hearing-Aid Firmware

Bare-metal real-time speech-enhancement firmware for the custom Nuvoton `M55M1R2LJAE` hearing-aid PCB. The active application runs the DeepFIR R2 gain/phase neural controller through TensorFlow Lite Micro and the Arm Ethos-U55 NPU, paired with causal spectral feature extraction, Q31 recurrent-state feedback, Hermitian inverse-DFT FIR synthesis, and 128-tap crossfade filtering on Cortex-M55 Helium MVE.

The paired KiCad hardware design lives in the sibling [Hardware README](../Hardware/README.md). All commands below run from `Firmware/` unless stated otherwise.

---

## Runtime Configuration

| Property | Current Implementation |
| --- | --- |
| MCU & Security | Nuvoton `M55M1R2LJAE`, Cortex-M55 @ 220 MHz (`APLL0`), secure-only (`TrustZone` disabled) |
| Audio Clock (`APLL1`) | Target 73.728 MHz (validated readback 73.728405 MHz), shared by DMIC0 & I2S1 via `APLL1_DIV2` |
| DSP Acceleration | CMSIS-DSP / CMSIS-NN with Cortex-M55 Helium MVE (`armclang` hard-float) |
| Neural Inference | TensorFlow Lite Micro (`TF_LITE_STATIC_MEMORY`) with single-flight `ethosu_runtime` on Ethos-U55 |
| Sampling & Hop | Mono, 16,000 Hz, 16-sample hop (`1 ms` interval, `b+2` = `2 ms` scheduling shift) |
| Audio Input | `DMIC0` CH2 on `PA1`/`PA2`, signed PCM16, `+36 dB` fixed digital gain, hardware HPF enabled (`DMIC_Open`), `OSR=128` (`2.048 MHz` PDM clock), `LPPDMA0` ch0 |
| Audio Output | `I2S1` (`4.096 MHz` direct `MCLK`) via `PDMA0` ch0 to TI `TLV320DAC3100` (`I2C0` `0x18`, `PRB_P7`, `DOSR=256`) |
| Model Placement | 516,848 B compiled flatbuffer relocated at startup into `U55_MODEL_RAM` (`0x20100000`) with one-time D-cache clean |
| Scheduling & Power | Bare-metal foreground superloop (`app/main.c`), bounded ISRs, unused-peripheral clock gating, and shallow CPU Idle (`WFI`) |

> **Note:** The 1 ms hop defines the block-processing interval (and `< 1 ms` per-hop compute budget). Acoustic microphone-to-ear latency also depends on FIR group delay and DAC/analog paths and requires physical board measurement.

---

## Audio Processing Pipeline

```text
DMIC0 + LPPDMA0 ch0 (ping-pong non-cacheable PCM16[16])
    │
    ▼  arm_q15_to_float (/ 32768.0f)
Normalized mono hop x[16]
    ├──► 256-pt causal Hamming STFT ─► Complex3 INT16 features ─► Ethos-U55 DeepFIR R2
    │                                                                │ gain[65], phase[65], h_next, c_next
    │                                                                ▼
    │                                              Q31 state carry + IDFT128 + roll64 + taper
    │                                                                │ current_taps[128]
    └──► 128-sample history ─────────────────────────────────────────▼
                                                   Dual-FIR + 16-sample midpoint-Hann crossfade
                                                                     │
                                                                     ▼  ties-away round & clamp
                                                           PCM16[16] ─► I2S1 PDMA0 ─► TLV320DAC3100
```

- **Frontend:** 256-sample rolling history advancing by 16 samples, symmetric Hamming window, forward `FFT256`, and compressed Complex3 features (`|X|^0.3`, `Re/Im * (P + 1e-16)^-0.35`) packaged as `[1, 2, 129, 3]` INT16 context (`[previous, current]`).
- **Controller & Feedback:** Consumes 3 INT16 inputs and emits 4 INT16 outputs; `h` and `c` (200 units each) undergo Q31 `int64_t` / MVE `vqrdmulhq_s32` requantization.
- **Synthesis & Crossfade:** Reconstructs a 128-tap linear-tapered FIR filter per hop and blends old and new filter outputs over 16 samples. Startup plays two silence slots before sequence-tagged audio begins.
- **Realtime Boundaries:** Zero dynamic allocation after initialization; ISRs only clear flags, capture cycle timestamps, advance descriptor ownership, and wake the foreground loop. For normative contracts, see [docs/architecture_contract.md](docs/architecture_contract.md) and [models/deepfir/DSP_CONTRACT.md](models/deepfir/DSP_CONTRACT.md).

---

## Directory Layout

```text
Firmware/
├── app/                     Boot composition and foreground event loop
├── services/
│   ├── audio_pipeline/      Hop orchestration, <1 ms deadline enforcement, SWD stats, fault recovery
│   └── deepfir/             Features, TFLM/Ethos-U service, tensor binding, Q31 carry, FIR synthesis & MVE DSP
├── drivers/
│   ├── audio_transport/     Board/codec binding seam and race-free WFI wait
│   ├── tlv320dac3100/       Bounded I2C control and I2S1/PDMA0 terminal-task ring driver
│   ├── ethosu_runtime/      Model-neutral Ethos-U55 singleton runtime and TFLM custom-op bridge
│   └── debug_uart_tx/       2048 B SPSC ring non-blocking UART2 telemetry driver (Debug/opt-in only)
├── board/                   M55M1 clocks, pin mux, DMA, IRQs, I2C recovery, power gating, timebase, stack monitor
├── common/                  Dependency-free utilities (fixed_byte_ring, sha256, wrapping_counter, trace structs)
├── models/deepfir/          Immutable deployed R2 model bytes, qparams, manifests, and DSP contract
├── libs/                    Vendored Nuvoton BSP, CMSIS-Core/DSP/NN, and TFLM (do not edit)
├── cmake/                   Arm Compiler 6 toolchain, scatter file (m55m1_audio.scf), model/TFLM CMake
├── tools/                   OpenOCD tooling, model importer, compiled replay runner, UART PCM capture, SRAM/MVE checks
├── tests/                   Python unittest suite covering architecture, contracts, numerics, and mocked hardware
└── docs/
    ├── architecture_contract.md   Normative architecture, hardware, realtime, and ABI contract
    ├── c_style_guide.md           Project C/C++ coding conventions
    ├── datasheets/                M55M1, NuMaker, MP34DT05, and TLV320DAC3100 PDFs
    ├── modules/                   Detailed per-module source documentation (10 guides)
    ├── driver/                    Historical driver verification notes (MP34DT05, TLV320DAC3100)
    ├── superpowers/               Historical design specs and implementation plans
    └── verification/              Dated build receipts, host logs, and verification records
```

---

## Prerequisites

| Tool | Purpose |
| --- | --- |
| CMake 3.20+ | Configure builds (`CMakePresets.json`: `m55m1-debug`, `m55m1-release`) |
| Ninja | Build executor |
| Arm Compiler for Embedded 6 (`armclang`, `armlink`, `fromelf`) + License | Compile and link Cortex-M55 firmware |
| Python 3 | Build/SRAM/MVE verification scripts and `unittest` host suite |
| Host C/C++ Compiler (`gcc`/`g++`) | Compile and execute native numeric & mocked-hardware unit tests |
| Nuvoton OpenOCD + Arm GNU GDB | Target flashing, debugging, and SWD inspection |
| VS Code + Cortex-Debug + clangd | IDE build tasks, debug launch profiles, and code navigation |

On Windows, `build.bat` automatically probes default Arm Compiler 6.24 and STM32CubeCLT Ninja paths if absent from `PATH`. POSIX builds (`./build.sh`) expect toolchain binaries on `PATH`.

---

## Build Commands

### Windows (`Firmware/`)

```powershell
cd Firmware
.\build.bat debug config
.\build.bat debug build
.\build.bat release build
```

### Linux / WSL (`Firmware/`)

```bash
cd Firmware
./build.sh debug config
./build.sh debug build
./build.sh release build
```

### Script Actions

Both scripts accept `[release|debug] [build|config|only|clean]`:

| Action | Behavior |
| --- | --- |
| `config` | Configure CMake preset and refresh `compile_commands.json` |
| `build` | Configure, then build (`build-debug/` or `build/`) |
| `only` | Build an already configured build directory without overwriting cache flags |
| `clean` | Delete the chosen build directory, reconfigure, and rebuild |

Each successful build outputs `M55M1_GestureAI.axf`, `M55M1_GestureAI.bin`, and `M55M1_GestureAI.axf.map`. Debug builds also automatically run `tools/report_model_sram.py` to summarize SRAM usage. Open `Firmware/` directly in VS Code and restart `clangd` whenever switching between Debug and Release profiles.

---

## Audio Gain Settings

| CMake Variable | Value / Range | Hardware / Driver Stage |
| --- | --- | --- |
| `M55M1_DMIC_GAIN_DB` | Forced `+36 dB` (`CACHE INTERNAL FORCE`) | `DMIC0` CH2 digital gain before `FIFO16` (`DMIC_Open()` keeps hardware DC-removal HPF active) |
| `M55M1_DAC_GAIN_DB` | Default `-9 dB`, integer range `[-63, 0]` | Startup `TLV320DAC3100` digital volume and runtime ceiling (`M55M1_AUDIO_SAFE_MAX_GAIN_DB`) |

`M55M1_DMIC_GAIN_DB` is locked at `+36 dB` across all profiles. Signed PCM16 samples are normalized identically by `32768.0f` for both DeepFIR features and FIR filtering. To override the DAC attenuation ceiling for Release (set each build directory independently):

```powershell
.\build.bat release config
cmake -S . -B build -DM55M1_DAC_GAIN_DB=-12
.\build.bat release only
```

The DAC driver rejects any runtime gain request above `M55M1_DAC_GAIN_DB`. Acoustic output still depends on headphone sensitivity and analog circuitry. To inspect input clipping rates non-intrusively in Debug or Release, inspect `'audio_pipeline.c'::g_stats` (`input_samples`, `input_clip_samples`, `input_peak`) over SWD as described in [tools/openocd/README.md](tools/openocd/README.md).

---

## Build Modes, Model Package & Diagnostics

The active model package in [`models/deepfir/`](models/deepfir/) conforms to candidate ABI `deepfir_ablation_r2_ac_v1_gain_phase_split_range_hc_v2` (`516,848`-byte compiled Vela model, `deployment_approved: false` in [`integration_manifest.json`](models/deepfir/integration_manifest.json)).

| Mode / CMake Flag | Behavior |
| --- | --- |
| `Debug` (`build-debug/`) | Continuous audio + `UART2` boot checkpoints (`[INIT]`, `[MODEL_MEMORY]`, `[INIT_TENSOR]`), stopped `[HOP_STAGE]`/`[AUDIO_FAULT]` traces, and periodic `[AUDIO]` telemetry every 1000 hops |
| `Release` (`build/`) | Silent continuous audio; `UART2` and debug drivers compiled out and clock-gated; retains `g_stats` debug symbols in AXF for SWD inspection |
| `M55M1_AUDIO_RELEASE_PROBE=ON` | Opt-in Release build (`build/`): runs up to 60,000 hops silently (or stops on first fault), stops DMA, and reports `[AUDIO_RELEASE_PROBE]` & `[AUDIO_RELEASE_RESULT]` over `UART2` |
| `M55M1_AUDIO_UART_PCM_CAPTURE=ON` | Opt-in Release build (`build/`): streams 1 second of aligned `(input_pcm16, fir_output_pcm16)` over `UART2` (`DFIRPCM1` packet, received by `tools/receive_deepfir_audio.py`) then stops audio |
| `M55M1_DEEPFIR_COMPILED_REPLAY=ON` | Audio DMA stopped; executes `deepfir_inference_replay_poll()` via `g_deepfir_replay_mailbox` driven by `tools/replay_deepfir_r2.py` |

Opt-in Release modes share `build/`; run them sequentially and restore silent product Release afterward with `.\build.bat release build`.

---

## Hardware Interfaces, Programming & Debugging

| Interface | M55M1 Pins | Peripheral / Function |
| --- | --- | --- |
| DMIC1 | `PA1` (`CLK`), `PA2` (`DAT`) | `DMIC0` CH2 via `LPPDMA0` ch0 |
| I2S1 | `PA8` (`DO`), `PA10` (`MCLK`), `PA11` (`BCLK`), `PB0` (`LRCK`) | `I2S1` TX via `PDMA0` ch0 (`TLV320DAC3100`) |
| I2C0 | `PA4` (`SDA`), `PA5` (`SCL`) | Codec control (`0x18` @ 400 kHz) + GPIO bus recovery |
| Debug UART2 | `PC5` (`TX`), `PC4` (`RX`) | `115200-8N1` diagnostics (Debug/opt-in only; schematic also labels BLE nets as `UART2`) |
| SWD | `PF0` (`SWDIO`), `PF1` (`SWCLK`) | Programming, debugging, and cold recovery (`J4` header) |

Install the pinned Nuvoton OpenOCD runtime from `Firmware/`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\openocd\install.ps1
```

Because the tested CH549F probe has no physical `nRESET` output, follow the exact `m55m1_program` guards, VS Code launch profiles, and cold-power-cycle recovery procedure in [tools/openocd/README.md](tools/openocd/README.md).

---

## Tests and Verification

Run from `Firmware/`:

```powershell
python -m unittest discover -s tests -v
python tools/verify_mve_disassembly.py build/M55M1_GestureAI.axf
git diff --check
```

The `tests/` directory contains 46 `test_*.py` suites validating layer boundaries, C coding style, repository hygiene, OpenOCD config safety, model SHA-256 provenance, fixed-point / MVE / STFT / FIR numerical parity, and mocked driver/board state machines. Report host compiler blockers, skipped checks, target build outcomes, and physical-board measurements separately.

---

## Documentation Index

### Architecture & Coding Standards
| Document | Description |
| --- | --- |
| [docs/architecture_contract.md](docs/architecture_contract.md) | Normative system architecture, layering, clocks, pins, DMA, cache coherency, scheduling, Ethos-U, and future BLE contracts |
| [docs/c_style_guide.md](docs/c_style_guide.md) | Project C/C++ formatting, naming, Doxygen, ownership, and real-time rules |

### Detailed Module Reference (`docs/modules/`)
| Module Document | Scope |
| --- | --- |
| [docs/modules/app.md](docs/modules/app.md) | `app/main.c` boot composition and superloop |
| [docs/modules/audio_pipeline.md](docs/modules/audio_pipeline.md) | `services/audio_pipeline/` hop orchestration, `< 1 ms` budget, stats, recovery, Release Probe, UART capture |
| [docs/modules/deepfir.md](docs/modules/deepfir.md) | `services/deepfir/` STFT features, TFLM/Ethos-U service, tensor binding, Q31 carry, FIR synthesis & Helium MVE |
| [docs/modules/audio_transport.md](docs/modules/audio_transport.md) | `drivers/audio_transport/` board/codec seam and race-free WFI idle |
| [docs/modules/tlv320dac3100.md](docs/modules/tlv320dac3100.md) | `drivers/tlv320dac3100/` bounded I2C state machine, codec init/depop, gain ceiling, PDMA ring |
| [docs/modules/ethosu_runtime.md](docs/modules/ethosu_runtime.md) | `drivers/ethosu_runtime/` Ethos-U55 singleton lifecycle, cache hooks, and `ethosu_tflm_bridge.cpp` |
| [docs/modules/debug_uart_tx.md](docs/modules/debug_uart_tx.md) | `drivers/debug_uart_tx/` 2048 B SPSC ring UART IRQ/DMA transmitter |
| [docs/modules/board.md](docs/modules/board.md) | `board/` clocks, pins, I2C recovery, DMIC capture, power gating, stack monitor, SysTick timebase, NPU board |
| [docs/modules/common.md](docs/modules/common.md) | `common/` lock-free SPSC byte ring, SHA-256, wrapping counter, startup & I2C trace structs |
| [docs/modules/models_and_tools.md](docs/modules/models_and_tools.md) | `models/deepfir/`, `cmake/` toolchain & scatter file, `tools/`, and `tests/` overview |

### Component Datasheets & Reference Manuals (`docs/datasheets/`)
| File | Reference |
| --- | --- |
| [en-us--DS_M55M1_Series_EN_Rev1.00.pdf](docs/datasheets/en-us--DS_M55M1_Series_EN_Rev1.00.pdf) | Nuvoton M55M1 Series Datasheet (Rev 1.00) |
| [en-us--TRM_M55M1_Series_EN_Rev1.02.pdf](docs/datasheets/en-us--TRM_M55M1_Series_EN_Rev1.02.pdf) | Nuvoton M55M1 Series Technical Reference Manual (Rev 1.02) |
| [en-us--UM_NuMaker-GestureAI-M55M1_EN_Rev1.00.pdf](docs/datasheets/en-us--UM_NuMaker-GestureAI-M55M1_EN_Rev1.00.pdf) | NuMaker-GestureAI-M55M1 User Manual (Rev 1.00) |
| [SCH_NuMaker-GestureAI-M55M1_V10.pdf](docs/datasheets/SCH_NuMaker-GestureAI-M55M1_V10.pdf) | NuMaker-GestureAI-M55M1 Reference Schematic (V1.0) |
| [mp34dt05.pdf](docs/datasheets/mp34dt05.pdf) | ST MP34DT05TR-A MEMS PDM Digital Microphone Datasheet |
| [tlv320dac3100.pdf](docs/datasheets/tlv320dac3100.pdf) | TI TLV320DAC3100 Low-Power Stereo Audio DAC Datasheet |

### Tooling, Driver Notes, Models & Verification Records
- [tools/openocd/README.md](tools/openocd/README.md) — OpenOCD installation, VS Code Flash/Attach/Probe profiles, SWD wiring, and recovery
- [models/README.md](models/README.md) & [models/deepfir/DSP_CONTRACT.md](models/deepfir/DSP_CONTRACT.md) — Model packaging policy and normative DSP specification
- [docs/driver/mp34dt05_dmic.md](docs/driver/mp34dt05_dmic.md) & [docs/driver/tlv320dac3100.md](docs/driver/tlv320dac3100.md) — Hardware driver bring-up notes
- [docs/verification/2026-11-14-pipeline-cleanup.md](docs/verification/2026-11-14-pipeline-cleanup.md) & [docs/verification/2026-11-09-continuous-product/README.md](docs/verification/2026-11-09-continuous-product/README.md) — Verification records and build evidence
- [Hardware README](../Hardware/README.md) — Custom PCB schematics, layout, BOM, and fabrication files

## License

Firmware uses the [Apache License 2.0](LICENSE). Vendored components under `libs/` remain subject to their own respective licenses.
