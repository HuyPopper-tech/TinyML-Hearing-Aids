# Firmware Architecture Contract

Normative architecture, hardware binding, real-time scheduling, memory, DSP/model ABI, and safety contract for the TinyML Hearing-Aid Firmware targeting the custom Nuvoton M55M1 PCB (`M55M1R2LJAE`). Read alongside [c_style_guide.md](c_style_guide.md), [Firmware/AGENTS.md](../AGENTS.md), and [models/deepfir/DSP_CONTRACT.md](../models/deepfir/DSP_CONTRACT.md).

---

## 1. Layering and Module Ownership

All project-owned firmware follows a strict acyclic downward dependency hierarchy:

```text
app -> services -> drivers -> board -> libs
```

| Layer | Directory | Responsibilities & Boundary Rules |
| --- | --- | --- |
| Application | `app/` | Boot composition (`main.c`) and foreground superloop. Calls public `services/` APIs only; never accesses peripherals or model artifacts directly. |
| Services | `services/` | `audio_pipeline/` owns 16 kHz / 1 ms hop scheduling, fault detection/recovery, statistics, and diagnostic reporting. `deepfir/` owns feature extraction, static TFLM/Ethos-U inference orchestration, recurrent state carry, FIR synthesis, crossfade DSP, and exclusive access to `models/deepfir/`. |
| Drivers | `drivers/` | Component and transport abstractions (`audio_transport/`, `tlv320dac3100/`, `ethosu_runtime/`, `debug_uart_tx/`). Exposes explicit status enums and caller-owned structs; never reaches upward into `services/` or `app/`. |
| Board | `board/` | Owns M55M1 pin multiplexing, clocks (`APLL0`/`APLL1`), DMA channel bindings (`LPPDMA0`, `PDMA0`, `PDMA1`), IRQs, shallow CPU idle, stack painting, I2C bus recovery, NPU board setup, and wrap-safe cycle timebase. |
| Common | `common/` | Optional, dependency-free portable utilities (`fixed_byte_ring`, `sha256`, `wrapping_counter`, raw startup/I2C trace structs). Depends only on standard C headers. |
| Model Package | `models/deepfir/` | Immutable generated R2 DeepFIR model bytes, quantization headers, ABI contracts, and SHA-256 manifests. Accessed exclusively by `services/deepfir/`. |
| Vendor Libraries | `libs/` | Vendored Nuvoton BSP/StdDriver, CMSIS-Core/DSP/NN, and TensorFlow Lite Micro. Read-only; do not modify without explicit approval. |

**Cross-layer invariants:**
- Services and application modules must never directly dereference vendor peripheral registers (`I2C0`, `I2S1`, `DMIC0`, `PDMA0`, `LPPDMA`, `SYS`, `CLK`) or include ESP-IDF APIs.
- Generic HAL wrappers that merely rename Nuvoton StdDriver calls are forbidden; introduce an abstraction seam only for genuine hardware substitution or host unit testing.

---

## 2. Target Hardware, Clocks, Pins, and DMA Contract

### 2.1 Execution Model & Security State
- **MCU:** Nuvoton `M55M1R2LJAE` (Arm Cortex-M55 + Ethos-U55 NPU).
- **Security Mode:** Secure-only execution (`TrustZone` disabled; `SCB->VTOR` relocated to `DTCM_VTOR` at `0x20000000`).
- **RTOS Policy:** Bare-metal foreground event loop. `CMSIS-RTOS2` is not used.

### 2.2 Clock Tree
- **External Crystal (`HXT`):** 24 MHz (`Y1` on custom PCB).
- **Core Clock (`SCLK` / `APLL0`):** 220,000,000 Hz (`220 MHz`).
- **Audio PLL (`APLL1`):** Configured for `73,728,000 Hz`; validated readback `73,728,405 Hz` (`M55M1_AUDIO_AUDIO_APLL_READBACK_HZ`), feeding both `I2S1` and `DMIC0` from `APLL1_DIV2` so RX and TX remain rate-locked without sample slip.
- **DMIC Clocking:** `DMIC0` uses `APLL1_DIV2` with module divider `2` and `OSR = 128`, producing a `2.048 MHz` PDM clock (within the ST MP34DT05TR-A normal operating window of `1.2..3.25 MHz`) and `16,000 Hz` PCM output.
- **I2S / DAC Clocking:** `I2S1` uses `APLL1_DIV2` divided by `9` (`4.096 MHz` direct `MCLK = 256 * 16 kHz`), operating the TI TLV320DAC3100 with `PRB_P7`, `DOSR = 256`, and PLL bypassed/off.
- **Timebase:** SysTick configured on external `ACLK/2` (`ST0CKEN` enabled, `TICKINT` disabled) so it continues counting through CPU Idle (`WFI`). Returns core-cycle units at 2-cycle resolution wrapping at `2^25` units (`0x01FFFFFF`, ~152.52 ms at 220 MHz). Vendor `CLK_SysTickDelay()` must not reprogram SysTick after `m55m1_timebase_init()`.

### 2.3 Peripheral & Pin Assignment Contract

| Subsystem | Peripheral / Channel | MCU Pins | Notes |
| --- | --- | --- | --- |
| Microphone | `DMIC0` CH2 + `LPPDMA0` ch0 | `PA1` (`DMIC1_CLK`), `PA2` (`DMIC1_DAT`) | Signed PCM16, FIFO16, rising-edge latch, `+36 dB` fixed digital gain, hardware DC-removal HPF enabled (`DMIC_Open()` BSP default) |
| Headphone DAC Audio | `I2S1` TX + `PDMA0` ch0 | `PA8` (`DO`), `PA10` (`MCLK`), `PA11` (`BCLK`), `PB0` (`LRCK`) | `PDMA0` required because `LPPDMA` hardware request map does not support `I2S` |
| DAC Control | `I2C0` @ 400 kHz | `PA4` (`SDA`), `PA5` (`SCL`) | TI TLV320DAC3100 at 7-bit address `0x18`; GPIO bit-bang stuck-bus recovery runs before `I2C_Open()` |
| Debug UART (Debug / Opt-in only) | `UART2` @ 115200-8N1 (+ `PDMA1` ch0 when enabled) | `PC5` (`TX`), `PC4` (`RX`) | Gated off in ordinary Release; note schematic routes E104-BT5010A BLE bridge on `UART2`-labelled nets |
| SWD Debug / Recovery | `ICE` / SWD | `PF0` (`SWDIO`), `PF1` (`SWCLK`) | Must be preserved across all builds; CH549 probe lacks physical `nRESET` |

### 2.4 Build-Time Audio Gain Contract
- **`M55M1_DMIC_GAIN_DB`:** Forced to `36` (`+36 dB`) at CMake configure time across all profiles.
- **`M55M1_DAC_GAIN_DB`:** Whole-dB integer in `[-63, 0]`, defaulting to `-9` (`-9 dB`). Acts as both the startup DAC digital volume and the runtime driver ceiling (`M55M1_AUDIO_SAFE_MAX_GAIN_DB`); runtime requests above this ceiling are rejected.

---

## 3. Memory Map and Cache Coherency Contract

Linker layout is governed by [cmake/m55m1_audio.scf](../cmake/m55m1_audio.scf):

| Region | Address / Size | Purpose & Cache Policy |
| --- | --- | --- |
| `LR_ROM` / `ER_ROM` (APROM) | `0x00100000`, 2 MiB | Application code, read-only constants, load copy of model image |
| `ITCM` | `0x00000000`, 64 KiB | Fast instruction region |
| `DTCM_VTOR` + `DTCM` + Stack | `0x20000000`, 128 KiB | Relocated vector table, DTCM globals, MSP stack (`M55M1_STACK_SIZE`, default `0x2000` / 8 KiB) |
| `U55_MODEL_RAM` (`SRAM` start) | `0x20100000`, `0x000C0000` (768 KiB) | Runtime SRAM execution copy of `deepfir_model_data.o (+RO)` when `M55M1_MODEL_IN_SRAM=ON` |
| `RW_NOINIT` + `RW_RAM` + Heap | Cacheable SRAM up to `0x20230000` | Application `.data`/`.bss`, 64 KiB static TFLM tensor arena, DSP/feature/model state, heap (`0x0800` default, unused after init) |
| `SRAM_NONCACHEABLE` | `0x20230000`, 128 KiB (`0x00020000`) | `LPPDMA0`/`PDMA0` audio buffers & scatter-gather descriptors (`NVT_NONCACHEABLE`), and `audio_pipeline.c` `g_stats` for direct SWD visibility without cache clean |
| `LPSRAM` | `0x20310000`, 8 KiB | Low-power SRAM section |

**Cache Coherency Rules (`NVT_DCACHE_ON=1`):**
- The Cortex-M55 D-cache line size is 32 bytes.
- All DMA sample buffers and scatter-gather descriptor tables accessed by `LPPDMA0`/`PDMA0` reside in `SRAM_NONCACHEABLE` (`NVT_NONCACHEABLE`) and are 4-byte or descriptor-aligned.
- The compiled DeepFIR model flatbuffer (`516,848` bytes, 32-byte aligned) is copied to `U55_MODEL_RAM` (`0x20100000`), registered as `immutable_memory` with `ethosu_runtime`, cleaned from D-cache once at startup, and skipped during per-hop cache maintenance because the NPU only reads it.
- Mutable Ethos-U55 command-stream, tensor-arena, input, and output buffers use cache-line-aligned D-cache clean/invalidate hooks around NPU execution.

---

## 4. Real-Time Execution, Scheduling, and Power Contract

### 4.1 Capture-Process-Play Schedule (`b + 2`)
- **Format:** Mono signed PCM16, `16,000` samples/s, fixed hop `H = 16` samples (`1 ms` interval).
- **Schedule Shift:** Block `b` captured during `[t0 + bH, t0 + (b+1)H)` is processed during `[t0 + (b+1)H, t0 + (b+2)H)` and begins playback at `t0 + (b+2)H` (`32`-sample / `2 ms` scheduling shift). Startup fills two silence slots (`playback_slot` 0 and 1) before tagged audio blocks begin (`playback_slot = sequence + 1`).
- **Real-Time Deadline:** Total per-hop foreground processing (`audio_transport_take_capture` + feature extraction + Ethos-U55 invocation + Q31 feedback + IDFT128/taper + dual-FIR crossfade + PCM16 rendering + `audio_transport_submit_tagged` + IRQ jitter) MUST complete under **1 ms** (`1000 us`).

### 4.2 Foreground Loop, ISR Boundaries, and Low-Power Idle
- **Static Allocation Only:** Zero heap allocation (`malloc`/`free`) is permitted after `audio_pipeline_init()` completes. All audio, DSP, TFLM, and ring buffers are fixed-capacity.
- **ISR Constraints:** Interrupt handlers (`LPPDMA_IRQHandler`, `PDMA0_IRQHandler`, `NPU_IRQHandler`, UART TX IRQ) may ONLY acknowledge hardware flags, capture cycle timestamps, advance descriptor/slot ownership, execute `__DSB()`/`__ISB()`, and signal foreground work. ISRs MUST NEVER block, allocate memory, format/emit logs, perform I2C transfers, or execute DSP/neural inference.
- **Shallow Idle (`WFI`) Policy:** Between hops, `audio_pipeline_wait_for_work()` masks interrupts (`__get_PRIMASK()` / `__disable_irq()`), re-checks pending capture and all four transport fault counters (`dmic_overrun_blocks`, `dmic_dma_errors`, `dac_underrun_blocks`, `dac_dma_errors`), enters Cortex-M55 shallow CPU Idle (`SCR.SLEEPDEEP = 0`, `__DSB()`, `__WFI()`, `__ISB()`), and restores `PRIMASK`. An IRQ arriving between the check and `WFI` remains pending, wakes the core, and executes immediately upon unmask.
- **Clock Gating:** `m55m1_power_configure()` explicitly gates unused peripherals (unused UARTs, MCU ADC/DAC, USB, Ethernet, CAN, camera, SPI, QSPI, `I2S0`, `I2C1..3`, timers/PWM, crypto/CRC, `PDMA1` when unused) while keeping audio, `LPPDMA0`, `PDMA0`, `NPU`/`FMC`/SRAM, GPIO/SWD, watchdogs, and oscillators active. Ordinary Release gates all UART/LPUART clocks and disables/clears their IRQs.

### 4.3 Fault Handling & Synchronized Recovery
- Sequence discontinuities, capture-to-publish deadline overruns (`>= 1000 us`), `b+2` playback-slot mismatches, RX overruns, TX underruns, DMA aborts, NaN/non-finite outputs, or NPU/model errors immediately break stream continuity.
- On fault, `audio_pipeline` halts the stream (`audio_transport_stop_safe()`), drains deferred Debug fault logs if enabled, increments fault/restart counters in `g_stats`, resets adapter/DSP/recurrent state (`deepfir_inference_reset()`), reinitializes transport, and restarts on a clean hop boundary with two fresh silence slots.

---

## 5. DeepFIR R2 DSP & Ethos-U55 Runtime Contract

### 5.1 DeepFIR R2 Streaming & DSP Contract
Authoritative normative details live in [models/deepfir/DSP_CONTRACT.md](../models/deepfir/DSP_CONTRACT.md) and [models/deepfir/integration_manifest.json](../models/deepfir/integration_manifest.json). Key invariants:
- **Normalization:** `x = pcm / 32768.0f` on input; `round_ties_away(y * 32768.0f)` saturated to `[-32768, 32767]` on output.
- **Causal STFT Frontend:** 256-sample rolling history (`x[16*b - 240 : 16*b + 16]`), symmetric Hamming window (`0.54 - 0.46*cos(2*pi*n/255)`), unnormalized forward `FFT256` (`arm_cfft_f32`), 129 bins (`0..128`), Complex3 compressed features `(|X|^0.3, R*(|X|^2 + 1e-16)^-0.35, I*(|X|^2 + 1e-16)^-0.35)`, quantized to `INT16`. Input tensor concatenates `[previous, current]` frames (`[1, 2, 129, 3] = 774` INT16 elements).
- **Candidate ABI:** `deepfir_ablation_r2_ac_v1_gain_phase_split_range_hc_v2` (all 7 interface tensors are `INT16`):
  - Semantic inputs -> runtime ports: `feature_context` -> port `0` (`[1,2,129,3]`), `h` -> port `2` (`[1,200]`), `c` -> port `1` (`[1,200]`).
  - Semantic outputs -> runtime ports: `gain` -> port `3` (`[1,65]`), `phase` -> port `2` (`[1,65]`), `h_next` -> port `0` (`[1,200]`), `c_next` -> port `1` (`[1,200]`).
  - **Immutable Binding:** `deepfir_tensor_binding` checks exact port index, tensor index, name, `INT16` type, rank, shape, byte count, scale, and zero point during initialization. Both `h` and `c` use Q31 `int64_t` feedback requantization (`deepfir_state_feedback`) and 4-lane MVE verification. Permutation and radius scaling live inside the compiled graph and must never be duplicated in firmware.
- **FIR Synthesis & Filtering:** Dequantize 65 gain/phase pairs, force DC/Nyquist imaginary parts (`bin 0`, `bin 64`) to zero, reconstruct Hermitian spectrum, apply normalized `IDFT128`, circular `roll +64`, apply tap taper `0.5 + 0.5*(1 - |k-64|/64)`, filter shared 128-sample history through `previous_taps` and `current_taps`, and blend with 16-sample midpoint-Hann crossfade (`0.5 - 0.5*cos(pi*(i+0.5)/16)`).
- **Startup Self-Tests:** Both Debug and Release compile with Helium/MVE (`M55M1_DEEPFIR_MVE=ON`) and verify MVE feature frontend, MVE Q31 state carry, and MVE FIR crossfade parity against scalar contracts before audio starts.

### 5.2 Ethos-U55 Runtime Foundation Contract
- Single-flight singleton state machine in `drivers/ethosu_runtime/`: `UNINITIALIZED -> READY -> RUNNING -> READY` (or `FAULT` on hardware/core error, cleared via `ethosu_runtime_soft_reset()`).
- Rejects null/empty command streams, non-4-byte-multiple payload lengths, lengths `> INT_MAX`, missing base arrays, `base_count > ETHOSU_RUNTIME_MAX_BASE_ADDRESSES` (`8`), zero addresses, non-16-byte-aligned base addresses, or buffers outside NPU-accessible SRAM.
- `ethosu_tflm_bridge.cpp` is the sole custom-op bridge between TFLM and `ethosu_runtime`, preventing duplicate `ethosu_driver` or `NPU_IRQHandler` ownership (enforced at configure time by [cmake/model_package.cmake](../cmake/model_package.cmake)).

---

## 6. Build Profiles and Verification Boundaries

| Profile / Option | Output Dir | UART2 (`PC4`/`PC5`) | Audio & Diagnostics Behavior |
| --- | --- | --- | --- |
| `Debug` (`build.bat debug build`) | `build-debug/` | Enabled (115200-8N1 + `PDMA1`) | Continuous audio; boot checkpoint logs (`[INIT]`, `[MODEL_MEMORY]`, `[INIT_TENSOR]`), stopped `[HOP_STAGE]`/`[AUDIO_FAULT]` diagnostics, periodic `[AUDIO]` stats |
| `Release` (`build.bat release build`) | `build/` | **Disabled** (clock-gated) | Silent continuous product audio; retains non-cacheable `g_stats` in AXF (`-g` on `audio_pipeline.c`) for SWD inspection |
| `Release Probe` (`-DM55M1_AUDIO_RELEASE_PROBE=ON`) | `build/` | Enabled after stop | Finite 60,000-hop observation; stops audio on completion or first fault and emits `[AUDIO_RELEASE_PROBE]` / `[AUDIO_RELEASE_RESULT]` |
| `Compiled Replay` (`-DM55M1_DEEPFIR_COMPILED_REPLAY=ON`) | `build/` or `build-debug/` | Diagnostic | Audio stays stopped; executes `deepfir_inference_replay_poll()` via debugger SWD mailbox |
| `UART PCM Capture` (`-DM55M1_AUDIO_UART_PCM_CAPTURE=ON`) | `build/` (Release only) | Enabled | Captures 1 s paired `(input_pcm16, fir_output_pcm16)` over UART2 (`DFIRPCM1` packet), then stops audio |

**Verification Boundaries:**
- Host unit tests, target builds, compiled replay, and physical-board measurements are distinct evidence levels. Passing host tests or builds does NOT establish acoustic latency, power draw, or prolonged soak stability.
- The active model manifest (`models/deepfir/integration_manifest.json`) records `deployment_approved: false`.

---

## 7. Future BLE Configuration & Persistent Settings Contract

BLE configuration and persistent user settings are currently outside the active audio application and remain future work subject to these non-negotiable constraints:
1. **Configuration Only:** BLE is strictly for parameter configuration; do not add OTA firmware updates, custom bootloaders, or rollback logic without an explicitly approved design.
2. **Hardware Isolation:** The current PCB routes the E104-BT5010A BLE module over `UART2`-labelled nets that conflict with debug UART2. Production BLE integration must provide a dedicated UART with hardware flow control (`TX`, `RX`, `RTS`, `CTS`) plus `WKP`, `LINK`, `MOD`, and `DISC` (and `RST` where available), using `MOD` for module maintenance and keeping AT/log traffic isolated from audio streams.
3. **Settings Commit Lifecycle:** Settings updates must follow:
   `pending -> active at an audio frame boundary -> explicit commit -> deferred NVM write`.
   Inputs must be validated before entering `pending`, the real-time audio path reads `active` settings only, and flash/NVM writes are deferred until audio is quiesced or safely outside real-time deadlines.
