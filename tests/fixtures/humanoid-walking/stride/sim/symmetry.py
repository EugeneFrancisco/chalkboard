"""Reflect left and right for the straight-walking regularizer."""
import numpy as np

SIGNS = np.tile([-1, -1, 1, 1, 1, -1], 2)


def mirror_action(action):
    return np.roll(action, 6, axis=-1) * SIGNS


def mirror_obs(obs):
    out = obs.copy()
    for start in (0, 12, 29):
        block = slice(start, start + 12)
        out[..., block] = mirror_action(obs[..., block])
    out[..., [24, 26]] *= -1  # roll and roll rate
    out[..., 41:43] = obs[..., [42, 41]]
    out[..., 43:45] *= -1  # half a gait cycle
    return out
