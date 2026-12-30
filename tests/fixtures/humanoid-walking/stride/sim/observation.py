import numpy as np

from .robot import HOME


def observe(s, target, clearance, lane, domain, rng):
    angle = 2 * np.pi * s.phase
    body = np.r_[s.q - HOME, s.dq / 10, s.tilt, s.omega / 5, s.speed]
    body += rng.normal(0., domain.sensor_sigma, body.shape)
    return np.r_[body, s.last_action, s.contact, np.sin(angle), np.cos(angle),
                 target, clearance, lane.preview(s.x)].astype(np.float32)
