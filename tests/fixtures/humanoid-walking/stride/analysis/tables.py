"""Export review tables without touching raw run folders."""

import csv
from .groups import group
from .metrics import summarize


def terrain_table(rows):
    for (policy, terrain), batch in group(rows, "policy", "terrain").items():
        yield dict(policy=policy, terrain=terrain, **summarize(batch))


def write_table(path, records):
    records = list(records)
    with path.open("w", newline="") as stream:
        if records:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            for row in records:
                writer.writerow({k: round(v, 4) if isinstance(v, float) else v
                                 for k, v in row.items()})
