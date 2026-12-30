"""Route failures into the qualitative review queue."""

from collections import Counter
from .groups import group


def breakdown(rows):
    for (policy, terrain), batch in group(rows, "policy", "terrain").items():
        counts = Counter(row.failure for row in batch if not row.completed)
        for reason, n in counts.most_common():
            examples = [row for row in batch if row.failure == reason]
            example = max(examples, key=lambda row: row.slip_cm)
            yield dict(policy=policy, terrain=terrain, reason=reason, count=n,
                       attempt_pct=100 * n / len(batch), example_seed=example.seed,
                       example_trial=example.trial)
