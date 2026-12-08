# Nuvoton OpenOCD Tooling, Debugging, and Recovery Guide

This directory contains the project OpenOCD configuration, pinned distribution manifest, and Windows installer for programming and debugging the custom Nuvoton `M55M1R2LJAE` PCB using the [OpenNuvoton/OpenOCD-Nuvoton-CMSIS-DAP](https://github.com/OpenNuvoton/OpenOCD-Nuvoton-CMSIS-DAP) distribution (`numicro_dap` flash driver and upstream `target/numicroM55.cfg`).

The pinned runtime archive version and SHA-256 checksum are declared in [`distribution.json`](distribution.json) and installed into the Git-ignored `.runtime/` subdirectory.

---

## 1. Prerequisites and Installation

1. **Install the pinned Nuvoton OpenOCD runtime** from `Firmware/` (or run the VS Code task **M55M1: Install OpenOCD Nuvoton**):

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\openocd\install.ps1
   ```

   An already downloaded archive matching the pinned SHA-256 can be supplied via `-ArchivePath <path>`. Any checksum mismatch aborts installation.

2. **Install VS Code extensions & GNU debugger:**
   - Install **Cortex-Debug** and **Arm GNU Toolchain** (`arm-none-eabi-gdb`, `arm-none-eabi-objdump`, `arm-none-eabi-nm`).
   - Set `cortex-debug.armToolchainPath` in VS Code user settings to the Arm GNU `bin/` directory. (Firmware compilation continues to use Arm Compiler for Embedded 6 via `build.bat`.)

---

## 2. Configuration Files in This Directory

| File | Purpose |
| --- | --- |
| [`distribution.json`](distribution.json) | Pinned OpenOCD-Nuvoton version, download URL, and expected archive SHA-256 |
| [`install.ps1`](install.ps1) | Verifies and extracts OpenOCD into `.runtime/` and checks binary/script integrity |
| [`interface/ch549-cmsis-dap.cfg`](interface/ch549-cmsis-dap.cfg) | CH549F CMSIS-DAP probe config (HID backend, Arm mode, serial `0001A0000001`) |
| [`m55m1-ch549.cfg`](m55m1-ch549.cfg) | Main target configuration: sets SW-DP ID `0x4c013477`, 400 kHz SWD speed, `reset_config none`, Secure MEM-AP (`apcsw 0 0x40000000`) on examine-end, `m55m1_halt` on `gdb-attach`, and `-work-area-backup 1` |
| [`m55m1-flash.tcl`](m55m1-flash.tcl) | Defines `m55m1_halt` and `m55m1_program` safety guards and APROM programming sequence |
| [`m55m1-ch549-memap.cfg`](m55m1-ch549-memap.cfg) | Memory-only 100 kHz MEM-AP diagnostic configuration (no Cortex-M CPU control or flash bank; cannot debug or flash) |

### Safety Guards in `m55m1_program` and `m55m1_halt`

- Rejects missing, empty (`< 8` bytes), oversized (`> 2 MiB`), or non-`.bin` images.
- Selects Secure MEM-AP transactions (`apcsw 0 0x40000000`), halts the CPU, reads `DHCSR` (`0xE000EDF0`) twice (clearing sticky `S_RESET_ST`) and verifies Secure debug enabled + halted + no reset/lockup (`(dhcsr & 0x021A0000) == 0x00120000`), and verifies `M55M1R2LJAE` `PDID` `0xA2000120` at `0x40000000`.
- Runs `reset halt` and re-verifies `m55m1_halt` before probing flash so the RAM flash algorithm runs cleanly before application caches, MPU, or DMA initialize.
- Programs and verifies only the image sectors starting at physical APROM base `0x00100000` (never issues chip erase or modifies CONFIG, OTP, or LDROM).
- Enables `-work-area-backup 1` because the vendor RAM work area starts at `0x20000000` (DTCM), overlapping the relocated vector table.

---

## 3. VS Code Launch Profiles and Tasks

Open `Firmware/` as the VS Code workspace (`.vscode/launch.json` and `.vscode/tasks.json`).

### Run and Debug Profiles (`F5`)

| Launch Profile | Behavior |
| --- | --- |
| `M55M1: Debug: Flash + Debug (OpenOCD Nuvoton)` | Builds Debug, flashes/verifies `build-debug/M55M1_GestureAI.bin`, resets, and stops at `main` |
| `M55M1: Debug: Attach (OpenOCD Nuvoton)` | Resets running chip via `monitor reset halt`, sets `thbreak main`, continues with `build-debug/M55M1_GestureAI.axf` |
| `M55M1: Release: Flash + Debug (OpenOCD Nuvoton)` | Builds Release, flashes/verifies `build/M55M1_GestureAI.bin`, resets, and stops at `main` |
| `M55M1: Release Probe: Flash + Debug (OpenOCD Nuvoton)` | Builds Release with `M55M1_AUDIO_RELEASE_PROBE=ON`, flashes/verifies `build/M55M1_GestureAI.bin`, stops at `main` |
| `M55M1: Release: Attach (OpenOCD Nuvoton)` | Resets running chip via `monitor reset halt`, sets `thbreak main`, continues with `build/M55M1_GestureAI.axf` |

> **Important Notes:**
> - Cortex-Debug starts and owns its OpenOCD process; never run a concurrent OpenOCD server task against the same probe.
> - Both `Attach` profiles restart execution (`monitor reset halt`); they cannot attach non-destructively to a live audio stream without resetting. Ensure the selected AXF matches the exact binary flashed on the chip.
> - Launch profiles set `set remotetimeout 60` because work-area backup/restore during flashing can exceed GDB's default keep-alive interval.

### Standalone Terminal Tasks (`Terminal > Run Task`)

| Task | Built / Flashed Image |
| --- | --- |
| `M55M1: Flash Debug (APROM, verify)` | `build-debug/M55M1_GestureAI.bin` |
| `M55M1: Flash Release (APROM, verify)` | `build/M55M1_GestureAI.bin` |
| `M55M1: Flash Release Probe (APROM, verify)` | `build/M55M1_GestureAI.bin` (`M55M1_AUDIO_RELEASE_PROBE=ON`) |
| `M55M1: OpenOCD gdbserver` | Starts a persistent OpenOCD server for manual GDB attachment |

Because **Release** and **Release Probe** share `build/`, never run those tasks concurrently. Running **Build Release** restores ordinary silent Release (`M55M1_AUDIO_RELEASE_PROBE=OFF`).

---

## 4. Manual OpenOCD Commands

Run from `Firmware/`:

**Start a persistent GDB server:**

```powershell
& .\tools\openocd\.runtime\bin\openocd.exe `
  -s .\tools\openocd `
  -s .\tools\openocd\.runtime\share\openocd\scripts `
  -f .\tools\openocd\m55m1-ch549.cfg
```

**One-shot APROM flash and verify:**

```powershell
& .\tools\openocd\.runtime\bin\openocd.exe `
  -s .\tools\openocd `
  -s .\tools\openocd\.runtime\share\openocd\scripts `
  -f .\tools\openocd\m55m1-ch549.cfg `
  -c init -c "poll off" `
  -c "m55m1_program {build-debug/M55M1_GestureAI.bin}" `
  -c shutdown
```

---

## 5. Debug UART Checkpoints and SWD Inspection

- **Debug Build (`115200-8N1` on `UART2`: `PC5` TX / `PC4` RX):** Open the serial monitor while halted at `main`, then continue. Boot emits `[INIT]` stages, `[INIT_TRANSPORT]`, `[MODEL_MEMORY] status=ALLOCATED`, `[INIT_TENSOR]`, `mve.feature` / `mve.fir` self-test status, and `stream RUNNING`. On fault, DMA stops before emitting `[AUDIO_FAULT]` and `[HOP_STAGE]` raw cycle marks.
- **Release Probe (`M55M1_AUDIO_RELEASE_PROBE=ON`):** Runs up to 60,000 hops silently (or stops on first fault), quiesces DMA, and emits `[AUDIO_RELEASE_PROBE]` followed by `[AUDIO_RELEASE_RESULT]`.
- **Ordinary Release:** UART2 is completely clock-gated off. Inspect real-time clipping and deadline counters non-intrusively via SWD (remember `g_stats` resides in `SRAM_NONCACHEABLE` for immediate SWD visibility):
  - In Cortex-Debug Debug Console (do not prefix with `-exec`):
    ```text
    p 'audio_pipeline.c'::g_stats
    ```

---

## 6. SWD Wiring, Probe Limits, and Recovery

### Custom PCB Header `J4` Pinout

| `J4` Pin | PCB Net | MCU Pin / Role |
| --- | --- | --- |
| 1 | `VDD` | `3V3` VREF |
| 2 | `ICE_CLK` | `PF1` (`SWCLK`) |
| 3 | `ICE_DAT` | `PF0` (`SWDIO`) |
| 4 | `Net-(U6-*RESET)` | `nRESET` (inspect schematic before wiring; CH549F has no nRESET driver) |
| 5 | `AVSS` | `GND` |

### CH549 Probe Limitations & Manual Recovery

- The tested CH549F CMSIS-DAP probe has **no physical `nRESET` output** (`reset_config none`); resets rely on Cortex-M `SYSRESETREQ`. Consequently, connect-under-reset is unavailable, and software reset may not reset external peripherals such as the TLV320DAC3100 codec.
- **Cold-Reset Recovery Procedure:** If `m55m1_halt` fails due to a stuck reset or Secure-debug lockup:
  1. Stop OpenOCD / Cortex-Debug.
  2. Disconnect board power **and** detach `SWDIO`/`SWCLK` (to prevent back-powering through ESD clamp diodes).
  3. Reapply board power and allow the MCU to boot.
  4. Reconnect `GND` and `SWDIO`/`SWCLK` (`nRESET` left released).
  5. Do not repeatedly retry chip-erase or alter security fuses when halt fails. Note that a blank (`0xFFFFFFFF`) or corrupted APROM vector table can also hinder subsequent reset attempts.

---

## 7. References

- [Nuvoton OpenOCD-Nuvoton-CMSIS-DAP (numicroM55.cfg)](https://github.com/OpenNuvoton/OpenOCD-Nuvoton-CMSIS-DAP/blob/ad7b6fa/tcl/target/numicroM55.cfg)
- [Nuvoton Flash Driver (`numicro_dap.c`)](https://github.com/OpenNuvoton/OpenOCD-Nuvoton-CMSIS-DAP/blob/ad7b6fa/src/flash/nor/numicro_dap.c)
- [SEGGER M55M1 Device Notes](https://kb.segger.com/Nuvoton_M55M1)
- [Architecture Contract](../../docs/architecture_contract.md)
