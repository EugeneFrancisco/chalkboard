# p02_wide · Run review

Double network width to isolate model capacity.

[Training settings](../../configs/policies/p02_wide.json) · [Recordings](../../videos/p02_wide/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84006 | 11 | 10-09 18:01 | 10-09 23:15 | 133.01 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84007 | 23 | 10-09 18:29 | 10-09 23:58 | 135.36 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84008 | 47 | 10-09 18:39 | 10-09 23:38 | 125.93 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84006-u2000

Seed 11 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-10-10 09:13:15 | [MP4](../../videos/p02_wide/20261010T091315Z_s84006_seed11_u2000_isaac.mp4) |
| mujoco | 2026-10-10 09:30:37 | [MP4](../../videos/p02_wide/20261010T093037Z_s84006_seed11_u2000_mujoco.mp4) |
| hardware | 2026-10-10 09:57:54 | [MP4](../../videos/p02_wide/20261010T095754Z_s84006_seed11_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 64.7% completed the course at a mean draw of 170.7 W. The weakest condition was steps (52.2% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 83.3% | 55.6% | 67.8% | 52.2% |
