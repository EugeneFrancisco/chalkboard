"""Leg coordinates in the order used by the residual policy."""
import numpy as np

JOINTS = tuple(
    f"{side}_{joint}"
    for side in ("left", "right")
    for joint in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")
)
HOME = np.tile([0., 0., -.21, .42, -.21, 0.], 2)
LOWER = np.tile([-.55, -.48, -1.2, .03, -.8, -.4], 2)
UPPER = np.tile([.55, .48, .7, 2., .5, .4], 2)
THIGH = .42
SHANK = .42
HIP_WIDTH = .19
DT = .02
