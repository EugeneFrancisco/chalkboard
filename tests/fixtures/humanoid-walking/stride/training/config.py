import argparse
import json
from pathlib import Path


def options():
    parser = argparse.ArgumentParser(description="Train one Stride policy")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, default=Path("scratch"))
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    if min(config["history"], config["updates"], args.workers) < 1:
        parser.error("history, updates and workers must be positive")
    return config, args
