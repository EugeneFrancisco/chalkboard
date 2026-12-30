# p16_blind · Run review

Ablate history from the balanced controller.

[Training settings](../../configs/policies/p16_blind.json) · [Recordings](../../videos/p16_blind/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84048 | 11 | 12-11 15:17 | 12-11 19:22 | 151.56 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84049 | 23 | 12-11 15:41 | 12-11 20:03 | 159.86 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84050 | 47 | 12-11 16:15 | 12-11 21:30 | 158.87 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84050-u2000

Seed 47 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-12-12 09:15:56 | [MP4](../../videos/p16_blind/20261212T091556Z_s84050_seed47_u2000_isaac.mp4) |
| mujoco | 2026-12-12 09:39:16 | [MP4](../../videos/p16_blind/20261212T093916Z_s84050_seed47_u2000_mujoco.mp4) |
| hardware | 2026-12-12 09:52:31 | [MP4](../../videos/p16_blind/20261212T095231Z_s84050_seed47_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 79.2% completed the course at a mean draw of 180.9 W. The weakest condition was steps (70.0% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 94.4% | 78.9% | 73.3% | 70.0% |
