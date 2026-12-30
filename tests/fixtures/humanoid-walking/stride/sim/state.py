from dataclasses import dataclass, field

import numpy as np

from .robot import HOME


@dataclass
class Walker:
    x: float = 0.
    speed: float = 0.
    phase: float = 0.
    tick: int = 0
    q: np.ndarray = field(default_factory=HOME.copy)
    dq: np.ndarray = field(default_factory=lambda: np.zeros(12))
    tilt: np.ndarray = field(default_factory=lambda: np.zeros(2))  # roll, pitch
    omega: np.ndarray = field(default_factory=lambda: np.zeros(2))
    contact: np.ndarray = field(default_factory=lambda: np.ones(2, dtype=bool))
    last_action: np.ndarray = field(default_factory=lambda: np.zeros(12))
