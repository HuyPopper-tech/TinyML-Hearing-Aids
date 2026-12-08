# Build-time audio gain configuration

| CMake variable | Setting | Position |
| --- | --- | --- |
| `M55M1_DMIC_GAIN_DB` | Fixed +36 dB | Digital DMIC gain on CH2 before FIFO16 |
| `M55M1_DAC_GAIN_DB` | Default -9 dB, range -63 to 0 dB | Startup digital volume and runtime ceiling for both DAC channels |

CMake applies the fixed DMIC gain to every profile, even when reconfiguring a
build directory with an older gain in its cache. UART capture reports the same
build value. Both DMIC high-pass filter groups are disabled at prepare and start.
Signed PCM16 samples are divided by 32768 and shared by the DeepFIR frontend
and waveform FIR.

Run these commands from the firmware root to configure DAC attenuation for Release.

```powershell
.\build.bat release config
cmake -S . -B build -DM55M1_DAC_GAIN_DB=-12
.\build.bat release build
```

Use a canonical whole-dB integer and set each build directory separately.
The driver rejects runtime requests above the configured ceiling. That ceiling
controls digital attenuation. Acoustic level depends on the output circuit and load.

The [SWD clipping guide](DMIC_CLIPPING_SWD.md) describes how to measure PCM16
endpoint counts with the exact programmed image. See the
[Nuvoton M55M1 datasheet](https://www.nuvoton.com/export/resource-files/en-us--DS_M55M1_Series_EN_Rev1.00.pdf)
and [TI TLV320DAC3100 datasheet](https://www.ti.com/lit/ds/symlink/tlv320dac3100.pdf)
for the device specifications.
