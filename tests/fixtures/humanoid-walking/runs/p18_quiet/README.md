# p18_quiet · Run review

Remove impulses while holding energy cost fixed.

[Training settings](../../configs/policies/p18_quiet.json) · [Recordings](../../videos/p18_quiet/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84054 | 11 | 12-15 15:52 | 12-15 20:18 | 172.88 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84055 | 23 | 12-15 16:06 | 12-15 21:34 | 173.99 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84056 | 47 | 12-15 16:34 | 12-15 21:56 | 170.85 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84054-u2000

Seed 11 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-12-16 09:03:58 | [MP4](../../videos/p18_quiet/20261216T090358Z_s84054_seed11_u2000_isaac.mp4) |
| mujoco | 2026-12-16 09:23:22 | [MP4](../../videos/p18_quiet/20261216T092322Z_s84054_seed11_u2000_mujoco.mp4) |
| hardware | 2026-12-16 09:44:21 | [MP4](../../videos/p18_quiet/20261216T094421Z_s84054_seed11_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 91.1% completed the course at a mean draw of 173.7 W. The weakest condition was steps (84.4% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 100% | 86.7% | 93.3% | 84.4% |
