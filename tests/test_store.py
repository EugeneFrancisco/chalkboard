"""Behavioral checks for isolated board persistence and source-reference safety."""

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from chalkboard.snapshot import render_svg
from chalkboard.store import ChalkboardError, Store, TEXT_SUFFIXES


PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aY1cAAAAASUVORK5CYII='
)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board('demo')

    def command(self, command, **kwargs):
        return self.store.command('demo', command, **kwargs)

    def add_text(self, text='Hello', **overrides):
        node = {'type': 'text', 'text': text, 'x': 2, 'y': -3, 'width': 10, 'height': 2}
        node.update(overrides)
        return self.command({'op': 'add', 'node': node})['nodes'][-1]

    def add_image(self, **overrides):
        path = self.root / 'image.png'
        path.write_bytes(PNG)
        node = {'file': str(path), 'x': 3, 'y': 5, 'width': 10, 'height': 6}
        node.update(overrides)
        return self.command({'op': 'add', 'node': node})['nodes'][-1]

    def assert_unchanged_after_error(self, command, **kwargs):
        before = self.store.get_board('demo')
        with self.assertRaises(ChalkboardError):
            self.command(command, **kwargs)
        self.assertEqual(self.store.get_board('demo'), before)

    @staticmethod
    def center(node):
        return (node['x'] + node['width'] / 2, node['y'] + node['height'] / 2)

    def test_text_bounds_follow_resize_and_undo_but_not_moves(self):
        note = self.add_text(auto_size=True)
        moved = self.command({'op': 'transform', 'nodes': [
            {'id': note['id'], 'x': 5, 'width': note['width'], 'height': note['height']}
        ]})['nodes'][0]
        self.assertTrue(moved['auto_size'])
        resized = self.command({'op': 'transform', 'nodes': [
            {'id': note['id'], 'width': 4}
        ]})['nodes'][0]
        self.assertFalse(resized['auto_size'])
        self.assertEqual(self.command({'op': 'undo'})['nodes'], [moved])
        self.assertEqual(self.command({'op': 'redo'})['nodes'], [resized])
        update = {'op': 'update', 'id': note['id']}
        measured = self.command({**update, 'changes': {
            'text': 'Longer note', 'width': 12, 'auto_size': True
        }})['nodes'][0]
        self.assertTrue(measured['auto_size'])
        pasted = self.command({'op': 'paste', 'x': 2, 'y': 3, 'nodes': [measured]})['nodes'][-1]
        self.assertTrue(pasted['auto_size'])
        self.assertFalse(self.command({**update, 'changes': {'height': 4}})['nodes'][0]['auto_size'])
        self.assert_unchanged_after_error({**update, 'changes': {'auto_size': 1}})
        self.assert_unchanged_after_error({'op': 'add', 'node': {'type': 'shape', 'auto_size': False}})

    def test_opening_text_without_sizing_flag_preserves_board(self):
        self.add_text('An older note', width=3)
        before = self.store.get_board('demo')
        self.assertNotIn('auto_size', before['nodes'][0])
        reopened = Store(self.root)
        reopened.init()
        self.assertEqual(reopened.get_board('demo'), before)

    def test_paste_snapshot_keeps_sources_geometry_and_independent_groups(self):
        note = self.add_text('Original', x=-5, y=-4, width=4, bold=True)
        image = self.add_image(x=1, y=0, width=14, height=8,
                               crop={'x': .1, 'y': .2, 'width': .8, 'height': .5})
        self.command({'op': 'group', 'ids': [note['id'], image['id']]})
        original = self.command({'op': 'collapse', 'ids': [image['id']]})['nodes']
        (self.root / 'image.png').unlink()
        self.command({'op': 'update', 'id': note['id'], 'changes': {'text': 'Changed'}})
        paste = {'op': 'paste', 'nodes': original, 'x': 10, 'y': -5}
        before = self.store.get_board('demo')['nodes']
        nodes = self.command(paste)['nodes']
        self.assertEqual(nodes[:2], before)
        self.assertEqual(len({n['id'] for n in nodes}), 4)
        text, card = nodes[2:]
        self.assertEqual((text['text'], text['bold']), ('Original', True))
        self.assertEqual(text['group_id'], card['group_id'])
        self.assertNotEqual(text['group_id'], before[0]['group_id'])
        for old, new in zip(original, nodes[2:]):
            self.assertEqual({**old, **{k: new[k] for k in ('id', 'group_id', 'x', 'y')}}, new)
        self.assertEqual((text['x'] + card['x'] + card['width']) / 2, paste['x'])
        self.assertEqual((text['y'] + card['y'] + card['height']) / 2, paste['y'])
        self.assertEqual(card['source'], image['source'])
        self.assertEqual(card['crop'], image['crop'])
        self.assertTrue(card['collapsed'])
        self.assertEqual(self.command({'op': 'undo'})['nodes'], before)
        self.assertEqual(self.command({'op': 'redo'})['nodes'], nodes)
        expanded = self.command({'op': 'expand', 'ids': [card['id']]})['nodes'][-1]
        self.assertEqual((expanded['width'], expanded['height']), (14, 8))
        self.assertEqual(self.center(expanded), self.center(card))
        single = self.command({**paste, 'nodes': [original[0]]})['nodes'][-1]
        self.assertNotIn('group_id', single)
        self.assertEqual(self.center(single), (10, -5))

    def test_paste_validates_entire_snapshot_before_commit(self):
        image = self.add_image()
        note = self.add_text()
        paste = {'op': 'paste', 'nodes': [note, image], 'x': 0, 'y': 0}
        for invalid in [
            {'ids': [note['id'], image['id']]}, {'ids': []}, {'nodes': []}, {'x': False},
            {'nodes': [note, {**image, 'text': 'File contents'}]},
            {'nodes': [note, {**image, 'source': {**image['source'], 'path': '/elsewhere'}}]},
            {'nodes': [note, {**image, 'expanded': {'width': -1, 'height': 10}}]},
            {'nodes': [{**note, 'collapsed': True}]},
        ]:
            self.assert_unchanged_after_error({**paste, **invalid})

    def test_powerpoint_slide_is_independent_read_only_board_state(self):
        source = self.root / 'deck.PPTX'
        source.write_bytes(b'original')
        first = self.command({'op': 'add', 'node': {'file': source.name}})['nodes'][0]
        self.assertEqual((first['type'], first['width'], first['height'], first['slide']), ('powerpoint', 24, 20, 1))
        self.assertEqual(first['powerpoint_view'], 'slide')
        self.assertTrue(first['expandable'] and not first['collapsed'])
        second = self.command({'op': 'add', 'node': {'file': source.name, 'slide': 3}})['nodes'][1]
        self.assertEqual(first['source'], second['source'])
        update = {'op': 'update', 'id': first['id']}
        for slide in (True, 0, -1, 2.5, '1', 2**31):
            self.assert_unchanged_after_error({**update, 'changes': {'slide': slide}})
        for changes in ({'page': 2}, {'pdf_view': 'scroll'}, {'powerpoint_view': 'page'}, {'text': 'Edit slide'}):
            self.assert_unchanged_after_error({**update, 'changes': changes})
        self.assert_unchanged_after_error({'op': 'add', 'node': {'type': 'text', 'slide': 1}})
        self.assert_unchanged_after_error({'op': 'add', 'node': {'type': 'text', 'powerpoint_view': 'scroll'}})
        changed = self.command({**update, 'changes': {'slide': 2, 'width': 17, 'powerpoint_view': 'scroll'}})
        self.assertIn('deck.PPTX · slide 2', render_svg(changed))
        self.assertEqual(self.command({'op': 'undo'})['nodes'], [first, second])
        self.command({'op': 'redo'})
        self.command({'op': 'collapse', 'ids': [first['id']]})
        self.command({'op': 'expand', 'ids': [first['id']]})
        restored, other = Store(self.root).get_board('demo')['nodes']
        self.assertEqual((restored['slide'], restored['width'], restored['powerpoint_view']), (2, 17, 'scroll'))
        self.assertEqual(second['powerpoint_view'], 'slide')
        self.assertEqual(other, second)
        self.command({'op': 'remove', 'ids': [first['id'], second['id']]})
        self.assertEqual(source.read_bytes(), b'original')

    def test_old_powerpoint_card_gains_preview_including_history(self):
        path = self.root / 'slides.pptx'
        path.touch()
        with patch('chalkboard.store.OFFICE_SUFFIXES', {}):
            old = self.command({'op': 'add', 'node': {'file': path.name, 'x': 2}})
        card = old['nodes'][0]
        self.assertFalse(card['expandable'])
        board = Store(self.root).get_board('demo')
        self.assertEqual(board['revision'], old['revision'])
        self.assertEqual(board['nodes'], [dict(card, type='powerpoint', expandable=True, slide=1, powerpoint_view='slide')])
        expanded = self.command({'op': 'expand', 'ids': [card['id']]})['nodes'][0]
        self.assertFalse(expanded['collapsed'])
        self.assertEqual(self.center(card), self.center(expanded))
        self.assertEqual((expanded['width'], expanded['height']), (24, 20))
        self.assertEqual(self.command({'op': 'undo'})['nodes'], board['nodes'])
        self.assertEqual(self.command({'op': 'redo'})['nodes'], [expanded])

    def test_pdf_pages_are_independent_board_state(self):
        source = self.root / 'report.PDF'
        source.write_bytes(b'%PDF-1.7')
        first, second = self.command({'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'file': source.name}},
            {'op': 'add', 'node': {'file': source.name, 'page': 3}},
        ]})['nodes']
        self.assertEqual(first['type'], 'pdf')
        self.assertEqual(first['pdf_view'], 'page')
        self.assert_unchanged_after_error({'op': 'add', 'node': {'type': 'text', 'pdf_view': 'scroll'}})
        self.assert_unchanged_after_error({'op': 'update', 'id': first['id'], 'changes': {'pdf_view': 'book'}})
        self.assertFalse(first['collapsed'])
        self.assertTrue(first['expandable'])
        self.assertEqual(first['source'], second['source'])
        for page in (False, 0, -1, 1.5, '2', 2**31):
            self.assert_unchanged_after_error({'op': 'update', 'id': first['id'], 'changes': {'page': page}})
        self.assert_unchanged_after_error({'op': 'add', 'node': {'type': 'text', 'page': 1}})
        self.command({'op': 'update', 'id': first['id'], 'changes': {'page': 2, 'width': 14, 'pdf_view': 'scroll'}})
        self.assertEqual(self.command({'op': 'undo'})['nodes'][0], first)
        self.command({'op': 'redo'})
        self.command({'op': 'collapse', 'ids': [first['id']]})
        expanded, other = self.command({'op': 'expand', 'ids': [first['id']]})['nodes']
        self.assertEqual(expanded['pdf_view'], 'scroll')
        self.assertEqual((expanded['page'], expanded['width'], expanded['height']), (2, 14, first['height']))
        self.assertEqual(other, second)
        self.command({'op': 'remove', 'ids': [first['id'], second['id']]})
        self.assertEqual(source.read_bytes(), b'%PDF-1.7')

    def test_initialization_is_idempotent_and_required(self):
        guide = self.root / '.chalkboard' / 'AGENTS.md'
        packaged_guide = (Path(__file__).resolve().parents[1] / 'chalkboard' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertEqual(guide.read_text(encoding='utf-8'), packaged_guide)
        before = self.store.get_board('demo')
        guide.write_text('Outdated installed guide', encoding='utf-8')
        entry_guides = {
            'CLAUDE.md': 'AGENTS.md',
            'GEMINI.md': './AGENTS.md',
            '.github/copilot-instructions.md': '../AGENTS.md',
        }
        for filename, guide_path in entry_guides.items():
            entry = guide.parent / filename
            self.assertIn(f'@{guide_path}\n', entry.read_text(encoding='utf-8'))
            self.assertEqual((entry.parent / guide_path).resolve(), guide)
            entry.write_text('Outdated entry guide', encoding='utf-8')
        self.store.init()
        self.assertEqual(guide.read_text(encoding='utf-8'), packaged_guide)
        for filename, guide_path in entry_guides.items():
            self.assertIn(f'@{guide_path}\n', (guide.parent / filename).read_text(encoding='utf-8'))
        self.assertEqual(self.store.get_board('demo'), before)
        self.assertEqual([b['name'] for b in self.store.list_boards()], ['demo'])
        other = self.root / 'other'
        other.mkdir()
        with self.assertRaises(ChalkboardError):
            Store(other).create_board('missing-init')
        self.assertFalse((other / '.chalkboard').exists())

    def test_graph_recipes_and_csv_references(self):
        csv = self.root / "sample.csv"
        csv.write_text("day,temp,city\n1,10,A\n2,12,B\n")
        linked = {"kind": "scatter", "x": "day", "y": "temp", "color": "city", "file": csv.name}
        result = self.command({"op": "add", "node": {"type": "graph", "graph": linked}})
        graph = result["nodes"][-1]
        self.assertEqual(graph["graph"], linked)
        self.assertNotIn("rows", graph["graph"])
        update = {"op": "update", "id": graph["id"]}
        for recipe in (dict(linked, file="../sample.csv"), dict(linked, rows=[]),
                       {"kind": "function", "expression": "x", "min": 5, "max": 2},
                       {"kind": "histogram", "rows": [{"a": 1}], "x": "b"}):
            with self.assertRaises(ChalkboardError):
                self.command(dict(update, changes={"graph": recipe}))
        manual = {"kind": "line", "rows": [{"a": 1, "b": 3}], "x": "a", "y": "b"}
        self.command(dict(update, changes={"graph": manual}))
        self.assertEqual(self.store.get_board("demo")["nodes"][0]["graph"], manual)
        self.assertEqual(self.command({"op": "undo"})["nodes"][0]["graph"], linked)
        self.command({"op": "remove", "ids": [graph["id"]]})
        self.assertEqual(csv.read_text(), "day,temp,city\n1,10,A\n2,12,B\n")

    def test_bar_plot_columns_and_csv_link(self):
        csv = self.root / 'totals.csv'
        csv.write_text('site,net\nNorth,5\nSouth,-3\n')
        recipe = dict(kind='bar', x='site', y='net', file=csv.name)
        board = self.command(dict(op='add', node=dict(type='graph', graph=recipe)))
        node = board['nodes'][0]
        self.assertEqual(node['graph'], recipe)
        inline = dict(kind='bar', x='site', y='net', rows=[dict(site='West', net=7)])
        update = dict(op='update', id=node['id'])
        self.command(dict(update, changes=dict(graph=inline)))
        self.assertEqual(self.store.get_board('demo')['nodes'][0]['graph'], inline)
        for invalid in (dict(inline, y='missing'), dict(inline, bins=2), dict(recipe, y='')):
            self.assert_unchanged_after_error(dict(update, changes=dict(graph=invalid)))
        self.assertEqual(self.command(dict(op='undo'))['nodes'][0]['graph'], recipe)

    def test_board_metadata_and_reopen(self):
        initial = self.store.get_board('demo')
        self.assertEqual(initial['description'], '')
        self.assertEqual(initial['nodes'], [])
        self.assertIn('created_at', initial)
        self.assertTrue(initial['id'])
        changed = self.command({'op': 'describe', 'description': 'Revenue and reports'})
        self.assertEqual(changed['id'], initial['id'])
        self.assertGreater(changed['revision'], initial['revision'])
        self.assertEqual(Store(self.root).get_board('demo'), changed)
        metadata = json.loads((self.root / '.chalkboard' / 'boards' / initial['id'] / 'metadata.json').read_text())
        self.assertEqual(metadata['description'], 'Revenue and reports')
        self.assertEqual(metadata['created_at'], initial['created_at'])

    def test_named_boards_are_isolated(self):
        self.store.create_board('other')
        self.add_text()
        self.assertEqual(self.store.get_board('other')['nodes'], [])
        with self.assertRaises(ChalkboardError):
            self.store.create_board('demo')
        with self.assertRaises(ChalkboardError):
            self.store.get_board('does-not-exist')

    def test_text_and_shape_geometry_persists(self):
        text = self.add_text('Unicode: café 你好')
        shape = self.command({'op': 'add', 'node': {
            'type': 'shape', 'shape': 'diamond', 'text': 'Decision',
            'x': -8, 'y': 7, 'width': 5, 'height': 4,
        }})['nodes'][-1]
        reopened = Store(self.root).get_board('demo')
        self.assertEqual(reopened['nodes'], [text, shape])
        self.assertEqual(text['text'], 'Unicode: café 你好')
        self.assertNotEqual(text['id'], shape['id'])

    def test_invalid_geometry_is_rejected_without_mutation(self):
        for field in ('x', 'y', 'width', 'height'):
            for value in (True, False, float('nan'), float('inf'), -float('inf'), '12', None):
                with self.subTest(field=field, value=value):
                    node = {'type': 'text', 'text': 'invalid', 'x': 0, 'y': 0, 'width': 5, 'height': 2}
                    node[field] = value
                    self.assert_unchanged_after_error({'op': 'add', 'node': node})
        for field in ('width', 'height'):
            for value in (0, -1):
                with self.subTest(field=field, value=value):
                    self.assert_unchanged_after_error({'op': 'add', 'node': {
                        'type': 'text', 'text': 'invalid', field: value,
                    }})

    def test_client_supplied_ids_support_dependent_atomic_operations(self):
        first, second = 'node_' + 'a' * 32, 'node_' + 'b' * 32
        result = self.command({'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'id': first, 'type': 'shape', 'text': 'Optimistic frame'}},
            {'op': 'add', 'node': {'id': second, 'type': 'text', 'text': 'Queued label'}},
            {'op': 'update', 'id': first, 'changes': {'x': 12, 'width': 20}},
            {'op': 'remove', 'ids': [second]},
        ]})
        self.assertEqual(len(result['nodes']), 1)
        self.assertEqual(result['nodes'][0]['id'], first)
        self.assertEqual((result['nodes'][0]['x'], result['nodes'][0]['width']), (12, 20))
        self.assertEqual(Store(self.root).get_board('demo')['nodes'], result['nodes'])
        self.assertEqual(self.command({'op': 'undo'})['nodes'], [])
        self.assertEqual(self.command({'op': 'redo'})['nodes'], result['nodes'])

    def test_client_id_validation_and_duplicate_rollback(self):
        valid = 'node_' + 'a1' * 16
        self.add_text('Existing', id=valid)
        for node_id in ('', 'node_123', 'node_' + 'g' * 32, 'node_' + 'a' * 31,
                        'node_' + 'a' * 33, '../node_' + 'a' * 32, 'node_' + 'A' * 32, True, None, 42, [], {}):
            with self.subTest(node_id=node_id):
                self.assert_unchanged_after_error({'op': 'add', 'node': {'id': node_id, 'text': 'Invalid'}})
        self.assert_unchanged_after_error({'op': 'add', 'node': {'id': valid, 'text': 'Duplicate'}})
        self.assert_unchanged_after_error({'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'id': 'node_' + 'b' * 32, 'text': 'Must roll back'}},
            {'op': 'add', 'node': {'id': valid, 'text': 'Duplicate in batch'}},
        ]})
        same = 'node_' + 'c' * 32
        self.assert_unchanged_after_error({'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'id': same, 'text': 'One'}},
            {'op': 'add', 'node': {'id': same, 'text': 'Two'}},
        ]})

    def test_client_id_concurrent_duplicates_commit_only_one_node(self):
        chosen = 'node_' + 'd' * 32
        def add(label):
            try:
                return Store(self.root).command('demo', {'op': 'add', 'node': {'id': chosen, 'text': label}})
            except ChalkboardError as exc:
                return exc
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(add, ('First', 'Second')))
        self.assertEqual(sum(isinstance(result, ChalkboardError) for result in results), 1)
        board = self.store.get_board('demo')
        self.assertEqual(len(board['nodes']), 1)
        self.assertEqual(board['nodes'][0]['id'], chosen)
        self.assertEqual(board['revision'], 1)

    def test_update_validates_and_preserves_node_identity(self):
        node = self.add_text()
        changed = self.command({'op': 'update', 'id': node['id'], 'changes': {
            'text': 'Updated', 'x': -12, 'font_size': 36,
        }})['nodes'][0]
        self.assertEqual(changed['id'], node['id'])
        self.assertEqual(changed['text'], 'Updated')
        self.assertEqual(changed['x'], -12)
        for changes in ({'id': 'forged'}, {'type': 'image'}, {'source': {'path': '/etc/passwd'}},
                        {'width': float('nan')}, {'invented': 'value'}):
            with self.subTest(changes=changes):
                self.assert_unchanged_after_error({'op': 'update', 'id': node['id'], 'changes': changes})

    def test_unknown_commands_and_nodes_do_not_mutate(self):
        for command in ({'op': 'destroy-files'}, {'op': 'update', 'id': 'missing', 'changes': {'x': 3}},
                        {'op': 'transform', 'nodes': [{'id': 'missing', 'x': 2}]},
                        {'op': 'add', 'node': {'type': 'unimplemented'}}):
            with self.subTest(command=command):
                self.assert_unchanged_after_error(command)

    def test_stale_revision_does_not_overwrite(self):
        old_revision = self.store.get_board('demo')['revision']
        self.add_text()
        self.assert_unchanged_after_error({'op': 'describe', 'description': 'stale'},
                                          expected_revision=old_revision)
        current = self.store.get_board('demo')['revision']
        result = self.command({'op': 'describe', 'description': 'current'}, expected_revision=current)
        self.assertEqual(result['description'], 'current')

    def test_batch_is_one_undoable_atomic_transaction(self):
        initial = self.store.get_board('demo')
        added = self.command({'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'type': 'text', 'text': 'One'}},
            {'op': 'add', 'node': {'type': 'shape', 'shape': 'ellipse', 'text': 'Two'}},
        ]})
        self.assertEqual(len(added['nodes']), 2)
        undone = self.command({'op': 'undo'})
        self.assertEqual(undone['nodes'], initial['nodes'])
        redone = self.command({'op': 'redo'})
        self.assertEqual(redone['nodes'], added['nodes'])
        self.assert_unchanged_after_error({'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'type': 'text', 'text': 'must roll back'}},
            {'op': 'update', 'id': 'not-a-node', 'changes': {'x': 5}},
        ]})

    def test_batch_with_no_net_change_preserves_revision_and_redo(self):
        node = self.add_text()
        self.command({'op': 'describe', 'description': 'Can still redo'})
        before = self.command({'op': 'undo'})
        result = self.command({'op': 'batch', 'commands': [
            {'op': 'update', 'id': node['id'], 'changes': {'x': 50}},
            {'op': 'update', 'id': node['id'], 'changes': {'x': node['x']}},
        ]})
        self.assertEqual(result, before)
        self.assertEqual(self.command({'op': 'redo'})['description'], 'Can still redo')

    def test_undo_redo_persists_and_new_command_clears_redo(self):
        node = self.add_text()
        undone = self.command({'op': 'undo'})
        self.assertEqual(undone['nodes'], [])
        self.assertTrue(undone['can_redo'])
        self.store = Store(self.root)
        redone = self.command({'op': 'redo'})
        self.assertEqual(redone['nodes'][0]['id'], node['id'])
        self.command({'op': 'undo'})
        self.add_text('Different')
        self.assertFalse(self.store.get_board('demo')['can_redo'])

    def test_files_are_referenced_without_copying_or_modification(self):
        path = self.root / 'report with spaces 你好.xls'
        original = b'Unique opaque source payload, never copied into board state.'
        path.write_bytes(original)
        first = self.command({'op': 'add', 'node': {'file': str(path), 'x': 1, 'y': 2}})['nodes'][-1]
        second = self.command({'op': 'add', 'node': {'file': str(path), 'x': 8, 'y': 9}})['nodes'][-1]
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(first['source']['path'], second['source']['path'])
        self.assertTrue(first['collapsed'])
        self.assertFalse(first['expandable'])
        self.command({'op': 'transform', 'nodes': [
            {'id': first['id'], 'x': 40, 'y': -20, 'width': 7, 'height': 3},
        ]})
        self.command({'op': 'remove', 'ids': [first['id'], second['id']]})
        self.assertEqual(path.read_bytes(), original)
        for state_file in (self.root / '.chalkboard').rglob('*'):
            if state_file.is_file():
                self.assertNotIn(original, state_file.read_bytes(), str(state_file))

    def test_move_workspace_keeps_local_sources_and_external_targets_distinct(self):
        original = self.root / 'original'
        (original / 'nested').mkdir(parents=True)
        source = original / 'nested' / 'notes.md'
        source.write_text('local')
        external = self.root / 'external.md'
        external.write_text('external')
        store = Store(original)
        store.init()
        store.create_board('board')
        before = store.command('board', {'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'file': str(path)}} for path in (source, 'nested', external)
        ]})
        store.command('board', {'op': 'undo'})
        moved = original.rename(self.root / 'moved')
        store = Store(moved)
        after = store.command('board', {'op': 'redo'})
        local, folder, outside = [n['source'] for n in after['nodes']]
        self.assertEqual(Path(local['path']), (moved / 'nested/notes.md').resolve())
        self.assertEqual(Path(folder['path']), (moved / 'nested').resolve())
        self.assertEqual(Path(outside['path']), external.resolve())
        self.assertEqual(local['id'], before['nodes'][0]['source']['id'])
        duplicate = store.command('board', {'op': 'add', 'node': {'file': 'nested/notes.md'}})
        self.assertEqual(duplicate['nodes'][-1]['source'], local)

    def test_v1_migration_preserves_ids_history_and_backup(self):
        root = self.root / 'old'
        root.mkdir()
        store = Store(root)
        store.directory.mkdir()
        file = root / 'notes.txt'
        file.write_text('before move')
        # The same absolute reference can appear in both history stacks.
        source = {'id': 'source_old', 'name': file.name, 'path': str(file.resolve())}
        def state(x):
            return {'description': '', 'nodes': [{'id': 'node_old', 'type': 'file', 'x': x,
                                                  'source': source, 'collapsed': False, 'expandable': True}]}
        board = dict(state(2), id='board_old', name='old', revision=4, created_at='a', updated_at='b')
        with closing(sqlite3.connect(store.db_path)) as db, db:
            db.execute('PRAGMA user_version = 1')
            db.execute('CREATE TABLE boards (name TEXT PRIMARY KEY, state TEXT, undo TEXT, redo TEXT)')
            db.execute('INSERT INTO boards VALUES (?,?,?,?)', ('old', json.dumps(board),
                       json.dumps([state(1)]), json.dumps([state(3)])))
        with patch.object(store, '_upgrade_v1', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                store.init()
        self.assertEqual(store.get_board('old')['revision'], 4)
        store.init()
        backups = list(store.directory.glob('state-v1-*.sqlite3'))
        self.assertEqual(len(backups), 2)
        with closing(sqlite3.connect(backups[0])) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 1)
            self.assertEqual(json.loads(db.execute('SELECT state FROM boards').fetchone()[0]), board)
        moved = root.rename(self.root / 'new')
        store = Store(moved)
        store.init()
        self.assertEqual(len(list(store.directory.glob('state-v1-*.sqlite3'))), 2)
        self.assertEqual(store.get_board('old')['revision'], 4)
        for op, x in [('redo', 3), ('undo', 2), ('undo', 1)]:
            node = store.command('old', {'op': op})['nodes'][0]
            self.assertEqual(node['x'], x)
            self.assertEqual(node['source']['path'], str((moved / file.name).resolve()))
        added = store.command('old', {'op': 'add', 'node': {'file': file.name}})
        self.assertEqual(added['nodes'][-1]['source']['id'], source['id'])

    def test_existing_card_gains_preview_without_layout_or_revision_change(self):
        path = self.root / 'data.newformat'
        path.write_text('preview')
        old = self.command({'op': 'add', 'node': {'file': path.name, 'x': 8, 'y': 9}})
        card = old['nodes'][0]
        self.assertFalse(card['expandable'])
        with patch('chalkboard.store.TEXT_SUFFIXES', TEXT_SUFFIXES | {'.newformat'}):
            reopened = Store(self.root).get_board('demo')
            self.assertEqual(reopened['revision'], old['revision'])
            self.assertEqual(reopened['nodes'], [dict(card, expandable=True)])
            expanded = self.command({'op': 'expand', 'ids': [card['id']]})['nodes'][0]
            self.assertFalse(expanded['collapsed'])
            self.assertEqual(self.center(expanded), self.center(card))
            self.assertEqual(self.command({'op': 'undo'})['nodes'], reopened['nodes'])

    def test_external_source_reference_and_missing_add(self):
        with tempfile.TemporaryDirectory() as external:
            path = Path(external) / 'outside.txt'
            path.write_text('outside')
            node = self.command({'op': 'add', 'node': {'file': str(path)}})['nodes'][-1]
            self.assertEqual(Path(node['source']['path']), path.resolve())
            self.assertEqual(path.read_text(), 'outside')
        self.assert_unchanged_after_error({'op': 'add', 'node': {'file': str(self.root / 'missing')}})

    def test_source_reference_from_symlinked_directory_is_canonical(self):
        physical = self.root / 'physical'
        physical.mkdir()
        link = self.root / 'alias'
        try:
            link.symlink_to(physical, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        source = link / 'outside.txt'
        source.write_text('source bytes', encoding='utf-8')
        node = self.command({'op': 'add', 'node': {'file': str(source)}})['nodes'][-1]
        self.assertEqual(Path(node['source']['path']), source.resolve())
        self.assertEqual(source.read_text(encoding='utf-8'), 'source bytes')

    def test_folder_and_unsupported_sources_cannot_expand(self):
        folder = self.root / 'folder'
        folder.mkdir()
        folder_node = self.command({'op': 'add', 'node': {'file': str(folder)}})['nodes'][-1]
        self.assertEqual(folder_node['type'], 'folder')
        self.assertTrue(folder_node['collapsed'])
        self.assertFalse(folder_node['expandable'])
        unsupported = self.root / 'checkpoint.pt'
        unsupported.write_bytes(b'opaque')
        file_node = self.command({'op': 'add', 'node': {'file': str(unsupported)}})['nodes'][-1]
        self.assertTrue(file_node['collapsed'])
        self.assertFalse(file_node['expandable'])
        self.assert_unchanged_after_error({'op': 'expand', 'ids': [file_node['id']]})

    def test_collapse_and_moved_expansion_restore_size_and_center(self):
        original = self.add_image()
        collapsed = self.command({'op': 'collapse', 'ids': [original['id']]})['nodes'][0]
        self.assertTrue(collapsed['collapsed'])
        self.assertEqual(self.center(collapsed), self.center(original))
        moved = self.command({'op': 'update', 'id': original['id'], 'changes': {
            'x': collapsed['x'] + 20, 'y': collapsed['y'] - 10, 'font_size': 32,
        }})['nodes'][0]
        expanded = self.command({'op': 'expand', 'ids': [original['id']]})['nodes'][0]
        self.assertFalse(expanded['collapsed'])
        self.assertEqual(expanded['width'], original['width'])
        self.assertEqual(expanded['height'], original['height'])
        self.assertEqual(expanded['font_size'], moved['font_size'])
        self.assertEqual(self.center(expanded), self.center(moved))

    def test_auto_collapse_uses_world_units_and_never_auto_expands(self):
        original = self.add_image(width=6, height=6)
        at_boundary = self.command({'op': 'transform', 'nodes': [{
            'id': original['id'], 'x': 0, 'y': 0, 'width': 1, 'height': 1,
        }]})['nodes'][0]
        self.assertFalse(at_boundary['collapsed'])
        collapsed = self.command({'op': 'transform', 'nodes': [{
            'id': original['id'], 'x': 0, 'y': 0, 'width': .5, 'height': .5,
        }]})['nodes'][0]
        self.assertTrue(collapsed['collapsed'])
        resized = self.command({'op': 'transform', 'nodes': [{
            'id': original['id'], 'x': 10, 'y': 20, 'width': 20, 'height': 20,
        }]})['nodes'][0]
        self.assertTrue(resized['collapsed'])
        expanded = self.command({'op': 'expand', 'ids': [original['id']]})['nodes'][0]
        self.assertFalse(expanded['collapsed'])
        self.assertEqual((expanded['width'], expanded['height']), (1, 1))
        self.assertEqual(self.center(expanded), self.center(resized))

    def test_image_defaults_fit_oriented_pixels_and_preserve_explicit_geometry(self):
        def add(file, **options):
            return self.command({'op': 'add', 'node': {'file': file, **options}})['nodes'][-1]

        for filename, size in [('wide.png', (300, 100)), ('tall.bmp', (40, 80)),
                               ('square.gif', (45, 45)), ('panorama.webp', (400, 20))]:
            with self.subTest(filename=filename):
                Image.new('RGB', size).save(self.root / filename)
                node = add(filename)
                self.assertFalse(node['collapsed'])
                self.assertAlmostEqual(node['width'] / node['height'], size[0] / size[1])
                self.assertEqual((node['x'], node['y']), (0, 0))

        rotated = Image.new('RGB', (120, 80))
        exif = rotated.getexif()
        exif[274] = 6
        rotated.save(self.root / 'rotated.JPG', exif=exif.tobytes())
        portrait = add('rotated.JPG', height=12)
        self.assertEqual((portrait['width'], portrait['height']), (8, 12))
        cropped = add('rotated.JPG', width=8, crop={'x': 0, 'y': 0, 'width': 1, 'height': .5})
        self.assertEqual((cropped['width'], cropped['height']), (8, 6))
        explicit = add('rotated.JPG', width=10, height=8)
        self.assertEqual((explicit['width'], explicit['height']), (10, 8))
        self.assertEqual(Store(self.root).get_board('demo')['nodes'][-1], explicit)
        self.assert_unchanged_after_error({'op': 'add', 'node': {'file': 'wide.png', 'height': 100000}})

    def test_unreadable_image_keeps_a_reference_and_fallback_frame(self):
        (self.root / 'broken.heic').write_bytes(b'bad data')
        node = self.command({'op': 'add', 'node': {'file': 'broken.heic'}})['nodes'][0]
        self.assertEqual((node['type'], node['width'], node['height']), ('image', 10, 8))

    def test_image_resize_preserves_ratio_with_one_dimension(self):
        original = self.add_image(width=10, height=5)
        resized = self.command({'op': 'update', 'id': original['id'], 'changes': {'width': 20}})['nodes'][0]
        self.assertEqual((resized['width'], resized['height']), (20, 10))
        self.assert_unchanged_after_error({'op': 'update', 'id': original['id'], 'changes': {
            'width': 20, 'height': 20,
        }})

    def test_video_resize_preserves_ratio(self):
        (self.root / 'clip.mp4').touch()
        node = self.command({'op': 'add', 'node': {'file': 'clip.mp4'}})['nodes'][0]
        resized = self.command({'op': 'update', 'id': node['id'], 'changes': {'height': 18}})['nodes'][0]
        self.assertEqual((resized['width'], resized['height']), (32, 18))
        self.assert_unchanged_after_error({'op': 'update', 'id': node['id'], 'changes': {
            'width': 20, 'height': 20,
        }})

    def test_derived_image_dimensions_cannot_exceed_geometry_limits(self):
        original = self.add_image(width=10000, height=1)
        self.assert_unchanged_after_error({'op': 'update', 'id': original['id'], 'changes': {
            'height': 100000,
        }})

    def test_revision_type_validation_rejects_booleans(self):
        for revision in (True, False, 0.0, '0'):
            with self.subTest(revision=revision):
                self.assert_unchanged_after_error({'op': 'describe', 'description': 'invalid'},
                                                  expected_revision=revision)

    def test_invalid_board_names_cannot_escape_board_directory(self):
        for name in ('', '../escape', '/absolute', '..', 'a/b', 'a\\b'):
            with self.subTest(name=name):
                with self.assertRaises(ChalkboardError):
                    self.store.create_board(name)
        self.assertEqual([b['name'] for b in self.store.list_boards()], ['demo'])

    def test_numeric_style_validation(self):
        node = self.add_text()
        for field in ('font_size', 'stroke_width'):
            for value in (True, float('nan'), float('inf'), -1, '24'):
                with self.subTest(field=field, value=value):
                    self.assert_unchanged_after_error({'op': 'update', 'id': node['id'],
                                                       'changes': {field: value}})

    def test_crop_changes_only_presentation_and_rejects_out_of_bounds(self):
        node = self.add_image()
        crop = {'x': .1, 'y': .2, 'width': .5, 'height': .6}
        updated = self.command({'op': 'update', 'id': node['id'], 'changes': {'crop': crop}})['nodes'][0]
        self.assertEqual(updated['crop'], crop)
        self.assertEqual((self.root / 'image.png').read_bytes(), PNG)
        for invalid in ({'x': .8, 'y': 0, 'width': .5, 'height': 1},
                        {'x': 0, 'y': 0, 'width': 0, 'height': 1},
                        {'x': 0, 'width': 1, 'height': 1}):
            with self.subTest(crop=invalid):
                self.assert_unchanged_after_error({'op': 'update', 'id': node['id'],
                                                   'changes': {'crop': invalid}})

    def test_changed_crop_can_atomically_reframe_and_undo_without_writing_source(self):
        node = self.add_image(width=10, height=6)
        crop = {'x': .1, 'y': .2, 'width': .5, 'height': .6}
        framed = self.command({'op': 'update', 'id': node['id'], 'changes': {
            'crop': crop, 'x': 20, 'y': 30, 'width': .5, 'height': 2,
        }})['nodes'][0]
        self.assertEqual((framed['x'], framed['y'], framed['width'], framed['height']), (20, 30, .5, 2))
        self.assertEqual(framed['crop'], crop)
        self.assertFalse(framed['collapsed'])
        self.assertEqual((self.root/'image.png').read_bytes(), PNG)
        self.assertEqual(self.command({'op': 'undo'})['nodes'][0], node)
        self.assertEqual(self.command({'op': 'redo'})['nodes'][0], framed)
        self.assert_unchanged_after_error({'op': 'update', 'id': node['id'], 'changes': {
            'crop': crop, 'width': 4, 'height': 4,
        }})

    def test_crop_reframe_invalid_values_roll_back_geometry_and_crop(self):
        node = self.add_image(width=10, height=6)
        for changes in (
            {'crop': {'x': .8, 'y': .2, 'width': .5, 'height': .5}, 'x': 100, 'width': 4, 'height': 2},
            {'crop': {'x': 0, 'y': 0, 'width': .5, 'height': .5}, 'x': 100, 'width': .009, 'height': 2},
            {'crop': {'x': 0, 'y': 0, 'width': .5, 'height': .5}, 'x': 100, 'width': 4, 'height': float('inf')},
            {'crop': {'x': 0, 'y': 0, 'width': 1, 'height': 1}, 'x': 100, 'width': 4, 'height': 4},
        ):
            with self.subTest(changes=changes):
                self.assert_unchanged_after_error({'op': 'update', 'id': node['id'], 'changes': changes})
        cropped = self.command({'op': 'update', 'id': node['id'], 'changes': {
            'crop': {'x': .1, 'y': .1, 'width': .6, 'height': .6},
        }})['nodes'][0]
        self.assertEqual((cropped['x'], cropped['y'], cropped['width'], cropped['height']),
                         (node['x'], node['y'], node['width'], node['height']))

    def test_group_and_ungroup_preserve_content_and_geometry(self):
        first = self.add_text('First')
        second = self.add_text('Second', x=20)
        grouped = self.command({'op': 'group', 'ids': [first['id'], second['id']]})['nodes']
        self.assertTrue(grouped[0]['group_id'])
        self.assertEqual(grouped[0]['group_id'], grouped[1]['group_id'])
        ungrouped = self.command({'op': 'ungroup', 'ids': [first['id'], second['id']]})['nodes']
        self.assertTrue(all(not n.get('group_id') for n in ungrouped))
        self.assertEqual([(n['x'], n['y'], n['text']) for n in ungrouped],
                         [(n['x'], n['y'], n['text']) for n in [first, second]])

    def test_transform_rejects_partial_invalid_selection(self):
        first = self.add_text('First')
        second = self.add_text('Second')
        self.assert_unchanged_after_error({'op': 'transform', 'nodes': [
            {'id': first['id'], 'x': 100, 'y': 100, 'width': 2, 'height': 2},
            {'id': second['id'], 'x': 200, 'y': 200, 'width': -1, 'height': 2},
        ]})

    def test_style_channels_are_independent_and_legacy_color_still_works(self):
        shape = self.command({'op': 'add', 'node': {'type': 'shape', 'text': 'Label'}})['nodes'][-1]
        changed = self.command({'op': 'update', 'id': shape['id'], 'changes': {
            'font_color': '#cd4237', 'border_color': '#b65e3c', 'fill': '#e8bc42',
            'horizontal_align': 'right', 'vertical_align': 'bottom',
        }})['nodes'][-1]
        self.assertEqual((changed['font_color'], changed['border_color'], changed['fill']),
                         ('#cd4237', '#b65e3c', '#e8bc42'))
        changed = self.command({'op': 'update', 'id': shape['id'], 'changes': {'font_color': '#ffffff'}})['nodes'][-1]
        self.assertEqual(changed['border_color'], '#b65e3c')
        self.assertEqual(changed['fill'], '#e8bc42')
        changed = self.command({'op': 'update', 'id': shape['id'], 'changes': {'color': '#123456'}})['nodes'][-1]
        self.assertEqual((changed['font_color'], changed['border_color']), ('#123456', '#123456'))
        self.assertEqual(changed['fill'], '#e8bc42')
        self.assertEqual((changed['horizontal_align'], changed['vertical_align']), ('right', 'bottom'))
        self.assertEqual(Store(self.root).get_board('demo')['nodes'][-1], changed)

    def test_node_formatting_history_and_legacy_defaults(self):
        before = self.command({'op':'add', 'node':{'type':'shape', 'fill':'transparent'}})
        self.assertEqual(Store(self.root).get_board('demo'), before)
        rectangle = before['nodes'][0]
        styles = {'bold':True, 'italic':True, 'underline':True, 'strikethrough':True,
                  'rounded':True, 'border_style':'dotted'}
        changed = self.command({'op':'update', 'id':rectangle['id'], 'changes':styles})['nodes'][0]
        self.assertEqual(changed, {**rectangle, **styles})
        self.assertEqual(self.command({'op':'undo'})['nodes'], [rectangle])
        self.assertEqual(self.command({'op':'redo'})['nodes'], [changed])
        for kind in ('ellipse', 'diamond'):
            other = self.command({'op':'update', 'id':rectangle['id'], 'changes':{
                'shape':kind, 'border_style':'dashed'}})['nodes'][0]
            self.assertNotIn('rounded', other)
            self.assertEqual(other['border_style'], 'dashed')
            self.assert_unchanged_after_error({'op':'update', 'id':other['id'], 'changes':{'rounded':True}})
        restored = self.command({'op':'update', 'id':rectangle['id'], 'changes':{
            'rounded':True, 'shape':'rectangle'}})['nodes'][0]
        self.assertTrue(restored['rounded'])
        self.assertEqual(restored['fill'], 'transparent')

    def test_shape_fill_history_and_paste(self):
        before = self.command({'op': 'add', 'node': {'type': 'shape', 'fill': '#fc9'}})
        original = before['nodes'][0]
        self.assertNotIn('fill_style', original)
        self.assertNotIn('paper_grain', original)
        reopened = Store(self.root)
        reopened.init()
        self.assertEqual(reopened.get_board('demo'), before)
        update = {'op': 'update', 'id': original['id']}
        settings = {'fill_style': 'cardstock', 'fill': '#fadbd9'}
        paper = self.command({**update, 'changes': settings})['nodes'][0]
        self.assertEqual(paper, {**original, **settings})
        self.assertEqual(reopened.get_board('demo')['nodes'], [paper])
        self.assertEqual(self.command({'op': 'undo'})['nodes'], [original])
        self.assertEqual(self.command({'op': 'redo'})['nodes'], [paper])
        pasted = self.command({'op': 'paste', 'nodes': [paper], 'x': 8, 'y': 4})['nodes'][-1]
        self.assertNotEqual(pasted['id'], paper['id'])
        for key, value in settings.items():
            self.assertEqual(pasted[key], value)
        for style in ('striped', 'solid'):
            changed = self.command({**update, 'changes': {'fill_style': style}})['nodes'][0]
            self.assertEqual(changed, {**paper, 'fill_style': style})

    def test_retired_grain_is_ignored_on_load_undo_and_copy(self):
        before = self.command({'op': 'add', 'node': {'type': 'shape', 'fill_style': 'cardstock'}})
        with closing(sqlite3.connect(self.store.db_path)) as conn, conn:
            state = json.loads(conn.execute("SELECT state FROM boards WHERE name='demo'").fetchone()[0])
            state['nodes'][0]['paper_grain'] = 90
            conn.execute("UPDATE boards SET state=? WHERE name='demo'", (json.dumps(state),))
        self.assertEqual(self.store.get_board('demo'), before)
        self.command({'op': 'remove', 'ids': [before['nodes'][0]['id']]})
        restored = self.command({'op': 'undo'})['nodes']
        self.assertEqual(restored, before['nodes'])
        pasted = self.command({'op': 'paste', 'nodes': restored, 'x': 1, 'y': 1})['nodes'][-1]
        self.assertNotIn('paper_grain', pasted)
        self.assertEqual(pasted['fill_style'], 'cardstock')

    def test_shape_fill_validation(self):
        self.assert_unchanged_after_error({'op': 'add', 'node': {'type': 'text', 'fill_style': 'striped'}})
        node = self.command({'op': 'add', 'node': {'type': 'shape'}})['nodes'][-1]
        for value in ('stripe', [], None):
            with self.subTest(value=value), self.assertRaises(ChalkboardError) as error:
                self.command({'op': 'update', 'id': node['id'], 'changes': {'fill_style': value}})
            self.assertEqual(error.exception.code, 'INVALID_NODE')
        self.assert_unchanged_after_error({'op': 'update', 'id': node['id'], 'changes': {'paper_grain': 12}})

    def test_style_validation_and_transparency(self):
        text = self.add_text()
        for changes in ({'rounded':True}, {'bold':1}, {'italic':'true'}, {'underline':None},
                        {'strikethrough':[]}, {'border_style':'double'}):
            self.assert_unchanged_after_error({'op':'update', 'id':text['id'], 'changes':changes})
        for changes in ({'rounded':'yes'}, {'rounded':True,'shape':'diamond'}):
            self.assert_unchanged_after_error({'op':'add','node':{'type':'shape', **changes}})
        image = self.add_image()
        for changes in ({'bold':True}, {'border_style':'dashed'}, {'rounded':False}):
            self.assert_unchanged_after_error({'op':'update','id':image['id'],'changes':changes})
        self.assertEqual((text['horizontal_align'], text['vertical_align']), ('left', 'top'))
        updated = self.command({'op': 'update', 'id': text['id'], 'changes': {
            'border_color': 'transparent', 'fill': 'transparent',
        }})['nodes'][0]
        self.assertEqual(updated['border_color'], 'transparent')
        for changes in ({'font_color': 'transparent'}, {'border_color': 'red'},
                        {'horizontal_align': 'middle'}, {'vertical_align': 'center'},
                        {'font_color': None}, {'vertical_align': True}):
            with self.subTest(changes=changes):
                self.assert_unchanged_after_error({'op': 'update', 'id': text['id'], 'changes': changes})

    def test_nonimage_resizing_has_independent_width_and_height(self):
        text = self.add_text(width=10, height=2)
        updated = self.command({'op': 'update', 'id': text['id'], 'changes': {
            'width': 4, 'height': 9,
        }})['nodes'][0]
        self.assertEqual((updated['width'], updated['height']), (4, 9))
        self.assertEqual(updated['font_size'], text['font_size'])

    def test_reorder_preserves_relative_order_and_is_undoable(self):
        for label in 'ABCDE':
            self.add_text(label)
        original = self.store.get_board('demo')['nodes']
        ids = {n['text']: n['id'] for n in original}
        for direction, expected in [('front', 'ACEBD'), ('back', 'BDACE'),
                                    ('up', 'ACBED'), ('down', 'BADCE')]:
            with self.subTest(direction=direction):
                changed = self.command({'op': 'reorder', 'ids': [ids['D'], ids['B']], 'direction': direction})
                self.assertEqual(''.join(n['text'] for n in changed['nodes']), expected)
                self.assertEqual({n['id']: n for n in changed['nodes']}, {n['id']: n for n in original})
                self.assertEqual(self.command({'op': 'undo'})['nodes'], original)
                self.assertEqual(self.command({'op': 'redo'})['nodes'], changed['nodes'])
                self.command({'op': 'undo'})
        self.assert_unchanged_after_error({'op': 'reorder', 'ids': [ids['A']], 'direction': 'sideways'})

    def test_concurrent_writers_do_not_lose_committed_nodes(self):
        def add(index):
            return Store(self.root).command('demo', {'op': 'add', 'node': {
                'type': 'text', 'text': f'node-{index}', 'x': index, 'y': 0,
            }})
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(add, range(18)))
        board = self.store.get_board('demo')
        self.assertEqual({n['text'] for n in board['nodes']}, {f'node-{i}' for i in range(18)})
        self.assertEqual(len({n['id'] for n in board['nodes']}), 18)


if __name__ == '__main__':
    unittest.main()
