"""Actuator load proxy without regenerative braking."""
import numpy as np


def input_power(torque, velocity):
    mechanical = np.maximum(torque * velocity, 0.)
    copper = .004 * torque ** 2
    return float(np.sum(mechanical / .82 + copper))
