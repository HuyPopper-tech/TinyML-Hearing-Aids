# Audio Transport Driver (`drivers/audio_transport/`)

## Overview & Layer

`drivers/audio_transport/` sits in the `drivers/` layer as the hardware-abstracted audio I/O seam consumed by `services/audio_pipeline/`. It binds the board-level DMIC capture, clock/pin setup, I2C recovery, cycle timebase, stack monitor, and shallow WFI idle (`board/m55m1_audio`, `m55m1_timebase`, `m55m1_stack_monitor`) to the headphone codec driver (`drivers/tlv320dac3100/`) behind a unified non-blocking 16 kHz / 16-sample block API.

## Source Files

| File | Purpose |
| --- | --- |
| [`drivers/audio_transport/audio_transport.h`](../../drivers/audio_transport/audio_transport.h) | Public types (`audio_transport_init_report_t`, `audio_transport_health_t`, tags) and transport API |
| [`drivers/audio_transport/audio_transport.c`](../../drivers/audio_transport/audio_transport.c) | Lifecycle binding, synchronized RX/TX startup, masked-IRQ WFI wait, health & timing forwarding |

## Architecture & Data Flow

- **Init Sequence (`audio_transport_init`):**
  1. Invokes `m55m1_audio_board_init(M55M1_AUDIO_PROFILE_16KHZ, &binding, audio_transport_playback_irq, ...)` which configures 220 MHz core / 73.728405 MHz audio clocks, audio/I2C pins, I2C stuck-bus recovery, and `PDMA0` / `I2S1` IRQs.
  2. Populates `audio_transport_init_report_t` with clock readbacks, `clocks_valid`, and optional `i2c_trace`.
  3. When `M55M1_ENABLE_DAC_I2S_OUTPUT == 1`, initializes `tlv320dac3100_init()` using board-supplied `binding` (including `max_digital_gain_db`); copies detailed codec I2C failure fields on error.
- **Synchronized Start (`audio_transport_start`):**
  1. Calls `m55m1_audio_dmic_prepare()` (configures DMIC0 + LPPDMA0 descriptors while leaving capture disabled).
  2. Starts `tlv320dac3100_start()` (prefills I2S TX FIFO with silence0, arms PDMA0 with silence1, enables I2S1 TX).
  3. Immediately calls `m55m1_audio_dmic_enable()` beside TX start to minimize initial RX/TX phase offset.
  - On failure at step 2, calls `m55m1_audio_dmic_stop()` before returning.
- **Steady-State Hop Transfer:**
  - `audio_transport_take_capture()`: Copies 16 PCM16 samples and `(sequence, completed_cycle)` from the board DMIC ring.
  - `audio_transport_submit_tagged()`: Packs mono PCM16 into tagged stereo frames via `tlv320dac3100_submit_mono_block_tagged()`.
  - `audio_transport_take_completion()`: Consumes FIFO-transfer completion tags (`playback_slot = sequence + 1`) from `tlv320dac3100_take_audio_completion()`.

## Public API Summary

- Lifecycle: `audio_transport_init()`, `audio_transport_start()`, `audio_transport_stop_safe()`
- Stream I/O: `audio_transport_take_capture()`, `audio_transport_capture_pending()`, `audio_transport_submit_tagged()`, `audio_transport_take_completion()`
- Power & Health: `audio_transport_wait_for_work()`, `audio_transport_get_health()`
- Timebase & Stack Diagnostics: `audio_transport_cycles_now()`, `audio_transport_cycles_elapsed()`, `audio_transport_cycles_to_us()`, `audio_transport_stack_configured_bytes()`, `audio_transport_stack_high_water_bytes()`, `audio_transport_stack_headroom_bytes()`
- Optional Trace (`M55M1_RUNTIME_TELEMETRY || M55M1_AUDIO_RELEASE_PROBE`): `audio_transport_get_startup_trace()`

## Real-Time, Memory & Concurrency Rules

- **Race-Free Shallow Idle (`audio_transport_wait_for_work`):**
  - Returns immediately if caller is inside an ISR (`__get_IPSR() != 0`), has `PRIMASK != 0`, `BASEPRI != 0`, or `FAULTMASK != 0`.
  - Masks interrupts (`__disable_irq()`), checks `!audio_transport_capture_pending()` and verifies all four health fault counters (`dmic_overrun_blocks`, `dmic_dma_errors`, `dac_underrun_blocks`, `dac_dma_errors`) are zero.
  - Calls `m55m1_power_idle()` (`WFI` with `PRIMASK=1`, so an interrupt arriving after the check wakes the CPU without being lost), then restores `PRIMASK`.
- **Stage Enum Lockstep:** `_Static_assert` verifies that `audio_transport_board_stage_t` and `m55m1_audio_board_stage_t` match identically.

## Related Tests

- `tests/test_continuous_low_power.py`
- `tests/test_r2_dma_ownership.py`
- `tests/test_audio_startup_trace.py`
- `tests/test_i2c_recovery_trace.py`
