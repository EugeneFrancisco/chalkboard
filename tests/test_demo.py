"""Real sample files and non-destructive demo upgrades."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from chalkboard.store import Store
from scripts.create_demo import populate

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'demo' / 'sample-files'


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def populate(self):
        with redirect_stdout(io.StringIO()):
            populate(self.root)
        return Store(self.root).get_board('demo')

    def test_real_office_fixtures_have_expected_parts_and_meaningful_content(self):
        with ZipFile(FIXTURES / 'sample.xlsx') as book:
            self.assertIsNone(book.testzip())
            workbook = ET.fromstring(book.read('xl/workbook.xml'))
            ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            self.assertEqual([s.attrib['name'] for s in workbook.findall('s:sheets/s:sheet', ns)],
                             ['Measurements', 'Overview'])
            measurements = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
            self.assertEqual(len(measurements.findall('s:sheetData/s:row', ns)), 31)
            overview = ET.fromstring(book.read('xl/worksheets/sheet2.xml'))
            self.assertIn('AVERAGE(Measurements!B2:B31)', [f.text for f in overview.findall('.//s:f', ns)])
        with ZipFile(FIXTURES / 'sample.docx') as document:
            self.assertIsNone(document.testzip())
            body = ET.fromstring(document.read('word/document.xml'))
            text = ' '.join(body.itertext())
            self.assertIn('Chalkboard sample report', text)
            self.assertIn('Source integrity', text)
            self.assertIn('Word editing is not yet implemented', text)

    def test_photo_and_scroll_fixtures_are_real_and_attributed(self):
        photo = (FIXTURES / 'dog.jpg').read_bytes()
        self.assertTrue(photo.startswith(b'\xff\xd8'))
        self.assertTrue(photo.endswith(b'\xff\xd9'))
        self.assertGreater(len(photo), 100000)
        attribution = (FIXTURES / 'README.md').read_text(encoding='utf-8')
        self.assertIn('Dirk Vorderstraße', attribution)
        self.assertIn('https://creativecommons.org/licenses/by/3.0/', attribution)
        self.assertGreater(len((FIXTURES / 'long-notes.md').read_text().splitlines()), 150)
        self.assertEqual(len((FIXTURES / 'results.csv').read_text().splitlines()), 101)

    def test_new_demo_references_real_sources_and_second_run_changes_nothing(self):
        board = self.populate()
        sources = {n['source']['name']: n for n in board['nodes'] if n.get('source')}
        self.assertEqual({node['font_size'] for node in sources.values()}, {24})
        self.assertEqual(sources['dog.jpg']['type'], 'image')
        self.assertFalse(sources['dog.jpg']['collapsed'])
        for name in ('sample.xlsx', 'sample.docx'):
            self.assertFalse(sources[name]['collapsed'])
            self.assertTrue(sources[name]['expandable'])
        self.assertEqual((self.root / 'sample-files' / 'dog.jpg').read_bytes(), (FIXTURES / 'dog.jpg').read_bytes())
        self.assertEqual(self.populate(), board)

    def test_upgrade_preserves_existing_layout_description_and_source_bytes(self):
        store = Store(self.root)
        store.init()
        store.create_board('demo')
        store.command('demo', {'op': 'describe', 'description': 'My saved layout'})
        before = store.command('demo', {'op': 'add', 'node': {'type': 'text', 'text': 'Keep me',
                               'x': 1000, 'y': -100, 'width': 20, 'height': 5}})['nodes'][0]
        directory = self.root / 'sample-files'
        directory.mkdir()
        (directory / 'sample.docx').write_bytes(b'user edited contents; never overwrite')
        board = self.populate()
        self.assertEqual(board['description'], 'My saved layout')
        self.assertEqual(board['nodes'][0], before)
        self.assertEqual((directory / 'sample.docx').read_bytes(), b'user edited contents; never overwrite')
        self.assertTrue(all(n['x'] >= 1024 for n in board['nodes'][1:]))
        self.assertEqual(len(board['nodes']), 5)
        self.assertEqual(self.populate(), board)


if __name__ == '__main__':
    unittest.main()
