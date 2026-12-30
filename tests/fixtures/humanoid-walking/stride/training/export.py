"""Convert one inference checkpoint to TorchScript."""
import argparse
from pathlib import Path

import torch
from .checkpoint import load_policy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    policy = load_policy(args.checkpoint)
    example = torch.zeros(1, policy.normalizer.mean.numel())
    traced = torch.jit.trace(policy, example)
    traced.save(str(args.checkpoint.with_suffix(".ts")))


if __name__ == "__main__":
    main()
