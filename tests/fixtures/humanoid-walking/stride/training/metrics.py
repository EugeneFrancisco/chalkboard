from collections import deque
from statistics import mean


class Meter:
    def __init__(self, count):
        self.returns = [0.0] * count
        self.recent = deque(maxlen=100)
        self.speed = []
        self.power = []

    def record(self, index, reward, done, info):
        self.returns[index] += float(reward)
        self.speed.append(float(info["speed_mps"]))
        self.power.append(float(info["power_w"]))
        if done:
            self.recent.append((self.returns[index], bool(info["fell"])))
            self.returns[index] = 0.0

    def report(self, update):
        result = {
            "update": update,
            "return_mean": mean(x for x, _ in self.recent) if self.recent else None,
            "speed_mps": mean(self.speed),
            "fall_rate": mean(fell for _, fell in self.recent) if self.recent else None,
            "power_w": mean(self.power),
        }
        self.speed.clear()
        self.power.clear()
        return result
