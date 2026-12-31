"""Generate or replay the humanoid training logs. See tests/README.md."""
import argparse
from contextlib import closing
import csv
from datetime import datetime
import json
import math
from pathlib import Path
from random import Random
import time

SOURCE = Path(__file__).resolve().parent / 'fixtures' / 'humanoid-walking'
TENSORBOARD = Path('tensorboard/quiet/events.out.tfevents.1797349924.quiet')
WANDB = Path('wandb/offline-run-20261204_223822-s84041/run-s84041.wandb')


def samples(run, seed):
    # Preserve archived measurements. Simulate a decaying loss and sparse evaluations.
    rng = Random(seed)
    with (SOURCE / 'runs' / run / f'seed_{seed}' / 'metrics.csv').open() as f:
        for row in csv.DictReader(f):
            step = int(row['update'])
            timestamp = datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00'))
            values = {
                'train/reward': float(row['return_mean']),
                'train/loss': round((2 * math.exp(-step / 480) + .1) * rng.uniform(.7, 1.3), 5),
                'train/power_w': float(row['power_w']),
                'train/speed_mps': float(row['speed_mps']),
                'train/fall_rate': float(row['fall_rate']),
            }
            if step % 100 == 0:
                values['eval/return'] = round(values['train/reward'] + rng.uniform(-14, 6), 2)
            yield step, int(timestamp.timestamp()), values


def generate(root):
    from tensorboard.compat.proto.event_pb2 import Event
    from tensorboard.summary.writer.record_writer import RecordWriter
    from wandb.proto.wandb_internal_pb2 import Record
    from wandb.sdk.internal.datastore import DataStore

    for path in (TENSORBOARD, WANDB):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
    with (root / TENSORBOARD).open('xb') as f:
        writer = RecordWriter(f)
        writer.write(Event(wall_time=1797349924, file_version='brain.Event:2').SerializeToString())
        for step, timestamp, values in samples('p18_quiet', 11):
            event = Event(wall_time=timestamp, step=step)
            for tag, value in values.items():
                event.summary.value.add(tag=tag, simple_value=value)
            writer.write(event.SerializeToString())

    with closing(DataStore()) as store:
        store.open_for_write(str(root / WANDB))
        run = Record(num=1)
        run.run.run_id = 's84041'
        run.run.project = 'stride'
        run.run.display_name = 'Braced'
        store.write(run)
        for i, (step, timestamp, values) in enumerate(samples('p13_braced', 47), start=2):
            record = Record(num=i)
            record.history.step.num = step
            for tag, value in dict(values, _step=step, _timestamp=timestamp).items():
                record.history.item.add(nested_key=[tag], value_json=json.dumps(value))
            store.write(record)


def replay(root):
    # Deliberately split records across writes, as can happen while training.
    if not (root / '.chalkboard').is_dir() or root.resolve() == SOURCE:
        raise SystemExit('Use a disposable copy from tests/workspace.py humanoid-walking.')
    logs = {root / path: (SOURCE / path).read_bytes() for path in (TENSORBOARD, WANDB)}
    for path, data in logs.items():
        if path.resolve() != path or path.stat().st_nlink != 1 or not data.startswith(path.read_bytes()):
            raise SystemExit(f'Expected an unmodified fixture copy or partial replay at {path}')
    for i in range(20):
        for path, data in logs.items():
            with path.open('ab' if i else 'wb') as f:
                f.write(data[i * len(data) // 20:(i + 1) * len(data) // 20])
        if i < 19:
            time.sleep(2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['generate', 'replay'])
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    (generate if args.action == 'generate' else replay)(args.directory.resolve())
