import torch

from .objectives import clipped_loss
from .schedules import LinearDecay


class PPO:
    def __init__(self, model, updates):
        self.model = model
        self.optimizer = torch.optim.Adam(model.parameters(), eps=1e-5)
        self.lr = LinearDecay(3e-4, 3e-5, updates)
        self.entropy = LinearDecay(0.005, 0.0005, updates)

    def optimize(self, batch, update, epochs=5, width=256):
        for group in self.optimizer.param_groups:
            group["lr"] = self.lr(update)
        for _ in range(epochs):
            for sample in batch.shuffle(width):
                loss, divergence = clipped_loss(self.model, sample, 0.2, self.entropy(update))
                if divergence.item() > 0.03:
                    return
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=0.8)
                self.optimizer.step()
