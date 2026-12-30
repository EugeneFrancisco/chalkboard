# p17_fixed · Run review

Remove randomization to quantify transfer loss.

[Training settings](../../configs/policies/p17_fixed.json) · [Recordings](../../videos/p17_fixed/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84051 | 11 | 12-14 15:43 | 12-14 20:48 | 161.83 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84052 | 23 | 12-14 15:56 | 12-14 20:32 | 157.76 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84053 | 47 | 12-14 16:29 | 12-14 21:48 | 156.21 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84052-u2000

Seed 23 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-12-15 09:08:39 | [MP4](../../videos/p17_fixed/20261215T090839Z_s84052_seed23_u2000_isaac.mp4) |
| mujoco | 2026-12-15 09:36:24 | [MP4](../../videos/p17_fixed/20261215T093624Z_s84052_seed23_u2000_mujoco.mp4) |
| hardware | 2026-12-15 10:01:23 | [MP4](../../videos/p17_fixed/20261215T100123Z_s84052_seed23_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 78.9% completed the course at a mean draw of 176.7 W. The weakest condition was steps (65.6% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 95.6% | 73.3% | 81.1% | 65.6% |
