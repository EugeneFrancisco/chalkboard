import torch
from torch import nn


class Normalizer(nn.Module):
    def __init__(self, size):
        super().__init__()
        self.register_buffer("mean", torch.zeros(size))
        self.register_buffer("variance", torch.ones(size))
        self.register_buffer("count", torch.tensor(1e-3))

    @torch.no_grad()
    def merge(self, batch):
        weight = len(batch) / (self.count + len(batch))
        delta = batch.mean(0) - self.mean
        self.variance.lerp_(batch.var(0, unbiased=False), weight)
        self.variance.add_(weight * (1 - weight) * delta.square())
        self.mean.add_(weight * delta)
        self.count.add_(len(batch))

    def forward(self, inputs):
        return ((inputs - self.mean) * (self.variance + 1e-5).rsqrt()).clamp(-8, 8)
