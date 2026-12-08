# Ethos-U55 Runtime & TFLM Bridge (`drivers/ethosu_runtime/`)

## Overview & Layer

`drivers/ethosu_runtime/` provides a model-neutral, single-flight hardware runtime for the Nuvoton M55M1 Ethos-U55 NPU and the sole TensorFlow Lite Micro (TFLM) `"ethos-u"` custom-operator bridge. Sitting in `drivers/`, it isolates Arm's vendored `ethosu_driver` (`libs/StdDriver/src/npu/`) and `NPU_IRQHandler` from upper layers and enforces strict alignment, SRAM residency, and D-cache coherency contracts.

## Source Files

| File | Purpose |
| --- | --- |
| [`drivers/ethosu_runtime/ethosu_runtime.h`](../../drivers/ethosu_runtime/ethosu_runtime.h) | Model-neutral lifecycle, state, hardware info, invocation, stats, and SRAM check API |
| [`drivers/ethosu_runtime/ethosu_runtime.c`](../../drivers/ethosu_runtime/ethosu_runtime.c) | Singleton driver wrapper, validation, OS-less mutex/semaphore (`WFE`/`SEV`), cache hooks, and `NPU_IRQHandler` |
| [`drivers/ethosu_runtime/ethosu_tflm_bridge.cpp`](../../drivers/ethosu_runtime/ethosu_tflm_bridge.cpp) | TFLM `"ethos-u"` custom operator (`Register_ETHOSU`, `GetString_ETHOSU`) delegating to `ethosu_runtime_invoke()` |

## State Machine & Lifecycle

```text
UNINITIALIZED ──► ethosu_runtime_init(&config) ──► READY
     ▲                                              │  ▲
     │                               start() /      │  │ wait() / poll() == OK
     └────────── ethosu_runtime_deinit() ◄──────────┤  │
                                                    ▼  │
                                                  RUNNING ──(core/HW err)──► FAULT
                                                                               │
                                                    READY ◄── soft_reset() ────┘
```

- `ethosu_runtime_init()`: Validates `fast_memory` (`16`-byte aligned if provided) and `immutable_memory` (`32`-byte cache-line aligned if provided), initializes `m55m1_ethosu_board_init()`, performs a one-time D-cache clean on `immutable_memory`, registers `g_ethosu_driver` via `ethosu_init()`, and enables `NPU_IRQn`.
- `ethosu_runtime_start()` / `poll()` / `wait()` / `invoke()`: Single-flight execution via `ethosu_invoke_async()` and `ethosu_wait()`. There is no artificial cancel or timeout because the BSP driver provides no safe NPU abort primitive.
- `ethosu_runtime_soft_reset()`: Recovers from `FAULT` or idle state via `ethosu_soft_reset()`.
- `ethosu_runtime_deinit()`: Disables `NPU_IRQn`, deinitializes `g_ethosu_driver`, and clears static synchronization state; rejects calls while `RUNNING`.

## Validation, Cache Coherency & OS-Less Synchronization

### Invocation Validation (`ethosu_runtime_validate_invocation`)
- Rejects `NULL` invocations or command-stream payloads, zero-byte payloads, payloads `> INT_MAX`, payloads whose byte size is not a multiple of `4`, and payloads not `4`-byte aligned (`ETHOSU_RUNTIME_ALIGNMENT_ERROR`).
- Rejects `base_count > ETHOSU_RUNTIME_MAX_BASE_ADDRESSES` (`8`).
- Guards against a vendored BSP bounds bug: rejects `base_count == 2` whenever `fast_memory` is active (because `ethosu_driver.c` indexes `FAST_MEMORY_BASE_ADDR_INDEX == 2`).
- Rejects zero base addresses, zero base sizes, or any base address not `16`-byte aligned.

### D-Cache Hooks & Immutable Model Skip
- Implements BSP weak hooks `ethosu_flush_dcache()` and `ethosu_invalidate_dcache()`:
  - **Immutable Memory Optimization:** Any range lying entirely within `[g_immutable_memory, g_immutable_memory + g_immutable_memory_size)` returns immediately because the NPU only reads constants that were cleaned once at `ethosu_runtime_init()`. This avoids ~517 KiB cache walks on every 1 ms audio hop.
  - **Mutable Ranges:** Aligns `[address, address + bytes)` outward to `32`-byte (`DCACHE_LINE_SIZE`) boundaries, calls `SCB_CleanDCache_by_Addr()` or `SCB_InvalidateDCache_by_Addr()`, and issues `__DMB()`. When `NVT_DCACHE_ON == 0`, falls back to `__DMB()`.

### Static Synchronization & Timing Hooks
- Provides static bare-metal implementations of `ethosu_mutex_*` and `ethosu_semaphore_*` (`2` static semaphores: global + driver) using `PRIMASK` critical sections, `__DMB()`, `__WFE()`, and `__SEV()` — zero `malloc`/`free`.
- Implements `ethosu_inference_begin()` and `ethosu_inference_end()` using `m55m1_ethosu_board_cycles_now()` to measure raw NPU hardware cycle duration.
- `NPU_IRQHandler()` delegates directly to `ethosu_irq_handler(&g_ethosu_driver)` followed by `__DSB()` and `__ISB()`.

## TFLM Custom-Op Bridge (`ethosu_tflm_bridge.cpp`)

- Registered once by `Register_ETHOSU()` (`GetString_ETHOSU()` returns `"ethos-u"`).
- `Prepare()`: Allocates TFLM persistent `OpData` and arena scratch buffers for `base_addresses` (`uint64_t[]`) and `base_sizes` (`size_t[]`) matching `inputs->size + outputs->size`, and records the command-stream payload size (`input[0]`).
- `Eval()`: Verifies `CO_TYPE == 1` (`ETHOSU_BRIDGE_CO_TYPE_ETHOSU`) via FlexBuffers, extracts byte-accurate tensor pointers and sizes (excluding `input[0]` which holds the command stream), caps `base_count` at `8` (`ETHOSU_RUNTIME_MAX_BASE_ADDRESSES`, as extra arena tensors are addressed via `BASEP1`), and executes `ethosu_runtime_invoke()`.

## Related Tests

- `tests/test_ethosu_runtime_contract.py`
- `tests/test_ethosu_runtime_host.py`
- `tests/test_deepfir_linkage_contract.py`
- `tests/test_board_npu_memory.py`
