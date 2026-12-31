"""OOXML order, resource bounds and package-only slide reads."""
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from chalkboard.office import OfficePreviewError, read_preview


class SlideTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / 'fixtures' / 'presentations' / 'bell-curve.pptx'
        with ZipFile(path) as deck:
            self.parts = {name: deck.read(name) for name in deck.namelist()}

    def read(self, number):
        stream = BytesIO()
        with ZipFile(stream, 'w') as deck:
            for name, data in self.parts.items():
                deck.writestr(name, data)
        return read_preview(stream.getvalue(), 'powerpoint', slide=number)

    def test_presentation_order_and_lazy_slide_loading(self):
        path = 'ppt/_rels/presentation.xml.rels'
        self.parts[path] = self.parts[path].replace(b'slides/slide1.xml', b'/ppt/slides/slide3.xml')
        self.parts['ppt/slides/slide2.xml'] = b'corrupt'
        slide = self.read(1)
        self.assertEqual((slide['slide'], slide['count']), (1, 3))
        self.assertIn('99.7%', [run['text'] for item in slide['elements']
                                for p in item.get('paragraphs', []) for run in p['runs']])
        with self.assertRaises(OfficePreviewError):
            self.read(2)

    def test_no_external_or_over_budget_images(self):
        with patch('chalkboard.powerpoint.MAX_IMAGE_BYTES', 1):
            data = self.read(2)
            self.assertTrue(data['truncated'])
            self.assertEqual(data['images'], [])
        path = 'ppt/slides/_rels/slide2.xml.rels'
        self.parts[path] = self.parts[path].replace(b'Target="../media/', b'TargetMode="External" Target="../media/')
        self.assertEqual(self.read(2)['images'], [])

    def test_rejects_xml_declarations_and_empty_decks(self):
        for xml in [b'<!DOCTYPE x><presentation/>', b'<presentation/>']:
            self.parts['ppt/presentation.xml'] = xml
            with self.assertRaises(OfficePreviewError):
                self.read(1)
