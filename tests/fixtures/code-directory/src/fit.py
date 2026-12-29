"""Fit two cooling curves and score the saved weights on held-out batches."""

import csv
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]


def read_split(split):
    with (ROOT / "data" / f"{split}.csv").open() as f:
        rows = list(csv.DictReader(f))
    minutes = torch.tensor([float(row["minutes"]) for row in rows])
    temperature = torch.tensor([float(row["temperature_c"]) for row in rows])
    return minutes, temperature


def features(minutes, degree):
    x = minutes / 60
    return torch.stack([x ** power for power in range(degree + 1)], dim=1)


def main():
    train_x, train_y = read_split("train")
    test_x, test_y = read_split("test")
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    with (results / "evaluation.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["checkpoint", "degree", "test_mae_c", "test_rmse_c"])
        for name, degree in [("linear", 1), ("quadratic", 2)]:
            design = features(train_x, degree)
            weights = torch.linalg.lstsq(design, train_y).solution
            path = results / f"{name}.pt"
            torch.save({"degree": degree, "weights": weights.clone()}, path)
            model = torch.load(path, weights_only=True)
            predictions = features(test_x, model["degree"]) @ model["weights"]
            error = predictions - test_y
            mae = error.abs().mean()
            rmse = error.square().mean().sqrt()
            writer.writerow([path.name, degree, f"{mae:.3f}", f"{rmse:.3f}"])


if __name__ == "__main__":
    main()
