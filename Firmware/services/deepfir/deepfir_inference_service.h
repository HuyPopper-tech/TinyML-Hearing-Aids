/**
 * @file deepfir_inference_service.h
 * @brief Foreground DeepFIR inference service for the production audio path.
 * @author Bui Minh Huy
 * @date 2026-09-23
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t feature_us;
    uint32_t pre_fft_us;
    uint32_t fft_us;
    uint32_t post_fft_us;
    uint32_t invoke_us;
    uint32_t npu_us;
    uint32_t invoke_overhead_us;
    uint32_t dsp_us;
    uint32_t total_us;
#if M55M1_RUNTIME_TELEMETRY || M55M1_AUDIO_RELEASE_PROBE
    uint32_t bridge_us;
    uint32_t carry_us;
    uint32_t taps_us;
    uint32_t fir_us;
    uint32_t pcm_us;
    uint32_t other_us;
#endif
} deepfir_inference_timing_t;

typedef struct {
    uint32_t model_bytes;
    uint32_t arena_capacity_bytes;
    uint32_t arena_used_bytes;
    uint32_t adapter_bytes;
    uint32_t frontend_bytes;
    uint32_t fft_bytes;
    uintptr_t model_address;
    uintptr_t arena_address;
    bool initialized;
} deepfir_inference_memory_t;

/**
 * @brief Snapshot static model, arena, and workspace memory layout.
 * @param memory Caller-owned destination; ignored when NULL.
 * @return None. Actual arena usage is valid only after initialization.
 */
void deepfir_inference_get_memory(deepfir_inference_memory_t *memory);

/**
 * @brief Initialize the single TFLM interpreter and the model state.
 * @return True when the model, ABI, runtime, and SRAM arena are ready.
 *
 * Foreground-only before audio starts. No allocation occurs after return.
 */
bool deepfir_inference_init(void);

/**
 * @brief Reset recurrent, feature and FIR state at a stream boundary.
 * @note Call with audio stopped.
 * @return None.
 */
void deepfir_inference_reset(void);

/**
 * @brief Process one 16-sample PCM16 hop into the model output stream.
 * @param input Signed mono PCM16 in separate caller-owned storage.
 * @param output Signed mono PCM16 output samples.
 * @param sample_count Must equal 16.
 * @return True when the hop completed successfully.
 */
bool deepfir_inference_process(const int16_t *input, int16_t *output, uint32_t sample_count);

/**
 * @brief Read the last Debug/Release Probe stage timing; ordinary Release returns zero.
 * @param timing Destination; ignored when NULL.
 * @return None.
 */
void deepfir_inference_get_last_timing(deepfir_inference_timing_t *timing);
/**
 * @brief Report retained Debug hop marks after capture/playback have stopped.
 * @return None.
 * @pre Foreground only, DMA quiesced; never call during processing or from an ISR.
 * @note May drain Debug UART while stopped; raw marks remain visible until the next hop.
 */
void deepfir_inference_report_trace(void);

/**
 * @brief Read active feature/FIR MVE paths and optional Debug self-test duration.
 * @param feature_mve_ready Output flag for MVE feature frontend; ignored when NULL.
 * @param fir_mve_ready Output flag for MVE FIR crossfade kernel; ignored when NULL.
 * @param self_test_us Output startup MVE self-test time in us; ignored when NULL.
 * @return None.
 */
void deepfir_inference_get_dsp_status(bool *feature_mve_ready, bool *fir_mve_ready,
                                      uint32_t *self_test_us);

#if M55M1_DEEPFIR_COMPILED_REPLAY
/**
 * @brief Poll the SWD mailbox for offline compiled-model replay requests.
 * @return None. Audio must remain stopped in compiled-replay builds.
 */
void deepfir_inference_replay_poll(void);
#endif

#ifdef __cplusplus
}
#endif
