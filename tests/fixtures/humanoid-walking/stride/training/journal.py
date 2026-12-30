import csv
import json


def start(config, args):
    directory = args.output / config["policy"] / f"seed_{args.seed}"
    directory.mkdir(parents=True, exist_ok=False)
    metadata = dict(config, seed=args.seed, workers=args.workers)
    (directory / "settings.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return directory


def append(directory, row):
    path = directory / "metrics.csv"
    with path.open("a", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        if stream.tell() == 0:
            writer.writeheader()
        writer.writerow(row)
