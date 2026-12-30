import numpy as np
import torch

from stride.learning import ActorCritic, PPO
from stride.learning.moments import Normalizer
from . import journal
from .checkpoint import save
from .collector import collect
from .config import options
from .metrics import Meter
from .workers import Workers


def main():
    config, args = options()
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    workers = Workers(config, args.seed, args.workers)
    meter = Meter(args.workers)
    model = ActorCritic(workers.inputs, workers.actions, config["hidden"])
    norm = Normalizer(workers.inputs)
    learner = PPO(model, config["updates"])
    directory = journal.start(config, args)
    for update in range(1, config["updates"] + 1):
        batch, raw = collect(workers, model, norm, meter)
        learner.optimize(batch, update)
        norm.merge(raw)
        journal.append(directory, meter.report(update))
        if update % 50 == 0 or update == config["updates"]:
            save(directory, model, norm, config, workers, update)


if __name__ == "__main__":
    main()
