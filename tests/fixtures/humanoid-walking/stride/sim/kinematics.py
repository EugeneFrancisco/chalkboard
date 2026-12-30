"""Approximate sole centers in the pelvis frame, xyz in meters."""
import numpy as np

from .robot import HIP_WIDTH, SHANK, THIGH


def soles(q):
    yaw, roll, pitch, knee, _, _ = q.reshape(2, 6).T
    reach = -THIGH * np.sin(pitch) - SHANK * np.sin(pitch + knee)
    length = THIGH * np.cos(pitch) + SHANK * np.cos(pitch + knee)
    x = reach * np.cos(yaw)
    y = np.array([.5, -.5]) * HIP_WIDTH + length * np.sin(roll) + reach * np.sin(yaw)
    z = -length * np.cos(roll)
    return np.column_stack([x, y, z])
