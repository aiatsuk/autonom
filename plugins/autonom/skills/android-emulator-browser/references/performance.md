# Performance boundary and measurements

The Canvas is good for iteration, not a measurement tool. Use scrcpy itself
for high-fidelity manual review, and Macrobenchmark / Perfetto / Flutter
profile mode for any performance claim. Read this when frame rate or latency
is poor, or when you choose `--max-size`.

## What decides the frame rate

Emulators encode H.264 in software, so the frame rate depends on the
emulator's GPU mode and the encoded size. Start the emulator with `-gpu host`,
and lower `--max-size` for more frames. Software encoders are also capped at
30 fps by default; the numbers below were measured at up to 60 fps, so repeat
them with `--fps 60`.

One measurement on an API 36 emulator (1080x2424): a `-no-window` emulator in
its default GPU mode rendered about 13 fps; `-gpu host` gave about 38 fps at
`--max-size 1280` with about 100 ms from touch to picture, and the device
produced about 44 frames/s at 1024 and 56 at 720.

## Live bench, 1280 px

With frames shown in order and 12 Mbit/s, the live bench (a finger dragging the
Settings list every 16 ms, headed Chromium) measured on the API 36 emulator
started with `-gpu host -cores 8 -memory 4096` at `--max-size 1280` (570x1280
video; the default for software encoders and when the encoders cannot be read):
59.4 frames/s produced by the device, 58.9 decoded, 59 presented and 59 distinct
(median of 3 runs of 10 s), none dropped, about 99 ms median and 117 ms p95 from
touch to picture, 0.67 ms of Canvas and adb CPU per frame, host load average
about 3.4 on 10 cores.

## Size trade-off on the API 36 emulator

Software encoders default to 1280 px; `--max-size 2048` or `0` gives a larger
picture. Re-measure CPU and visual quality on the target host.

Every video encoder of the API 36 emulator is software (`c2.android.avc`, no
host-accelerated one in any `-gpu` mode). Measured with
`-gpu host -cores 8 -memory 4096`, 1080x2424, the live bench and the encoder's
own rate, as ranges over several runs on a quiet host, with SSIM of the decoded
picture against a native screenshot:

| `--max-size` | Video | Device fps (median) | Presented fps (median) | Host CPU busy | SSIM |
|---|---|---|---|---|---|
| 0 (native) | 1080x2424 | 55.8-58.5 | 55.5-58 | 39-53% | 0.9993 |
| 2048 | 912x2048 | 57.9-58.0 | 57.5-58 | 33-34% | 0.981 |
| 1920 | 854x1920 | 56-59 | 56-59 | 32-34% | 0.959 |
| 1600 | 712x1600 | 58.7-59.5 | 58.5-59 | 32-33% | 0.973 |
| 1280 (default for software encoders and when the encoders cannot be read) | 570x1280 | 57.6-58.8 | 57.5-58 | 28-30% | 0.977 |

- Touch-to-picture latency was 83-101 ms median at every size.
- Native is the first size to drop frames when the host is busy and costs
  40-50% more host CPU than 2048.
- 1920 scales unevenly on the device (lowest SSIM); 1600 leaves the most
  headroom.
- Phones encode in hardware and stream native size by default; that was not
  measured here.
