"""Split a 120 ms perturbation across consecutive policy ticks."""
import numpy as np

from .robot import DT


class Push:
    def __init__(self, magnitude, rng):
        self.onset = int(rng.uniform(2., 5.) / DT)
        angle = rng.uniform(0., 2. * np.pi)
        self.force = magnitude * np.array([np.cos(angle), np.sin(angle)])

    def at(self, tick):
        if 0 <= tick - self.onset < round(.12 / DT):
            return self.force
        return np.zeros(2)
