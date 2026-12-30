# How much swing clearance does a simulated walker need?

Locomotion group · Internal draft · December 18, 2026

## Abstract

We compared 18 walking policies on four simulated courses. Raising toe clearance from 35 to 85 mm increased stair completion from 67.8% to 80.0%. A further 30 mm yielded one additional finish in 90 starts and increased average power across courses by 22.6 W. We selected the 85 mm setting for a second study of effort penalties.

## Main comparison

![Completion by terrain](../reports/figures/terrain.png)

We trained three seeds per design and evaluated each on the same 120 course starts. The selection rule favored the highest overall completion below 190 W. Quiet met that budget on average. A deployment decision would require additional measurements of peak draw and thermal load.

## Limitations and edits

- Three training seeds leave substantial uncertainty. Show per-seed estimates alongside pooled fractions.
- The comparison between Quiet and Balance concerns transfer to undisturbed courses. Add the [recovery experiment](../notes/protocols/push-recovery.md) before discussing resistance to shoves.
- Attach synchronized simulator exports for the three clearance comparisons before submission.
