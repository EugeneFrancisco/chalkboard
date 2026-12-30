# Offline review

From the project root, build a fresh packet with Python 3.10+ and the standard library.

```sh
python -m stride.analysis --out scratch/review
```

Pass `--baseline` with a policy ID from [the episode ledger](../../evaluation/episodes.csv) to include a paired comparison. Use a separate output folder for each review. The command rewrites tables in place.

## Reading the packet

1. Check **training_tail.csv** for runs that stopped early. Each row averages the last ten logged points for a single seed.
2. Open **terrain.csv** beside **failure_queue.csv**. Completion counts every attempt. Speed error, slip and power describe completed walks only. The energy estimate assumes equal durations and divides total mean power by total mean speed. A blank estimate means there were no usable walks.
3. Use **frontier.csv** to find policies for which no competitor improves completion or energy without sacrificing the other. Check terrain coverage before selecting one.
4. Compare **seed_spread.csv** with **paired.csv**. The former resamples entire training seeds. Three seeds give a rough sensitivity check. The latter counts wins and losses on matching seed, terrain and trial IDs, with the net change in percentage points.

Each failure example points to the largest slip in its group. Search the ledger by policy, terrain, seed and trial to inspect it. Use evaluation_id to locate the [session](../../evaluation/sessions.csv) and recover its checkpoint.
