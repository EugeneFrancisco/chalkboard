# p07_slope · Run review

Measure transfer from steady uphill walking.

[Training settings](../../configs/policies/p07_slope.json) · [Recordings](../../videos/p07_slope/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84021 | 11 | 11-13 07:34 | 11-13 11:56 | 161.63 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84022 | 23 | 11-13 07:52 | 11-13 12:57 | 154.24 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84023 | 47 | 11-13 07:58 | 11-13 12:25 | 166.58 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84021-u2000

Seed 11 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-11-13 13:57:39 | [MP4](../../videos/p07_slope/20261113T135739Z_s84021_seed11_u2000_isaac.mp4) |
| mujoco | 2026-11-13 14:18:24 | [MP4](../../videos/p07_slope/20261113T141824Z_s84021_seed11_u2000_mujoco.mp4) |
| hardware | 2026-11-13 14:44:12 | [MP4](../../videos/p07_slope/20261113T144412Z_s84021_seed11_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 80.3% completed the course at a mean draw of 183.5 W. The weakest condition was steps (65.6% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 93.3% | 72.2% | 90.0% | 65.6% |
