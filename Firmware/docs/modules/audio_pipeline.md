# Audio Pipeline Service (`services/audio_pipeline/`)

## Overview & Layer

`services/audio_pipeline/` orchestrates the real-time mono 16 kHz / 1 ms (`16`-sample) speech-enhancement stream in foreground thread mode. Sitting in the `services/` layer, it coordinates `drivers/audio_transport/` for capture/playback/timing and `services/deepfir/` for model inference and FIR filtering while enforcing the `< 1 ms` processing deadline and automatic fault recovery.

## Source Files

| File | Purpose |
| --- | --- |
| [`services/audio_pipeline/audio_pipeline.h`](../../services/audio_pipeline/audio_pipeline.h) | Public lifecycle API and `audio_pipeline_stats_t` definition |
| [`services/audio_pipeline/audio_pipeline.c`](../../services/audio_pipeline/audio_pipeline.c) | Hop loop, deadline/sequence enforcement, SWD stats, recovery, Debug logs, Release Probe, and UART PCM capture |

## Architecture & Data Flow

```text
audio_transport_take_capture() ─► capture[16] + timing (seq, completed_cycle)
    │
    ├── check timing.sequence == g_expected_sequence
    ├── record input peak / clipping into non-cacheable g_stats
    │
    ▼
deepfir_inference_process(capture[16], playback[16], 16)
    │
    ├── check process_us < 1000 us and transport_faulted() == false
    │
    ▼
audio_transport_submit_tagged(playback[16], {seq, capture_completed_cycle})
    │
    └── check total capture-to-publish elapsed_us < 1000 us; ++g_expected_sequence
```

## Public API & Key Types

| Symbol | Role |
| --- | --- |
| `audio_pipeline_init(void)` | Initializes UART (when enabled), `audio_transport_init()`, and `deepfir_inference_init()`. Re-entrant safe when already initialized. |
| `audio_pipeline_start(void)` | Calls `deepfir_inference_reset()`, clears working buffers, sets `g_expected_sequence = 1`, and calls `audio_transport_start()`. |
| `audio_pipeline_poll(void)` | Non-blocking foreground tick: checks transport health, consumes one captured block, invokes DeepFIR, checks `< 1000 us` budgets, and submits tagged playback. |
| `audio_pipeline_wait_for_work(void)` | Delegates to `audio_transport_wait_for_work()` only when `g_running` is true. |
| `audio_pipeline_stop_safe(void)` | Stops active transport, resets `g_initialized`/`g_running`, and resets inference state. |
| `audio_pipeline_get_stats(stats)` | Copies cumulative non-cacheable `g_stats` snapshot to caller storage. |

### `audio_pipeline_stats_t` & SWD Clipping Visibility

`g_stats` is explicitly placed in linker section `.bss.audio_pipeline_stats` inside `SRAM_NONCACHEABLE` (and compiled with `-g` even in Release) so SWD debuggers can inspect live counters without a D-cache clean:
- `input_samples`, `input_clip_samples` (exact `INT16_MIN` or `INT16_MAX` codes), `input_peak` (`0..32768`)
- `sequence_faults`, `deadline_misses`, `model_faults`, `transport_faults`, `restarts`, `restart_failures`
- `max_capture_to_publish_us`, `last_sequence`, `capture_sample_position`, `scheduled_playback_slot`
- `capture_completed_cycle`, `process_start_cycle`, `process_end_cycle`, `published_cycle`

Counters in `g_stats` persist across automatic stream restarts and only reset on board reset.

## Real-Time, Memory & Concurrency Rules

- **Non-Reentrant Foreground Only:** `audio_pipeline_poll()` must never be called from an ISR.
- **Fixed Storage:** `g_audio_working_set` holds separate `capture[16]` and `playback[16]` PCM16 buffers; zero heap allocation occurs after initialization.
- **Strict `< 1000 us` Budget:** Both `process_us` (`capture_completed_cycle` to `process_end_cycle`) and `elapsed_us` (`capture_completed_cycle` to `published_cycle`) trigger a fault if `>= AUDIO_PIPELINE_HOP_BUDGET_US` (`1000 us`).
- **Two Startup Silence Slots:** `scheduled_playback_slot = timing.sequence + 1U`, matching the DAC driver's two pre-queued silence slots (`b + 2` schedule).

## Fault Handling & Diagnostic Build Modes

Any transport health fault (`dmic_overrun_blocks`, `dmic_dma_errors`, `dac_underrun_blocks`, `dac_dma_errors`), sequence gap, inference failure, submit error/busy, or deadline overrun invokes `restart_stream()`:
1. Stops capture and playback (`audio_pipeline_stop_safe()`).
2. In `Debug` (`M55M1_RUNTIME_TELEMETRY=1`): prints `[HOP_STAGE]`, `[AUDIO_STARTUP]`, and category-deduplicated `[AUDIO_FAULT]` messages over stopped UART, then reinitializes and restarts the stream cleanly.
3. In `Release Probe` (`M55M1_AUDIO_RELEASE_PROBE=1`): stops permanently on the first fault or after `60,000` hops (`AUDIO_PIPELINE_PROBE_HOPS`), initializes UART2, and emits `[AUDIO_STARTUP]`, `[AUDIO_RELEASE_PROBE]` (peak/mean stage timings), and `[AUDIO_RELEASE_RESULT]`.
4. In `UART PCM Capture` (`M55M1_AUDIO_UART_PCM_CAPTURE=1`): emits `READY`, arms on `'C'` byte over UART2 RX, records `16,000` aligned `(input, output)` PCM16 sample pairs into `g_capture_input`/`g_capture_output`, stops audio, and streams a CRC-32-protected `DFIRPCM1` packet (`48`-byte header + interleaved PCM16).

## Related Tests

- `tests/test_r2_schedule.py`
- `tests/test_deepfir_audio_release_probe.py`
- `tests/test_deepfir_audio_runtime_debug.py`
- `tests/test_deepfir_uart_capture_firmware.py`
- `tests/test_audio_startup_trace.py`
