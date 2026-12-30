# p05_broad · Run review

Widen randomization and measure the power cost.

[Training settings](../../configs/policies/p05_broad.json) · [Recordings](../../videos/p05_broad/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84015 | 11 | 10-27 18:15 | 10-27 23:07 | 159.62 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84016 | 23 | 10-27 18:42 | 10-28 00:08 | 163.12 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84017 | 47 | 10-27 18:59 | 10-28 00:36 | 150.96 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84015-u2000

Seed 11 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-10-28 09:44:38 | [MP4](../../videos/p05_broad/20261028T094438Z_s84015_seed11_u2000_isaac.mp4) |
| mujoco | 2026-10-28 10:10:11 | [MP4](../../videos/p05_broad/20261028T101011Z_s84015_seed11_u2000_mujoco.mp4) |
| hardware | 2026-10-28 10:36:40 | [MP4](../../videos/p05_broad/20261028T103640Z_s84015_seed11_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 78.3% completed the course at a mean draw of 184.2 W. The weakest condition was steps (64.4% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 94.4% | 74.4% | 80.0% | 64.4% |
