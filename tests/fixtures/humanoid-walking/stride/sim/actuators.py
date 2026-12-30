from collections import deque

import numpy as np

from .robot import LOWER, UPPER, DT

KP = np.tile([50, 90, 110, 120, 65, 45], 2)
KD = np.tile([5, 7, 8, 9, 4, 4], 2)
LIMIT = np.tile([45, 65, 95, 100, 55, 35], 2)
INERTIA = np.tile([.22, .28, .38, .33, .15, .12], 2)


class Drive:
    def __init__(self, initial, domain):
        self.pending = deque(initial.copy() for _ in range(domain.latency))
        self.capacity = LIMIT * domain.motor_strength

    def integrate(self, state, request):
        self.pending.append(np.clip(request, LOWER, UPPER))
        target = self.pending.popleft()
        torque = KP * (target - state.q) - KD * state.dq
        torque = np.clip(torque, -self.capacity, self.capacity)
        state.dq += DT * torque / INERTIA
        candidate = state.q + DT * state.dq
        state.q = np.clip(candidate, LOWER, UPPER)
        state.dq[candidate != state.q] = 0.
        return torque
