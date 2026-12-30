import torch

from stride.learning import ActorCritic
from stride.learning.moments import Normalizer
from stride.learning.inference import WalkingPolicy


def save(folder, model, norm, config, workers, update):
    temporary = folder / "latest.part"
    torch.save(dict(weights=model.state_dict(), moments=norm.state_dict(),
                    inputs=workers.inputs, actions=workers.actions,
                    hidden=config["hidden"], update=update), temporary)
    temporary.replace(folder / "latest.pt")


def load_policy(path):
    data = torch.load(path, map_location="cpu", weights_only=True)
    model = ActorCritic(data["inputs"], data["actions"], data["hidden"])
    model.load_state_dict(data["weights"])
    norm = Normalizer(data["inputs"])
    norm.load_state_dict(data["moments"])
    return WalkingPolicy(model, norm).eval()
