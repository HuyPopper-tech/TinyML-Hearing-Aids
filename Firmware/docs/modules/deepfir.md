# DeepFIR Inference & DSP Service (`services/deepfir/`)

## Overview & Layer

`services/deepfir/` implements the complete R2 TinyML speech-enhancement pipeline: causal STFT feature extraction, static TensorFlow Lite Micro (TFLM) + Ethos-U55 execution, encoded Q31 recurrent state feedback, Hermitian inverse-DFT FIR synthesis, 16-sample midpoint-Hann crossfade dual-FIR filtering, and PCM16 rendering. It is the **only** module permitted to read from `models/deepfir/`.

## Source Files

| File | Responsibility |
| --- | --- |
| [`deepfir_inference_service.h`](../../services/deepfir/deepfir_inference_service.h) / [`.cpp`](../../services/deepfir/deepfir_inference_service.cpp) | Top-level service: TFLM interpreter/arena setup, Ethos-U55 init, tensor audit, MVE self-tests, per-hop timing/trace, SWD replay mailbox |
| [`deepfir_model_adapter.h`](../../services/deepfir/deepfir_model_adapter.h) / [`.c`](../../services/deepfir/deepfir_model_adapter.c) | Semantic tensor map, `feature_context_buffer[774]`, Q31 `int64_t` / Helium state carry, hop coordination, fault latching |
| [`deepfir_model_binding.h`](../../services/deepfir/deepfir_model_binding.h) | Programs compiled `qparams` and `DF_FEEDBACK_*` constants into the adapter |
| [`deepfir_tensor_binding.h`](../../services/deepfir/deepfir_tensor_binding.h) / [`.c`](../../services/deepfir/deepfir_tensor_binding.c) | Compile-time expected port, tensor index, name, INT16 dtype, rank, shape, byte length, scale, and zero-point validation |
| [`deepfir_model_package.h`](../../services/deepfir/deepfir_model_package.h) / [`.cc`](../../services/deepfir/deepfir_model_package.cc) | Encapsulates read-only access to `models/deepfir/` model bytes and quantization arrays |
| [`deepfir_features.c`](../../services/deepfir/deepfir_features.c) | 256-sample rolling history, symmetric Hamming window, FFT256, Complex3 features (`|X|^0.3`, `R/I*(P+1e-16)^-0.35`), INT16 quantizer, MVE vector path |
| [`deepfir_cmsis_fft_adapter.h`](../../services/deepfir/deepfir_cmsis_fft_adapter.h) / [`.c`](../../services/deepfir/deepfir_cmsis_fft_adapter.c) | Caller-owned `arm_cfft_instance_f32` wrappers for forward `256`-point FFT and inverse `128`-point FFT |
| [`deepfir_reconstruction.h`](../../services/deepfir/deepfir_reconstruction.h) / [`.c`](../../services/deepfir/deepfir_reconstruction.c) | Dequantizes `gain[65]`/`phase[65]`, completes Hermitian symmetry, runs IDFT128 + circular `roll +64` + triangular tap taper |
| [`deepfir_dsp.h`](../../services/deepfir/deepfir_dsp.h) / [`.c`](../../services/deepfir/deepfir_dsp.c) | 128-tap dual-FIR filtering (`previous_taps` / `current_taps`), 16-sample midpoint-Hann crossfade, Helium MVE FIR kernel, ties-away PCM16 rendering |

## Architecture & Signal Processing Pipeline

```text
pcm16[16] ──► (arm_q15_to_float: / 32768.0f) ──► pcm_float[16]
                                                       │
        ┌──────────────────────────────────────────────┴──────────────────────────────────────────────┐
        ▼                                                                                             │
deepfir_feature_float()                                                                               │
  • Append 16 samples into 256-sample rolling history                                                 │
  • Apply symmetric Hamming window w[n] = 0.54 - 0.46*cos(2*pi*n/255)                                 │
  • Unnormalized forward FFT256 (bins 0..128)                                                         │
  • MVE arm_vlog_f32/arm_vexp_f32: |X|^0.3, Re*(P+1e-16)^-0.35, Im*(P+1e-16)^-0.35                    │
  • Ties-away INT16 quantize -> feature_context_buffer[387..773]                                      │
        │                                                                                             │
        ▼                                                                                             │
TFLM + Ethos-U55 Invoke()                                                                             │
  • Inputs : feature_context[1,2,129,3] (port 0), c[1,200] (port 1), h[1,200] (port 2)               │
  • Outputs: h_next[1,200] (port 0), c_next[1,200] (port 1), phase[1,65] (port 2), gain[1,65] (port 3)│
        │                                                                                             │
        ├──► deepfir_model_adapter_commit_state(): Q31 INT64/MVE VQRDMULH carry h_next->h, c_next->c │
        ├──► Shift current features to previous slot feature_context_buffer[0..386]                   │
        ▼                                                                                             │
deepfir_reconstruct_taps()                                                                            │
  • Dequantize gain[65], phase[65] (rad); zero imaginary parts at bins 0 & 64                         │
  • Hermitian completion -> IDFT128 -> circular roll(+64) -> taper(0.5 + 0.5*(1 - |k-64|/64))        │
        │                                                                                             │
        ▼                                                                                             ▼
deepfir_dsp_process() ◄───────────────────────────────────────────────────────────────────────────────┘
  • Filter shared 128-sample audio history with previous_taps and current_taps (MVE 2x4-lane FMA)
  • Midpoint-Hann crossfade: alpha[i] = 0.5 - 0.5*cos(pi*(i+0.5)/16)
  • Set previous_taps = current_taps
        │
        ▼
deepfir_pcm16_render_hop() ──► y[16] * 32768.0f -> ties-away round -> saturate [-32768, 32767] -> out[16]
```

## Public API & Key Types

### `deepfir_inference_service`
- `deepfir_inference_init()`: Validates model placement in NPU SRAM, calls `ethosu_runtime_init()` with `immutable_memory = model_data` (`secure_enable = true`, `privilege_enable = true`), constructs `MicroMutableOpResolver<1>` with `AddEthosU()`, checks TFLite schema (`1` subgraph, `3` inputs, `4` outputs), constructs static `MicroInterpreter` on `g_tensor_arena[65536]`, validates all 7 tensor contracts via `deepfir_tensor_validate()`, loads qparams and CMSIS FFT contexts, and runs startup MVE self-tests (`deepfir_feature_prepare_mve`, `deepfir_dsp_prepare_mve`, `deepfir_model_adapter_prepare_mve`).
- `deepfir_inference_reset()`: Zeroes causal feature history, clears `feature_context_buffer` / `h` / `c` / `next_h` / `next_c` to their quantizer zero points, resets FIR history to zero, and sets both initial FIRs to a unit delta at tap index `64`.
- `deepfir_inference_process(input, output, sample_count)`: Processes one non-overlapping `16`-sample hop. Any error latches `g_faulted = true` until `deepfir_inference_init()` / `deepfir_inference_reset()` is run with audio stopped.
- `deepfir_inference_get_memory()`, `deepfir_inference_get_last_timing()`, `deepfir_inference_get_dsp_status()`, `deepfir_inference_report_trace()`.
- `deepfir_inference_replay_poll()` (`M55M1_DEEPFIR_COMPILED_REPLAY=1`): Polls non-cacheable `g_deepfir_replay_mailbox` (magic `0x52325250`, `3428`-byte ABI) for offline compiled-model verification via SWD.

### `deepfir_model_adapter` & `deepfir_dsp`
- Semantic tensor enum (`deepfir_tensor_semantic_t`): `FEATURE`, `H`, `C`, `GAIN`, `PHASE`, `H_NEXT`, `C_NEXT`.
- `deepfir_state_feedback()`: Q31 fixed-point requantization using `int64_t` intermediates and symmetric ties-away rounding; MVE builds use `vqrdmulhq_s32()` across 4 lanes (`deepfir_feedback_q31`).
- `deepfir_quantize_feature_block()`: MVE vectorized quantization with per-lane half-tie guard (`0.03125f`) delegating ambiguous lanes to exact `double` scalar rounding.

## Memory, Numerics & Compiler Rules

- **Static Placement:** `g_tensor_arena` (`65536` bytes, `alignas(32)`) resides in cacheable SRAM accessible to Ethos-U55. CPU-only `g_adapter`, `g_feature_state`, and `g_fft_context` (`alignas(16)`) are placed in `.bss.DTCM.ZeroInit` for zero-wait-state Cortex-M55 access.
- **Compiler Guard:** `CMakeLists.txt` compiles `services/deepfir/*.c` and `deepfir_inference_service.cpp` with `-fno-finite-math-only` so `isfinite()` / NaN checks remain valid under optimization.
- **Graph Coordinate Invariant:** Permutation and radius scaling of `h` and `c` (`deepfir_ablation_r2_ac_v1_gain_phase_split_range_hc_v2`) are already embedded inside the compiled model graph; firmware must never permute or radius-scale `h`/`c` outside the graph.

## Related Tests

- `tests/test_complex3_contract.py`, `tests/test_complex3_stream.py`
- `tests/test_deepfir_exact_feature_lut.py`, `tests/test_deepfir_fir_blend_cache.py`, `tests/test_deepfir_fir_mve.py`
- `tests/test_deepfir_state_carry.py`, `tests/test_deepfir_adapter_stage_probe.py`
- `tests/test_r2_cmsis.py`, `tests/test_r2_integration.py`, `tests/test_r2_optimization.py`, `tests/test_r2_replay.py`
- `tests/test_pcm16.py`, `tests/test_mve_verification_ranges.py`, `tests/test_deepfir_linkage_contract.py`
