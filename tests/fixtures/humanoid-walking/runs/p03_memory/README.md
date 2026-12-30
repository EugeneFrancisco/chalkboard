# p03_memory · Run review

Stack four frames to expose stance transitions.

[Training settings](../../configs/policies/p03_memory.json) · [Recordings](../../videos/p03_memory/) · [All policies](../../evaluation/summary.csv)

## Training · 2026

| Run | Seed | Start (UTC) | Finish (UTC) | Last return | Files |
| --- | ---: | --- | --- | ---: | --- |
| s84009 | 11 | 10-15 18:55 | 10-15 23:50 | 128.98 | [Curve](seed_11/metrics.csv) · [Log](seed_11/job.log) |
| s84010 | 23 | 10-15 19:09 | 10-16 00:15 | 136.13 | [Curve](seed_23/metrics.csv) · [Log](seed_23/job.log) |
| s84011 | 47 | 10-15 19:29 | 10-15 23:26 | 127.02 | [Curve](seed_47/metrics.csv) · [Log](seed_47/job.log) |

## Recordings · s84009-u2000

Seed 11 had the median final return. The other two runs have metrics only. See the [recording protocol](../../videos/README.md).

| View | Recorded (UTC) | Clip |
| --- | --- | --- |
| isaac | 2026-10-16 09:25:37 | [MP4](../../videos/p03_memory/20261016T092537Z_s84009_seed11_u2000_isaac.mp4) |
| mujoco | 2026-10-16 09:46:12 | [MP4](../../videos/p03_memory/20261016T094612Z_s84009_seed11_u2000_mujoco.mp4) |
| hardware | 2026-10-16 10:09:56 | [MP4](../../videos/p03_memory/20261016T100956Z_s84009_seed11_u2000_hardware.mp4) |

## Evaluation

Across 360 evaluation trials, 67.2% completed the course at a mean draw of 166.4 W. The weakest condition was steps (54.4% completion).

| Flat | Gravel | Ramp | Steps |
| ---: | ---: | ---: | ---: |
| 85.6% | 64.4% | 64.4% | 54.4% |
