"""Host behavior and build isolation for the custom-PCB product capture."""

from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CustomCaptureTests(unittest.TestCase):
    def test_product_capture_start_preserves_custom_pins_and_order(self):
        board = (ROOT / "board/m55m1_audio.c").read_text()
        clock_config = board[board.index("#define M55M1_AUDIO_CORE_HZ"):
                             board.index("\n#if M55M1_ENABLE_DAC_I2S_OUTPUT\n#define M55M1_AUDIO_I2C_SDA")]
        start = board[board.index("bool m55m1_audio_dmic_prepare("):
                      board.index("bool m55m1_audio_dmic_take_block(")]
        harness = textwrap.dedent(r'''
            #include <assert.h>
            #include <stdbool.h>
            #include <stdint.h>
            #include <stdlib.h>
            #define TEST_WARMUP 0
            #define M55M1_AUDIO_PROFILE_16KHZ 0
            #define CLK_SRCCTL_HXTEN_Msk 1
            #define CLK_STATUS_HXTSTB_Msk 1
            #define CLK_STATUS_APLL1STB_Msk 128
            #define CLK_APLLCTL_APLLSRC_HXT 0
            #define DMIC_APLL1_FREQ_196608KHZ 196608000
            #define CLK_APLL1_SELECT 1
            #define DMIC0_MODULE 1
            #define LPPDMA0_MODULE 2
            #define GPIOA_MODULE 3
            #define CLK_DMICSEL_DMIC0SEL_APLL1_DIV2 1
            #define CLK_DMICDIV_DMIC0DIV(n) ((n) - 1)
            #define SYS_DMIC0RST 7
            #define DMIC_FIFOWIDTH_16 0u
            #define DMIC_FIFOWIDTH_24 (1u << 31)
            #define DMIC_CTL_CHEN2_Msk 4u
            #define DMIC_CTL_CH01HPFEN_Msk (1u << 20)
            #define DMIC_CTL_CH23HPFEN_Msk (1u << 21)
            #define HPF_BITS (DMIC_CTL_CH01HPFEN_Msk | DMIC_CTL_CH23HPFEN_Msk)
            #define DMIC_CTL_SWRST_Msk (1u << 24)
            #define DMIC_DIV_DMCLKDIV_Pos 8
            #define DMIC_DIV_DMCLKDIV_Msk (0x3fu << DMIC_DIV_DMCLKDIV_Pos)
            #define DMIC_DOWNSAMPLE_128 1
            #define DMIC_DOWNSAMPLE_64 0
            #define DMIC_LATCHDATA_CH23RF 512
            #define LPPDMA_DMIC0_RX 1
            #define LPPDMA_OP_SCATTER 2
            #define LPPDMA_INT_TRANS_DONE 1
            #define LPPDMA_IRQn 8
            typedef int m55m1_audio_profile_t;
            typedef struct {
                uint16_t samples_per_block;
                bool block_ready;
                unsigned active_slot, completed_slot, last_completed_cycle;
            } m55m1_audio_dmic_state_t;
            static m55m1_audio_dmic_state_t g_dmic_state;
            static unsigned g_dmic_descriptors[2];
            static bool g_dmic_clocks_enabled;
            static bool g_clock_snapshot_valid = true;
            static struct { unsigned STATUS, DMICDIV; } clock_regs = {128, 0};
            static struct { unsigned CTL, DIV; bool empty; } dmic_regs;
            #define CLK (&clock_regs)
            #define DMIC0 (&dmic_regs)
            #define LPPDMA 0
            static unsigned scenario, resets, dsp_resets, clears, waited, descriptors, pins;
            static bool unlocked, channel, dma_open, irq, requests, closed;
            #define SYS_UnlockReg() (unlocked = true)
            #define SYS_LockReg() (unlocked = false)
            #define CLK_EnableXtalRC(mask) ((void)(mask))
            #define CLK_WaitClockReady(mask) ((void)(mask), 1)
            #define CLK_EnableModuleClock(module) ((void)(module))
            #define CLK_EnableAPLL(src, hz, pll) ((void)(src), (void)(pll), (hz))
            static void CLK_SetModuleClock(unsigned module, unsigned src, unsigned div) {
                assert(unlocked && module == DMIC0_MODULE && src == CLK_DMICSEL_DMIC0SEL_APLL1_DIV2);
                assert(div == (g_clock_snapshot_valid ? 1u : 0u));
                clock_regs.DMICDIV = div;
            }
            #define SET_DMIC1_CLK_PA1() (pins |= 1)
            #define SET_DMIC1_DAT_PA2() (pins |= 2)
            #define SET_DMIC1_CLK_PB2() (pins |= 4)
            #define SET_DMIC1_DAT_PB3() (pins |= 8)
            #define DMIC_SetFIFOWidth(d, width) \
                ((d)->CTL = ((d)->CTL & ~DMIC_FIFOWIDTH_24) | (width))
            #define DMIC_SetDSPGainVolume(d, ch, gain) \
                assert((d) == DMIC0 && (ch) == 4 && (gain) == 36)
            #define DMIC_SET_DOWNSAMPLE(d, osr) do { \
                assert((d) == DMIC0 && (osr) == 1); (d)->DIV = 1u << 24; \
            } while (0)
            #define DMIC_SET_LATCHEDGE_CH23(d, edge) ((d)->CTL |= (edge))
            #define DMIC_IS_FIFOEMPTY(d) ((d)->empty)
            #define DMIC_Close(d) ((void)(d), channel = false, closed = true)
            static uint32_t m55m1_audio_profile_sample_rate_hz(int p) {
                return p == 0 ? 16000 : 0;
            }
            static uint16_t m55m1_audio_profile_samples_per_block(int p) {
                return p == 0 ? 16 : 0;
            }
            void SYS_ResetModule(unsigned module) {
                assert(unlocked && module == SYS_DMIC0RST);
                ++resets; dmic_regs.CTL = 0;
            }
            static void DMIC_Open(void *d) {
                assert(d == DMIC0 && resets == (TEST_WARMUP ? 1u : 0u));
                assert(pins == 3u);
                dmic_regs.CTL |= HPF_BITS | DMIC_FIFOWIDTH_24;
            }
            static uint32_t DMIC_SetSampleRate(void *d, unsigned fs) {
                assert(d == DMIC0 && fs == 16000 && !g_clock_snapshot_valid);
                return fs;
            }
            static uint32_t DMIC_GetSampleRate(void *d) {
                assert(d == DMIC0 && g_clock_snapshot_valid);
                assert(dmic_regs.DIV == ((1u << 24) | (8u << DMIC_DIV_DMCLKDIV_Pos)));
                // BSP integer readback for the 73.728 MHz request from 24 MHz HXT.
                return scenario == 4 ? 0 : 73728405u / 2u / (clock_regs.DMICDIV + 1u) /
                       (((dmic_regs.DIV & DMIC_DIV_DMCLKDIV_Msk) >> DMIC_DIV_DMCLKDIV_Pos) + 1u) /
                       128u;
            }
            void DMIC_ClearFIFO(void *d) {
                assert(d == DMIC0 && !dma_open && !irq && !requests);
                ++clears;
                dmic_regs.empty = !((scenario == 1 && clears == 1) ||
                                    (scenario == 3 && clears == 2));
                if (clears == 2 && TEST_WARMUP) { assert(channel && waited >= 10000); }
            }
            void DMIC_ResetDSP(void *d) {
                assert(d == DMIC0 && !channel && clears == 1);
                ++dsp_resets;
                dmic_regs.CTL = scenario == 2 ? DMIC_CTL_SWRST_Msk : 0;
            }
            void DMIC_EnableChMsk(void *d, unsigned mask) {
                assert(d == DMIC0 && mask == 4);
                if (dma_open) {
                    assert(irq && descriptors == 2 && requests);
                } else if (TEST_WARMUP) {
                    assert(dsp_resets == 1 && !dma_open);
                } else {
                    assert(dsp_resets == 0 && dma_open && irq && descriptors == 2);
                }
                dmic_regs.CTL |= HPF_BITS | mask;
                channel = true;
            }
            void m55m1_timebase_delay_us(unsigned us) {
                assert(channel && !dma_open && !requests); waited += us;
            }
            static void m55m1_audio_configure_dmic_descriptor(uint8_t slot) {
                if (TEST_WARMUP) {
                    assert(!channel && waited >= 10000 && clears == 3 && dmic_regs.empty);
                } else {
                    assert(!channel && waited == 0 && clears == 1);
                }
                assert(slot < 2 && g_dmic_state.samples_per_block == 16); ++descriptors;
            }
            #define LPPDMA_Open(d, mask) ((void)(d), (void)(mask), dma_open = true)
            #define LPPDMA_SetTransferMode(d, ch, req, mode, next) \
                ((void)(d), (void)(ch), (void)(req), (void)(mode), (void)(next))
            #define LPPDMA_EnableInt(d, ch, mode) ((void)(d), (void)(ch), (void)(mode))
            #define NVIC_SetPriority(n, p) ((void)(n), (void)(p))
            #define NVIC_EnableIRQ(n) ((void)(n), irq = true)
            static void enable_requests(void) {
                assert(!channel && dma_open && irq && descriptors == 2);
                assert(clears == (TEST_WARMUP ? 3u : 1u));
                requests = true;
            }
            #define DMIC_DisableChMsk(d, mask) ((d)->CTL &= ~(mask), channel = false)
            #define DMIC_DISABLE_LPPDMA(d) ((void)(d), requests = false)
            #define LPPDMA_DisableInt(d, ch, mode) ((void)(d), (void)(ch), (void)(mode))
            #define NVIC_DisableIRQ(n) ((void)(n), irq = false)
            #define NVIC_ClearPendingIRQ(n) ((void)(n))
            #define LPPDMA_Close(d) ((void)(d), dma_open = false)
            #define __get_PRIMASK() 0u
            #define __disable_irq() ((void)0)
            #define __set_PRIMASK(value) ((void)(value))
            #define LPPDMA_CLR_TD_FLAG(d, mask) ((void)(d), (void)(mask))
            #define LPPDMA_CLR_ABORT_FLAG(d, mask) ((void)(d), (void)(mask))
            #define __DMB() ((void)0)
            #define __DSB() ((void)0)
            #define __ISB() ((void)0)
            #define DMIC_ENABLE_LPPDMA(d) ((void)(d), enable_requests())
        ''')
        harness += clock_config + start + textwrap.dedent(r'''
            int main(int argc, char **argv) {
                assert(M55M1_AUDIO_AUDIO_APLL_HZ == 73728000u);
                assert(argc == 2); scenario = (unsigned)atoi(argv[1]);
                g_clock_snapshot_valid = scenario != 6;
                bool ok = m55m1_audio_dmic_prepare(scenario == 5 ? 99 : 0);
                if (ok) {
                    assert((dmic_regs.CTL & (HPF_BITS | DMIC_FIFOWIDTH_24)) == HPF_BITS);
                    assert(!requests && !(dmic_regs.CTL & DMIC_CTL_CHEN2_Msk));
                    m55m1_audio_dmic_enable();
                }
                assert(!unlocked);
                if (scenario == 0 || (!TEST_WARMUP && scenario < 4) || scenario == 6) {
                    assert(ok && requests && channel && !closed);
                    assert(dmic_regs.CTL == (512u | HPF_BITS | DMIC_CTL_CHEN2_Msk));
                    m55m1_audio_dmic_stop();
                    assert(!requests && !dma_open && !irq);
                    assert(!(dmic_regs.CTL & DMIC_CTL_CHEN2_Msk));
                    closed = false;
                    clears = descriptors = 0;
                    assert(m55m1_audio_dmic_start(0));
                    assert(dmic_regs.CTL == (512u | HPF_BITS | DMIC_CTL_CHEN2_Msk));
                    assert(waited == (TEST_WARMUP ? 10000u : 0u));
                } else {
                    assert(!ok && !requests && !dma_open && !irq && !channel);
                    assert(scenario == 5 ? resets == 0 : closed);
                }
                return 0;
            }
        ''')
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "start.c"
            binary = Path(directory) / "start.exe"
            source.write_text(harness)
            compiled = subprocess.run([
                "gcc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                "-Wno-pointer-to-int-cast", "-DM55M1_DMIC_GAIN_DB=36",
                str(source), "-o", str(binary),
            ], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            for scenario in range(7):
                with self.subTest(scenario=scenario):
                    result = subprocess.run([str(binary), str(scenario)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
