# Debug UART Telemetry Driver (`drivers/debug_uart_tx/`)

## Overview & Layer

`drivers/debug_uart_tx/` provides a non-blocking, fixed-capacity UART transmitter (and non-blocking byte receiver) used strictly in `Debug` builds and opt-in diagnostics (`M55M1_AUDIO_RELEASE_PROBE`, `M55M1_AUDIO_UART_PCM_CAPTURE`). In ordinary `Release` builds (`M55M1_DEBUG_UART_ENABLED == 0`), `CMakeLists.txt` excludes this driver and its board clock source completely, and `board/m55m1_power.c` clock-gates UART2 off.

## Source Files

| File | Purpose |
| --- | --- |
| [`drivers/debug_uart_tx/debug_uart_tx.h`](../../drivers/debug_uart_tx/debug_uart_tx.h) | Public init, non-blocking enqueue/RX, poll, bounded flush, and drop/DMA counters |
| [`drivers/debug_uart_tx/debug_uart_tx.c`](../../drivers/debug_uart_tx/debug_uart_tx.c) | 2048-byte SPSC ring transmitter with IRQ backend and optional PDMA1 diagnostic backend |

## Architecture & Backends

### 1. Whole-Message Admission Ring
- Allocates a fixed `2048`-byte ring (`DEBUG_UART_TX_RING_BYTES = 2048U`) backed by `common/fixed_byte_ring`.
- `debug_uart_tx_try_enqueue(message, length)` copies either the complete message or drops it atomically (`all-or-drop`), incrementing `g_drop_count` on rejection rather than interleaving truncated log lines.

### 2. Transmission Backends
- **Default Interrupt-Driven Backend (`!M55M1_CUSTOM_DMIC_TEST`):**
  - Places `g_tx_storage` in zero-wait-state DTCM (`.bss.DTCM.ZeroInit`).
  - `debug_uart_tx_try_enqueue()` enables `UART_INTEN_THREIEN_Msk`.
  - `DEBUG_PORT_IRQHandler()` pops bytes into `DEBUG_PORT->DAT` while `!UART_IS_TX_FULL(DEBUG_PORT)` and disables `THREIEN` once empty.
  - `debug_uart_tx_poll()` is a no-op.
- **Optional PDMA1 DMA Backend (`M55M1_CUSTOM_DMIC_TEST=1`, standalone diagnostic builds):**
  - Places `g_tx_storage` in `NVT_NONCACHEABLE` 32-byte aligned SRAM.
  - `debug_uart_tx_poll()` reaps `PDMA1` ch0 transfer-done/abort flags, calls `fixed_byte_ring_consume()`, peeks the next contiguous span via `fixed_byte_ring_peek()`, issues `__DMB()`, and programs `PDMA1` ch0 (`PDMA_UART2_TX`) without blocking.

### 3. Receive & Bounded Flushing
- `debug_uart_rx_try_read(&byte)`: Non-blocking check for one received byte (`UART_GET_RX_EMPTY`), used by `M55M1_AUDIO_UART_PCM_CAPTURE` to arm on host `'C'` command.
- `debug_uart_tx_flush_blocking()`: Masks `DEBUG_PORT_IRQn` (or polls PDMA1) to drain all queued bytes and wait for TX shift-register empty (`UART_IS_TX_EMPTY`) within a bounded `SystemCoreClock` iteration spin limit. Intended **only** during cold initialization or after DMA has been quiesced in fault/probe exit paths — never during live audio processing.

## Public API Summary

| Function | Context & Behavior |
| --- | --- |
| `debug_uart_tx_init()` | Idempotent foreground setup; configures UART2 via `m55m1_debug_uart_init()` and initializes SPSC ring |
| `debug_uart_tx_try_enqueue(msg, len)` | Non-blocking foreground producer; atomic copy or increment `g_drop_count` |
| `debug_uart_tx_poll()` | Non-blocking foreground DMA pump (active when `M55M1_CUSTOM_DMIC_TEST` is set) |
| `debug_uart_rx_try_read(&val)` | Non-blocking single-byte RX read |
| `debug_uart_tx_flush_blocking()` | Bounded foreground drain for boot/stopped-fault diagnostics only |
| `debug_uart_tx_drop_count()` / `dma_error_count()` | Diagnostic counters |

## Related Tests

- `tests/test_debug_uart_dma.py`
- `tests/test_debug_configuration.py`
- `tests/test_pf01_uart_firmware.py`
- `tests/test_fixed_byte_ring.py`
