"""Read-only NumPy previews, persisted slices and linked graphs."""
from contextlib import redirect_stdout
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import numpy as np

from chalkboard.cli import main
from chalkboard.snapshot import render_svg
from chalkboard.store import ChalkboardError, Store, numpy_preview

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from viewer_helpers import running_viewer


class NumPyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board('demo')
        self.path = self.root / 'samples.npz'
        self.data = np.arange(2*3*4*5*2).reshape(2, 3, 4, 5, 2)
        np.savez_compressed(self.path, values=np.asfortranarray(self.data), scores=[.1234567, 1e-8])
        self.settings = dict(key='values', axes=[3, 1], indices={'0': 1, '2': 2, '4': 0})

    def command(self, op, **args):
        return self.store.command('demo', dict(op=op, **args))

    def cli(self, *args, error=None):
        with redirect_stdout(StringIO()) as output:
            status = main(['-C', str(self.root), '--board', 'demo', '--json', 'nodes', *args])
        data = json.loads(output.getvalue())
        self.assertEqual(status, int(error is not None), data)
        if error:
            self.assertEqual(data['error']['code'], error)
        else:
            return data['data']

    def test_cli_independent_slices_and_undo(self):
        original = self.path.read_bytes()
        node = self.cli('add', '--file', self.path.name, '--numpy', json.dumps(self.settings))['node']
        self.assertEqual((node['type'], node['width'], node['height']), ('numpy', 18, 12))
        self.assertEqual(node['numpy'], self.settings)
        svg = render_svg(self.store.get_board('demo'))
        self.assertIn('samples.npz · values', svg)
        self.assertIn('D4 × D2', svg)
        args = ('numpy', '--id', node['id'])
        preview = self.cli(*args)
        self.assertEqual(preview['shape'], [2, 3, 4, 5, 2])
        self.assertEqual(preview['keys'], ['values', 'scores'])
        self.assertEqual(preview['numpy'], self.settings)
        self.assertEqual(preview['rows'], self.data[1, :, 2, :, 0].T.astype(str).tolist())
        self.assertEqual(self.cli(*args, '--row', '1', '--column', '2')['rows'],
                         [row[2:] for row in preview['rows'][1:]])
        self.assertEqual(self.cli(*args, '--numpy', '{}')['rows'], self.data[:, :, 0, 0, 0].astype(str).tolist())
        copy = self.command('paste', nodes=[node], x=0, y=0)['nodes'][-1]
        self.assertEqual(copy['source'], node['source'])
        self.cli('update', '--id', copy['id'], '--changes', '{"numpy":{"key":"scores"}}')
        self.assertEqual(self.cli('numpy', '--id', copy['id'])['rows'], [['0.12346'], ['1e-08']])
        self.assertEqual(self.cli('numpy', '--id', copy['id'], '--plot')['rows'][0],
                         {'index': 0, 'c0': .1234567})
        self.assertEqual(self.cli('list')[0], node)
        self.assertEqual(self.command('undo')['nodes'][-1], copy)
        self.command('remove', ids=[copy['id'], node['id']])
        self.assertEqual(self.path.read_bytes(), original)
        self.path.unlink()
        missing = self.command('paste', nodes=[node], x=0, y=0)['nodes'][0]
        self.assertEqual(missing['numpy'], self.settings)
        self.assertEqual(missing['source'], node['source'])

    def test_old_card_expansion_preserves_layout_and_history(self):
        with patch('chalkboard.store.preview_kind', return_value='file'):
            old = self.command('add', node=dict(file=self.path.name, x=7, y=1))
        self.store.init()
        card = dict(old['nodes'][0], type='numpy', numpy={}, expandable=True)
        self.assertTrue(card['collapsed'])
        self.assertEqual(self.store.get_board('demo'), dict(old, nodes=[card]))
        expanded = self.command('expand', ids=[card['id']])['nodes'][0]
        self.assertEqual(expanded, dict(card, x=3, y=-4, width=18, height=12, collapsed=False))
        self.assertEqual(self.command('undo')['nodes'], [card])
        self.assertEqual(self.command('redo')['nodes'], [expanded])

    def test_slice_rejections_leave_board_unchanged(self):
        before = self.command('add', node=dict(file=self.path.name))
        node_id = before['nodes'][0]['id']
        for value in (None, [], {'key': 'unknown'}, {'key': []}, {'axes': [1, 1]}, {'axes': [0]},
                      {'axes': [False, 1]}, {'axes': [5, 0]}, {'indices': {'2': 1.5}},
                      {'indices': {'2': -1}}, {'indices': {'3': 5}}, {'indices': {'0': 0}},
                      {'indices': {'04': 0}}, {'indices': {'4': True}}, {'data': 'not a setting'}):
            with self.subTest(settings=value), self.assertRaises(ChalkboardError) as error:
                self.command('batch', commands=[dict(op='add', node={'text': 'temporary'}),
                                                dict(op='update', id=node_id, changes={'numpy': value})])
            self.assertEqual(error.exception.code, 'INVALID_NUMPY')
        self.assertEqual(self.store.get_board('demo'), before)
        self.cli('numpy', '--id', node_id, '--column', '-1', error='INVALID_NUMPY')
        self.cli('add', '--text', 'Note', '--numpy', '{}', error='INVALID_NUMPY')
        self.path.unlink()
        self.cli('numpy', '--id', node_id, error='SOURCE_MISSING')

    def test_bounded_pages_dtypes_and_unsupported_data(self):
        path = self.root / 'values.npy'
        cases = [
            (np.array(9), [['9']]),
            (np.array([[1.234567, 1e20]], dtype='>f8'), [['1.2346', '1e+20']]),
            (np.array([1234567], dtype='u4'), [['1.2346e+06']]),
            (np.array([True, False]), [['True'], ['False']]),
            (np.array(['α', 'β']), [['α'], ['β']]),
            (np.empty((2, 0, 4)), []),
        ]
        for array, rows in cases:
            np.save(path, array)
            self.assertEqual(numpy_preview(path, {})['rows'], rows)
        np.save(path, np.zeros((130, 34), dtype='u1'))
        page = numpy_preview(path, {})
        self.assertEqual((len(page['rows']), len(page['rows'][0])), (128, 32))
        self.assertEqual(numpy_preview(path, {}, row=128, column=32)['rows'], [['0', '0'], ['0', '0']])
        np.save(path, np.array([{'arbitrary': 'object'}], dtype=object))
        with patch('pickle.load', side_effect=AssertionError('must never use pickle')):
            with self.assertRaises(ChalkboardError) as error:
                numpy_preview(path, {})
            self.assertEqual(error.exception.code, 'NUMPY_UNAVAILABLE')
        np.save(path, [3, 4])
        path.write_bytes(path.read_bytes()[:-1])
        for metadata_only in (True, False):
            with self.assertRaises(ChalkboardError):
                numpy_preview(path, {}, metadata_only=metadata_only)
        path.write_bytes(b'\x93NUMPY\x02\x00\xff\xff\xff\xff')
        with self.assertRaisesRegex(ChalkboardError, 'header exceeds'):
            numpy_preview(path, {})
        self.path.write_bytes(b'bad archive')
        with self.assertRaises(ChalkboardError):
            numpy_preview(self.path, {})

    def test_linked_graph_and_source_move(self):
        graph = dict(file=self.path.name, kind='line', x='index', y='c2', numpy=self.settings)
        self.command('add', node={'file': self.path.name})
        before = self.command('add', node=dict(type='graph', graph=graph))
        self.assertEqual(before['nodes'][-1]['graph'], graph)
        np.save(self.root / 'label.npy', ['hello'])
        for invalid in (dict(graph, x='c3'), dict(graph, numpy={'key': 'other'}), dict(graph, file='../samples.npz'),
                        dict(graph, file=str(self.path)), dict(graph, file='label.npy', numpy={})):
            with self.assertRaises(ChalkboardError) as error:
                self.command('add', node=dict(type='graph', graph=invalid))
            self.assertEqual(error.exception.code, 'INVALID_GRAPH')
        self.assertEqual(self.store.get_board('demo'), before)
        self.path.rename(self.root / 'renamed.npz')
        source, plot = self.store.get_board('demo')['nodes']
        self.assertEqual(source['source']['name'], 'renamed.npz')
        self.assertEqual(plot['graph'], dict(graph, file='renamed.npz'))

    def test_http_preview_is_shared_with_cli(self):
        node = self.cli('add', '--file', self.path.name, '--numpy', json.dumps(self.settings))['node']
        with running_viewer(self.root, 'demo') as server:
            def request(endpoint, status=200, **params):
                client = HTTPConnection('127.0.0.1', server.server_port, timeout=10)
                try:
                    client.request('GET', '/api/' + endpoint + '?' + urlencode(params),
                                   headers={'Authorization': 'Bearer ' + server.token})
                    response = client.getresponse()
                    data = json.loads(response.read())
                    self.assertEqual(response.status, status, data)
                    return data
                finally:
                    client.close()

            self.assertEqual(request('files')['entries'][0]['kind'], 'numpy')
            self.assertEqual(request('source-info', id=node['id'])['kind'], 'numpy')
            self.assertEqual(request('source', id=node['id']), self.cli('numpy', '--id', node['id']))
            self.assertEqual(request('file-preview', path=self.path.name, numpy=json.dumps(self.settings), plot=1),
                             self.cli('numpy', '--id', node['id'], '--plot'))
            scores = request('source', id=node['id'], numpy='{"key":"scores"}', row=1)
            self.assertEqual(scores['rows'], [['1e-08']])
            for params in ({'row': -1}, {'column': '3.14'}, {'plot': 'no'}, {'numpy': '[oops'}):
                self.assertEqual(request('source', id=node['id'], status=400, **params)['error']['code'],
                                 'INVALID_NUMPY')
            self.assertEqual(self.cli('list'), [node])
