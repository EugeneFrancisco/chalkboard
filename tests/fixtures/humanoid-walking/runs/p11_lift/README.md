# p11_lift · Run review

Test high swing clearance on the approach to a riser.

[Training settings](../../configs/policies/p11_lift.json) · [Recordings](../../videos/p11_lift/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84033 | 11 | 11-23 21:07 | 11-24 02:19 | 169.36 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84034 | 23 | 11-23 21:26 | 11-24 02:47 | 164.92 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84035 | 47 | 11-23 21:33 | 11-24 01:46 | 170.6 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84033-u2000

Seed 11 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-11-24 09:09:11 | [MP4](../../videos/p11_lift/20261124T090911Z_s84033_seed11_u2000_isaac.mp4) |
| mujoco | 2026-11-24 09:28:33 | [MP4](../../videos/p11_lift/20261124T092833Z_s84033_seed11_u2000_mujoco.mp4) |
| hardware | 2026-11-24 09:47:04 | [MP4](../../videos/p11_lift/20261124T094704Z_s84033_seed11_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 85.0% completed the course at a mean draw of 206.1 W. The weakest condition was gravel (78.9% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 97.8% | 78.9% | 83.3% | 80.0% |
