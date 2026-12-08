/**
 * @file audio_startup_trace.h
 * @brief Portable raw startup observations; timestamps are board counter units.
 * @author Bui Minh Huy
 * @date 2026-11-08
 */
#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define AUDIO_STARTUP_TRACE_CAPACITY 12U

typedef enum {
    AUDIO_STARTUP_TX_ARM = 1,     /**< Initial I2S TX PDMA descriptor armed before TX enable. */
    AUDIO_STARTUP_TX_ENABLED,     /**< I2S1 TX and underflow IRQ enabled. */
    AUDIO_STARTUP_DMIC_ENABLED,   /**< DMIC0 LPPDMA requests and channel 2 enabled. */
    AUDIO_STARTUP_TX_TD,          /**< PDMA0 TX transfer-done IRQ (FIFO refill, not acoustic). */
    AUDIO_STARTUP_RX_TD,          /**< LPPDMA DMIC transfer-done IRQ (16-sample hop captured). */
    AUDIO_STARTUP_CAPTURE_TAKE,   /**< Foreground consumed captured hop for processing. */
    AUDIO_STARTUP_STOP,           /**< Stream stopped; trace latches inactive afterward. */
} audio_startup_phase_t;

typedef struct {
    uint32_t phase;               /**< audio_startup_phase_t value stored in fixed 32-bit slot. */
    uint32_t cycle;               /**< Wrapping board timebase in core-cycle units. */
    uint32_t i2s_status0;         /**< Raw I2S1->STATUS0 snapshot (valid when I2S is clocked). */
    uint32_t i2s_status1;         /**< Raw I2S1->STATUS1 snapshot (includes TXCNT FIFO level). */
    uint32_t i2s_ctl1;            /**< Raw I2S1->CTL1 snapshot (includes TXTH threshold). */
    uint32_t tx_dma_ctl;          /**< Active PDMA0 channel CTL descriptor word. */
    uint32_t rx_dma_ctl;          /**< Active LPPDMA channel CTL descriptor word. */
    uint32_t tx_td_status;        /**< PDMA0->TDSTS bitmask at observation time. */
    uint32_t rx_td_status;        /**< LPPDMA->TDSTS bitmask at observation time. */
    uint32_t rx_sequence;         /**< Cumulative completed DMIC blocks at observation time. */
    uint32_t primask;             /**< Captured Cortex-M PRIMASK bit before trace entry. */
    uint32_t basepri;             /**< Captured Cortex-M BASEPRI register. */
    uint32_t ipsr;                /**< Active exception number (0 = foreground thread mode). */
    uint32_t irq_pending;         /**< Raw SCB->ICSR snapshot (pending/active IRQ status). */
    uint32_t tx_fifo_words;       /**< Decoded I2S1 TX FIFO occupancy in 32-bit stereo words. */
    uint32_t tx_threshold_words;  /**< Decoded I2S1 TX FIFO DMA/IRQ threshold in words. */
} audio_startup_event_t;

/** Board owns storage. Foreground/IRQ writers serialize with a bounded IRQ mask;
 * readers borrow only after stop. No DMA accesses this cacheable CPU-only buffer.
 * Counters count recorded events, not total stream transfers. */
typedef struct {
    uint32_t count;
    uint32_t tx_events;
    uint32_t rx_events;
    uint32_t take_events;
    uint32_t active;
    audio_startup_event_t events[AUDIO_STARTUP_TRACE_CAPACITY];
} audio_startup_trace_t;

#ifdef __cplusplus
}
#endif
