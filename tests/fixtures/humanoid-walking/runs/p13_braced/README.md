# p13_braced · Run review

Combine push recovery with the high swing gait.

[Training settings](../../configs/policies/p13_braced.json) · [Recordings](../../videos/p13_braced/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84039 | 11 | 12-04 21:54 | 12-05 02:33 | 182.13 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84040 | 23 | 12-04 22:22 | 12-05 03:10 | 192.61 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84041 | 47 | 12-04 22:38 | 12-05 03:58 | 182.78 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84041-u2000

Seed 47 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-12-05 09:50:39 | [MP4](../../videos/p13_braced/20261205T095039Z_s84041_seed47_u2000_isaac.mp4) |
| mujoco | 2026-12-05 10:15:57 | [MP4](../../videos/p13_braced/20261205T101557Z_s84041_seed47_u2000_mujoco.mp4) |
| hardware | 2026-12-05 10:24:49 | [MP4](../../videos/p13_braced/20261205T102449Z_s84041_seed47_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 91.4% completed the course at a mean draw of 223.6 W. The weakest condition was gravel (86.7% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 97.8% | 86.7% | 92.2% | 88.9% |
