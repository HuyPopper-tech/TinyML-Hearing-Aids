# CLAUDE.md

This file provides guidance for working in `Firmware/`. Follow repository policy in `AGENTS.md` and code formatting rules in `.clang-format`.

## Project Overview

Bare-metal TinyML hearing-aid firmware targeting Nuvoton M55M1 (`M55M1R2LJAE`, Cortex-M55 + Ethos-U55 NPU). The build system uses CMake, Ninja, and Arm Compiler for Embedded 6 (`armclang`). Firmware executes secure-only with TrustZone disabled.

## Common Commands

Run commands from `Firmware/` (on Windows PowerShell, use `.\build.bat`; on POSIX, `./build.sh`):

```powershell
# Configure active profile and refresh Firmware/compile_commands.json for clangd.
.\build.bat debug config
.\build.bat release config

# Configure and build AXF/BIN artifacts (build-debug/ or build/).
.\build.bat debug build
.\build.bat release build

# Rebuild configured profile or clean/reconfigure.
.\build.bat debug only
.\build.bat release clean

# Run host unit/contract tests and MVE disassembly check.
python -m unittest discover -s tests -v
python tools/verify_mve_disassembly.py build/M55M1_GestureAI.axf
git diff --check
```

Build prerequisites: CMake 3.20+, Ninja, Python 3, licensed Arm Compiler 6 (`armclang`, `armasm`, `armlink`, `armar`, `fromelf`), and host C/C++ compilers (`gcc`/`g++`) for host-executed tests under `tests/`. Restart `clangd` after switching build profiles.

## Architecture

Strict layer dependency direction:

```text
app -> services -> drivers -> board -> libs
```

- `common/`: portable, dependency-free fixed-capacity utilities (`fixed_byte_ring`, `sha256`, `wrapping_counter`, trace structs).
- `models/deepfir/`: immutable deployed DeepFIR R2 quantized model artifacts, headers, and `DSP_CONTRACT.md` (consumed exclusively by `services/deepfir/`).
- `app/`: minimal foreground entry (`main.c` initializes and runs `audio_pipeline_poll()` with idle gating).
- `services/audio_pipeline/`: non-reentrant foreground 16 kHz / 1 ms (16-sample) hop orchestrator enforcing the < 1 ms capture-to-publish deadline, fault restart recovery, and optional diagnostic telemetry/release probes.
- `services/deepfir/`: R2 DeepFIR streaming service: 256-point Hamming STFT compressed feature extraction (`|X|^0.3`, `(P+1e-16)^-0.35`), static TFLM/Ethos-U55 interpreter & arena validation, Q31 recurrent state feedback, Hermitian IDFT128 + roll-64 + tapered FIR synthesis, 16-sample Hann crossfade FIR, and PCM16 rendering with Helium MVE acceleration.
- `drivers/`: service-safe runtime adapters (`audio_transport/`, `tlv320dac3100/`, `ethosu_runtime/` + `ethosu_tflm_bridge.cpp`, `debug_uart_tx/`).
- `board/`: M55M1 clock setup (220 MHz APLL0 core, 73.728405 MHz APLL1 audio), DMIC1 (`PA1`/`PA2`, signed PCM16, +36 dB gain, hardware HPF enabled, OSR128, rising-edge latch) on LPPDMA0, optional I2S1/PDMA0/I2C0 codec pins (`PA4`/`PA5`), UART2 (`PC4`/`PC5`), SysTick-on-ACLK/2 timebase, stack high-water monitor, shallow CPU Idle (`WFI`), and Ethos-U55 board binding.
- `libs/`: vendored Nuvoton BSP, CMSIS, CMSIS-DSP/NN, and TFLM sources. Obtain explicit approval before modifying `libs/`.

Audio flow: `DMIC1 + LPPDMA0 -> audio_transport -> deepfir STFT/features -> Ethos-U55 R2 model -> IDFT128/crossfade FIR/PCM16 -> optional I2S1 + PDMA0 -> TLV320DAC3100`.

## Realtime & Coding Conventions

- Keep realtime audio buffers fixed-capacity and non-cacheable where accessed by PDMA/LPPDMA (`NVT_NONCACHEABLE`); maintain D-cache clean/invalidate boundaries around Ethos-U55 SRAM buffers.
- Keep ISRs bounded to flag clearing, cycle timestamping, descriptor/slot ownership updates, and `__DSB()` ordering — never log, allocate, wait on I2C, or run DSP/inference in ISRs.
- Follow `.clang-format` and `AGENTS.md`: LLVM 4-space indentation, attached braces, 100-column max line width, always brace control statements, `snake_case` functions/variables, `snake_case_t` typedefs, module-prefixed uppercase macros, `#pragma once` + `extern "C"` guards on public C headers, Doxygen `@file`/`@brief`/`@author`/`@date` blocks, and preserve SWD recovery access.
