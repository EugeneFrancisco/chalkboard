from typing import NamedTuple

import torch

from .advantages import estimate


class Batch(NamedTuple):
    state: torch.Tensor
    action: torch.Tensor
    log_prob: torch.Tensor
    advantage: torch.Tensor
    target: torch.Tensor

    def shuffle(self, width):
        for idx in torch.randperm(len(self.state)).split(width):
            yield Batch(*(column[idx] for column in self))


def collate(steps, bootstrap):
    states, actions, logp, values, rewards, done = map(torch.stack, zip(*steps))
    advantage, target = estimate(rewards, values, done, bootstrap)
    fields = states, actions, logp, advantage, target
    return Batch(*(column.flatten(0, 1) for column in fields))
