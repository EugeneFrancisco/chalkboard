# p14_economy · Run review

Probe the low power limit under strong regularization.

[Training settings](../../configs/policies/p14_economy.json) · [Recordings](../../videos/p14_economy/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84042 | 11 | 12-07 18:06 | 12-07 23:36 | 168.17 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84043 | 23 | 12-07 18:27 | 12-07 23:40 | 160.44 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84044 | 47 | 12-07 18:58 | 12-08 00:13 | 158.63 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84043-u2000

Seed 23 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-12-08 09:20:01 | [MP4](../../videos/p14_economy/20261208T092001Z_s84043_seed23_u2000_isaac.mp4) |
| mujoco | 2026-12-08 09:28:28 | [MP4](../../videos/p14_economy/20261208T092828Z_s84043_seed23_u2000_mujoco.mp4) |
| hardware | 2026-12-08 09:51:15 | [MP4](../../videos/p14_economy/20261208T095115Z_s84043_seed23_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 78.9% completed the course at a mean draw of 159.4 W. The weakest condition was gravel (72.2% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 91.1% | 72.2% | 74.4% | 77.8% |
