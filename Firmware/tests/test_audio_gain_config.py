"""CMake gain boundaries and configured production audio arithmetic."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AudioGainConfigTests(unittest.TestCase):
    def test_cmake_fixes_dmic_gain_even_with_existing_cache(self):
        cmake = (ROOT/'CMakeLists.txt').read_text()
        block = cmake[cmake.index('set(M55M1_DMIC_GAIN_DB '):
                      cmake.index('if(CMAKE_BUILD_TYPE STREQUAL "Debug")')]
        definitions = cmake[cmake.index('set(M55M1_DEFS\n'):
                            cmake.index('set(M55M1_DEVICE_SOURCES')]
        minimum, maximum, default = -63, 0, -9
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory)/'gains.cmake'
            script.write_text(block + definitions + '\nmessage(STATUS "DEFS=${M55M1_DEFS}")\n')

            def configure(name=None, value=None):
                return subprocess.run(['cmake', *([] if name is None else [f'-D{name}={value}']),
                                       '-P', str(script)], capture_output=True, text=True)

            result = configure()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('M55M1_DMIC_GAIN_DB=36', result.stdout)
            self.assertNotIn('M55M1_SOFTWARE_GAIN_DB=', result.stdout)
            self.assertIn(f'M55M1_DAC_GAIN_DB={default}', result.stdout)
            for stale in ('12', '30', '36'):
                with self.subTest(stale=stale):
                    configured = configure('M55M1_DMIC_GAIN_DB', stale)
                    self.assertEqual(configured.returncode, 0, configured.stderr)
                    self.assertIn('M55M1_DMIC_GAIN_DB=36', configured.stdout)
            for value in (minimum, maximum):
                accepted = configure('M55M1_DAC_GAIN_DB', value)
                self.assertEqual(accepted.returncode, 0, accepted.stderr)
                self.assertIn(f'M55M1_DAC_GAIN_DB={value}', accepted.stdout)
            for value in (minimum-1, maximum+1, '', '1.5', 'nan', 'OFF', '08',
                          '1;2', '1e1', '9999999999999999999999999999'):
                rejected = configure('M55M1_DAC_GAIN_DB', value)
                self.assertNotEqual(rejected.returncode, 0, rejected.stdout)
                self.assertIn('M55M1_DAC_GAIN_DB', rejected.stderr)
                self.assertIn(f'[{minimum}, {maximum}]', rejected.stderr)

    def test_dac_gain_defaults_overrides_and_guards(self):
        board = (ROOT/'board/m55m1_audio.c').read_text()
        self.assertIn('.max_digital_gain_db = M55M1_AUDIO_SAFE_MAX_GAIN_DB', board)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path/'NuMicro.h').write_text('typedef struct I2C_T I2C_T;\n'
                                         'typedef struct I2S_T I2S_T;\n'
                                         'typedef struct PDMA_T PDMA_T;\n')
            for dac in (None, -63, 0, -64, 1):
                valid = dac is None or -63 <= dac <= 0
                with self.subTest(dac=dac):
                    source = path/'board.c'
                    source.write_text('#include "board/m55m1_audio.h"\n'
                                      f'_Static_assert(M55M1_AUDIO_SAFE_MAX_GAIN_DB == '
                                      f'{-9 if dac is None else dac}, "DAC");\n')
                    result = subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                             *([] if dac is None else [f'-DM55M1_DAC_GAIN_DB={dac}']),
                                             '-I', str(path), '-I', str(ROOT), '-c', str(source),
                                             '-o', str(path/'board.o')], capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, valid, result.stderr)

    def test_bsp_encodes_plus_36_db_for_capture_channel(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path/'dmic.c'
            # Execute the unchanged BSP function against its real register layout.
            vendor = (ROOT/'libs/StdDriver/src/dmic.c').read_text()
            start = vendor.index('void DMIC_SetDSPGainVolume(')
            function = vendor[start:vendor.index('\n/**', start)]
            source.write_text('#include <stdint.h>\n#include <assert.h>\n'
                              '#define __IO volatile\n#define __I volatile\n#define __O volatile\n'
                              '#define BIT15 (1U << 15)\n'
                              '#include "libs/Device/Nuvoton/M55M1/Include/dmic_reg.h"\n'
                              + function + '\nint main(void) {\n'
                              'DMIC_T mic = {0};\n'
                              'mic.GAINCTL1 = 0x12340000U;\n'
                              'DMIC_SetDSPGainVolume(&mic, DMIC_CTL_CHEN2_Msk, 36);\n'
                              'assert(mic.GAINCTL0 == 0);\n'
                              'assert(mic.GAINCTL1 == 0x1234AE00U);\n'
                              'return 0; }\n')
            binary = path/'dmic.exe'
            result = subprocess.run(['gcc', '-std=c11', '-O2', '-I', str(ROOT),
                                     str(source), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
