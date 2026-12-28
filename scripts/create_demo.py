#!/usr/bin/env python3
"""Create a disposable, populated board without touching existing files."""
import math
from pathlib import Path
import struct
import sys
import zlib
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from chalkboard.store import Store, ChalkboardError


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else '/tmp/chalkboard-demo').expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    sources = root / 'sample-files'
    sources.mkdir(exist_ok=True)
    readme = sources / 'notes.md'
    if not readme.exists():
        readme.write_text('# Experiment notes\n\nThis is a real file on the Linux machine.\n\nEdit it outside Chalkboard and its preview will refresh.\nMoving or deleting its node leaves this file intact.\n', encoding='utf-8')
    data = sources / 'results.csv'
    if not data.exists():
        data.write_text('epoch,accuracy,loss\n1,0.61,0.89\n2,0.73,0.62\n3,0.85,0.38\n4,0.91,0.23\n', encoding='utf-8')
    image = sources / 'experiment.png'
    if not image.exists():
        width, height = 600, 360
        pixels = bytearray([255] * width * height * 3)
        def point(x, y, color):
            if 0 <= x < width and 0 <= y < height:
                offset = (y * width + x) * 3
                pixels[offset:offset+3] = bytes(color)
        for y in range(30, 331, 60):
            for x in range(40, 570):
                point(x, y, (233, 233, 229))
        for x in range(40, 571):
            y = int(300 - 230 * (1 - math.exp(-(x - 40) / 170)))
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    point(x+dx, y+dy, (177, 83, 52))
        def chunk(kind, body):
            return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff)
        raw = b''.join(b'\x00' + pixels[y*width*3:(y+1)*width*3] for y in range(height))
        image.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
    store = Store(root)
    store.init()
    try:
        store.create_board('demo')
    except ChalkboardError as exc:
        if exc.code != 'BOARD_EXISTS':
            raise
        print(f'Demo already exists in {root}; leaving it unchanged.')
        return
    store.command('demo', {'op': 'batch', 'commands': [
        {'op': 'describe', 'description': 'A first workspace for trying Chalkboard.'},
        {'op': 'add', 'node': {'type': 'text', 'text': 'A little space to think.', 'x': -20, 'y': -12, 'width': 35, 'height': 3, 'font_size': 38}},
        {'op': 'add', 'node': {'file': str(image), 'x': -20, 'y': -6, 'width': 22, 'height': 13.2}},
        {'op': 'add', 'node': {'type': 'text', 'text': 'Experiment 01', 'x': -20, 'y': 8, 'width': 18, 'height': 2, 'font_size': 20, 'color': '#ad5334'}},
        {'op': 'add', 'node': {'type': 'shape', 'shape': 'rectangle', 'text': 'What should we explore next?', 'x': 6, 'y': -6, 'width': 12, 'height': 7, 'font_size': 25, 'fill': '#fbf2ce'}},
        {'op': 'add', 'node': {'file': str(readme), 'x': 6, 'y': 3, 'width': 16, 'height': 11, 'font_size': 28}},
        {'op': 'add', 'node': {'file': str(data), 'x': -20, 'y': 13, 'width': 20, 'height': 7, 'font_size': 28}},
    ]})
    print(f'Demo ready: {root}')
    print(f'Run: chalkboard -C {root} view demo --no-browser')


if __name__ == '__main__':
    main()
