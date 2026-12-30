# p04_mild · Run review

Introduce a small spread of plant parameters.

[Training settings](../../configs/policies/p04_mild.json) · [Recordings](../../videos/p04_mild/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84012 | 11 | 10-21 21:35 | 10-22 03:05 | 139.28 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84013 | 23 | 10-21 21:53 | 10-22 02:26 | 137.47 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84014 | 47 | 10-21 22:33 | 10-22 04:11 | 150.15 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84012-u2000

Seed 11 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-10-22 09:33:09 | [MP4](../../videos/p04_mild/20261022T093309Z_s84012_seed11_u2000_isaac.mp4) |
| mujoco | 2026-10-22 09:43:05 | [MP4](../../videos/p04_mild/20261022T094305Z_s84012_seed11_u2000_mujoco.mp4) |
| hardware | 2026-10-22 10:09:11 | [MP4](../../videos/p04_mild/20261022T100911Z_s84012_seed11_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 73.6% completed the course at a mean draw of 168.4 W. The weakest condition was steps (62.2% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 93.3% | 64.4% | 74.4% | 62.2% |
