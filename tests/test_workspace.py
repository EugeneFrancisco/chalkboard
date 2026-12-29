"""Manual test workspaces use disposable copies and the checkout's real CLI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from chalkboard.store import Store

HERE = Path(__file__).resolve().parent


class WorkspaceTests(unittest.TestCase):
    def test_manual_workspaces_are_fresh_and_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            def create():
                result = subprocess.check_output(
                    [sys.executable, HERE / 'workspace.py', 'graphs'],
                    env=dict(os.environ, TMPDIR=temp, TMP=temp, TEMP=temp), text=True)
                root = Path(result.strip())
                self.assertTrue(root.is_relative_to(Path(temp).resolve()))
                self.assertEqual(Store(root).get_board('default')['nodes'], [])
                self.assertEqual((root / '.chalkboard/AGENTS.md').read_bytes(),
                                 (HERE.parent / 'chalkboard/AGENTS.md').read_bytes())
                return root

            first = create()
            (first / 'drift.csv').write_text('changed')
            second = create()
            self.assertNotEqual(first, second)
            self.assertEqual((second / 'drift.csv').read_bytes(),
                             (HERE / 'fixtures/graphs/drift.csv').read_bytes())
            self.assertEqual((first / 'drift.csv').read_text(), 'changed')

    def test_catalog_has_sources_only(self):
        fixtures = HERE / 'fixtures'
        names = subprocess.check_output(
            [sys.executable, HERE / 'workspace.py'], text=True).splitlines()
        self.assertCountEqual(names, [p.name for p in fixtures.iterdir()
                                      if p.is_dir() and not p.name.startswith(('.', '_'))])
        self.assertFalse(list(fixtures.rglob('.chalkboard')))
