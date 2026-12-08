# Common Portable Utilities (`common/`)

## Overview & Layer

`common/` provides optional, dependency-free C data structures, cryptography, wrapping arithmetic, and portable diagnostic trace definitions. Files in `common/` depend only on standard C headers (`<stdbool.h>`, `<stddef.h>`, `<stdint.h>`, `<string.h>`) and never reference vendor BSP (`NuMicro.h`), board peripherals, drivers, or services.

## Source Files

| File | Purpose |
| --- | --- |
| [`common/fixed_byte_ring.h`](../../common/fixed_byte_ring.h) / [`.c`](../../common/fixed_byte_ring.c) | Fixed-capacity single-producer/single-consumer (SPSC) lock-free byte ring |
| [`common/sha256.h`](../../common/sha256.h) / [`.c`](../../common/sha256.c) | Zero-allocation FIPS 180-4 SHA-256 digest helper |
| [`common/wrapping_counter.h`](../../common/wrapping_counter.h) | Inline modular elapsed ticks for `N`-bit wrapping counters |
| [`common/audio_startup_trace.h`](../../common/audio_startup_trace.h) | Portable raw startup DMA/I2S/DMIC observation ring structure |
| [`common/i2c_recovery_trace.h`](../../common/i2c_recovery_trace.h) | Portable GPIO/I2C/SysTick recovery trace structure |

## Component Details

### 1. `fixed_byte_ring` — Lock-Free SPSC Byte Queue
- Used by `drivers/debug_uart_tx/` for foreground-to-ISR / foreground-to-DMA log transport.
- Requires caller-owned power-of-two capacity in `[1, 2^31]` (`fixed_byte_ring_init()`). Invalid capacities safely latch `capacity = 0` so all operations return `false`.
- Uses compiler atomic intrinsics (`__atomic_load_n` with `__ATOMIC_ACQUIRE` / `__ATOMIC_RELAXED` and `__atomic_store_n` with `__ATOMIC_RELEASE`) so producer updates (`head`) and consumer updates (`tail`) stay lock-free without vendor headers:
  - `fixed_byte_ring_try_enqueue()`: Atomic whole-message copy; rejects if free space `< length`.
  - `fixed_byte_ring_try_pop()`: Pops one byte for IRQ byte-by-byte TX.
  - `fixed_byte_ring_peek()` / `fixed_byte_ring_consume()`: Zero-copy contiguous span access for DMA TX (`tail` advances only after DMA completion).
  - `fixed_byte_ring_count()`: Diagnostic snapshot only.

### 2. `sha256` — Zero-Allocation FIPS 180-4 SHA-256
- `sha256_compute(data, length, digest)` hashes an arbitrary-length contiguous buffer into a caller-owned `32`-byte digest (`SHA256_DIGEST_BYTES`).
- Uses stack-allocated `sha256_context_t` only (`~152` bytes), performs zero dynamic allocation, retains no buffers, and handles empty or long (`> 4 GiB` bit length) inputs safely.

### 3. `wrapping_counter` — Modular Elapsed Calculation
- `wrapping_counter_elapsed(start, end, mask)` computes `(end - start) & mask` for contiguous low-bit masks `2^N - 1` (`1 <= N <= 32`).
- Used by `board/m55m1_timebase.c` with `mask = 0x01FFFFFFUL` (`N = 25`). Caller guarantees `start` and `end` are separated by less than one full wrap period.

### 4. `audio_startup_trace` & `i2c_recovery_trace` — Diagnostic Data Contracts
- `audio_startup_trace.h`: Defines `AUDIO_STARTUP_TRACE_CAPACITY = 12U`, `audio_startup_phase_t` (`TX_ARM` through `STOP`), `audio_startup_event_t` (capturing `I2S1` FIFO occupancy, DMA `CTL`/`TDSTS`, `PRIMASK`/`BASEPRI`/`IPSR`/`ICSR`), and `audio_startup_trace_t`.
- `i2c_recovery_trace.h`: Defines `I2C_RECOVERY_TRACE_CAPACITY = 44U` (accommodating two attempts of `RELEASE` + `9` clock pairs + `3` `STOP` steps), `i2c_recovery_phase_t`, `i2c_recovery_gpio_t`, `i2c_recovery_event_t`, and `i2c_recovery_trace_t`.

## Related Tests

- `tests/test_fixed_byte_ring.py`
- `tests/test_sha256_long_input.py`
- `tests/test_audio_startup_trace.py`
- `tests/test_i2c_recovery_trace.py`
- `tests/test_project_style.py`
