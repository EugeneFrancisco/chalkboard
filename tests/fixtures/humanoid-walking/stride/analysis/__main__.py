"""Build a review packet from a frozen experiment directory."""

import argparse
from pathlib import Path
from .audit import check
from .comparison import compare
from .curves import tail_stats
from .episodes import read_episodes
from .failures import breakdown
from .frontier import shortlist
from .tables import terrain_table, write_table
from .uncertainty import seed_spread


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--out", type=Path, default=Path("scratch/review"))
    parser.add_argument("--baseline", help="Policy name for paired comparisons")
    args = parser.parse_args()
    rows = list(read_episodes(args.root / "evaluation/episodes.csv"))
    check(rows)
    if args.baseline and args.baseline not in {row.policy for row in rows}:
        parser.error("Unknown baseline")
    tables = {
        "terrain": terrain_table(rows),
        "failure_queue": breakdown(rows),
        "frontier": shortlist(rows),
        "seed_spread": seed_spread(rows),
        "training_tail": tail_stats(args.root / "runs"),
    }
    if args.baseline:
        tables["paired"] = compare(rows, args.baseline)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, records in tables.items():
        write_table(args.out / f"{name}.csv", records)


if __name__ == "__main__":
    main()
