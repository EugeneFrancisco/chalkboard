from dataclasses import dataclass


@dataclass(frozen=True)
class LinearDecay:
    start: float
    finish: float
    steps: int

    def __call__(self, update):
        fraction = min(1, max(0, (update - 1) / max(1, self.steps - 1)))
        return self.start + fraction * (self.finish - self.start)
