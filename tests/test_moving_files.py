"""Reference recovery using real moves in disposable workspaces."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from chalkboard import sources
from chalkboard.server import public_board
from chalkboard.store import Store


class MovingFilesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name).resolve()
        self.root = self.parent / 'workspace'
        self.root.mkdir()
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board('one')
        self.store.create_board('two')

    def add(self, path, board='one'):
        return self.store.command(board, {'op': 'add', 'node': {'file': str(path)}})['nodes'][-1]

    def snapshot(self, board='one'):
        return public_board(self.store.get_board(board), self.root)

    def test_offline_folder_move_updates_all_instances_and_history_once(self):
        folder = self.root / 'photos'
        folder.mkdir()
        image = folder / 'image.png'
        image.touch()
        self.add(folder)
        first = self.add(image)
        self.add(image)
        self.add(image, 'two')
        before = self.store.command('one', {'op': 'update', 'id': first['id'], 'changes': {'x': 10}})
        other = self.root / 'nested'
        other.mkdir()
        moved = folder.rename(other / 'renamed')
        # An unrelated file with the same basename must not be picked.
        (self.root / image.name).write_text('different')
        self.store = Store(self.root)
        with patch.object(sources, '_find', wraps=sources._find) as find:
            after = self.snapshot()
            self.assertEqual(find.call_count, 1)
            self.assertEqual(self.snapshot(), after)
            self.assertEqual(find.call_count, 1)
        self.assertEqual(after['revision'], before['revision'])
        self.assertEqual([n['id'] for n in after['nodes']], [n['id'] for n in before['nodes']])
        self.assertEqual([Path(n['source']['path']) for n in after['nodes']],
                         [moved, moved / image.name, moved / image.name])
        self.assertEqual(after['nodes'][0]['source']['name'], moved.name)
        self.assertEqual(self.snapshot('two')['nodes'][0]['source'], after['nodes'][1]['source'])
        for op, x in [('undo', 0), ('redo', 10)]:
            restored = self.store.command('one', {'op': op})['nodes'][1]
            self.assertEqual(restored['x'], x)
            self.assertEqual(restored['source']['path'], str(moved / image.name))
        pasted = self.store.command('one', {'op': 'paste', 'nodes': [first], 'x': 2, 'y': 4})
        self.assertEqual(pasted['nodes'][-1]['source'], restored['source'])
        folder.mkdir()
        image.touch()
        self.assertNotEqual(self.add(image)['source']['id'], first['source']['id'])

    def test_original_identity_wins_if_old_name_is_reused_before_poll(self):
        path = self.root / 'report.txt'
        path.write_text('original')
        source = self.add(path)['source']
        moved = path.rename(self.root / 'saved.txt')
        path.write_text('different')
        recovered = self.snapshot()['nodes'][0]['source']
        self.assertEqual(recovered['path'], str(moved))
        self.assertEqual(recovered['id'], source['id'])
        self.assertNotEqual(self.add(path)['source']['id'], source['id'])

    def test_same_path_replacement_refreshes_identity_before_next_move(self):
        path = self.root / 'data.csv'
        path.write_text('a,b\n1,2\n')
        source = self.add(path)['source']
        self.store.command('one', {'op': 'add', 'node': {'type': 'graph', 'graph': {
            'kind': 'line', 'file': path.name, 'x': 'a', 'y': 'b'}}})
        replacement = self.root / 'tmp'
        replacement.write_text('a,b\n3,4\n')
        replacement.replace(path)
        self.assertEqual(self.store.get_board('one')['nodes'][0]['source'], source)
        moved = path.rename(self.root / 'new.csv')
        self.store = Store(self.root)
        file, graph = self.snapshot()['nodes']
        self.assertEqual(file['source']['id'], source['id'])
        self.assertEqual(file['source']['path'], str(moved))
        self.assertEqual(graph['graph']['file'], moved.name)
        self.assertEqual(graph['csv_version'], file['source']['version'])
        self.assertNotIn('csv_id', graph)

    def test_adding_moved_file_before_poll_reuses_id_even_in_redo(self):
        original = self.root / 'notes.md'
        original.touch()
        node = self.add(original)
        self.store.command('one', {'op': 'undo'})
        moved = original.rename(self.root / 'other.md')
        copy = self.add(moved, 'two')
        self.assertEqual(copy['source']['id'], node['source']['id'])
        self.assertEqual(self.store.command('one', {'op': 'redo'})['nodes'][0]['source'], copy['source'])

    def test_existing_v2_board_learns_identity_before_close(self):
        path = self.root / 'notes.txt'
        path.touch()
        node = self.add(path)
        csv = self.root / 'observations.csv'
        csv.write_text('a,b\n1,2\n')
        self.store.command('two', {'op': 'add', 'node': {'type': 'graph', 'graph': {
            'kind': 'line', 'file': csv.name, 'x': 'a', 'y': 'b'}}})
        self.store.command('two', {'op': 'undo'})
        with closing(sqlite3.connect(self.store.db_path)) as db, db:
            history = json.loads(db.execute("SELECT redo FROM boards WHERE name='two'").fetchone()[0])
            del history[0]['nodes'][0]['csv_id']
            db.execute("UPDATE boards SET redo=? WHERE name='two'", (json.dumps(history),))
            db.execute("DELETE FROM source_ids WHERE path=?", (csv.name,))
            db.execute('DROP TABLE source_identity')
            db.execute('DROP TABLE source_alias')
        self.store.init()
        moved = path.rename(self.root / 'log.txt')
        csv.rename(self.root / 'data.csv')
        restored = self.store.command('two', {'op': 'redo'})
        self.assertEqual(restored['nodes'][0]['graph']['file'], 'data.csv')
        board = Store(self.root).get_board('one')
        self.assertEqual(board['nodes'][0]['source']['path'], str(moved))
        self.assertEqual(board['nodes'][0]['source']['id'], node['source']['id'])
        self.assertEqual(board['revision'], 1)

    def test_external_excluded_and_ambiguous_targets_stay_missing(self):
        original = self.root / 'pic.png'
        original.touch()
        self.add(original)
        outside = original.rename(self.parent / 'pic.png')
        external = self.parent / 'outside.txt'
        external.touch()
        self.add(external)
        external.rename(self.root / 'outside.txt')
        private = self.root / 'private.txt'
        private.touch()
        self.add(private)
        private.rename(self.store.directory / private.name)
        try:
            (self.root / 'shortcut').symlink_to(self.parent, target_is_directory=True)
            linked = self.root / 'linked.txt'
            linked.touch()
            self.add(linked)
            os.link(linked, self.root / 'first.txt')
            linked.rename(self.root / 'second.txt')
        except OSError as exc:
            self.skipTest(str(exc))
        with patch.object(sources, '_find', wraps=sources._find) as find:
            for _ in range(2):
                self.assertFalse(any(n['source']['exists'] for n in self.snapshot()['nodes']))
            self.assertEqual(find.call_count, 1)
        outside.rename(original)
        self.assertTrue(self.snapshot()['nodes'][0]['source']['exists'])

    def test_simultaneous_viewers_recover_one_path_without_layout_changes(self):
        path = self.root / 'notes.txt'
        path.touch()
        self.add(path)
        moved = path.rename(self.root / 'renamed.txt')
        with ThreadPoolExecutor(4) as pool:
            boards = list(pool.map(lambda _: Store(self.root).get_board('one'), range(8)))
        for board in boards:
            self.assertEqual(board['revision'], 1)
            self.assertEqual(board['nodes'][0]['source']['path'], str(moved))
