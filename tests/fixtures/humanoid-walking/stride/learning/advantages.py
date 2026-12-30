import torch


def estimate(rewards, values, ends, bootstrap, gamma=0.99, trace=0.95):
    """Time-major tensors. Reset each actor's trace independently."""
    advantages = torch.zeros_like(values)
    follow = bootstrap
    tail = torch.zeros_like(bootstrap)
    for t in reversed(range(len(rewards))):
        discount = gamma * (~ends[t]).float()
        residual = rewards[t] + discount * follow - values[t]
        tail = residual + trace * discount * tail
        advantages[t] = tail
        follow = values[t]
    targets = advantages + values
    centered = advantages - advantages.mean()
    return centered / (advantages.std(unbiased=False) + 1e-8), targets
