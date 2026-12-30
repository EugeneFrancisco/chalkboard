# p01_flat · Run review

Establish the reference gait on a rigid floor.

[Training settings](../../configs/policies/p01_flat.json) · [Recordings](../../videos/p01_flat/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84003 | 11 | 10-06 15:52 | 10-06 20:30 | 130.12 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84004 | 23 | 10-06 16:10 | 10-06 19:45 | 128.24 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84005 | 47 | 10-06 16:32 | 10-06 20:55 | 128.5 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84005-u2000

Seed 47 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-10-07 09:08:00 | [MP4](../../videos/p01_flat/20261007T090800Z_s84005_seed47_u2000_isaac.mp4) |
| mujoco | 2026-10-07 09:32:36 | [MP4](../../videos/p01_flat/20261007T093236Z_s84005_seed47_u2000_mujoco.mp4) |
| hardware | 2026-10-07 09:55:01 | [MP4](../../videos/p01_flat/20261007T095501Z_s84005_seed47_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 61.9% completed the course at a mean draw of 163.7 W. The weakest condition was steps (44.4% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 90.0% | 56.7% | 56.7% | 44.4% |
