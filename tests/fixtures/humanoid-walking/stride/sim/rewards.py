"""Signed contributions to the instantaneous objective."""
import numpy as np


def score(s, action, target, heights, clearance, watts, weight, fell):
    swing = abs(np.sin(2 * np.pi * s.phase))
    error = np.max(heights) - clearance * swing
    return {
        "tracking": float(np.exp(-4 * (target - s.speed) ** 2)),
        "balance": float(.4 * np.exp(-10 * np.dot(s.tilt, s.tilt))),
        "swing": float(.25 * np.exp(-400 * error ** 2)),
        "smoothness": -float(.06 * np.mean((action - s.last_action) ** 2)),
        "effort": -float(weight * watts / 100.),
        "fall": -5. if fell else 0.,
    }
