import torch
from torch.nn import functional as F


def clipped_loss(model, batch, clip, entropy_weight):
    distribution, prediction = model(batch.state)
    shift = distribution.log_prob(batch.action).sum(-1) - batch.log_prob
    ratio = shift.exp()
    bounded = ratio.clamp(1 - clip, 1 + clip)
    gain = torch.minimum(ratio * batch.advantage, bounded * batch.advantage)
    value_loss = F.mse_loss(prediction, batch.target)
    entropy = distribution.entropy().sum(-1).mean()
    loss = -gain.mean() + 0.5 * value_loss - entropy_weight * entropy
    approx_kl = ((ratio - 1) - shift).mean().detach()
    return loss, approx_kl
