"""Inspect a single policy without setting up a training job."""
import numpy as np

from .walking import WalkingEnv


def trace(config, seed, policy):
    env = WalkingEnv(config, seed)
    obs = env.reset()
    while True:
        obs, reward, done, info = env.step(policy(obs))
        yield dict(tick=env.state.tick, reward=reward, **info)
        if done:
            break


def open_loop(config, seed):
    """Evaluate the nominal gait with corrections disabled."""
    return trace(config, seed, lambda obs: np.zeros(WalkingEnv.action_dim))
