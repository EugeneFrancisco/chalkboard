"""Compare late training performance across runs of different lengths."""

import csv
from statistics import fmean


def tail_stats(root, window=10):
    for path in sorted(root.glob("*/seed_*/metrics.csv")):
        with path.open(newline="") as stream:
            rows = sorted(csv.DictReader(stream), key=lambda r: int(r["update"]))
        if not rows:
            continue
        tail = rows[-window:]
        fields = ("return_mean", "speed_mps", "fall_rate", "power_w")
        means = {field: fmean(float(r[field]) for r in tail) for field in fields}
        yield dict(policy=path.parents[1].name, seed=int(path.parent.name[5:]),
                   last_update=int(tail[-1]["update"]), points=len(tail), **means)
