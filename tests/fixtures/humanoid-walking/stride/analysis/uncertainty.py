"""Estimate sensitivity to training seed by resampling full seed blocks."""

from random import Random
from statistics import fmean
from .groups import group
from .metrics import completion


def seed_spread(rows, draws=2000):
    for policy, batch in group(rows, "policy").items():
        rates = [100 * completion(block) for block in group(batch, "seed").values()]
        # Reuse the same seed draws across policies for comparable summaries.
        rng = Random(19)
        means = sorted(fmean(rng.choices(rates, k=len(rates))) for _ in range(draws))
        yield dict(policy=policy, seeds=len(rates), seed_mean_pct=fmean(rates),
                   p05=means[int(draws * .05)], p95=means[int(draws * .95)])
