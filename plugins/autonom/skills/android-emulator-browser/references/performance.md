# Performance boundary and measurements

The Canvas is good for iteration, not a measurement tool. Use scrcpy itself
for high-fidelity manual review, and Macrobenchmark / Perfetto / Flutter
profile mode for any performance claim. Read this when frame rate or latency
is poor, or when you choose `--max-size`.

## What decides the frame rate

Emulators encode H.264 in software, so the frame rate depends on the
emulator's GPU mode and the encoded size. Start the emulator with `-gpu host`,
and lower `--max-size` for more frames.

One measurement on an API 36 emulator (1080x2424): a `-no-window` emulator in
its default GPU mode rendered about 13 fps; `-gpu host` gave about 38 fps at
`--max-size 1280` with about 100 ms from touch to picture, and the device
produced about 44 frames/s at 1024 and 56 at 720.

## Live bench, 1280 px

With frames shown in order and 12 Mbit/s, the live bench
(`tests/live/canvas_scrcpy_live.mjs --case bench`, a finger dragging the
Settings list every 16 ms, headed Chromium) measured on the API 36 emulator
started with `-gpu host -cores 8 -memory 4096` at `--max-size 1280` (570x1280
video; the default before the encoder-chosen size, now used when the encoders
cannot be read): 59.4 frames/s produced by the device, 58.9 decoded, 59
presented and 59 distinct (median of 3 runs of 10 s), none dropped, about 99 ms
median and 117 ms p95 from touch to picture, 0.67 ms of Canvas and adb CPU per
frame, host load average about 3.4 on 10 cores.

## Size trade-off on the API 36 emulator

The measurements below describe the earlier 2048 px default. The current
software-encoder default is 1280 px; an explicit `--max-size 2048` restores
the previous resolution. Re-measure CPU and visual quality on the target host.

Every video encoder of the API 36 emulator is software (`c2.android.avc`, no
host-accelerated one in any `-gpu` mode). The earlier default there was 2048.
Measured with `-gpu host -cores 8 -memory 4096`, 1080x2424, the live bench and
the encoder's own rate, as ranges over several runs on a quiet host, with SSIM
of the decoded picture against a native screenshot:

| `--max-size` | Video | Device fps (median) | Presented fps (median) | Host CPU busy | SSIM |
|---|---|---|---|---|---|
| 0 (native) | 1080x2424 | 55.8-58.5 | 55.5-58 | 39-53% | 0.9993 |
| 2048 (previous software default) | 912x2048 | 57.9-58.0 | 57.5-58 | 33-34% | 0.981 |
| 1920 | 854x1920 | 56-59 | 56-59 | 32-34% | 0.959 |
| 1600 | 712x1600 | 58.7-59.5 | 58.5-59 | 32-33% | 0.973 |
| 1280 (current software and probe-failure default) | 570x1280 | 57.6-58.8 | 57.5-58 | 28-30% | 0.977 |

- Touch-to-picture latency was 83-101 ms median at every size.
- Native is the first size to drop frames when the Mac is busy and costs 40-50%
  more host CPU than 2048; the earlier 52-54 fps at native came from 4 vCPUs
  and a loaded host.
- With the earlier encoder-chosen default (2048, 912x2048 video) on a host at
  load average 4-5, the bench presented a median of 57 fps (runs 52, 59, 57),
  84.5 ms median and 117 ms p95 latency.
- 1920 scales unevenly on the device (lowest SSIM); 1600 leaves the most
  headroom.
- Phones encode in hardware and stream native size by default; that was not
  measured here.
