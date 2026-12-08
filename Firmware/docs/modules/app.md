# Application Entry Module (`app/`)

## Overview & Layer

The `app/` layer sits at the top of the firmware dependency hierarchy (`app -> services -> drivers -> board -> libs`). It owns bare-metal system startup composition and the non-blocking foreground superloop, delegating all audio lifecycle, DSP, model inference, and transport control to `services/`.

## Source Files

| File | Purpose |
| --- | --- |
| [`app/main.c`](../../app/main.c) | Entry point (`main`), boot initialization, safe-stop error trap, and continuous polling loop |

## Responsibilities & Execution Flow

1. **Initialization & Safe-Stop Trap:**
   - Calls `audio_pipeline_init()` to bring up board clocks/pins/I2C/codec, NPU runtime, TFLM interpreter, tensor verification, and MVE self-tests.
   - In standard audio builds (`M55M1_DEEPFIR_COMPILED_REPLAY == 0`), calls `audio_pipeline_start()` to reset stream state and start I2S1 TX + DMIC0 LPPDMA capture.
   - If initialization or start returns `false`, `main()` calls `audio_pipeline_stop_safe()` and halts in an infinite spin loop so uninitialized DMA or codec paths never execute.
2. **Foreground Loop:**
   - **Normal Audio Builds (`Debug`, `Release`, `Release Probe`, `UART PCM Capture`):** Repeatedly calls `audio_pipeline_poll()` followed by `audio_pipeline_wait_for_work()` to process captured 16-sample hops and enter shallow CPU Idle (`WFI`) cleanly when no capture block is pending.
   - **Compiled Replay Builds (`M55M1_DEEPFIR_COMPILED_REPLAY == 1`):** Skips `audio_pipeline_start()` so audio DMA stays stopped and calls `deepfir_inference_replay_poll()` to service debugger SWD mailbox replay requests.

## Public Interfaces Consumed

- `services/audio_pipeline/audio_pipeline.h`: `audio_pipeline_init()`, `audio_pipeline_start()`, `audio_pipeline_poll()`, `audio_pipeline_wait_for_work()`, `audio_pipeline_stop_safe()`.
- `services/deepfir/deepfir_inference_service.h` (under `#if M55M1_DEEPFIR_COMPILED_REPLAY`): `deepfir_inference_replay_poll()`.

## Constraints

- Bare-metal secure-only execution without `CMSIS-RTOS2`.
- Never directly invokes `drivers/`, `board/`, vendor peripheral headers (`NuMicro.h`), or `models/deepfir/`.

## Related Documentation & Tests

- [Architecture Contract](../architecture_contract.md)
- [Audio Pipeline Service (`audio_pipeline.md`)](audio_pipeline.md)
- [DeepFIR Service (`deepfir.md`)](deepfir.md)
- Host tests: `tests/test_project_style.py`, `tests/test_isolated_audio_test_apps.py`
