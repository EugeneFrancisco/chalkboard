import numpy as np

from . import balance, contact, diagnostics, energy, gait, randomization, rewards
from .actuators import Drive
from .disturbances import Push
from .kinematics import soles
from .observation import observe
from .robot import DT
from .state import Walker
from .termination import fall_detected
from .terrain import Lane


class WalkingEnv:
    obs_dim = 52
    action_dim = 12

    def __init__(self, config: dict, seed: int):
        self.config = dict(config)
        self.seeds = np.random.SeedSequence(seed)
        self.target = config.get("target_mps", 1.)
        self.clearance = config.get("clearance_m", .065)
        self.horizon = round(config.get("horizon_s", 10.) / DT)

    def reset(self):
        terrain, body, pushes, self.sensors = map(np.random.default_rng, self.seeds.spawn(4))
        self.lane = Lane(self.config.get("terrain", "flat"), terrain)
        self.domain = randomization.sample(body, self.config.get("randomization", 0.))
        self.push = Push(self.config.get("push_n", 0.), pushes)
        self.state = Walker()
        self.drive = Drive(self.state.q, self.domain)
        return self._observe()

    def _observe(self):
        return observe(self.state, self.target, self.clearance, self.lane,
                       self.domain, self.sensors)

    def step(self, action):
        s = self.state
        action = np.clip(np.asarray(action).reshape(self.action_dim), -1., 1.)
        previous = soles(s.q)
        s.phase = (s.phase + DT * gait.cadence(self.target)) % 1.
        nominal = gait.reference(s.phase, self.target, self.clearance)
        torque = self.drive.integrate(s, nominal + .28 * action)
        feet = soles(s.q)
        heights = contact.support(s, feet, self.lane)
        belt = contact.stance_speed(s.contact, previous, feet)
        balance.advance(s, self.domain, feet, belt, self.lane.grade(s.x), self.push.at(s.tick))

        s.tick += 1
        fell = fall_detected(s)
        timeout = s.tick >= self.horizon
        watts = energy.input_power(torque, s.dq)
        terms = rewards.score(s, action, self.target, heights, self.clearance,
                              watts, self.config.get("energy_weight", .02), fell)
        s.last_action = action.copy()
        info = diagnostics.frame(s, watts, fell, timeout, terms)
        return self._observe(), sum(terms.values()), fell or timeout, info
