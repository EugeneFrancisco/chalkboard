"""Launch a small sequential sweep from the project root."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("policies", nargs="+", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+", required=True)
    args = parser.parse_args()
    for path in args.policies:
        for seed in args.seeds:
            subprocess.run([sys.executable, "-m", "stride.training.train",
                            "--config", str(path), "--seed", str(seed)], check=True)


if __name__ == "__main__":
    main()
