import numpy as np

from .robot import DT


def support(state, feet, lane):
    """Translate the pelvis vertically until the lowest sole touches."""
    ground = lane.height(state.x + feet[:, 0])
    relative = feet[:, 2] + feet[:, 1] * state.tilt[0] - ground
    heights = relative - relative.min()
    state.contact = heights <= .014
    return heights


def stance_speed(mask, previous, feet):
    return np.mean(previous[mask, 0] - feet[mask, 0]) / DT
