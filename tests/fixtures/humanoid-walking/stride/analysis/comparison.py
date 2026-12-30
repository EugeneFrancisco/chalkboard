"""Measure recoveries and regressions against a fixed reference."""

from .groups import group


def compare(rows, baseline):
    policies = group(rows, "policy")
    ref = {row.case: row.completed for row in policies.pop(baseline)}
    for name, batch in policies.items():
        for terrain, trials in group(batch, "terrain").items():
            saved = sum(r.completed and not ref[r.case] for r in trials)
            lost = sum(not r.completed and ref[r.case] for r in trials)
            yield dict(policy=name, baseline=baseline, terrain=terrain,
                       saved=saved, lost=lost, change_pp=100 * (saved - lost) / len(trials))
