# Board Support Layer (`board/`)

## Overview & Layer

The `board/` layer sits immediately above vendored `libs/` (`app -> services -> drivers -> board -> libs`). It owns all physical Nuvoton `M55M1R2LJAE` PCB resources: clock trees (`APLL0`/`APLL1`/`HXT`), pin multiplexing, DMA engines (`LPPDMA0`, `PDMA0`, `PDMA1`), interrupt vector priorities, I2C stuck-bus recovery, power/clock gating, stack high-water painting, Ethos-U55 SRAM/reset binding, and the idle-continuous cycle timebase.

## Source Files

| Module | Files | Responsibility |
| --- | --- | --- |
| Audio Board | [`m55m1_audio.h`](../../board/m55m1_audio.h) / [`.c`](../../board/m55m1_audio.c) | Clocks, pins, I2C recovery, DMIC0/LPPDMA0 capture ring, PDMA0/I2S1 IRQ forwarding, startup trace |
| Debug UART | [`m55m1_debug_uart.h`](../../board/m55m1_debug_uart.h) / [`.c`](../../board/m55m1_debug_uart.c) | UART2 `PC4`/`PC5` 115200-8N1 init, background IRQ priority, optional PDMA1 clock |
| Ethos-U Board | [`m55m1_ethosu_board.h`](../../board/m55m1_ethosu_board.h) / [`.c`](../../board/m55m1_ethosu_board.c) | `FMC0`/`NPU0` clocks, `SYS_NPURST` reset, `NPU_IRQn` control, SRAM range validation |
| Power | [`m55m1_power.h`](../../board/m55m1_power.h) / [`.c`](../../board/m55m1_power.c) | Explicit unused-peripheral clock gating and shallow CPU Idle (`WFI`) |
| Stack Monitor | [`m55m1_stack_monitor.h`](../../board/m55m1_stack_monitor.h) / [`.c`](../../board/m55m1_stack_monitor.c) | Boot `0xA5` stack painting and monotonic high-water/headroom inspection |
| Timebase | [`m55m1_timebase.h`](../../board/m55m1_timebase.h) / [`.c`](../../board/m55m1_timebase.c) | External `ACLK/2` SysTick counter, wrap-safe elapsed math, chunked `delay_us()` |

---

## Submodule Details

### 1. `m55m1_audio` — Clocks, Pins, I2C Recovery & DMIC Capture
- **Clock Bring-Up (`m55m1_audio_board_init`):**
  1. Calls `m55m1_power_configure()` to gate unused peripherals.
  2. Temporarily switches `SCLK` to `HIRC` before reprogramming `APLL0` (preventing CPU clock loss on warm restart).
  3. Starts `HXT` (24 MHz crystal) and verifies `CLK_STATUS_HXTSTB_Msk`.
  4. Configures `APLL1` (`73,728,000 Hz` target, exact readback `73,728,405 Hz`) and `APLL0` (`220,000,000 Hz`), switches `SCLK` to `APLL0`, and validates exact frequencies in `g_clock_snapshot`.
  5. Enables `I2S1` (`APLL1_DIV2 / 9` = `4.096 MHz` MCLK), `I2C0`, `PDMA0`, `GPIOA`, `GPIOB`.
- **I2C Stuck-Bus Recovery (`m55m1_audio_recover_i2c_bus`):**
  - Before muxing `PA4`/`PA5` to `I2C0`, resets `SYS_I2C0RST`, drives `PA4`/`PA5` open-drain high, and issues up to `9` clock pulses + `STOP` sequence (`5 us` phase delay, retrying once at `2 ms` delay if `SDA` remains held low while `SCL` is high). Records GPIO/clock/edge telemetry into `i2c_recovery_trace_t` in Debug builds.
- **DMIC0 & LPPDMA0 Capture (`m55m1_audio_dmic_prepare` / `enable` / `stop` / `take_block_timed`):**
  - Muxes `DMIC1_CLK` (`PA1`) and `DMIC1_DAT` (`PA2`), uses `APLL1_DIV2` with module divider `2` (`DMCLKDIV = 8`) and `OSR = 128` -> `2.048 MHz` PDM clock and `16,000 Hz` PCM output.
  - Configures `DMIC0` CH2 with `DMIC_Open()` (enables hardware DC-removal HPF `CH01HPFEN`/`CH23HPFEN`), `DMIC_FIFOWIDTH_16`, fixed gain `M55M1_DMIC_GAIN_DB` (`+36 dB`), and rising-edge data latch (`DMIC_LATCHDATA_CH23RF`, required by MP34DT05 with `L/R` tied low).
  - Arms two `NVT_NONCACHEABLE` ping-pong buffers (`g_dmic_buffers[2][16]`) and linked scatter descriptors (`g_dmic_descriptors[2]`) on `LPPDMA0` ch0 (`LPPDMA_IRQn` priority `1`).
  - `m55m1_audio_dmic_take_block_timed()` temporarily disables `DMIC_DISABLE_LPPDMA`, spins up to `64` times for any in-flight 16-bit burst, verifies no overrun/pending TD collision, copies 16 samples + sequence/cycle tag, and re-enables `DMIC_ENABLE_LPPDMA`.
- **IRQ Forwarding & Startup Trace:**
  - `LPPDMA_IRQHandler()` updates `completed_blocks`, `last_completed_cycle`, `overrun_blocks`, and toggles `active_slot` / `completed_slot` / `block_ready`.
  - `PDMA0_IRQHandler()` and `I2S1_IRQHandler()` (priority `1`) forward cycle timestamps to `g_playback_irq_callback` (`tlv320dac3100_handle_pdma_irq`).
  - When telemetry or Release Probe is active, `m55m1_audio_record_startup_event()` captures up to `12` bounded snapshots of peripheral/DMA/FIFO state in `g_startup_trace`.

### 2. `m55m1_timebase` — Idle-Continuous Cycle Counter
- Configures `SysTick` on external `CLK_STSEL_ST0SEL_ACLK_DIV2` (`ST0_MODULE` enabled, `TICKINT` disabled) so elapsed time keeps advancing during CPU `WFI` (`ACLK` remains active in shallow Idle).
- `m55m1_timebase_cycles_now()` returns `(0x00FFFFFF - VAL) << 1`, providing 2-core-cycle resolution over a `25`-bit wrap period (`0x01FFFFFF`, `~152.52 ms` at `220 MHz`).
- `m55m1_timebase_delay_us()` splits arbitrarily long waits (such as the `800 ms` codec depop) into `10 ms` (`10000 us`) chunks safely under one counter wrap without reprogramming `SysTick`.

### 3. `m55m1_power` — Peripheral Gating & Shallow Idle
- `m55m1_power_configure()` disables and clears IRQs on all unused UART/LPUART channels (including `UART2` when `M55M1_DEBUG_UART_ENABLED == 0`), disables module clocks for unused analog/USB/Ethernet/CAN/camera/SPI/timer/crypto/CRC/`PDMA1` peripherals, and clears `SCB_SCR_SLEEPDEEP_Msk | SCB_SCR_SLEEPONEXIT_Msk`.
- `m55m1_power_idle()` executes shallow CPU Idle (`__DSB()`, `__WFI()`, `__ISB()`) keeping `APLL0`, `APLL1`, SRAM, NPU, DMIC, I2S, LPPDMA0, PDMA0, and SWD active.

### 4. `m55m1_ethosu_board` — NPU Binding & SRAM Guard
- `m55m1_ethosu_board_init()` clocks `FMC0_MODULE` & `NPU0_MODULE`, resets `SYS_NPURST`, disables/clears `NPU_IRQn`, and initializes `m55m1_timebase_init()`.
- `NPU_IRQn` uses priority `2` (lower preemption priority than audio `PDMA0`/`I2S1`/`LPPDMA` at priority `1`).
- `m55m1_ethosu_board_memory_is_accessible(data, bytes)` validates that the entire non-empty span `[data, data + bytes)` falls inside cacheable NPU-accessible SRAM `[0x20100000, 0x20230000)`.

### 5. `m55m1_debug_uart` & `m55m1_stack_monitor`
- `m55m1_debug_uart`: Muxes `UART2` (`PC4` RX / `PC5` TX) at `115200-8N1` on `HIRC` (so boot stages before `APLL0` lock can emit UART logs), sets `UART2_IRQn` priority `3`, and optionally clocks `PDMA1`.
- `m55m1_stack_monitor`: Under `__ARMCC_VERSION`, reads linker symbols `Image$$ARM_LIB_STACK$$ZI$$Base/Limit`, masks IRQs, and paints stack bytes below `MSP - 128` with `0xA5` at boot; exposes `configured`, monotonic `high_water`, and `headroom` byte queries in foreground.

## Related Tests

- `tests/test_continuous_low_power.py`
- `tests/test_i2c_recovery_trace.py`
- `tests/test_board_npu_memory.py`
- `tests/test_custom_dmic.py`
- `tests/test_debug_uart_dma.py`
- `tests/test_audio_gain_config.py`
