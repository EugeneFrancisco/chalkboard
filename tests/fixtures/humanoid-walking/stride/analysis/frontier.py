"""Find policies trading completion against energy per metre."""

from .groups import group
from .metrics import summarize


def dominates(left, right):
    ds = left["success_pct"] - right["success_pct"]
    de = right["joules_per_m"] - left["joules_per_m"]
    return ds >= 0 and de >= 0 and (ds > 0 or de > 0)


def shortlist(rows):
    table = [dict(policy=name, **summarize(batch))
             for name, batch in group(rows, "policy").items()]
    valid = [row for row in table if row["joules_per_m"] is not None]
    for row in sorted(valid, key=lambda r: -r["success_pct"]):
        if not any(dominates(other, row) for other in valid):
            yield row
