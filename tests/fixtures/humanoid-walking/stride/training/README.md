# Training desk

Run from the project root with NumPy and PyTorch installed. To train Quiet locally, run the following command.

```sh
python -m stride.training.train --config configs/policies/p18_quiet.json --seed 11
```

For a sequential sweep, pass several JSON paths to `python -m stride.training.sweep` followed by `--seeds` and the seed numbers. Each launch needs a fresh output directory. Use `--output` on the single-run command to repeat a seed under another parent.

## Reading a run

Under `scratch/<policy>/seed_11/`, check settings.json before comparing curves. Increasing the number of workers increases transitions per update. Each worker contributes 128 simulator steps per update. Workers advance sequentially in this CPU implementation.

- Speed and power average all transitions in the update.
- Return and fall rate use the last 100 completed episodes. Empty cells indicate no completed episodes yet.
- The latest.pt snapshot carries weights and observation statistics for playback. It omits optimizer and environment state. Export with `python -m stride.training.export PATH_TO_LATEST_PT`.

See the [learner](../learning/README.md) for the PPO update and the [training calendar](../../runs/README.md) for historical cluster jobs.
