# Training calendar · 2026

All times are UTC. The first two dates span the three jobs for each policy. Open a policy for per-seed times and links to the recordings. The [run register](index.csv) has exact start and finish times, duration in seconds, GPU node and scheduler job ID.

| Policy | First start | Last finish | Recorded run | Seed | Recording date |
| --- | --- | --- | --- | ---: | --- |
| [p01_flat](p01_flat/README.md) | Oct 06 | Oct 06 | s84005 | 47 | 2026-10-07 |
| [p02_wide](p02_wide/README.md) | Oct 09 | Oct 09 | s84006 | 11 | 2026-10-10 |
| [p03_memory](p03_memory/README.md) | Oct 15 | Oct 16 | s84009 | 11 | 2026-10-16 |
| [p04_mild](p04_mild/README.md) | Oct 21 | Oct 22 | s84012 | 11 | 2026-10-22 |
| [p05_broad](p05_broad/README.md) | Oct 27 | Oct 28 | s84015 | 11 | 2026-10-28 |
| [p06_shove](p06_shove/README.md) | Nov 04 | Nov 05 | s84019 | 23 | 2026-11-05 |
| [p07_slope](p07_slope/README.md) | Nov 13 | Nov 13 | s84021 | 11 | 2026-11-13 |
| [p08_loose](p08_loose/README.md) | Nov 16 | Nov 17 | s84025 | 23 | 2026-11-17 |
| [p09_stairs](p09_stairs/README.md) | Nov 18 | Nov 19 | s84029 | 47 | 2026-11-19 |
| [p10_low](p10_low/README.md) | Nov 20 | Nov 21 | s84032 | 47 | 2026-11-21 |
| [p11_lift](p11_lift/README.md) | Nov 23 | Nov 24 | s84033 | 11 | 2026-11-24 |
| [p12_march](p12_march/README.md) | Nov 30 | Dec 01 | s84037 | 23 | 2026-12-01 |
| [p13_braced](p13_braced/README.md) | Dec 04 | Dec 05 | s84041 | 47 | 2026-12-05 |
| [p14_economy](p14_economy/README.md) | Dec 07 | Dec 08 | s84043 | 23 | 2026-12-08 |
| [p15_balance](p15_balance/README.md) | Dec 09 | Dec 09 | s84046 | 23 | 2026-12-10 |
| [p16_blind](p16_blind/README.md) | Dec 11 | Dec 11 | s84050 | 47 | 2026-12-12 |
| [p17_fixed](p17_fixed/README.md) | Dec 14 | Dec 14 | s84052 | 23 | 2026-12-15 |
| [p18_quiet](p18_quiet/README.md) | Dec 15 | Dec 15 | s84054 | 11 | 2026-12-16 |

The scheduler allocates one GPU per job. Each run logs metrics every ten updates, writes a progress line every hundred and saves weights every 500. The checkpoint name combines the run ID and update number. We keep the weights in separate storage.

Use recording_count to distinguish the selected seed from the two runs with no video. Join the [video manifest](../videos/index.csv) by run_id and the [evaluation sessions](../evaluation/sessions.csv) by evaluation_id. Compare policies on course outcomes because the reward weights change across runs.
