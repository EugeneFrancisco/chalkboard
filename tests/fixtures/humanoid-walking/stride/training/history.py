from collections import deque

import numpy as np


class History:
    def __init__(self, depth):
        self.frames = deque(maxlen=depth)

    def reset(self, obs):
        self.frames.clear()
        self.frames.extend([np.copy(obs)] * self.frames.maxlen)

    def append(self, obs):
        self.frames.append(np.copy(obs))

    def vector(self):
        return np.concatenate(self.frames)
