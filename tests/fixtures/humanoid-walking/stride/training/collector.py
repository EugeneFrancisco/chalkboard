import torch

from stride.learning.buffer import collate


@torch.no_grad()
def collect(workers, model, norm, meter, horizon=128):
    steps = []
    observations = []
    for _ in range(horizon):
        raw = workers.observe()
        observations.append(raw)
        state = norm(raw)
        distribution, value = model(state)
        action = distribution.sample()
        logp = distribution.log_prob(action).sum(-1)
        reward, done = workers.advance(action.tanh().numpy(), meter)
        steps.append((state, action, logp, value, reward, done))
    _, bootstrap = model(norm(workers.observe()))
    return collate(steps, bootstrap), torch.cat(observations)
