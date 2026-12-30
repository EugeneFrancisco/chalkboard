import torch
from torch import nn
from torch.distributions import Normal


def tower(width, hidden, outputs, gain):
    layers = []
    for size in hidden:
        layers.extend([nn.Linear(width, size), nn.Tanh()])
        width = size
    head = nn.Linear(width, outputs)
    nn.init.orthogonal_(head.weight, gain)
    nn.init.zeros_(head.bias)
    return nn.Sequential(*layers, head)


class ActorCritic(nn.Module):
    def __init__(self, inputs, actions, hidden):
        super().__init__()
        self.actor = tower(inputs, hidden, actions, 0.01)
        self.critic = tower(inputs, hidden, 1, 1.0)
        self.log_std = nn.Parameter(torch.full((actions,), -0.7))

    def forward(self, state):
        policy = Normal(self.actor(state), self.log_std.clamp(-4, 0.5).exp())
        return policy, self.critic(state).squeeze(-1)
