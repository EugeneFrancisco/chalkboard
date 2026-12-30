# p08_loose · Run review

Train on irregular footing to reduce sliding.

[Training settings](../../configs/policies/p08_loose.json) · [Recordings](../../videos/p08_loose/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84024 | 11 | 11-16 21:06 | 11-17 02:19 | 169.07 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84025 | 23 | 11-16 21:26 | 11-17 02:13 | 165.86 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84026 | 47 | 11-16 21:52 | 11-17 03:06 | 154.51 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84025-u2000

Seed 23 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-11-17 09:42:04 | [MP4](../../videos/p08_loose/20261117T094204Z_s84025_seed23_u2000_isaac.mp4) |
| mujoco | 2026-11-17 09:50:11 | [MP4](../../videos/p08_loose/20261117T095011Z_s84025_seed23_u2000_mujoco.mp4) |
| hardware | 2026-11-17 10:12:02 | [MP4](../../videos/p08_loose/20261117T101202Z_s84025_seed23_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 81.7% completed the course at a mean draw of 186.5 W. The weakest condition was steps (62.2% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 95.6% | 77.8% | 91.1% | 62.2% |
