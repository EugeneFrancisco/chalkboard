import numpy as np
import torch

from stride.sim import WalkingEnv
from .history import History


class Workers:
    def __init__(self, config, seed, count):
        self.envs = [WalkingEnv(config, seed + 1009 * i) for i in range(count)]
        self.inputs = self.envs[0].obs_dim * config["history"]
        self.actions = self.envs[0].action_dim
        self.windows = [History(config["history"]) for _ in self.envs]
        for window, env in zip(self.windows, self.envs):
            window.reset(env.reset())

    def observe(self):
        return torch.tensor(np.stack([h.vector() for h in self.windows]), dtype=torch.float32)

    def advance(self, commands, meter):
        rewards, ends = [], []
        for i, (env, window, action) in enumerate(zip(self.envs, self.windows, commands)):
            obs, reward, done, info = env.step(action)
            meter.record(i, reward, done, info)
            rewards.append(float(reward))
            ends.append(bool(done))
            if done:
                window.reset(env.reset())
            else:
                window.append(obs)
        return torch.tensor(rewards), torch.tensor(ends)
