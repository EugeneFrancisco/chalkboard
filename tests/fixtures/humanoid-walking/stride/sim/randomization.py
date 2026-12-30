"""Draw parameters once per episode. Keep terrain and actuator RNGs separate."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Domain:
    mass: float
    friction: float
    motor_strength: float
    sensor_sigma: float
    latency: int


def sample(rng, scale):
    def vary(nominal, radius):
        return nominal * (1. + rng.uniform(-radius, radius) * scale)

    return Domain(
        mass=vary(61., .12),
        friction=vary(.8, .4),
        motor_strength=vary(1., .15),
        sensor_sigma=.006 * scale,
        latency=int(round(rng.uniform(0., 2.) * scale)),
    )
