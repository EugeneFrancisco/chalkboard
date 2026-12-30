# p15_balance · Run review

Split the difference between recovery and motor effort.

[Training settings](../../configs/policies/p15_balance.json) · [Recordings](../../videos/p15_balance/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84045 | 11 | 12-09 18:34 | 12-09 23:33 | 178.82 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84046 | 23 | 12-09 18:54 | 12-09 23:46 | 177.77 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84047 | 47 | 12-09 19:08 | 12-09 23:26 | 170.62 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84046-u2000

Seed 23 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-12-10 09:37:23 | [MP4](../../videos/p15_balance/20261210T093723Z_s84046_seed23_u2000_isaac.mp4) |
| mujoco | 2026-12-10 09:55:24 | [MP4](../../videos/p15_balance/20261210T095524Z_s84046_seed23_u2000_mujoco.mp4) |
| hardware | 2026-12-10 10:02:50 | [MP4](../../videos/p15_balance/20261210T100250Z_s84046_seed23_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 88.6% completed the course at a mean draw of 181.9 W. The weakest condition was steps (81.1% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 98.9% | 84.4% | 90.0% | 81.1% |
