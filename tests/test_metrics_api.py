"""Read-only training logs across board history, HTTP previews and the CLI."""
from contextlib import redirect_stdout
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from chalkboard.cli import main
from chalkboard.server import markdown_version, save_markdown
from chalkboard.store import ChalkboardError, Store, preview_kind

# The tests directory is already on the search path under unittest discovery.
if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from training_logs import SOURCE, TENSORBOARD, WANDB
from viewer_helpers import running_viewer


class MetricsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board('demo')

    def command(self, op, **args):
        return self.store.command('demo', {'op': op, **args})

    def cli(self, *args, error=None):
        with redirect_stdout(StringIO()) as output:
            result = main(['-C', str(self.root), '--board', 'demo', '--json', 'nodes', *args])
        payload = json.loads(output.getvalue())
        self.assertEqual(result, int(error is not None), payload)
        if error:
            self.assertEqual(payload['error']['code'], error)
        else:
            return payload['data']

    def test_saved_card_recognition_and_undo(self):
        for path in (TENSORBOARD, WANDB):
            (self.root / path.name).touch()
            with patch('chalkboard.store.preview_kind', return_value='file'):
                old = self.command('add', node={'file': path.name, 'x': 6, 'y': -4})
            card = old['nodes'][-1]
            self.assertFalse(card['expandable'])
            self.assertTrue(card['collapsed'])
            self.store.init()
            reopened = self.store.get_board('demo')
            self.assertEqual(reopened['revision'], old['revision'])
            expected = dict(card, type=preview_kind(path), expandable=True, metrics={})
            self.assertEqual(reopened['nodes'][-1], expected)
            expanded = self.command('expand', ids=[card['id']])['nodes'][-1]
            self.assertEqual(expanded, dict(expected, collapsed=False, width=22, height=14, x=0, y=-10))
            self.assertEqual(self.command('undo')['nodes'][-1], expected)
            self.assertEqual(self.command('redo')['nodes'][-1], expanded)
            self.command('undo')
            changed = self.command('update', id=card['id'], changes={'metrics': {'log_y': True}})
            self.assertEqual(changed['nodes'][-1], dict(expected, metrics={'log_y': True}))

    def test_presentation_is_per_node_and_source_is_read_only(self):
        settings = {'tags': ['train/loss', 'next'], 'smoothing': .99, 'x_axis': 'elapsed',
                    'log_y': True, 'x_range': [-1, 12.5], 'colors': {'train/loss': '#Ab12CD'}}
        source = self.root / 'events.out.tfevents.1.md'
        source.write_bytes(b'test')
        node = self.command('add', node={'file': source.name, 'metrics': settings})['nodes'][0]
        self.assertEqual(node['metrics'], settings)
        self.assertEqual((node['width'], node['height']), (22, 14))
        with self.assertRaises(ChalkboardError) as error:
            save_markdown(self.root, node, {'text': 'changed', 'version': markdown_version(source.read_bytes())})
        self.assertEqual(error.exception.code, 'INVALID_SOURCE')
        copied = self.command('paste', nodes=[node], x=0, y=0)['nodes'][-1]
        self.assertEqual(copied['source'], node['source'])
        self.assertEqual(copied['metrics'], settings)
        first, second = self.command('update', id=copied['id'], changes={'metrics': {}})['nodes']
        self.assertEqual(first, node)
        self.assertEqual(second['metrics'], {})
        self.command('remove', ids=[node['id'], copied['id']])
        self.assertEqual(source.read_bytes(), b'test')

    def test_bad_settings_roll_back_batch(self):
        (self.root / WANDB.name).touch()
        before = self.command('add', node={'file': WANDB.name})
        for settings in (None, {'tags': 'loss'}, {'tags': [' ', 'loss']}, {'tags': ['loss'] * 2},
                         {'tags': [{}]}, {'tags': [str(i) for i in range(9)]}, {'tags': ['x' * 257]},
                         {'colors': []}, {'colors': {'loss': 'red'}}, {'colors': {'loss': None}},
                         {'smoothing': True}, {'smoothing': 1}, {'smoothing': -1}, {'log_y': 1},
                         {'x_axis': 'epochs'}, {'x_range': [1, 1]}, {'x_range': [1, 2, 3]},
                         {'x_range': [0, float('inf')]}, {'points': []}):
            with self.subTest(settings=settings), self.assertRaises(ChalkboardError) as error:
                self.command('batch', commands=[
                    {'op': 'describe', 'description': 'should roll back'},
                    {'op': 'update', 'id': before['nodes'][0]['id'], 'changes': {'metrics': settings}},
                ])
            self.assertIn(error.exception.code, ('INVALID_METRICS', 'INVALID_COMMAND'))
        with self.assertRaises(ChalkboardError):
            self.command('add', node={'type': 'text', 'metrics': {}})
        self.assertEqual(self.store.get_board('demo'), before)

    def test_cli_latest_and_tag_preview(self):
        path = self.root / 'wandb-history.jsonl'
        path.write_bytes(b'{"_step":10,"_timestamp":5,"loss":1.5}\n')
        node = self.cli('add', '--file', path.name)['node']
        self.assertEqual(node['type'], 'wandb')
        args = ('metrics', '--id', node['id'])
        summary = self.cli(*args)
        self.assertEqual(summary['series'], [{'tag': 'loss', 'count': 1, 'latest': [10, 1.5, 5]}])
        with path.open('ab') as stream:
            stream.write(b'{"_step":20,"_timestamp":8,"loss":0.25}\n')
        detail = self.cli(*args, '--tag', 'loss')
        self.assertNotEqual(detail['version'], summary['version'])
        self.assertEqual(detail['series'], [{'tag': 'loss', 'count': 2, 'latest': [20, .25, 8],
                                             'points': [[10, 1.5, 5], [20, .25, 8]]}])
        self.cli(*args, '--tag', 'absent', error='METRIC_NOT_FOUND')
        self.assertEqual(self.cli('list'), [node])
        path.unlink()
        self.cli(*args, error='SOURCE_MISSING')
        self.cli('metrics', '--id', 'missing', error='NODE_NOT_FOUND')
        try:
            path.symlink_to(SOURCE / WANDB)
        except (OSError, NotImplementedError):
            return
        self.cli(*args, error='SOURCE_MISSING')

    def test_authenticated_live_binary_previews(self):
        with running_viewer(self.root, 'demo') as server:
            def request(path, command=None, status=200, auth=True):
                connection = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
                headers = {'Content-Type': 'application/json'}
                if auth:
                    headers['Authorization'] = 'Bearer ' + server.token
                try:
                    if command:
                        connection.request('POST', path, json.dumps(command), headers)
                    else:
                        connection.request('GET', path, headers=headers)
                    response = connection.getresponse()
                    data = json.loads(response.read())
                    self.assertEqual(response.status, status, data)
                    return data
                finally:
                    connection.close()

            for fixture, kind in ((TENSORBOARD, 'tensorboard'), (WANDB, 'wandb')):
                data = (SOURCE / fixture).read_bytes()
                path = self.root / fixture.name
                path.write_bytes(data[:-5])
                files = request('/api/files')['entries']
                self.assertEqual(next(f['kind'] for f in files if f['name'] == path.name), kind)
                preview = request('/api/file-preview?path=' + path.name)
                board = request('/api/command', {'op': 'add', 'node': {'file': path.name}})
                node = board['nodes'][-1]
                self.assertEqual(node['type'], kind)
                self.assertEqual(node['source']['kind'], kind)
                url = '/api/source?id=' + node['id']
                request(url, status=401, auth=False)
                self.assertEqual(request(url), preview)
                self.assertEqual(preview['version'], node['source']['version'])
                with path.open('ab') as stream:
                    stream.write(data[-5:])
                live = request(url)
                self.assertNotEqual(live['version'], preview['version'])
                self.assertEqual(live['kind'], kind)
                reward = next(s for s in live['series'] if s['tag'] == 'train/reward')
                self.assertEqual(reward['count'], 200)
                self.assertEqual(reward['points'][-1][0], 2000)
                self.assertEqual(request('/api/board')['revision'], board['revision'])
                self.assertEqual(path.read_bytes(), data)
                settings = {'tags': ['train/reward'], 'smoothing': .8}
                request('/api/command', {'op': 'update', 'id': node['id'], 'changes': {'metrics': settings}})
                self.assertEqual(self.cli('list')[-1]['metrics'], settings)
                self.assertEqual(request(url), live)
            path.write_bytes(b'no W&B header')
            self.assertEqual(request(url, status=422)['error']['code'], 'METRICS_UNAVAILABLE')

        self.assertEqual(preview_kind(Path('events.out.tfevents.1.profile-empty')), 'file')
        self.assertEqual(preview_kind(Path('metrics.jsonl')), 'text')
