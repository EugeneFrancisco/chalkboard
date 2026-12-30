"""One record per held-out walk, including early terminations."""

import csv
from dataclasses import dataclass


@dataclass(frozen=True)
class Episode:
    policy: str
    seed: int
    terrain: str
    trial: int
    completed: bool
    speed_mps: float
    power_w: float
    slip_cm: float
    failure: str

    @property
    def case(self):
        return self.seed, self.terrain, self.trial


def read_episodes(path):
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            yield Episode(
                row["policy"], int(row["seed"]), row["terrain"], int(row["trial"]),
                bool(int(row["completed"])), float(row["speed_mps"]),
                float(row["power_w"]), float(row["slip_cm"]), row["failure"],
            )
