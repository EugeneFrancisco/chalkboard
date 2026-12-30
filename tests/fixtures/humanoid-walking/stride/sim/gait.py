"""Nominal gait clock and sagittal joint targets for residual control."""
import numpy as np

from .robot import HOME, SHANK


def cadence(target):
    return np.clip(.64 + .4 * abs(target), .64, 1.6)


def reference(phase, target, clearance):
    angle = 2 * np.pi * phase
    swing = np.array([np.sin(angle), -np.sin(angle)])
    stride = .24 * target / cadence(target) * np.cos(angle)
    lift = np.clip(swing, 0., 1.) * clearance
    flexion = 2 * np.arccos(np.clip(1 - lift / (2 * SHANK), 0., 1.))
    q = HOME.copy().reshape(2, 6)
    q[:, 2] += [stride, -stride] - .5 * flexion
    q[:, 3] += flexion
    q[:, 4] = -q[:, 2] - q[:, 3]
    q[:, 1] = .045 * np.sin(angle)
    q[:, 5] = -q[:, 1]
    return q.ravel()
