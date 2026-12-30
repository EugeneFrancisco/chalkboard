# p09_stairs · Run review

Isolate the effect of stair exposure.

[Training settings](../../configs/policies/p09_stairs.json) · [Recordings](../../videos/p09_stairs/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84027 | 11 | 11-18 21:14 | 11-19 02:16 | 156.13 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84028 | 23 | 11-18 21:42 | 11-19 02:25 | 162.15 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84029 | 47 | 11-18 22:12 | 11-19 03:10 | 158.22 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84029-u2000

Seed 47 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-11-19 09:41:42 | [MP4](../../videos/p09_stairs/20261119T094142Z_s84029_seed47_u2000_isaac.mp4) |
| mujoco | 2026-11-19 09:51:37 | [MP4](../../videos/p09_stairs/20261119T095137Z_s84029_seed47_u2000_mujoco.mp4) |
| hardware | 2026-11-19 10:16:21 | [MP4](../../videos/p09_stairs/20261119T101621Z_s84029_seed47_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 82.5% completed the course at a mean draw of 190.0 W. The weakest condition was steps (76.7% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 93.3% | 78.9% | 81.1% | 76.7% |
