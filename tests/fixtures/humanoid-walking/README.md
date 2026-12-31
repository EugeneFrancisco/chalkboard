# Stride | Humanoid walking under a power budget

Can a controller trained to walk at 1 m/s keep its footing on loose ground and stairs while averaging less than 190 W? Our locomotion group trains policies in simulation and uses a second round of disturbance tests to decide which ones merit a longer study.

## Fall 2026 campaign

The [training calendar](runs/README.md) covers 54 jobs from October 6 through December 15. Each policy has three training seeds. We evaluate all three and keep a [recording set](videos/README.md) for the seed with the median final return. The [run register](runs/index.csv) lists the checkpoint and recording count for every job.

## December review

Read the [three-page brief](reports/selection-review.pdf) or open the [comparison workbook](reports/review.xlsx). Quiet finished 328 of 360 trials at 173.7 W. Braced finished 329 at 223.6 W. Quiet gets the next simulation slot. Keep Braced as a recovery reference until we know how they handle timed pushes.

The [Quiet TensorBoard events](tensorboard/quiet/events.out.tfevents.1797349924.quiet) and [Braced W&B history](wandb/offline-run-20261204_223822-s84041/run-s84041.wandb) cover the recorded seeds. Compare `train/power_w` and `train/fall_rate` across the two runs. Their reward weights differ.

![Power versus completion for all 18 policies](reports/figures/power.png)

## Quiet ablation

1. Look up the intervention in the [catalog](configs/catalog.csv). Compare [Quiet](configs/policies/p18_quiet.json) with its parent [Balance](configs/policies/p15_balance.json). Quiet drops the 80 N training push while keeping the same effort penalty.
2. Inspect the [three training seeds](runs/p18_quiet/README.md). Match the run to a row in the [job index](runs/index.csv).
3. Check [terrain scores](evaluation/summary.csv) against the [failure breakdown](evaluation/failures/steps.csv). Use the [protocol](evaluation/README.md) to recover individual attempts.
4. The [December 16 recordings](videos/p18_quiet/) belong to the review of run s84054, seed 11. Read the [decision log](notes/README.md) before extending the [paper draft](paper/draft.md).

## Working tree

- [stride](stride/README.md) contains the simulator, PPO implementation, job runner and analysis tools.
- [configs](configs/README.md) freezes the training designs. [runs](runs/README.md) holds their archived learning curves and logs.
- [evaluation](evaluation/) holds the scored attempts. [reports](reports/README.md) contains the material circulated at group meeting.
- [videos](videos/README.md) lists the review clips by policy, seed and checkpoint.

## Development

Use Python 3.10 or later. Install dependencies with `python -m pip install -r requirements.txt` for local training. The [offline analysis](stride/analysis/README.md) uses the standard library. Keep new outputs under `scratch/` so the December tables remain reproducible.
