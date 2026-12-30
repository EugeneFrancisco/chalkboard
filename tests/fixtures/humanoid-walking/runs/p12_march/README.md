# p12_march · Run review

Check for diminishing returns above 85 mm.

[Training settings](../../configs/policies/p12_march.json) · [Recordings](../../videos/p12_march/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84036 | 11 | 11-30 21:48 | 12-01 02:53 | 173.38 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84037 | 23 | 11-30 22:01 | 12-01 02:41 | 164.34 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84038 | 47 | 11-30 22:26 | 12-01 02:54 | 161.21 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84037-u2000

Seed 23 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-12-01 09:19:43 | [MP4](../../videos/p12_march/20261201T091943Z_s84037_seed23_u2000_isaac.mp4) |
| mujoco | 2026-12-01 09:35:10 | [MP4](../../videos/p12_march/20261201T093510Z_s84037_seed23_u2000_mujoco.mp4) |
| hardware | 2026-12-01 09:43:04 | [MP4](../../videos/p12_march/20261201T094304Z_s84037_seed23_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 85.8% completed the course at a mean draw of 228.7 W. The weakest condition was gravel (81.1% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 100% | 81.1% | 81.1% | 81.1% |
