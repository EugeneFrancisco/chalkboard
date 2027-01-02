"""Command-line integration exercises the same persisted boards as the viewer."""

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from chalkboard.store import Store


REPO = Path(__file__).resolve().parents[1]
LAUNCHER = REPO / 'bin' / 'chalkboard'


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_cli(self, *arguments, expected=0, input=None):
        result = subprocess.run([sys.executable, str(LAUNCHER), '-C', str(self.root),
                                 '--json', *arguments], cwd=self.root,
                                text=True, input=input, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(payload['ok'], expected == 0, payload)
        return payload.get('data') if expected == 0 else payload['error']

    def initialize(self):
        self.run_cli('init')
        self.run_cli('new', 'demo', '--no-open')

    def test_launcher_without_photo_dependencies(self):
        # -S simulates a launcher whose Python cannot see the user's pip packages.
        def launch(*args):
            result = subprocess.run([sys.executable, '-S', str(LAUNCHER), '--json', *args],
                                    cwd=self.root, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            return json.loads(result.stdout)['data']

        launch('init')
        launch('new', 'demo', '--no-open')
        shutil.copyfile(REPO / 'tests/fixtures/demo/sample-files/dog.jpg', self.root / 'photo.jpg')
        node = launch('nodes', 'add', '--board', 'demo', '--file', 'photo.jpg')['node']
        self.assertEqual(node['type'], 'image')
        snapshot = launch('snapshot', '--board', 'demo')
        self.assertTrue(snapshot['nodes'][0]['source']['exists'])

    def test_initialization_lifecycle_and_explicit_board_selection(self):
        error = self.run_cli('ls', expected=1)
        self.assertEqual(error['code'], 'NOT_INITIALIZED')
        self.initialize()
        self.run_cli('init')
        boards = self.run_cli('ls')
        self.assertEqual([b['name'] for b in boards], ['demo'])
        error = self.run_cli('nodes', 'list', expected=1)
        self.assertEqual(error['code'], 'BOARD_REQUIRED')
        self.assertEqual(self.run_cli('nodes', 'list', '--board', 'demo'), [])
        error = self.run_cli('new', 'demo', '--no-open', expected=1)
        self.assertEqual(error['code'], 'BOARD_EXISTS')

    @unittest.skipUnless(shutil.which('git'), 'Git is required to verify ignore behavior')
    def test_init_keeps_workspace_state_out_of_git(self):
        def git(*args):
            return subprocess.check_output(['git', *args], cwd=self.root, text=True)

        self.initialize()
        bundle = self.root / '.chalkboard'
        self.assertFalse((self.root / '.gitignore').exists())
        (bundle / 'runtime').mkdir()
        (bundle / 'runtime' / 'preview.json').write_text('test')
        git('init', '-q')
        (self.root / 'notes.md').write_text('project file')
        git('add', '.')
        self.assertEqual(git('ls-files').splitlines(), ['notes.md'])

    def test_reinit_restores_ignore_rules_and_preserves_project_files_and_legacy_guides(self):
        project = self.root / '.gitignore'
        project.write_text('build/\n')
        (self.root / 'AGENTS.md').write_text('project instructions')
        self.initialize()
        self.run_cli('nodes', 'add', '--board', 'demo', '--text', 'Keep this')
        before = self.run_cli('snapshot', '--board', 'demo')
        bundle = self.root / '.chalkboard'
        guides = [bundle / name for name in ('AGENTS.md', 'CLAUDE.md', 'GEMINI.md',
                                             '.github/copilot-instructions.md')]
        for path in guides:
            self.assertFalse(path.exists())
            path.parent.mkdir(exist_ok=True)
            path.write_text('custom instructions')
        ignore = bundle / '.gitignore'
        ignore.unlink()
        self.run_cli('init')
        self.assertEqual(ignore.read_text(), '*\n')
        for path in guides:
            self.assertEqual(path.read_text(), 'custom instructions', path)
        ignore.write_text('*\n!shared.txt\n')
        self.run_cli('init')
        self.assertEqual(ignore.read_text(), '*\n!shared.txt\n')
        self.assertEqual(project.read_text(), 'build/\n')
        self.assertEqual((self.root / 'AGENTS.md').read_text(), 'project instructions')
        self.assertEqual(self.run_cli('snapshot', '--board', 'demo'), before)

    def test_invalid_open_options_do_not_create_a_board(self):
        self.run_cli('init')
        error = self.run_cli('new', 'must-not-exist', expected=1)
        self.assertEqual(error['code'], 'INVALID_OPTION')
        self.assertEqual(self.run_cli('ls'), [])
        error = self.run_cli('new', 'also-must-not-exist', '--no-open', '--port', '-1', expected=1)
        self.assertEqual(error['code'], 'INVALID_PORT')
        self.assertEqual(self.run_cli('ls'), [])

    def test_missing_board_cannot_start_a_viewer(self):
        self.run_cli('init')
        error = self.run_cli('view', 'missing', '--background', '--port', '0', expected=1)
        self.assertEqual(error['code'], 'BOARD_NOT_FOUND')
        self.assertFalse((self.root / '.chalkboard' / 'runtime').exists())

    def test_node_commands_and_file_source_preservation(self):
        self.initialize()
        source = self.root / 'data.txt'
        source.write_text('underlying source')
        added = self.run_cli('nodes', 'add', '--board', 'demo', '--file', 'data.txt', '--x', '4', '--y', '-5')
        node_id = added['node']['id']
        moved = self.run_cli('nodes', 'move', '--board', 'demo', '--id', node_id, '--x', '20', '--y', '30')
        self.assertEqual((moved['node']['x'], moved['node']['y']), (20, 30))
        resized = self.run_cli('nodes', 'resize', '--board', 'demo', '--id', node_id, '--width', '10', '--height', '6')
        self.assertEqual((resized['node']['width'], resized['node']['height']), (10, 6))
        self.run_cli('nodes', 'remove', '--board', 'demo', '--id', node_id)
        self.assertEqual(self.run_cli('nodes', 'list', '--board', 'demo'), [])
        self.assertEqual(source.read_text(), 'underlying source')

    def test_snapshot_recovers_an_offline_move_without_a_viewer(self):
        self.initialize()
        source = self.root / 'data.txt'
        source.write_text('example')
        node = self.run_cli('nodes', 'add', '--board', 'demo', '--file', source.name)['node']
        folder = self.root / 'archive'
        folder.mkdir()
        moved = source.rename(folder / source.name)
        snapshot = self.run_cli('snapshot', '--board', 'demo')
        recovered = snapshot['nodes'][0]
        self.assertEqual(snapshot['revision'], 1)
        self.assertEqual(recovered['id'], node['id'])
        self.assertEqual(recovered['source']['id'], node['source']['id'])
        self.assertEqual(recovered['source']['path'], str(moved.resolve()))
        self.assertTrue(recovered['source']['exists'])

    def test_text_shape_update_and_undo_redo(self):
        self.initialize()
        text = self.run_cli('nodes', 'add', '--board', 'demo', '--text', 'Hello')
        shape = self.run_cli('nodes', 'add', '--board', 'demo', '--shape', 'diamond', '--label', 'Question')
        self.assertEqual(shape['node']['shape'], 'diamond')
        updated = self.run_cli('nodes', 'update', '--board', 'demo', '--id', text['node']['id'],
                               '--changes', '{"text":"Updated","font_size":32}')
        self.assertEqual(updated['node']['text'], 'Updated')
        self.assertEqual(self.run_cli('undo', '--board', 'demo')['nodes'][0]['text'], 'Hello')
        self.assertEqual(self.run_cli('redo', '--board', 'demo')['nodes'][0]['text'], 'Updated')

    def test_layer_command_preserves_selected_order_and_undo(self):
        self.initialize()
        added = [self.run_cli('nodes', 'add', '--board', 'demo', '--text', label)['node'] for label in 'ABCD']
        result = self.run_cli('nodes', 'reorder', '--board', 'demo', '--id', added[2]['id'], added[0]['id'],
                              '--direction', 'front')
        self.assertEqual(''.join(n['text'] for n in result['nodes']), 'BDAC')
        restored = self.run_cli('undo', '--board', 'demo')
        self.assertEqual([n['id'] for n in restored['nodes']], [n['id'] for n in added])

    def test_description_and_snapshot_round_trip(self):
        self.initialize()
        self.assertEqual(self.run_cli('describe', '--board', 'demo')['description'], '')
        self.run_cli('describe', '--board', 'demo', 'Board about revenue')
        self.run_cli('nodes', 'add', '--board', 'demo', '--text', '<unsafe & text>')
        snapshot = self.run_cli('snapshot', '--board', 'demo')
        self.assertEqual(snapshot['description'], 'Board about revenue')
        self.assertEqual(snapshot['coordinates']['unit'], 'lattice')
        output = self.root / 'snapshot.json'
        self.run_cli('snapshot', '--board', 'demo', '--output', str(output))
        self.assertEqual(json.loads(output.read_text()), snapshot)
        svg = self.root / 'snapshot.svg'
        self.run_cli('snapshot', '--board', 'demo', '--output', str(svg))
        parsed = ET.fromstring(svg.read_text())
        self.assertEqual(parsed.tag, '{http://www.w3.org/2000/svg}svg')
        self.assertNotIn('id="dots"', svg.read_text(encoding='utf-8'))
        self.assertIn('<unsafe & text>', ''.join(parsed.itertext()))

    def test_snapshot_refuses_overwriting_existing_files_or_bundle_content(self):
        self.initialize()
        source = self.root / 'data.json'
        source.write_text('{"original":true}')
        self.run_cli('nodes', 'add', '--board', 'demo', '--file', str(source))
        error = self.run_cli('snapshot', '--board', 'demo', '--output', str(source), expected=1)
        self.assertEqual(error['code'], 'INVALID_OUTPUT')
        self.assertEqual(source.read_text(), '{"original":true}')
        error = self.run_cli('snapshot', '--board', 'demo', '--output',
                             str(self.root / '.chalkboard' / 'export.svg'), expected=1)
        self.assertEqual(error['code'], 'INVALID_OUTPUT')
        output = self.root / 'existing.svg'
        output.write_text('existing content')
        self.run_cli('snapshot', '--board', 'demo', '--output', str(output), expected=1)
        self.assertEqual(output.read_text(), 'existing content')
        error = self.run_cli('snapshot', '--board', 'demo', '--output', str(self.root / 'unsupported.png'), expected=1)
        self.assertEqual(error['code'], 'UNSUPPORTED_FORMAT')

    def test_batch_input_from_stdin_and_file_with_stale_revision(self):
        self.initialize()
        command = {'op': 'batch', 'commands': [
            {'op': 'add', 'node': {'type': 'text', 'text': 'One'}},
            {'op': 'add', 'node': {'type': 'shape', 'shape': 'ellipse'}},
        ]}
        result = self.run_cli('command', '--board', 'demo', '-', input=json.dumps(command))
        self.assertEqual(len(result['nodes']), 2)
        file = self.root / 'command.json'
        file.write_text(json.dumps({'op': 'describe', 'description': 'from file'}))
        result = self.run_cli('command', '--board', 'demo', '@' + str(file))
        self.assertEqual(result['description'], 'from file')
        error = self.run_cli('command', '--board', 'demo', '{"op":"describe","description":"stale"}',
                             '--expected-revision', '0', expected=1)
        self.assertEqual(error['code'], 'STALE_REVISION')
        self.assertEqual(Store(self.root).get_board('demo')['description'], 'from file')

    def test_invalid_json_is_structured_and_does_not_change_board(self):
        self.initialize()
        for payload in ('{', '{"op":"add","node":{"width":NaN}}', 'null', '[]'):
            with self.subTest(payload=payload):
                error = self.run_cli('command', '--board', 'demo', payload, expected=1)
                self.assertTrue(error['code'])
                self.assertTrue(error['message'])
        self.assertEqual(self.run_cli('nodes', 'list', '--board', 'demo'), [])

    def test_svg_snapshot_preserves_shape_and_text_styles(self):
        self.initialize()
        nodes = [
            {'type':'shape', 'rounded':True, 'border_style':'dashed', 'text':'Label', 'bold':True, 'font_family':'Excalifont'},
            {'type':'shape', 'shape':'ellipse', 'border_style':'dotted', 'fill':'#fc9', 'fill_style':'striped'},
            {'type':'shape', 'shape':'diamond', 'border_style':'dashed', 'fill':'#abcdef80', 'fill_style':'cardstock'},
            {'type':'text', 'text':'Note', 'italic':True, 'underline':True, 'strikethrough':True, 'font_family':'Excalifont'},
        ]
        batch = {'op':'batch', 'commands':[{'op':'add', 'node':node} for node in nodes]}
        result = self.run_cli('command', '--board', 'demo', '-', input=json.dumps(batch))
        self.assertEqual(result['nodes'][0]['fill'], '#ffffff')
        output = self.root / 'styles.svg'
        self.run_cli('snapshot', '--board', 'demo', '--output', str(output))
        svg = ET.parse(output)
        rect = svg.find('.//{*}rect[@stroke-dasharray]')
        self.assertGreater(float(rect.get('rx')), 0)
        self.assertEqual(rect.get('stroke-dasharray'), '8 6')
        ellipse = svg.find('.//{*}ellipse')
        self.assertEqual(ellipse.get('stroke-linecap'), 'round')
        stripes = svg.find('.//{*}pattern')
        self.assertEqual(ellipse.get('fill'), f"url(#{stripes.get('id')})")
        self.assertEqual(stripes.get('patternTransform'), 'rotate(45)')
        self.assertEqual(stripes.find('{*}rect').get('fill'), '#fc9')
        self.assertEqual(svg.find('.//{*}polygon').get('fill'), '#abcdef80')
        self.assertEqual(svg.find('.//{*}polygon').get('stroke-dasharray'), '8 6')
        label, note = svg.findall('.//{*}text')
        self.assertEqual([label.get('font-family'), note.get('font-family')], ['Excalifont'] * 2)
        face = (REPO / 'chalkboard/web/vendor/Excalifont-Regular.woff2').read_bytes()
        self.assertEqual(output.read_bytes().count(b'data:font/woff2;base64,' + base64.b64encode(face)), 1)
        self.assertEqual(label.get('font-weight'), 'bold')
        self.assertEqual(note.get('font-style'), 'italic')
        self.assertEqual(note.get('text-decoration'), 'underline line-through')

    def test_text_resize_wraps_svg_without_changing_source_label(self):
        self.initialize()
        note = {'type': 'text', 'text': 'First second third fourth fifth', 'auto_size': True}
        board = self.run_cli('command', '--board', 'demo', json.dumps({'op': 'add', 'node': note}))
        node = self.run_cli('nodes', 'resize', '--board', 'demo', '--id', board['nodes'][0]['id'],
                            '--width', '5', '--height', '2')['node']
        self.assertFalse(node['auto_size'])
        self.assertEqual(node['text'], note['text'])
        self.assertEqual(node['font_size'], 24)
        output = self.root / 'wrapped.svg'
        self.run_cli('snapshot', '--board', 'demo', '--output', str(output))
        labels = ET.parse(output).findall('.//{*}text')
        self.assertNotIn(b'data:font/woff2', output.read_bytes())
        self.assertGreater(len(labels), 1)
        self.assertEqual(' '.join(row.text for row in labels), note['text'])
        self.assertLess(float(labels[0].get('font-size')), 24)
        self.assertLess(float(labels[-1].get('y')), 48)

    def test_svg_snapshot_sanitizes_xml_control_characters(self):
        self.initialize()
        self.run_cli('nodes', 'add', '--board', 'demo', '--text', 'Visible\x01text\x0bnext <&>')
        output = self.root / 'controls.svg'
        self.run_cli('snapshot', '--board', 'demo', '--output', str(output))
        parsed = ET.fromstring(output.read_text())
        text = ''.join(parsed.itertext())
        self.assertIn('Visible', text)
        self.assertIn('next <&>', text)

    def test_cropped_image_svg_export_cannot_reveal_uncropped_content(self):
        self.initialize()
        source = self.root / 'private-image.png'
        source.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aY1cAAAAASUVORK5CYII='))
        added = self.run_cli('nodes', 'add', '--board', 'demo', '--file', str(source))
        crop = {'x': .25, 'y': .25, 'width': .5, 'height': .5}
        self.run_cli('nodes', 'update', '--board', 'demo', '--id', added['node']['id'],
                     '--changes', json.dumps({'crop': crop}))
        output = self.root / 'cropped.svg'
        error = self.run_cli('snapshot', '--board', 'demo', '--output', str(output), expected=1)
        self.assertTrue(error['code'])
        self.assertFalse(output.exists())
        snapshot = self.run_cli('snapshot', '--board', 'demo')
        self.assertEqual(snapshot['nodes'][0]['crop'], crop)

    @unittest.skipUnless(hasattr(os, 'symlink'), 'Symlink test needs filesystem support')
    def test_snapshot_does_not_follow_dangling_output_symlink(self):
        self.initialize()
        link = self.root / 'output.svg'
        target = self.root / 'unintended.svg'
        try:
            link.symlink_to(target)
        except OSError as error:
            self.skipTest(str(error))
        error = self.run_cli('snapshot', '--board', 'demo', '--output', str(link), expected=1)
        self.assertTrue(error['code'])
        self.assertFalse(target.exists())
        self.assertTrue(link.is_symlink())

    def test_storage_failure_is_machine_readable(self):
        self.initialize()
        (self.root / '.chalkboard' / 'state.sqlite3').write_bytes(b'not a SQLite database')
        error = self.run_cli('ls', expected=1)
        self.assertEqual(error['code'], 'STORAGE_ERROR')
        self.assertTrue(error['message'])

    def test_common_options_work_at_root_or_leaf(self):
        self.initialize()
        command = [sys.executable, str(LAUNCHER), 'nodes', 'list', '-C', str(self.root),
                   '--board', 'demo', '--json']
        result = subprocess.run(command, text=True, capture_output=True, cwd=self.root, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'ok': True, 'data': []})


if __name__ == '__main__':
    unittest.main()
