import torch
from torch import nn


class WalkingPolicy(nn.Module):
    """Inputs contain oldest-first concatenated observations."""

    def __init__(self, network, normalizer):
        super().__init__()
        self.normalizer = normalizer
        self.actor = network.actor

    def forward(self, history):
        return torch.tanh(self.actor(self.normalizer(history)))
