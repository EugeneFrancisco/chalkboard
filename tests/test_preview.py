"""Managed previews must survive their launching CLI and stop cleanly."""
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from chalkboard import preview
from chalkboard.server import ViewerServer
from chalkboard.store import ChalkboardError, Store

REPO = Path(__file__).resolve().parents[1]


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board('demo')
        self.addCleanup(self.cleanup_preview)

    def cleanup_preview(self):
        try:
            preview.stop(self.root, 'demo')
        except Exception:
            pass

    def cli(self, *arguments):
        result = subprocess.run([sys.executable, str(REPO / 'bin' / 'chalkboard'), '-C', str(self.root),
                                 '--json', *arguments], capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)['data']

    def test_background_survives_launcher_and_reuses_healthy_preview(self):
        guide = self.store.directory / 'AGENTS.md'
        guide.write_text('stale')
        entry = self.store.directory / 'CLAUDE.md'
        entry.unlink()
        started = self.cli('view', 'demo', '--background', '--port', '0', '--no-browser')
        self.assertTrue(started['running'])
        self.assertEqual(guide.read_bytes(), (REPO / 'chalkboard/AGENTS.md').read_bytes())
        self.assertIn('@AGENTS.md', entry.read_text())
        # The subprocess above has fully exited; these calls use new CLI processes.
        current = self.cli('preview', 'status', '--board', 'demo')
        self.assertTrue(current['running'])
        self.assertEqual(current['pid'], started['pid'])
        again = self.cli('view', 'demo', '--background', '--port', '0')
        self.assertEqual(again['pid'], started['pid'])
        record_path = next((self.root / '.chalkboard' / 'runtime').glob('*.json'))
        record = json.loads(record_path.read_text(encoding='utf-8'))
        self.assertNotIn(record['management_token'], json.dumps(current))
        if os.name != 'nt':
            self.assertEqual(record_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(os.getsid(started['pid']), started['pid'])
        stopped = self.cli('preview', 'stop', '--board', 'demo')
        self.assertTrue(stopped['stopped'])
        self.assertFalse(self.cli('preview', 'status', '--board', 'demo')['running'])
        record = json.loads(record_path.read_text(encoding='utf-8'))
        self.assertNotIn('access_token', record)
        self.assertNotIn('management_token', record)

    def test_default_viewers_run_and_stop_independently(self):
        first = self.cli('view', 'demo', '--background')
        second = self.cli('new', 'other', '--background')
        self.addCleanup(preview.stop, self.root, 'other')
        self.assertNotEqual(urlsplit(first['local_url']).port, urlsplit(second['local_url']).port)
        self.assertTrue(self.cli('preview', 'status', '--board', 'demo')['running'])
        self.assertTrue(self.cli('preview', 'stop', '--board', 'demo')['stopped'])
        self.assertTrue(self.cli('preview', 'status', '--board', 'other')['running'])

    def test_stop_rechecks_a_status_response_cut_short_by_shutdown(self):
        _, _, path, _ = preview._paths(self.root, 'demo')
        preview._write(path, {'state': 'running', 'local_url': 'http://localhost:8743', 'pid': 1})
        responses = [{}, {}, http.client.IncompleteRead(b''), ConnectionRefusedError()]
        with patch.object(preview, '_request', side_effect=responses) as request:
            self.assertTrue(preview.stop(self.root, 'demo')['stopped'])
            self.assertEqual(request.call_count, 4)

    def test_stale_record_does_not_produce_a_working_link(self):
        _, _, path, _ = preview._paths(self.root, 'demo')
        preview._write(path, {'state': 'running', 'local_url': 'not a URL',
                              'access_token': 'expired', 'public_url': 'https://expired.example'})
        result = preview.status(self.root, 'demo')
        self.assertFalse(result['running'])
        self.assertNotIn('public_url', result)
        self.assertFalse(preview.stop(self.root, 'demo')['stopped'])

    def test_background_and_no_open_fails_before_creating_board(self):
        from chalkboard import cli
        args = cli.parser().parse_args(['-C', str(self.root), 'new', 'must-not-exist', '--background', '--no-open'])
        with self.assertRaises(ChalkboardError) as caught:
            cli.run(args)
        self.assertEqual(caught.exception.code, 'INVALID_OPTION')
        self.assertEqual([b['name'] for b in self.store.list_boards()], ['demo'])

    def test_shutdown_requires_separate_management_secret(self):
        server = ViewerServer(self.root, 'demo', port=0, management_token='private-management-secret')
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for manage, expected in ((None, 401), ('wrong', 401), ('private-management-secret', 200)):
                connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
                headers = {'Authorization': 'Bearer ' + server.token}
                if manage:
                    headers['X-Chalkboard-Management'] = manage
                connection.request('POST', '/api/shutdown', headers=headers)
                response = connection.getresponse()
                self.assertEqual(response.status, expected)
                response.read()
                connection.close()
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
        finally:
            if thread.is_alive():
                server.shutdown()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
