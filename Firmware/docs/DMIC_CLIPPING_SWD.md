# DMIC clipping statistics over SWD

The normal Debug and Release images collect input statistics without UART.
The foreground audio pipeline owns the counters in `audio_pipeline.c`'s
`g_stats`. They survive automatic stream restarts and pipeline initialization;
a board reset clears them. The linker places `g_stats` in non-cacheable SRAM
so SWD sees CPU writes without a D-cache clean. `volatile` alone is insufficient.
Only contiguous capture hops accepted by the
foreground are counted, before inference and deadline checks. Dropped DMA
blocks and rejected sequence hops are not counted.

Release retains optimization and typed debug information for the audio pipeline
in its AXF. For the current PCM16 configuration use the AXF matching the flashed
BIN, and record both SHA-256 values. With DMIC capture running, inspect DMIC0
in the peripheral register view. Expect CH2 enabled, `FIFOWIDTH=0`,
`CH01HPFEN=0`, `CH23HPFEN=0` and CH2 gain field encoding +36 dB
(`GAINCTL1` low volume field `0xAE00` in bits 15:7 of the register).
Repeat the register check after a stream restart.

Run audio continuously, speak for a bounded interval, then pause once. In the
VS Code Cortex-Debug Debug Console, enter:

```text
p 'audio_pipeline.c'::g_stats
p 'audio_pipeline.c'::g_stats.input_samples
p 'audio_pipeline.c'::g_stats.input_clip_samples
p 'audio_pipeline.c'::g_stats.input_peak
p 'audio_pipeline.c'::g_stats.deadline_misses
p 'audio_pipeline.c'::g_stats.restarts
p 100.0 * 'audio_pipeline.c'::g_stats.input_clip_samples / 'audio_pipeline.c'::g_stats.input_samples
```

Do not prefix these commands with `-exec`: this Cortex-Debug configuration
treats a leading dash as a raw MI command. The equivalent explicit MI syntax
is `-interpreter-exec console "p 'audio_pipeline.c'::g_stats"`.

Only calculate the percentage when `input_samples > 0`. Sample count divided
by 16000 gives observed audio seconds, excluding gaps. `input_clip_samples`
counts exact PCM16 codes -32768 and +32767. Peak is an absolute code
magnitude from 0 to 32768. For positive peak, calculate
`20 * log10(input_peak / 32768.0)` offline. Endpoint counts measure code-rail
contact. Frequent restarts can leave gaps in the observed stream.

Pause stops foreground processing and disrupts the audio stream. Reset for
the next trial. The existing Attach profiles reset the board and stop at main,
so attaching after a trial discards that trial; attach first, run, then pause.

Compare separate reset-to-pause trials at 20 cm, 50 cm and 1 m with the same
speech level and environment. Run each for at least 10 seconds without stepping
or breakpoints. Save counters before resetting. Compare peak, endpoint fraction,
fault counts and listening observations. The model can suppress quiet sounds;
these input counters measure the stream before enhancement. They do not measure
the speech/noise ratio or prove that distant speech becomes intelligible.

The opt-in [paired UART capture](DEEPFIR_UART_PCM_CAPTURE.md) can record the
same PCM16 samples for offline DC, low-frequency spectrum and endpoint checks
when UART2 is accessible. Use the matched Release Probe image to verify timing
over 60,000 observed hops. Measure continuous Release current with the same
supply and headphone load as the baseline.

Normal Release returns zero from `deepfir_inference_get_last_timing()`;
stage timing belongs to Debug/Probe. This does not disable `g_stats`.
Physical FIFO packing, audio quality and the 1 ms deadline still need a board run.
