# p10_low · Run review

Lower toe height to estimate the trip penalty.

[Training settings](../../configs/policies/p10_low.json) · [Recordings](../../videos/p10_low/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84030 | 11 | 11-20 21:49 | 11-21 02:21 | 145.12 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84031 | 23 | 11-20 22:16 | 11-21 03:31 | 126.79 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84032 | 47 | 11-20 22:33 | 11-21 04:08 | 136.6 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84032-u2000

Seed 47 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-11-21 09:17:34 | [MP4](../../videos/p10_low/20261121T091734Z_s84032_seed47_u2000_isaac.mp4) |
| mujoco | 2026-11-21 09:36:33 | [MP4](../../videos/p10_low/20261121T093633Z_s84032_seed47_u2000_mujoco.mp4) |
| hardware | 2026-11-21 09:49:19 | [MP4](../../videos/p10_low/20261121T094919Z_s84032_seed47_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 74.7% completed the course at a mean draw of 177.7 W. The weakest condition was steps (67.8% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 82.2% | 70.0% | 78.9% | 67.8% |
