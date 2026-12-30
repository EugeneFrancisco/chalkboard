"""Reduced-order pelvis dynamics for the screening lane."""
import numpy as np

from .robot import DT


def advance(state, domain, feet, belt_speed, grade, force):
    traction = domain.friction * 9.81
    accel = np.clip((belt_speed - state.speed) / .2, -traction, traction)
    state.speed += DT * (accel - 2. * grade + force[0] / domain.mass)
    state.x += DT * state.speed

    support_center = feet[state.contact].mean(axis=0)
    ankles = state.q.reshape(2, 6)[state.contact, 4:6].mean(axis=0)
    bias = np.array([-support_center[1], grade - .25 * support_center[0]])
    lean = bias - .4 * ankles[::-1]
    moment = .65 * np.array([-force[1], force[0]])
    state.omega += DT * (42 * (lean - state.tilt) - 6 * state.omega + moment / 9.)
    state.tilt += DT * state.omega
