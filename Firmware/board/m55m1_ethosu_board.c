/**
 * @file m55m1_ethosu_board.c
 * @brief M55M1 clock, reset, interrupt, and timing binding for Ethos-U55.
 * @author Bui Minh Huy
 * @date 2026-09-14
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "board/m55m1_ethosu_board.h"
#include "board/m55m1_timebase.h"
#include "NuMicro.h"

#define M55M1_ETHOSU_IRQ_PRIORITY 2U
/* Matches cacheable SRAM in cmake/m55m1_audio.scf (SRAM_START + SRAM_CACHEABLE_SIZE). */
#define M55M1_ETHOSU_SRAM_BASE 0x20100000UL
#define M55M1_ETHOSU_SRAM_END 0x20230000UL

static bool g_board_ready;

bool m55m1_ethosu_board_init(void) {
    if (g_board_ready) {
        return true;
    }

    const bool registers_locked = (SYS_IsRegLocked() != 0U);
    SYS_UnlockReg();
    CLK_EnableModuleClock(FMC0_MODULE);
    CLK_EnableModuleClock(NPU0_MODULE);
    SYS_ResetModule(SYS_NPURST);
    NVIC_DisableIRQ(NPU_IRQn);
    __DSB();
    __ISB();
    NVIC_ClearPendingIRQ(NPU_IRQn);
    if (registers_locked) {
        SYS_LockReg();
    }
    m55m1_timebase_init();
    g_board_ready = true;
    return true;
}

void m55m1_ethosu_board_enable_irq(void) {
    NVIC_SetPriority(NPU_IRQn, M55M1_ETHOSU_IRQ_PRIORITY);
    NVIC_EnableIRQ(NPU_IRQn);
}

void m55m1_ethosu_board_disable_irq(void) {
    NVIC_DisableIRQ(NPU_IRQn);
    /* Ensure any in-flight NPU ISR completion finishes before clearing pending status. */
    __DSB();
    __ISB();
    NVIC_ClearPendingIRQ(NPU_IRQn);
}

const void *m55m1_ethosu_board_get_base_address(void) {
    return (const void *)(uintptr_t)NPU_BASE;
}

uint32_t m55m1_ethosu_board_cycles_now(void) {
    return m55m1_timebase_cycles_now();
}

uint32_t m55m1_ethosu_board_cycles_elapsed(uint32_t start_cycle, uint32_t end_cycle) {
    return m55m1_timebase_cycles_elapsed(start_cycle, end_cycle);
}

bool m55m1_ethosu_board_memory_is_accessible(const void *data, size_t bytes) {
    const uintptr_t begin = (uintptr_t)data;
    return (data != NULL) && (bytes != 0U) && (begin >= M55M1_ETHOSU_SRAM_BASE) &&
           (begin < M55M1_ETHOSU_SRAM_END) && (bytes <= (size_t)(M55M1_ETHOSU_SRAM_END - begin));
}
