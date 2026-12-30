# p06_shove · Run review

Apply lateral impulses during training.

[Training settings](../../configs/policies/p06_shove.json) · [Recordings](../../videos/p06_shove/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84018 | 11 | 11-04 22:13 | 11-05 02:20 | 171.89 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84019 | 23 | 11-04 22:26 | 11-05 04:04 | 162.58 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84020 | 47 | 11-04 22:43 | 11-05 03:37 | 161.89 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84019-u2000

Seed 23 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-11-05 09:34:29 | [MP4](../../videos/p06_shove/20261105T093429Z_s84019_seed23_u2000_isaac.mp4) |
| mujoco | 2026-11-05 09:41:47 | [MP4](../../videos/p06_shove/20261105T094147Z_s84019_seed23_u2000_mujoco.mp4) |
| hardware | 2026-11-05 09:50:27 | [MP4](../../videos/p06_shove/20261105T095027Z_s84019_seed23_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 81.7% completed the course at a mean draw of 197.7 W. The weakest condition was steps (65.6% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 100% | 80.0% | 81.1% | 65.6% |
