"""Signed PCM16 capture handoff and exact UART sample export."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Pcm16Tests(unittest.TestCase):
    def test_pcm_operations_are_owned_without_a_generic_header(self):
        self.assertFalse((ROOT/'common/audio_pcm.h').exists())
        for folder in ('app', 'board', 'drivers', 'services'):
            for path in (ROOT/folder).rglob('*'):
                if path.suffix in ('.c', '.cpp', '.h'):
                    self.assertNotIn('common/audio_pcm.h', path.read_text(), str(path))

    def test_dma16_descriptors_and_foreground_signed_capture(self):
        board = (ROOT / 'board/m55m1_audio.c').read_text()
        descriptor = board[board.index('static void m55m1_audio_configure_dmic_descriptor('):
                           board.index('m55m1_audio_board_init_result_t m55m1_audio_board_init(')]
        take = board[board.index('bool m55m1_audio_dmic_take_block_timed('):
                     board.index('void m55m1_audio_dmic_get_status(')]
        code = r'''
        #include <assert.h>
        #include <stdbool.h>
        #include <stddef.h>
        #include <stdint.h>
        #define M55M1_AUDIO_LPPDMA_CH 0
        #define M55M1_AUDIO_DMIC_DMA_IDLE_SPINS 64U
        #define LPPDMA_OP_SCATTER 1u
        #define LPPDMA_REQ_SINGLE 2u
        #define LPPDMA_WIDTH_16 4u
        #define LPPDMA_WIDTH_32 8u
        #define LPPDMA_SAR_FIX 16u
        #define LPPDMA_DAR_INC 32u
        #define LPPDMA_TBINTDIS_ENABLE 64u
        #define LPPDMA_DSCT_CTL_TXCNT_Pos 16
        typedef struct { uint32_t CTL, SA, DA, NEXT; } descriptor_t;
        typedef struct { uint32_t sequence, completed_cycle; } m55m1_audio_dmic_block_timing_t;
        static struct {
            bool block_ready;
            uint8_t completed_slot;
            uint16_t samples_per_block;
            uint32_t completed_blocks, last_completed_cycle, overrun_blocks;
        } g_dmic_state;
        static int16_t g_dmic_buffers[2][16];
        static descriptor_t g_dmic_descriptors[2];
        static struct { uint32_t FIFO; } dmic;
        #define DMIC0 (&dmic)
        static unsigned masked, requests, busy, pending;
        #define __get_PRIMASK() masked
        #define __disable_irq() (masked = 1)
        #define __set_PRIMASK(p) (masked = (p))
        #define __DSB() ((void)0)
        #define __DMB() ((void)0)
        #define DMIC_DISABLE_LPPDMA(d) ((void)(d), requests = 0)
        #define DMIC_ENABLE_LPPDMA(d) ((void)(d), requests = 1)
        #define LPPDMA_IS_CH_BUSY(d, ch) busy
        #define LPPDMA_GET_TD_STS(d) pending
        ''' + descriptor + take + r'''
        int main(void) {
            g_dmic_state.samples_per_block = 16;
            for (uint8_t slot = 0; slot < 2; ++slot) {
                m55m1_audio_configure_dmic_descriptor(slot);
                assert((g_dmic_descriptors[slot].CTL & 12u) == 4u);
                assert((g_dmic_descriptors[slot].CTL >> 16) == 15);
                assert(g_dmic_descriptors[slot].SA == (uint32_t)(uintptr_t)&DMIC0->FIFO);
                assert(g_dmic_descriptors[slot].DA == (uint32_t)(uintptr_t)g_dmic_buffers[slot]);
                assert(g_dmic_descriptors[slot].NEXT == (uint32_t)(uintptr_t)&g_dmic_descriptors[slot ^ 1]);
            }
            const int16_t samples[] = {0, 1, 32767, -32768, -30000, -1, 1000, 255};
            for (unsigned i = 0; i < 16; ++i) { g_dmic_buffers[1][i] = samples[i % 8]; }
            g_dmic_buffers[0][0] = 700;
            g_dmic_state.completed_slot = 1;
            g_dmic_state.completed_blocks = 42;
            g_dmic_state.last_completed_cycle = 1234;
            g_dmic_state.block_ready = true;
            requests = 1;
            int16_t out[16];
            m55m1_audio_dmic_block_timing_t timing = {0};
            assert(!m55m1_audio_dmic_take_block_timed(NULL, 16, &timing));
            assert(!m55m1_audio_dmic_take_block_timed(out, 15, &timing));
            assert(m55m1_audio_dmic_take_block_timed(out, 16, &timing));
            for (unsigned i = 0; i < 16; ++i) { assert(out[i] == samples[i % 8]); }
            assert(timing.sequence == 42 && timing.completed_cycle == 1234);
            assert(!masked && requests && !g_dmic_state.block_ready);
            assert(!m55m1_audio_dmic_take_block_timed(out, 16, &timing));
            assert(!masked && requests);
            g_dmic_state.block_ready = true;
            g_dmic_state.completed_slot = 0;
            ++g_dmic_state.completed_blocks;
            assert(m55m1_audio_dmic_take_block_timed(out, 16, &timing));
            assert(out[0] == 700 && timing.sequence == 43);
            g_dmic_state.block_ready = true;
            pending = 1;
            out[0] = 99;
            assert(!m55m1_audio_dmic_take_block_timed(out, 16, &timing));
            assert(out[0] == 99 && !requests && !masked && g_dmic_state.overrun_blocks == 1);
            g_dmic_state.overrun_blocks = 0;
            requests = 1;
            pending = 0;
            busy = 1;
            out[0] = 99;
            assert(!m55m1_audio_dmic_take_block_timed(out, 16, &timing));
            assert(out[0] == 99 && !requests && !masked && g_dmic_state.overrun_blocks == 1);
            return 0;
        }
        '''
        self.compile_and_run(code)

    def test_uart_export_preserves_every_pcm16_code(self):
        pipeline = (ROOT/'services/audio_pipeline/audio_pipeline.c').read_text()
        function = pipeline[pipeline.index('static void capture_store_hop('):]
        function = function[:function.index('\n#endif')]
        code = r'''
        #include <assert.h>
        #include <stdbool.h>
        #include <stdint.h>
        #define AUDIO_TRANSPORT_SAMPLES_PER_BLOCK 16
        #define AUDIO_PIPELINE_CAPTURE_SAMPLE_COUNT 32
        static bool g_capture_has_sequence;
        static uint32_t g_capture_last_sequence, g_capture_sequence_gaps, g_capture_sample_count;
        static uint32_t g_capture_input_clips, g_capture_output_clips;
        static int16_t g_capture_input[16], g_capture_output[16];
        static void capture_send_packet(uint32_t status) { (void)status; assert(0); }
        ''' + function + r'''
        int main(void) {
            int16_t input[16];
            int16_t output[16] = {0};
            uint32_t sequence = 0;
            for (int32_t base=INT16_MIN; base<=INT16_MAX; base+=16) {
                for (unsigned i=0; i<16; ++i) input[i] = base+(int32_t)i;
                g_capture_sample_count = 0;
                capture_store_hop(input,output,sequence++);
                for (unsigned i=0; i<16; ++i) {
                    assert(g_capture_input[i] == input[i]);
                    assert(g_capture_output[i] == 0);
                }
                assert(g_capture_sample_count == 16);
            }
            assert(g_capture_input_clips == 2 && g_capture_output_clips == 0);
            assert(g_capture_sequence_gaps == 0);
        }
        '''
        self.compile_and_run(code)

    def compile_and_run(self, code):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'pcm16.c'
            binary = Path(directory) / 'pcm16.exe'
            source.write_text(code)
            built = subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                    '-I', str(ROOT), str(source), '-lm', '-o', str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
