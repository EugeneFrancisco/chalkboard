"""Reject incomplete comparisons before computing ranks."""

from math import isfinite
from .groups import common_cases, group


def check(rows):
    if not rows:
        raise ValueError("Empty evaluation")
    policies = group(rows, "policy")
    shared = common_cases(policies)
    for name, batch in policies.items():
        cases = {row.case for row in batch}
        if len(cases) != len(batch):
            raise ValueError(f"{name} has duplicate trials")
        if cases != shared:
            raise ValueError(f"Unmatched trials in {name}: {sorted(cases - shared)[:3]}")
    for row in rows:
        if row.completed != (row.failure == "none"):
            raise ValueError(f"Outcome mismatch in {row}")
        if not all(map(isfinite, (row.speed_mps, row.power_w, row.slip_cm))):
            raise ValueError(f"Non-finite telemetry in {row}")
