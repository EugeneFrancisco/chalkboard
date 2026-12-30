# Replay library

We keep three views for the median-return seed of each policy at update 2,000. The [manifest](index.csv) links each file to its training curve. The [calendar](../runs/README.md) links to each policy review, including the seeds without recordings.

For example, `20261216T090358Z_s84054_seed11_u2000_isaac.mp4` is the Isaac view for Quiet, run s84054, seed 11, checkpoint 2,000. The UTC prefix matches recorded_at in the manifest.

## Media sources

The review sets reuse the same three Unitree G1 reference clips. Timestamps identify the lab review sessions. Original capture dates are unknown. Use the [evaluation ledger](../evaluation/episodes.csv) for policy outcomes. The reference clips cannot establish performance or hardware transfer.

| View | Original from [Unitree RL Gym](https://github.com/unitreerobotics/unitree_rl_gym) |
| --- | --- |
| isaac | [Isaac Gym training environment](https://oss-global-cdn.unitree.com/static/5bbc5ab1d551407080ca9d58d7bec1c8.mp4) |
| mujoco | [MuJoCo transfer](https://oss-global-cdn.unitree.com/static/5aa48535ffd641e2932c0ba45c8e7854.mp4) |
| hardware | [Physical G1](https://oss-global-cdn.unitree.com/static/0818dcf7a6874b92997354d628adcacd.mp4) |

Credit to Unitree Robotics. See the upstream [BSD 3-Clause notice](LICENSE.unitree). Copies are downscaled to 854 × 480, encoded in H.264 and muted.
