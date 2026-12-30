"""A narrow lane sampled along the intended line of travel."""
import numpy as np


class Lane:
    def __init__(self, kind, rng):
        self.kind = kind
        self.elevation = rng.uniform(-.025, .025, 512)
        self.elevation[:6] = 0.

    def height(self, x):
        x = np.asarray(x)
        if self.kind == "flat":
            return np.zeros_like(x, dtype=float)
        if self.kind == "gravel":
            return np.interp(x / .1, np.arange(len(self.elevation)), self.elevation)
        if self.kind == "ramp":
            return .09 * np.clip(x - 1., 0., 6.)
        if self.kind == "steps":
            return .055 * np.floor(np.clip((x - 1.) / .42, 0., 8.))
        raise ValueError(f"Unknown terrain {self.kind}")

    def preview(self, x):
        return self.height(x + np.arange(1, 6) * .12) - self.height(x)

    def grade(self, x):
        return (self.height(x + .2) - self.height(x - .2)) / .4
