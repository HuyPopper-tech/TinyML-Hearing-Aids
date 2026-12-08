# Repository Guidelines

## Scope and Current Firmware

These guidelines apply within `Firmware/`. Paths and commands below are relative to
this directory. Read the [repository guidelines](../AGENTS.md) and
[firmware README](README.md) for shared conventions and setup. The KiCad design
lives in the sibling [Hardware directory](../Hardware/README.md).

The active application targets the custom Nuvoton M55M1R2LJAE PCB and runs a
bare-metal event loop. It processes mono 16 kHz audio in 16-sample hops using
DeepFIR R2, TensorFlow Lite Micro, Ethos-U55, and Cortex-M55 Helium/MVE.
Capture uses signed PCM16 (+36 dB DMIC, hardware HPF enabled); playback uses PCM16 through TLV320DAC3100.
CMSIS-RTOS2 is not used currently.

## Structure and Ownership

Follow `app -> services -> drivers -> board -> libs`.

- `app/` composes startup and the foreground loop through public service APIs.
- `services/audio_pipeline/` owns hop scheduling, fault handling, and statistics.
  `services/deepfir/` owns conditioning, features, inference, recurrent feedback,
  FIR reconstruction, and filtering.
- `drivers/` owns component and transport behavior through public interfaces.
- `board/` owns pins, clocks, DMA bindings, interrupts, cache handling, and recovery.
- `common/` is optional and dependency-free.
- `models/deepfir/` contains generated or read-only artifacts and provenance.
  Only the inference service accesses model artifacts.
- `libs/` is vendored BSP, CMSIS, TFLM, and supporting code.
  Do not edit `libs/` unless explicitly requested.

Keep each module focused, with explicit interfaces and minimal coupling.
Services use public driver APIs; vendor and register access belongs in the lower
layers. Add interfaces for real substitutions or test seams. Reuse Nuvoton
StdDriver APIs instead of introducing generic wrappers.

## Build and Development

Install CMake 3.20+, Ninja, Python 3, and licensed Arm Compiler for Embedded 6.
Run from `Firmware/` on Windows:

```powershell
.\build.bat debug config
.\build.bat debug build
.\build.bat release build
python -m unittest discover -s tests -v
git diff --check
```

The Windows build entry point is `build.bat debug build`; the POSIX equivalent is
`./build.sh debug build`. Both scripts support `release`, `config`, `only`, and
`clean`. Debug outputs go into `build-debug/`; Release outputs go into `build/`.
Configure before editing compiler-sensitive code, and restart clangd after
switching profiles. Open this directory in VS Code.

Ordinary Debug/Release run continuously. Standard scripts disable Release Probe,
compiled replay, and UART PCM capture. Follow the diagnostic guides for opt-in
configurations; Release Probe shares the Release build directory.

## Coding Style

Follow [.clang-format](.clang-format), using four spaces, attached braces, and
a 100-column limit. Always brace control statements. Use `snake_case` functions
and variables, `snake_case_t` typedefs, and module-prefixed `UPPER_CASE` macros.

Public headers use `#pragma once` and `extern "C"` guards. New C/header files
document purpose, author, and date. Order includes as standard, project, then
vendor headers. Document public API units, ownership, and synchronization.
Do not use ESP-IDF APIs or ESP-IDF CMake.

## Realtime and Hardware Rules

Use fixed-capacity buffers after audio starts. ISRs must not block, allocate memory, log,
parse protocols, run DSP/inference, write flash, or acquire mutexes. They acknowledge
hardware, transfer descriptors, and signal foreground work. Audio has priority
over background tasks. Document DMA producer/consumer ownership, alignment,
cache direction, and barriers.

Before flashing or changing pins/clocks/DMA, identify affected signals and recovery
access. Current bindings include DMIC PA1/PA2, I2S1 PA8/PA10/PA11/PB0, I2C0 PA4/PA5,
and debug UART2 PC5 TX/PC4 RX. Preserve PF0/PF1 SWD and access to
SWDIO, SWCLK, nRESET, GND, and VREF/3V3. The documented CH549 probe lacks physical
nRESET output. Follow the [OpenOCD guide](docs/M55M1_OPENOCD_DEBUG.md).

### Future BLE and Settings Work

BLE configuration only; do not add OTA, bootloader, or rollback behavior without
an approved design. BLE/settings integration remains future work. The current
schematic uses UART2-labelled BLE nets, while firmware uses UART2 for debug.

For an approved BLE integration, resolve that wiring and provide
dedicated UART TX, RX, RTS, and CTS. Account for WKP, LINK, MOD, and DISC, plus RST when available.
Use MOD for module maintenance and keep AT/log traffic out of the product stream.
Future settings must follow
`pending -> active at an audio frame boundary -> explicit commit -> deferred NVM write`.
Validate before pending; audio reads active settings only.

## Testing and Contribution Checks

Use Python `unittest` and `test_*.py` filenames. Define proportionate acceptance
checks before implementation. Preserve numeric contracts, failure handling,
meaningful assertions, and cohesive coverage. Run
`python -m unittest discover -s tests -v`, `git diff --check`, and relevant target
builds. Report compiler/license failures, environment blockers, and skipped checks
accurately. Keep model hashes and generated bindings consistent.

Use scoped commits such as `feat(audio): ...` or `docs(firmware): ...`.
Describe changes, validation, and limitations in pull requests. Exclude generated
builds, caches, compilation databases, local diagnostics, and unrelated files.
Preserve existing untracked content.

## Agent Workflow and Documentation

Default to the Light route for bounded tasks and inspect relevant files directly.
Obtain confirmation before deleting main project documents.

Batch independent read-only inspections and nonconflicting checks using
`Promise.allSettled()` when partial results remain useful. Keep dependent work,
overlapping writes, Git mutations, and builds sharing outputs sequential.

Record verified facts in durable documentation. Keep temporary reasoning and raw
logs in local scratch space. Distinguish host tests, target builds, replay, and
physical-board measurements when reporting results.
