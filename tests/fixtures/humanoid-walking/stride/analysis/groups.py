"""Deterministic splits for lab tables."""

from collections import defaultdict
from operator import attrgetter


def group(rows, *fields):
    key = attrgetter(*fields)
    buckets = defaultdict(list)
    for row in rows:
        buckets[key(row)].append(row)
    return dict(sorted(buckets.items()))


def common_cases(policies):
    indices = [{row.case for row in rows} for rows in policies.values()]
    return set.intersection(*indices) if indices else set()
