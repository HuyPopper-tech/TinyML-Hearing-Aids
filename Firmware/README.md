# TinyML Hearing-Aid Firmware

Bare-metal speech-enhancement firmware for the custom M55M1 hearing-aid PCB. The active application runs DeepFIR R2 using TensorFlow Lite Micro and Ethos-U55, with feature extraction, recurrent-state feedback, FIR reconstruction, and waveform processing on Cortex-M55.

The hardware design is in the sibling [Hardware directory](../Hardware/README.md). All commands below run from `Firmware/` unless a different working directory is explicitly shown.

## Runtime configuration

| Property | Current configuration |
| --- | --- |
| MCU | Nuvoton M55M1R2LJAE |
| CPU | Cortex-M55, 220 MHz configuration |
| DSP | CMSIS-DSP with Helium/MVE kernels |
| Inference | TensorFlow Lite Micro with Ethos-U55 runtime |
| Sampling | Mono, 16 kHz |
| Processing hop | 16 samples, corresponding to a 1 ms interval |
| Input | DMIC FIFO24/DMA32, sign-extended PCM24 |
| Output | PCM16 through I2S1 DMA to TLV320DAC3100 |
| Model placement | SRAM enabled by the standard build scripts |
| Scheduling | Bare-metal event loop, DMA-driven capture and playback |
| Application entry | `app/main.c` |

The 1 ms hop determines the interval between processing blocks. It does not establish the acoustic latency of the complete device.

## Audio processing

```text
DMIC DMA
  → signed PCM24 conversion and normalization
  → software preamplifier, compressor, and input limiter
  → shared conditioned float samples
      ├── spectral analysis → quantized DeepFIR R2 controller
      │                          → recurrent feedback and FIR reconstruction
      └── waveform history ────────────────────→ FIR / crossfade
  → PCM16 conversion
  → I2S1 DMA
  → TLV320DAC3100
```

The causal frontend uses a 256-sample Hamming-windowed FFT, advances by 16 samples, and retains the feature context required by the deployed model. The controller consumes three INT16 inputs and produces four INT16 outputs representing gain, phase, and updated recurrent states. The DSP path applies 128-tap FIR filters with a 16-sample crossfade.

The production input conditioner uses a -12 dBFS compressor threshold, a 3:1 ratio, a 6 dB knee, and 3/120 ms attack/release constants. An independent limiter uses a -1 dBFS input ceiling. Gain settings and dynamics operate before model analysis and FIR waveform processing. The limiter's digital input ceiling requires separate acoustic calibration at the headphone output.

Audio processing runs in the foreground. Interrupt handlers acknowledge events and transfer buffer ownership. Realtime buffers have fixed capacity, and background work must fit around audio deadlines. The [pipeline verification record](docs/verification/2026-11-14-pipeline-cleanup.md) explains the numerical checks and runtime boundaries.

## Source layout and responsibilities

```text
Firmware/
├── app/                 Boot composition and foreground event loop
├── services/
│   ├── audio_pipeline/  Hop scheduling, processing, fault handling, and statistics
│   └── deepfir/         Conditioning, features, model adapter, inference, and FIR DSP
├── drivers/             Audio transport, DAC, debug UART, and Ethos-U runtime
├── board/               PCB pins, clocks, DMA, IRQs, power, and timebase
├── common/              Portable utilities
├── models/deepfir/      Deployed model, contracts, quantization data, and provenance
├── libs/                Vendored BSP, CMSIS, TFLM, and supporting libraries
├── cmake/               Toolchain, linker layout, and dependency integration
├── tests/               Host, architecture, numeric, and configuration checks
├── tools/               OpenOCD installation, model import, replay, and diagnostics
├── docs/                Engineering guides and verification records
├── agent_docs/          Project context and development history
├── CMakeLists.txt       Firmware build definition
├── CMakePresets.json    Debug and Release CMake presets
├── build.bat            Windows build entry point
└── build.sh             POSIX build entry point
```

The dependency direction is `app → services → drivers → board → libs`. The `common/` directory holds portable utilities. The inference service accesses model artifacts, while the board layer owns pin and peripheral configuration.

## Prerequisites

| Tool | Purpose |
| --- | --- |
| CMake 3.20 or newer | Configure and generate builds |
| Ninja | Execute the generated build |
| Arm Compiler for Embedded 6 | Compile and link the Cortex-M55 firmware |
| Active Arm compiler license | Enable compiler and linker execution |
| Python 3 | Build helpers and host tests |
| Host C/C++ compiler | Execute native numeric and mocked-hardware tests |
| Git | Version control and whitespace checks |
| Nuvoton OpenOCD and Arm GNU GDB | Programming and debugging |
| VS Code with Cortex-Debug and clangd | Use the supplied editor tasks and launch profiles |

The Windows build script tries the local Arm Compiler 6.24 installation and a Ninja installation bundled with STM32CubeCLT when those tools are absent from `PATH`. Update your environment to match your installation. The POSIX script expects toolchain executables on `PATH`.

Vendored runtime libraries and the active model artifacts are included in this tree. Historical training packages and local diagnostics are stored separately from the tracked runtime inputs.

## Build

### Windows

From the repository root:

```powershell
cd Firmware
.\build.bat debug config
.\build.bat debug build
.\build.bat release build
```

### Linux or WSL

From the repository root, with a working Arm Compiler for Embedded installation:

```bash
cd Firmware
./build.sh debug config
./build.sh debug build
./build.sh release build
```

### Script actions

Both scripts accept `[release|debug] [build|config|only|clean]`.

| Action | Behavior |
| --- | --- |
| `config` | Configure the chosen profile and refresh the editor compilation database |
| `build` | Configure, then build |
| `only` | Build the existing configured directory |
| `clean` | Remove the chosen build directory, configure it, and rebuild |

Running a script without arguments configures and builds Release. Debug writes to `build-debug/`, and Release writes to `build/`.

Each successful target build generates `M55M1_GestureAI.axf`, `M55M1_GestureAI.bin`, and linker analysis output including `M55M1_GestureAI.axf.map`. Use the AXF and BIN from the same build for debugging and programming.

The CMake presets are `m55m1-debug` and `m55m1-release`. The scripts also refresh `compile_commands.json`, making them the normal entry point for editor development.

### Editor setup

Open `Firmware/` as the VS Code workspace to use `.vscode/tasks.json` and `.vscode/launch.json`. Configure a Debug or Release profile before editing compiler-sensitive code. Restart clangd after changing profiles.

The compilation database is copied on Windows and linked on POSIX to the most recently configured profile. After relocating the checkout, configure a fresh build directory because existing CMake caches contain absolute paths.

## Audio gain settings

| CMake variable | Default | Accepted range | Effect |
| --- | --- | --- | --- |
| `M55M1_DMIC_GAIN_DB` | 12 dB | -127 to 36 dB | Digital DMIC gain before capture |
| `M55M1_SOFTWARE_GAIN_DB` | 21 dB | 0 to 36 dB | Input gain before compression and shared analysis/FIR processing |
| `M55M1_DAC_GAIN_DB` | -9 dB | -63 to 0 dB | DAC startup digital volume and runtime ceiling |

Values must be canonical whole-dB integers. Configure overrides after selecting a build profile:

```powershell
.\build.bat release config
cmake -S . -B build -DM55M1_DMIC_GAIN_DB=12 -DM55M1_SOFTWARE_GAIN_DB=21 -DM55M1_DAC_GAIN_DB=-9
.\build.bat release build
```

The build scripts preserve cached gain overrides. Set each build directory separately. See the [gain configuration guide](docs/AUDIO_GAIN_CONFIGURATION.md) for validation rules and signal-level implications.

## Model artifacts and diagnostics

The standard build selects `models/deepfir/`. Its integration manifest records the package identity, hashes, and deployment status. The candidate ABI is `deepfir_ablation_r2_ac_v1_gain_phase_split_range_hc_v2`.

Generated tensor bindings, state-coordinate mappings, quantization parameters, and model bytes belong to one compatible package. Model changes should go through the import and parity workflow. See the [integration record](docs/r2_custom_integration.md), [DSP contract](models/deepfir/DSP_CONTRACT.md), and [integration manifest](models/deepfir/integration_manifest.json).

| Build mode | Behavior |
| --- | --- |
| Debug | Continuous audio with initialization and diagnostic reporting |
| Ordinary Release | Continuous audio with UART reporting gated off |
| Release Probe | Finite instrumented observation with reporting after audio stops |
| Compiled Replay | Debugger-mailbox replay with audio stopped |

The standard scripts set probe, UART PCM capture, and compiled replay options to OFF. Opt-in diagnostics require the corresponding documented configuration. Release Probe tasks share `build/` with ordinary Release, so these tasks must run sequentially. The current custom-PCB UART WAV capture path remains unresolved. Use the documented SWD workflow for current input trials. See the [input trial procedure](docs/INPUT_LONG_TRIAL.md) and [programming guide](docs/M55M1_OPENOCD_DEBUG.md).

## Hardware interfaces and programming

| Interface | MCU pins |
| --- | --- |
| DMIC1 | PA1 clock, PA2 data |
| I2S1 | PA8 data out, PA10 MCLK, PA11 BCLK, PB0 LRCK |
| I2C0 DAC control | PA4 SDA, PA5 SCL |
| Debug UART2 | PC5 TX, PC4 RX, 115200 baud, 8-N-1 |
| SWD | PF0 SWDIO, PF1 SWCLK |

The hardware schematic also routes the BLE bridge using UART2-labelled nets. Check that wiring before connecting a debug serial adapter. BLE transport and product settings require further integration beyond the current audio application.

Install the pinned Nuvoton OpenOCD runtime from `Firmware/`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\openocd\install.ps1
```

The installer validates the distribution hash and places it under the Git-ignored `tools/openocd/.runtime/` directory. Configure the Cortex-Debug GNU toolchain path for your machine, then choose the matching Debug or Release profile.

The CH549 probe used by the documented setup has no physical nRESET output. Preserve SWD access, ground, and target voltage reference, and follow the board-specific reset and recovery instructions before programming. The [OpenOCD guide](docs/M55M1_OPENOCD_DEBUG.md) covers wiring, verified programming, target checks, attach behavior, and recovery.

## Tests and verification

Run the complete host suite from `Firmware/`:

```powershell
python -m unittest discover -s tests -v
git diff --check
git diff --cached --check
```

On hosts where Python is named `python3`, use that executable. The suite covers source-layer boundaries, build/debug configuration, buffer ownership, numeric processing, model identity, and mocked hardware interactions. Some checks require a native C/C++ compiler, Arm compiler access, installed OpenOCD, or existing target linker maps.

Debug and Release target builds passed after the directory reorganization. Seventeen focused repository/configuration/linker-placement checks passed. The complete host suite encountered a local MinGW/GCC startup failure. These observations describe the reorganization verification, while dated records under `docs/verification/` preserve earlier evidence.

For board evaluation, record the board revision, build configuration, AXF/BIN hashes, audio settings, power source, and debugger state alongside the measurements. The integration manifest currently records `deployment_approved=false`.

## Further reading

| Document | Contents |
| --- | --- |
| [R2 integration](docs/r2_custom_integration.md) | Model identity, runtime contract, replay, and acceptance |
| [Gain configuration](docs/AUDIO_GAIN_CONFIGURATION.md) | Gain defaults, ranges, and overrides |
| [OpenOCD debugging](docs/M55M1_OPENOCD_DEBUG.md) | Installation, programming, attach, and recovery |
| [Input long trial](docs/INPUT_LONG_TRIAL.md) | PCM24 conditioning and sustained board observation |
| [Low-power operation](docs/continuous_low_power.md) | Idle policy and board power-comparison procedure |
| [Pipeline verification](docs/verification/2026-11-14-pipeline-cleanup.md) | Numerical and build evidence with board verification limits |
| [Hardware README](../Hardware/README.md) | Schematics, PCB, interfaces, and manufacturing files |

## License

Firmware uses the existing [Apache License 2.0](LICENSE). Consult the license files accompanying vendored components under `libs/` for their respective terms.
