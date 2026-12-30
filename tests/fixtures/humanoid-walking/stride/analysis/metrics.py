"""Keep tracking and efficiency estimates conditional on success."""

from statistics import fmean


def completion(rows):
    return fmean(row.completed for row in rows)


def summarize(rows, target=1.0):
    good = [row for row in rows if row.completed]
    distance_rate = sum(row.speed_mps for row in good)
    return {
        "attempts": len(rows),
        "success_pct": 100 * completion(rows),
        "tracking_mae_mps": fmean(abs(row.speed_mps - target) for row in good) if good else None,
        "power_w": fmean(row.power_w for row in good) if good else None,
        "joules_per_m": sum(row.power_w for row in good) / distance_rate if distance_rate > 0 else None,
        "slip_cm": fmean(row.slip_cm for row in good) if good else None,
    }
