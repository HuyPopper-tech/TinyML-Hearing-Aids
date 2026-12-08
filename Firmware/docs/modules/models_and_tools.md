# Models, Build System, Host Tools, and Tests

This guide documents the supporting non-C/C++ directories in `Firmware/`: the active model package (`models/deepfir/`), CMake toolchain/linker configuration (`cmake/`), Python build/diagnostic scripts (`tools/`), and the host test suite (`tests/`).

---

## 1. Deployed Model Package (`models/deepfir/`)

`models/deepfir/` holds the immutable deployed DeepFIR R2 quantized model artifacts. Only `services/deepfir/` accesses headers and data from this directory; `models/deepfir/**` files are read-only and verified byte-for-byte via SHA-256 checksums.

| Artifact | Role |
| --- | --- |
| [`models/deepfir/DSP_CONTRACT.md`](../../models/deepfir/DSP_CONTRACT.md) | Normative mathematical DSP, STFT, tensor, FIR synthesis, and `b+2` schedule contract |
| [`models/deepfir/integration_manifest.json`](../../models/deepfir/integration_manifest.json) | Active package SHA-256 inventory (`516,848` B compiled Vela model, `deployment_approved: false`) |
| [`models/deepfir/source_integration_manifest.json`](../../models/deepfir/source_integration_manifest.json) | Upstream export manifest (`47` verified artifact hashes) |
| [`models/deepfir/m55m1_model_package.cmake`](../../models/deepfir/m55m1_model_package.cmake) | Declares `M55M1_MODEL_SOURCES`, `M55M1_MODEL_INCLUDE_DIRS`, and compile definitions |
| `deepfir_model_data.cc` / `.h` | 32-byte aligned Vela-compiled TFLite byte array (`g_deepfir_model`) |
| `deepfir_model_qparams.h`, `deepfir_*contract.h`, `*.json` | Exact INT16 scales, zero points, Q31 feedback constants, state coordinates, and Vela/PTQ receipts |

---

## 2. CMake Toolchain & Memory Layout (`cmake/`)

| File | Purpose |
| --- | --- |
| [`cmake/armclang.cmake`](../../cmake/armclang.cmake) | Arm Compiler 6 (`armclang`, `armasm`, `armlink`, `armar`, `fromelf`) toolchain setup targeting `cortex-m55` hard-float + Helium MVE with microlib and `-g` DWARF in Debug |
| [`cmake/m55m1_audio.scf`](../../cmake/m55m1_audio.scf) | Scatter linker script defining APROM (`0x00100000`, 2 MiB), `ITCM` (`0x00000000`, 64 KiB), `DTCM_VTOR` + `DTCM` + Stack (`0x20000000`, 128 KiB), `U55_MODEL_RAM` (`0x20100000`, 768 KiB), cacheable RW SRAM, `SRAM_NONCACHEABLE` (`0x20230000`, 128 KiB), and `LPSRAM` (`0x20310000`, 8 KiB) |
| [`cmake/model_package.cmake`](../../cmake/model_package.cmake) | Validates `M55M1_MODEL_PACKAGE_DIR`, blocks model sources from escaping `models/deepfir/` or `services/`, and forbids duplicate `ethosu_driver` or `NPU_IRQHandler` symbols |
| [`cmake/tensorflow_lite_micro.cmake`](../../cmake/tensorflow_lite_micro.cmake) | Builds static `TensorFlowLiteMicro` library from `libs/tensorflow/`, replacing generic kernels with CMSIS-NN optimized ones (`CMSIS_NN=1`, `TF_LITE_STATIC_MEMORY=1`) and excluding upstream generic `ethosu.cpp` in favor of `ethosu_tflm_bridge.cpp` |

### Key CMake Build Options ([`CMakeLists.txt`](../../CMakeLists.txt) & [`CMakePresets.json`](../../CMakePresets.json))
- **Presets:** `m55m1-release` (`build/`) and `m55m1-debug` (`build-debug/`).
- **Fixed / Validated Audio Gains:** `M55M1_DMIC_GAIN_DB=36` (forced), `M55M1_DAC_GAIN_DB=-9` (range `[-63, 0]`).
- **Core Features (ON by default):** `M55M1_ENABLE_DSP`, `M55M1_ENABLE_NN`, `M55M1_ENABLE_ETHOSU_RUNTIME`, `M55M1_ENABLE_TFLM`, `M55M1_ENABLE_DCACHE`, `M55M1_ENABLE_DAC_I2S_OUTPUT`, `M55M1_DEEPFIR_MVE`, `M55M1_MODEL_IN_SRAM`.
- **Mutually Exclusive Opt-In Diagnostics (OFF by default):**
  - `M55M1_AUDIO_RELEASE_PROBE=ON` (Release + DAC/I2S required; finite 60,000-hop profiling)
  - `M55M1_AUDIO_UART_PCM_CAPTURE=ON` (Release + UART2 + DAC/I2S + Ethos-U/TFLM required)
  - `M55M1_DEEPFIR_COMPILED_REPLAY=ON` (audio stopped; SWD replay mailbox)

---

## 3. Host Tools (`tools/`)

| Tool | Purpose |
| --- | --- |
| [`tools/import_deepfir_r2.py`](../../tools/import_deepfir_r2.py) | Verifies all `47` hashes in the source R2 export package, archives previous `models/deepfir/`, and imports verified artifacts |
| [`tools/replay_deepfir_r2.py`](../../tools/replay_deepfir_r2.py) | Drives the compiled SWD mailbox (`g_deepfir_replay_mailbox`) over OpenOCD on a running replay firmware without flashing or resetting |
| [`tools/receive_deepfir_audio.py`](../../tools/receive_deepfir_audio.py) | Triggers (`'C'`), validates CRC-32 `DFIRPCM1` packets over UART2, and writes `input.wav`, `fir_output.wav`, and `report.json` |
| [`tools/report_model_sram.py`](../../tools/report_model_sram.py) | Runs automatically after Debug builds to parse `M55M1_GestureAI.axf.map` and report `U55_MODEL_RAM`, tensor arena, adapter, and state SRAM sizes |
| [`tools/verify_mve_disassembly.py`](../../tools/verify_mve_disassembly.py) | Inspects AXF disassembly and linker map to confirm real Cortex-M55 Helium `q0..q7` instructions exist inside all 10 required DSP/feature/feedback kernels |
| [`tools/openocd/`](../../tools/openocd/README.md) | Pinned Nuvoton OpenOCD installer, CH549 CMSIS-DAP target/flash configs, and recovery guide |

---

## 4. Verification & Test Suite (`tests/`)

Run all host tests from `Firmware/`:

```powershell
python -m unittest discover -s tests -v
```

The suite contains 46 `test_*.py` modules covering five validation categories:
- **Repository, Style & Architecture Contracts:** `test_project_style.py` (enforces `app -> services -> drivers -> board -> libs`, headers, formatting), `test_repository_hygiene.py`, `test_codex_agent_guidance.py`, `test_cmake_model_package_policy.py`, `test_tensorflow_library_layout.py`, `test_profile_partition.py`.
- **Model Identity & Provenance:** `test_r2_integration.py` (verifies all SHA-256 digests in `integration_manifest.json`), `test_complex3_contract.py`, `test_deepfir_linkage_contract.py`, `test_model_diagnostic_contract.py`, `test_sha256_long_input.py`.
- **Numerical DSP, MVE & Schedule Parity (Host C compilation):** `test_complex3_stream.py`, `test_deepfir_exact_feature_lut.py`, `test_deepfir_fir_blend_cache.py`, `test_deepfir_fir_mve.py`, `test_deepfir_state_carry.py`, `test_r2_cmsis.py`, `test_r2_optimization.py`, `test_r2_schedule.py`, `test_r2_replay.py`, `test_pcm16.py`, `test_mve_verification_ranges.py`.
- **Driver, Board & Transport Seams (Mocked hardware C tests):** `test_tlv320dac3100_driver.py`, `test_codec_i2c_transaction.py`, `test_continuous_low_power.py`, `test_r2_dma_ownership.py`, `test_ethosu_runtime_contract.py`, `test_ethosu_runtime_host.py`, `test_fixed_byte_ring.py`, `test_frontend_ring.py`, `test_custom_dmic.py`, `test_debug_uart_dma.py`, `test_board_npu_memory.py`, `test_audio_startup_trace.py`, `test_i2c_recovery_trace.py`.
- **Tooling, Build & Diagnostic Configuration:** `test_build_scripts.py`, `test_audio_gain_config.py`, `test_debug_configuration.py`, `test_deepfir_adapter_stage_probe.py`, `test_deepfir_audio_release_probe.py`, `test_deepfir_audio_runtime_debug.py`, `test_deepfir_uart_capture.py`, `test_deepfir_uart_capture_firmware.py`, `test_isolated_audio_test_apps.py`, `test_m55m1_openocd_support.py`, `test_pf01_uart_firmware.py`.

> **Environment Note:** Tests that compile and execute C/C++ harnesses on the host require a working host `gcc`/`g++` toolchain, while disassembly and OpenOCD checks expect Arm tools or installed `.runtime/` artifacts as applicable.
