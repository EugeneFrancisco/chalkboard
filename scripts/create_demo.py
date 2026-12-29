#!/usr/bin/env python3
"""Create a disposable, populated board without touching existing files."""
import shutil
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from chalkboard.store import Store, ChalkboardError


def populate(root):
    root = Path(root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    sources = root / 'sample-files'
    sources.mkdir(exist_ok=True)
    fixtures = Path(__file__).resolve().parents[1] / 'tests' / 'fixtures' / 'demo' / 'sample-files'
    for fixture in fixtures.iterdir():
        target = sources / fixture.name
        if fixture.is_file() and not target.exists():
            shutil.copyfile(fixture, target)
    readme = sources / 'notes.md'
    data = sources / 'results.csv'
    image = sources / 'experiment.png'
    store = Store(root)
    store.init()
    created = False
    try:
        store.create_board('demo')
        created = True
    except ChalkboardError as exc:
        if exc.code != 'BOARD_EXISTS':
            raise
    if created:
        store.command('demo', {'op': 'batch', 'commands': [
        {'op': 'describe', 'description': 'A first workspace for trying Chalkboard.'},
        {'op': 'add', 'node': {'type': 'text', 'text': 'A little space to think.', 'x': -20, 'y': -12, 'width': 35, 'height': 3, 'font_size': 38}},
        {'op': 'add', 'node': {'file': str(image), 'x': -20, 'y': -6, 'width': 22, 'height': 13.2}},
        {'op': 'add', 'node': {'type': 'text', 'text': 'Experiment 01', 'x': -20, 'y': 8, 'width': 18, 'height': 2, 'font_size': 20, 'color': '#ad5334'}},
        {'op': 'add', 'node': {'type': 'shape', 'shape': 'rectangle', 'text': 'What should we explore next?', 'x': 6, 'y': -6, 'width': 12, 'height': 7, 'font_size': 25, 'fill': '#fbf2ce'}},
        {'op': 'add', 'node': {'file': str(readme), 'x': 6, 'y': 3, 'width': 16, 'height': 11}},
        {'op': 'add', 'node': {'file': str(data), 'x': -20, 'y': 13, 'width': 20, 'height': 7}},
        ]})
    # Append missing fixture references beside, never over, the user's saved layout.
    board = store.get_board('demo')
    referenced = {Path(n['source']['path']).resolve() for n in board['nodes'] if n.get('source')}
    x = max((n['x'] + n['width'] for n in board['nodes']), default=-20) + 4
    y = min((n['y'] for n in board['nodes']), default=-12)
    additions = []
    for filename, width, height in [('dog.jpg', 18, 12), ('sample.xlsx', 22, 13), ('sample.docx', 19, 15), ('long-notes.md', 20, 12)]:
        path = sources / filename
        if path.resolve() in referenced:
            continue
        additions.append({'op': 'add', 'node': {'file': str(path), 'x': x, 'y': y, 'width': width, 'height': height}})
        y += height + 3
    if additions:
        store.command('demo', {'op': 'batch', 'commands': additions})
    print(f'Demo ready: {root}')
    print(f'Run: chalkboard -C {root} view demo --no-browser')


if __name__ == '__main__':
    populate(sys.argv[1] if len(sys.argv) > 1 else '/tmp/chalkboard-demo')
