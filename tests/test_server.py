"""HTTP integration checks against a real isolated localhost service."""

import errno
import http.client
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import quote, urlsplit

from PIL import Image
from pillow_heif import register_heif_opener

from chalkboard.snapshot import render_svg
from chalkboard.server import ViewerServer
from chalkboard.store import ChalkboardError, Store


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board('demo')
        self.server = ViewerServer(self.root, 'demo', port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def request(self, method='GET', path='/api/board', body=None, authenticated=True, headers=None):
        request_headers = {}
        if authenticated:
            request_headers['Authorization'] = 'Bearer ' + self.server.token
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            request_headers['Content-Type'] = 'application/json'
        request_headers.update(headers or {})
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            payload = response.read()
            response_headers = dict(response.getheaders())
            if payload and response_headers.get('Content-Type', '').startswith('application/json'):
                payload = json.loads(payload)
            return response.status, response_headers, payload
        finally:
            connection.close()

    def test_markdown_save_preserves_format_and_rejects_stale_edits(self):
        source = self.root / 'note.md'
        source.write_bytes(b'\xef\xbb\xbf# First\r\n')
        source.chmod(0o640)
        node = self.store.command('demo', {'op': 'add', 'node': {'file': 'note.md'}})['nodes'][0]
        board = self.store.get_board('demo')
        query = '?id=' + node['id']
        status, headers, _ = self.request(path='/api/source' + query)
        self.assertEqual(status, 200)
        body = {'version': headers['X-Markdown-Version'], 'text': '# Second\n'}
        origin = {'Origin': f'http://127.0.0.1:{self.server.server_port}'}
        endpoint = '/api/markdown' + query
        self.assertEqual(self.request('POST', endpoint, body)[0], 403)
        status, _, result = self.request('POST', endpoint, body, headers=origin)
        self.assertEqual(status, 200, result)
        self.assertEqual(source.read_bytes(), b'\xef\xbb\xbf# Second\r\n')
        self.assertEqual(source.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.request('POST', endpoint, body, headers=origin)[0], 409)
        source.write_bytes(b'External change')
        body['version'] = result['version']
        self.assertEqual(self.request('POST', endpoint, body, headers=origin)[0], 409)
        self.assertEqual(source.read_bytes(), b'External change')
        self.assertEqual(self.store.get_board('demo'), board)

    def test_move_before_preview_and_immediately_after_markdown_save(self):
        source = self.root / 'note.md'
        source.write_text('before')
        node = self.store.command('demo', {'op': 'add', 'node': {'file': source.name}})['nodes'][0]
        query = '?id=' + node['id']
        moved = source.rename(self.root / 'renamed.md')
        status, headers, original = self.request(path='/api/source' + query)
        self.assertEqual((status, original), (200, b'before'))
        body = {'version': headers['X-Markdown-Version'], 'text': 'after'}
        origin = {'Origin': f'http://127.0.0.1:{self.server.server_port}'}
        result = self.request('POST', '/api/markdown' + query, body, headers=origin)
        self.assertEqual(result[0], 200)
        final = moved.rename(self.root / 'final.md')
        self.assertEqual(self.request(path='/api/source' + query)[2], b'after')
        info = self.request(path='/api/source-info' + query)[2]
        self.assertEqual(info['path'], str(final.resolve()))
        self.assertEqual(info['id'], node['source']['id'])
        self.assertFalse(source.exists())

    def test_video_seek(self):
        (self.root / 'dog.MP4').write_bytes(b'0123456789')
        node = self.store.command('demo', {'op': 'add', 'node': {'file': 'dog.MP4'}})['nodes'][0]
        self.assertEqual(node['type'], 'video')
        self.assertFalse(node['collapsed'])
        path = '/api/source?id=' + node['id']
        for value, expected, interval in [('2-5', b'2345', '2-5'), ('7-', b'789', '7-9'), ('-2', b'89', '8-9')]:
            status, headers, data = self.request(path=path, headers={'Range': 'bytes=' + value})
            self.assertEqual((status, data), (206, expected))
            self.assertEqual(headers['Content-Range'], f'bytes {interval}/10')
            self.assertEqual(headers['Content-Type'], 'video/mp4')
        self.assertEqual(self.request(path=path, headers={'Range': 'bytes=10-'})[0], 416)
        self.assertEqual(self.request(path=path)[2], b'0123456789')

    def test_loopback_binding_and_authentication(self):
        self.assertEqual(self.server.server_address[0], '127.0.0.1')
        for path in ('/', '/api/board', '/api/files', '/app.js'):
            with self.subTest(path=path):
                status, _, body = self.request(path=path, authenticated=False)
                self.assertEqual(status, 401)
                self.assertEqual(body['error']['code'], 'UNAUTHORIZED')
        status, _, body = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(body['name'], 'demo')
        self.assertEqual(body['coordinates']['unit'], 'lattice')
        self.assertEqual(body['coordinates']['anchor'], 'top-left')

    def test_pdf_preview_is_authenticated_and_bounded(self):
        source = self.root / 'report.PDF'
        source.write_bytes(b'%PDF-1.7')
        node = self.store.command('demo', {'op': 'add', 'node': {'file': source.name}})['nodes'][0]
        path = '/api/source?id=' + node['id']
        self.assertEqual(self.request(path='/api/board')[2]['nodes'][0]['source']['kind'], 'pdf')
        for route in [path, '/api/file-preview?path=report.PDF']:
            self.assertEqual(self.request(path=route, authenticated=False)[0], 401)
            status, headers, data = self.request(path=route)
            self.assertEqual((status, headers['Content-Type'], data), (200, 'application/pdf', b'%PDF-1.7'))
        with source.open('r+b') as stream:
            stream.truncate(64 * 1024 * 1024 + 1)
        self.assertEqual(self.request(path=path)[0], 413)
        source.unlink()
        self.assertEqual(self.request(path=path)[0], 404)

    def test_cancelled_preview_does_not_write_a_second_response(self):
        for name, writes in [
            ('report.pdf', [None, ConnectionResetError()]),
            ('report.pdf', [BrokenPipeError()]),
            ('clip.mp4', [BrokenPipeError()]),
            ('clip.mp4', [None, ConnectionResetError()]),
        ]:
            with self.subTest(name=name, writes=writes):
                (self.root / name).write_bytes(b'preview')
                request = Mock()
                request.makefile.return_value = BytesIO((
                    f'GET /api/file-preview?path={name} HTTP/1.1\r\n'
                    f'Host: localhost\r\nAuthorization: Bearer {self.server.token}\r\n\r\n'
                ).encode())
                # Fail on the headers or the body. Any retry would exhaust the list.
                request.sendall.side_effect = writes
                self.server.finish_request(request, ('127.0.0.1', 12345))
                self.assertEqual(request.sendall.call_count, len(writes))

    def test_preview_read_error_still_returns_io_error(self):
        (self.root / 'report.pdf').write_bytes(b'%PDF-1.7')
        with patch('chalkboard.server.preview_bytes', side_effect=OSError('read failed')):
            status, _, body = self.request(path='/api/file-preview?path=report.pdf')
        self.assertEqual(status, 400)
        self.assertEqual(body['error']['code'], 'IO_ERROR')

    def test_powerpoint_preview_reads_one_slide_without_changing_the_board(self):
        original = (Path(__file__).parent / 'fixtures' / 'presentations' / 'bell-curve.pptx').read_bytes()
        path = self.root / 'deck.PPTX'
        path.write_bytes(original)
        board = self.store.command('demo', {'op': 'add', 'node': {'file': path.name, 'slide': 2}})
        route = '/api/source?id=' + board['nodes'][0]['id']
        pending = '/api/file-preview?path=' + path.name
        self.assertEqual(self.request(path='/api/files')[2]['entries'][0]['kind'], 'powerpoint')
        self.assertEqual(self.request()[2]['nodes'][0]['source']['kind'], 'powerpoint')
        for url in [route, pending]:
            self.assertEqual(self.request(path=url, authenticated=False)[0], 401)
            status, _, data = self.request(path=url + '&slide=99')
            self.assertEqual((status, data['kind'], data['count'], data['slide']), (200, 'powerpoint', 3, 3))
            self.assertIn('99.7%', json.dumps(data['elements']))
            self.assertEqual(data['images'], [])
            self.assertEqual(self.request(path=url + '&slide=0')[2]['error']['code'], 'INVALID_SLIDE')
        title = self.request(path=pending)[2]
        self.assertEqual((title['slide'], title['width'], title['height']), (1, 720, 540))
        self.assertIn('The bell curve', json.dumps(title['elements']))
        self.assertNotIn('99.7%', json.dumps(title['elements']))
        chart = self.request(path=route)[2]
        self.assertEqual(chart['slide'], 2)
        self.assertTrue(chart['images'][0].startswith('data:image/png;base64,'))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.store.get_board('demo'), board)
        path.write_bytes(b'broken presentation')
        self.assertEqual(self.request(path=route)[2]['error']['code'], 'OFFICE_PREVIEW_UNAVAILABLE')
        with path.open('r+b') as stream:
            stream.truncate(32 * 1024 * 1024 + 1)
        self.assertEqual(self.request(path=route)[0], 413)

    def test_office_previews_use_authenticated_source_routes_without_writes(self):
        fixtures = Path(__file__).resolve().parent / 'fixtures' / 'demo' / 'sample-files'
        originals = {name: (fixtures / name).read_bytes() for name in ('sample.docx', 'sample.xlsx')}
        for name, data in originals.items():
            (self.root / name).write_bytes(data)

        word = self.store.command('demo', {'op': 'add', 'node': {'file': 'sample.docx'}})['nodes'][-1]
        self.assertFalse(word['collapsed'])
        path = '/api/source?id=' + word['id']
        self.assertEqual(self.request(path=path, authenticated=False)[0], 401)
        status, _, body = self.request(path=path)
        self.assertEqual(status, 200)
        self.assertEqual(body['kind'], 'word')
        self.assertIn({'text': 'Chalkboard sample report', 'bold': True, 'points': 16.0},
                      body['blocks'][0]['runs'])

        path = '/api/file-preview?path=sample.xlsx'
        status, _, body = self.request(path=path)
        self.assertEqual(status, 200)
        self.assertEqual(body['sheets'], ['Measurements', 'Overview'])
        self.assertEqual(body['cells']['2:2']['text'], '0.608')
        status, _, body = self.request(path=path + '&sheet=1')
        self.assertEqual(status, 200)
        self.assertEqual(body['cells']['4:2']['formula'], '=AVERAGE(Measurements!B2:B31)')
        self.assertEqual(self.request(path=path + '&sheet=invalid')[0], 400)
        self.assertEqual(self.request(path=path + '&sheet=5')[0], 422)
        self.assertEqual({name: (self.root / name).read_bytes() for name in originals}, originals)

        (self.root / 'broken.docx').write_bytes(b'An incomplete Word file')
        status, _, body = self.request(path='/api/file-preview?path=broken.docx')
        self.assertEqual(status, 422)
        self.assertEqual(body['error']['code'], 'OFFICE_PREVIEW_UNAVAILABLE')

    def test_bootstrap_exchanges_token_for_cookie_and_removes_url_token(self):
        url = urlsplit(self.server.url)
        status, headers, _ = self.request(path='/?' + url.query, authenticated=False)
        self.assertEqual(status, 303)
        self.assertNotIn('token=', headers['Location'])
        self.assertIn('board=demo', headers['Location'])
        cookie = headers['Set-Cookie']
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=Lax', cookie)
        status, _, body = self.request(authenticated=False, headers={'Cookie': cookie.split(';')[0]})
        self.assertEqual(status, 200)
        self.assertEqual(body['name'], 'demo')
        status, _, _ = self.request(path='/?token=wrong', authenticated=False)
        self.assertEqual(status, 401)

    def test_explicit_busy_port_is_not_reassigned(self):
        with self.assertRaises(OSError) as error:
            ViewerServer(self.root, 'demo', port=self.server.server_port).server_close()
        self.assertEqual(error.exception.errno, errno.EADDRINUSE)

    def test_separate_viewers_can_share_a_browser_cookie_jar(self):
        first = self.server
        second = ViewerServer(self.root, 'demo', port=0)
        thread = threading.Thread(target=second.serve_forever, daemon=True)
        thread.start()
        try:
            _, first_headers, _ = self.request(path='/?' + urlsplit(first.url).query, authenticated=False)
            self.server = second
            _, second_headers, _ = self.request(path='/?' + urlsplit(second.url).query, authenticated=False)
            cookie = '; '.join(headers['Set-Cookie'].split(';')[0]
                               for headers in (first_headers, second_headers))
            for server in (first, second):
                self.server = server
                status, _, body = self.request(authenticated=False, headers={'Cookie': cookie})
                self.assertEqual(status, 200)
                self.assertEqual(body['name'], 'demo')
        finally:
            self.server = first
            second.shutdown()
            second.server_close()
            thread.join(timeout=3)

    def test_non_ascii_tokens_return_structured_unauthorized_errors(self):
        for path, headers in (
            ('/?token=%F0%9F%94%92', {}),
            ('/api/board', {'Authorization': 'Bearer caf\xe9'}),
            ('/api/board', {'Cookie': self.server.cookie_name + '=caf\xe9'}),
        ):
            with self.subTest(path=path, headers=headers):
                status, _, body = self.request(path=path, authenticated=False, headers=headers)
                self.assertEqual(status, 401)
                self.assertEqual(body['error']['code'], 'UNAUTHORIZED')

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'FIFO replacement is a POSIX filesystem test')
    def test_source_replaced_by_fifo_is_not_opened_as_a_preview(self):
        source = self.root / 'notes.txt'
        source.write_text('regular at the time of addition')
        node = self.store.command('demo', {'op': 'add', 'node': {'file': str(source)}})['nodes'][-1]
        source.unlink()
        os.mkfifo(source)
        status, _, body = self.request(path='/api/source?id=' + node['id'])
        self.assertEqual(status, 415)
        self.assertTrue(body['error']['code'])

    def test_rejects_foreign_host_and_cross_origin_changes(self):
        status, _, body = self.request(headers={'Host': 'attacker.example'})
        self.assertEqual(status, 403)
        self.assertEqual(body['error']['code'], 'INVALID_HOST')
        command = {'op': 'add', 'node': {'type': 'text', 'text': 'unwanted'}}
        status, _, body = self.request('POST', '/api/command', command,
                                       headers={'Origin': 'http://attacker.example'})
        self.assertEqual(status, 403)
        self.assertEqual(body['error']['code'], 'INVALID_ORIGIN')
        self.assertEqual(self.store.get_board('demo')['nodes'], [])

    def test_static_assets_have_explicit_types_and_security_headers(self):
        for path, content_type in (
            ('/', 'text/html'), ('/app.js', 'text/javascript'), ('/style.css', 'text/css'),
            ('/cardstock-worker.js', 'text/javascript'), ('/cardstock-geometry.js', 'text/javascript'),
            ('/vendor/Excalifont-Regular.woff2', 'font/woff2'), ('/icons/cardstock.svg', 'image/svg+xml'),
        ):
            with self.subTest(path=path):
                status, headers, body = self.request(path=path)
                self.assertEqual(status, 200)
                self.assertTrue(headers['Content-Type'].startswith(content_type))
                self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
                self.assertEqual(headers['Referrer-Policy'], 'no-referrer')
                self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
                self.assertTrue(body)
        status, _, _ = self.request(path='/../../etc/passwd')
        self.assertEqual(status, 404)

    def test_icon_assets_are_authenticated_and_cannot_traverse(self):
        status, _, _ = self.request(path='/icons/folder.svg', authenticated=False)
        self.assertEqual(status, 401)
        status, headers, body = self.request(path='/icons/folder.svg')
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'image/svg+xml')
        self.assertTrue(body.startswith(b'<svg'))
        for name in ('image', 'word', 'excel', 'text', 'code', 'generic'):
            with self.subTest(icon=name):
                status, _, _ = self.request(path='/icons/' + name + '.png', authenticated=False)
                self.assertEqual(status, 401)
                status, headers, body = self.request(path='/icons/' + name + '.png')
                self.assertEqual(status, 200)
                self.assertEqual(headers['Content-Type'], 'image/png')
                self.assertTrue(body.startswith(b'\x89PNG\r\n\x1a\n'))
        for path in ('/icons/../server.py', '/icons/unknown.png', '/icons/folder.svg/anything'):
            status, _, _ = self.request(path=path)
            self.assertEqual(status, 404)
        status, headers, body = self.request(path='/toolbar.js')
        self.assertEqual(status, 200)
        self.assertTrue(headers['Content-Type'].startswith('text/javascript'))
        self.assertTrue(body)

    def test_commands_persist_through_shared_store_and_reject_stale_state(self):
        revision = self.store.get_board('demo')['revision']
        status, _, body = self.request('POST', '/api/command', {
            'op': 'add', 'node': {'type': 'text', 'text': 'From browser', 'x': 4, 'y': -2},
            'expected_revision': revision,
        })
        self.assertEqual(status, 200)
        node_id = body['nodes'][0]['id']
        self.assertEqual(self.store.get_board('demo')['nodes'][0]['id'], node_id)
        status, _, body = self.request('POST', '/api/command', {
            'op': 'describe', 'description': 'stale', 'expected_revision': revision,
        })
        self.assertEqual(status, 409)
        self.assertEqual(body['error']['code'], 'STALE_REVISION')
        self.assertEqual(self.store.get_board('demo')['description'], '')

    def test_board_selector_cannot_change_wrong_board(self):
        for name, status_code, code in [('missing', 404, 'BOARD_NOT_FOUND'), ('..', 400, 'INVALID_NAME')]:
            with self.subTest(name=name):
                status, _, result = self.request('POST', '/api/command?board=' + name, {
                    'op': 'describe', 'description': 'wrong board',
                })
                self.assertEqual(status, status_code)
                self.assertEqual(result['error']['code'], code)
        self.store.create_board('other board')
        status, _, result = self.request('POST', '/api/command?board=' + quote('other board'), {
            'op': 'describe', 'description': 'other only',
        })
        self.assertEqual(status, 200)
        self.assertEqual(result['name'], 'other board')
        self.assertEqual(self.store.get_board('demo')['description'], '')
        self.assertEqual(self.store.get_board('other board')['description'], 'other only')
        status, _, result = self.request(path='/api/boards')
        self.assertEqual(status, 200)
        self.assertEqual({board['name'] for board in result}, {'demo', 'other board'})

    def test_invalid_command_bodies_have_structured_errors(self):
        cases = [
            (b'{broken', {'Content-Type': 'application/json'}, 400),
            (b'[]', {'Content-Type': 'application/json'}, 400),
            (b'{"op":"add","node":{"x":NaN}}', {'Content-Type': 'application/json'}, 400),
            (b'{}', {'Content-Type': 'text/plain'}, 415),
            (b'{}', {'Content-Type': 'application/json', 'Content-Length': str(3 * 1024 * 1024)}, 413),
        ]
        for data, headers, expected_status in cases:
            with self.subTest(data=data, headers=headers):
                status, _, body = self.request('POST', '/api/command', data, headers=headers)
                self.assertEqual(status, expected_status)
                self.assertTrue(body['error']['code'])
                self.assertTrue(body['error']['message'])
        self.assertEqual(self.store.get_board('demo')['nodes'], [])

    def test_source_endpoint_only_serves_referenced_previewable_files(self):
        source = self.root / 'notes.txt'
        source.write_text('source text <script>not HTML</script>')
        node = self.store.command('demo', {'op': 'add', 'node': {'file': str(source)}})['nodes'][-1]
        status, headers, content = self.request(path='/api/source?id=' + node['id'])
        self.assertEqual(status, 200)
        self.assertTrue(headers['Content-Type'].startswith('text/plain'))
        self.assertEqual(content.decode(), source.read_text())
        status, _, _ = self.request(path='/api/source?path=' + quote(str(source)))
        self.assertEqual(status, 404)
        other = self.root / 'secret.bin'
        other.write_bytes(b'no downloadable adapter')
        node = self.store.command('demo', {'op': 'add', 'node': {'file': str(other)}})['nodes'][-1]
        status, _, _ = self.request(path='/api/source?id=' + node['id'])
        self.assertEqual(status, 415)
        self.assertEqual(other.read_bytes(), b'no downloadable adapter')

    def test_workspace_file_preview_can_load_before_node_creation_without_importing_data(self):
        source = self.root / 'notes.md'
        source.write_text('Preview before the node has a server ID. 你好 café', encoding='utf-8')
        path = '/api/file-preview?path=' + quote(str(source))
        status, _, body = self.request(path=path, authenticated=False)
        self.assertEqual(status, 401)
        before = self.store.get_board('demo')
        status, headers, body = self.request(path=path)
        self.assertEqual(status, 200)
        self.assertTrue(headers['Content-Type'].startswith('text/plain'))
        self.assertEqual(body.decode('utf-8'), source.read_text(encoding='utf-8'))
        self.assertEqual(self.store.get_board('demo'), before)
        photo = self.root / 'dog.jpg'
        image = (Path(__file__).resolve().parent / 'fixtures' / 'demo' / 'sample-files' / 'dog.jpg').read_bytes()
        photo.write_bytes(image)
        status, headers, body = self.request(path='/api/file-preview?path=' + quote(str(photo)))
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'image/jpeg')
        self.assertEqual(body, image)
        self.assertEqual(self.store.get_board('demo'), before)

    def test_workspace_file_preview_rejects_external_private_and_unsupported_paths(self):
        with tempfile.TemporaryDirectory() as outside:
            source = Path(outside) / 'outside.txt'
            source.write_text('Not approved for the workspace picker preview', encoding='utf-8')
            for path in (str(source), '../outside.txt'):
                status, _, body = self.request(path='/api/file-preview?path=' + quote(path))
                self.assertEqual(status, 403)
                self.assertTrue(body['error']['code'])
            link = self.root / 'escape.txt'
            try:
                link.symlink_to(source)
            except OSError:
                pass
            else:
                status, _, _ = self.request(path='/api/file-preview?path=' + quote(str(link)))
                self.assertEqual(status, 403)
        private = self.root / '.chalkboard' / 'private.txt'
        private.write_text('runtime and board state must not be previewed', encoding='utf-8')
        status, _, _ = self.request(path='/api/file-preview?path=' + quote(str(private)))
        self.assertEqual(status, 403)
        unsupported = self.root / 'raw.bin'
        unsupported.write_bytes(b'not a supported preview')
        status, _, _ = self.request(path='/api/file-preview?path=' + quote(str(unsupported)))
        self.assertEqual(status, 415)
        status, _, _ = self.request(path='/api/file-preview?path=' + quote(str(self.root)))
        self.assertEqual(status, 415)
        status, _, _ = self.request(path='/api/file-preview?path=' + quote(str(self.root / 'missing.txt')))
        self.assertEqual(status, 404)

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'FIFO preview rejection requires POSIX')
    def test_workspace_preview_does_not_open_nonregular_files(self):
        source = self.root / 'pipe.txt'
        os.mkfifo(source)
        status, _, body = self.request(path='/api/file-preview?path=' + quote(str(source)))
        self.assertEqual(status, 415)
        self.assertTrue(body['error']['code'])

    def test_workspace_preview_enforces_image_and_text_size_limits(self):
        source = self.root / 'large.txt'
        source.write_bytes(b'x' * (1024 * 1024 + 50))
        status, _, body = self.request(path='/api/file-preview?path=' + quote(str(source)))
        self.assertEqual(status, 200)
        self.assertLess(len(body), 1024 * 1024 + 200)
        self.assertIn(b'truncated', body.lower())
        image = self.root / 'large.png'
        with image.open('wb') as stream:
            stream.truncate(32 * 1024 * 1024 + 1)
        status, _, body = self.request(path='/api/file-preview?path=' + quote(str(image)))
        self.assertEqual(status, 413)
        self.assertTrue(body['error']['code'])

    def test_source_changes_and_deletion_are_reflected_without_board_mutation(self):
        source = self.root / 'notes.txt'
        source.write_text('before')
        node = self.store.command('demo', {'op': 'add', 'node': {'file': str(source)}})['nodes'][-1]
        original_board = self.store.get_board('demo')
        status, _, before = self.request(path='/api/source-info?id=' + node['id'])
        self.assertEqual(status, 200)
        source.write_text('after with different size')
        _, _, after = self.request(path='/api/source-info?id=' + node['id'])
        self.assertNotEqual(before['version'], after['version'])
        status, _, content = self.request(path='/api/source?id=' + node['id'])
        self.assertEqual(status, 200)
        self.assertEqual(content.decode(), 'after with different size')
        source.unlink()
        _, _, missing = self.request(path='/api/board')
        self.assertFalse(missing['nodes'][0]['source']['exists'])
        status, _, body = self.request(path='/api/source?id=' + node['id'])
        self.assertEqual(status, 404)
        self.assertEqual(body['error']['code'], 'SOURCE_MISSING')
        self.assertEqual(self.store.get_board('demo'), original_board)

    def test_storage_failure_returns_a_structured_service_error(self):
        (self.root / '.chalkboard' / 'state.sqlite3').write_bytes(b'not a SQLite database')
        status, _, body = self.request()
        self.assertEqual(status, 503)
        self.assertEqual(body['error']['code'], 'STORAGE_ERROR')

    def test_public_origin_requires_one_exact_https_quick_tunnel_host(self):
        self.assertIsNone(self.server.public_origin)
        invalid = (
            'http://demo.trycloudflare.com', 'https://example.com',
            'https://trycloudflare.com', 'https://one.two.trycloudflare.com',
            'https://demo.trycloudflare.com.attacker.example',
            'https://user:password@demo.trycloudflare.com',
            'https://demo.trycloudflare.com:443',
            'https://demo.trycloudflare.com/another-path',
            'https://demo.trycloudflare.com?token=unexpected',
            'https://demo.trycloudflare.com#unexpected',
        )
        for origin in invalid:
            with self.subTest(origin=origin):
                with self.assertRaises(ChalkboardError):
                    self.server.configure_public_origin(origin)
                self.assertIsNone(self.server.public_origin)
        self.server.configure_public_origin('https://demo-123.trycloudflare.com')
        self.assertEqual(self.server.public_origin, 'https://demo-123.trycloudflare.com')

    def test_tunnel_hostname_is_exact_and_authentication_is_still_required(self):
        self.server.configure_public_origin('https://demo-123.trycloudflare.com')
        status, _, body = self.request(headers={'Host': 'demo-123.trycloudflare.com'})
        self.assertEqual(status, 200)
        self.assertEqual(body['name'], 'demo')
        status, _, body = self.request(authenticated=False, headers={'Host': 'demo-123.trycloudflare.com'})
        self.assertEqual(status, 401)
        self.assertEqual(body['error']['code'], 'UNAUTHORIZED')
        for hostname in ('different.trycloudflare.com', 'nested.demo-123.trycloudflare.com',
                         'demo-123.trycloudflare.com.attacker.example'):
            with self.subTest(hostname=hostname):
                status, _, body = self.request(headers={'Host': hostname})
                self.assertEqual(status, 403)
                self.assertEqual(body['error']['code'], 'INVALID_HOST')

    def test_tunnel_origin_accepts_only_configured_https_origin_or_local_origin(self):
        origin = 'https://demo-123.trycloudflare.com'
        self.server.configure_public_origin(origin)
        command = {'op': 'describe', 'description': 'over the tunnel'}
        # Cloudflared rewrites Host to localhost but preserves the browser Origin.
        status, _, body = self.request('POST', '/api/command', command,
                                       headers={'Origin': origin})
        self.assertEqual(status, 200)
        self.assertEqual(body['description'], 'over the tunnel')
        status, _, body = self.request('POST', '/api/command', command,
                                       headers={'Host': 'demo-123.trycloudflare.com', 'Origin': origin})
        self.assertEqual(status, 200)
        for invalid in ('http://demo-123.trycloudflare.com', 'https://different.trycloudflare.com',
                        'https://demo-123.trycloudflare.com.attacker.example', 'null'):
            with self.subTest(origin=invalid):
                status, _, body = self.request('POST', '/api/command', command, headers={'Origin': invalid})
                self.assertEqual(status, 403)
                self.assertEqual(body['error']['code'], 'INVALID_ORIGIN')
        status, _, _ = self.request('POST', '/api/command', command, headers={
            'Origin': 'http://127.0.0.1:' + str(self.server.server_port),
        })
        self.assertEqual(status, 200)

    def test_forwarded_headers_cannot_expand_allowed_hosts_or_origins(self):
        self.server.configure_public_origin('https://demo-123.trycloudflare.com')
        status, _, body = self.request(headers={
            'Host': 'attacker.example', 'X-Forwarded-Host': 'demo-123.trycloudflare.com',
            'X-Forwarded-Proto': 'https',
        })
        self.assertEqual(status, 403)
        self.assertEqual(body['error']['code'], 'INVALID_HOST')
        status, _, body = self.request('POST', '/api/command', {'op': 'describe', 'description': 'bad'}, headers={
            'Origin': 'https://attacker.example', 'X-Forwarded-Host': 'attacker.example',
            'X-Forwarded-Proto': 'https',
        })
        self.assertEqual(status, 403)
        self.assertEqual(body['error']['code'], 'INVALID_ORIGIN')
        self.assertEqual(self.store.get_board('demo')['description'], '')

    def test_tunnel_bootstrap_sets_secure_cookie_without_changing_local_cookie_behavior(self):
        bootstrap = '/?' + urlsplit(self.server.url).query
        _, headers, _ = self.request(path=bootstrap, authenticated=False,
                                      headers={'X-Forwarded-Proto': 'https'})
        self.assertNotIn('Secure', headers['Set-Cookie'])
        self.server.configure_public_origin('https://demo-123.trycloudflare.com')
        for request_headers in ({'Host': 'demo-123.trycloudflare.com'}, {'X-Forwarded-Proto': 'https'}):
            with self.subTest(headers=request_headers):
                status, headers, _ = self.request(path=bootstrap, authenticated=False, headers=request_headers)
                self.assertEqual(status, 303)
                self.assertIn('Secure', headers['Set-Cookie'])
                self.assertIn('HttpOnly', headers['Set-Cookie'])
                self.assertIn('SameSite=Lax', headers['Set-Cookie'])
                self.assertNotIn('token=', headers['Location'])
        _, headers, _ = self.request(path=bootstrap, authenticated=False)
        self.assertNotIn('Secure', headers['Set-Cookie'])

    def test_files_picker_canonicalizes_a_symlinked_directory(self):
        physical = self.root / 'physical'
        physical.mkdir()
        link = self.root / 'alias'
        try:
            link.symlink_to(physical, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        source = physical / 'notes.txt'
        source.write_text('source', encoding='utf-8')
        status, _, body = self.request(path='/api/files?path=' + quote(str(link)))
        self.assertEqual(status, 200)
        self.assertEqual(Path(body['path']), link.resolve())
        self.assertEqual(Path(body['entries'][0]['path']), source.resolve())

    @unittest.skipUnless(hasattr(os, 'symlink'), 'Looping symlinks need filesystem support')
    def test_picker_skips_looping_symlink_and_rejects_opening_it_cleanly(self):
        loop = self.root / 'loop'
        try:
            loop.symlink_to(loop)
        except OSError as exc:
            self.skipTest(str(exc))
        (self.root / 'notes.txt').write_text('Readable source', encoding='utf-8')
        status, _, body = self.request(path='/api/files')
        self.assertEqual(status, 200)
        names = [entry['name'] for entry in body['entries']]
        self.assertIn('notes.txt', names)
        self.assertNotIn('loop', names)
        status, _, body = self.request(path='/api/files?path=' + quote(str(loop)))
        self.assertEqual(status, 400)
        self.assertEqual(body['error']['code'], 'INVALID_DIRECTORY')

    def test_picker_stays_inside_workspace_with_root_breadcrumbs(self):
        status, _, root = self.request(path='/api/files')
        self.assertEqual(status, 200)
        self.assertEqual(root['root'], str(self.root.resolve()))
        self.assertEqual(root['root_name'], self.root.resolve().name)
        self.assertIsNone(root['parent'])
        self.assertEqual(root['breadcrumbs'], [{'name': root['root_name'], 'path': root['root']}])
        nested = self.root / 'nested'
        nested.mkdir()
        status, _, child = self.request(path='/api/files?path=' + quote(str(nested)))
        self.assertEqual(status, 200)
        self.assertEqual(child['parent'], root['root'])
        self.assertEqual(child['breadcrumbs'][-1], {'name': 'nested', 'path': str(nested.resolve())})
        with tempfile.TemporaryDirectory() as outside:
            status, _, denied = self.request(path='/api/files?path=' + quote(outside))
            self.assertEqual(status, 403)
            self.assertEqual(denied['error']['code'], 'OUTSIDE_WORKSPACE')
            link = self.root / 'escape'
            try:
                link.symlink_to(outside, target_is_directory=True)
            except OSError:
                return
            status, _, denied = self.request(path='/api/files?path=' + quote(str(link)))
            self.assertEqual(status, 403)
            self.assertEqual(denied['error']['code'], 'OUTSIDE_WORKSPACE')

    def test_missing_codecs_only_block_heif_conversion(self):
        (self.root / 'phone.heic').write_bytes(b'photo')
        (self.root / 'other.jpg').write_bytes(b'jpeg bytes')
        with patch('chalkboard.images._pillow', return_value=None):
            status, _, error = self.request(path='/api/file-preview?path=phone.heic')
            self.assertEqual((status, error['error']['code']), (422, 'IMAGE_PREVIEW_UNAVAILABLE'))
            self.assertIn('Pillow and pillow-heif', error['error']['message'])
            status, headers, data = self.request(path='/api/file-preview?path=other.jpg')
            self.assertEqual((status, headers['Content-Type'], data), (200, 'image/jpeg', b'jpeg bytes'))

    def test_heic_preview_and_first_expansion_of_an_old_card(self):
        path = self.root / 'phone.HEIC'
        register_heif_opener()
        photo = Image.new('RGB', (120, 80), 'blue')
        exif = photo.getexif()
        exif[274] = 6
        photo.save(path, format='HEIF', exif=exif.tobytes())
        original = path.read_bytes()
        with patch.dict('chalkboard.store.IMAGE_TYPES', {}, clear=True):
            before = self.store.command('demo', {'op': 'add', 'node': {'file': path.name, 'x': 3, 'y': 7}})
        card = before['nodes'][0]
        self.assertFalse(card['expandable'])
        self.assertEqual(self.request(path='/api/files')[2]['entries'][0]['kind'], 'image')
        current = self.request()[2]
        self.assertEqual(current['revision'], before['revision'])
        node = current['nodes'][0]
        self.assertTrue(node['collapsed'] and node['expandable'])
        self.assertEqual(node['source']['kind'], 'image')
        for key in ('id', 'x', 'y', 'width', 'height'):
            self.assertEqual(node[key], card[key])
        expanded = self.store.command('demo', {'op': 'expand', 'ids': [card['id']]})
        node = expanded['nodes'][0]
        self.assertAlmostEqual(node['width'] / node['height'], 2 / 3)
        self.assertAlmostEqual(node['x'] + node['width'] / 2, 8)
        self.assertAlmostEqual(node['y'] + node['height'] / 2, 8)
        self.assertTrue(self.store.command('demo', {'op': 'undo'})['nodes'][0]['collapsed'])
        self.assertEqual(self.store.command('demo', {'op': 'redo'})['nodes'], expanded['nodes'])
        for url in ('/api/file-preview?path=phone.HEIC', '/api/source?id=' + card['id']):
            status, headers, body = self.request(path=url)
            self.assertEqual((status, headers['Content-Type']), (200, 'image/jpeg'))
            with Image.open(BytesIO(body)) as preview:
                preview.load()
                self.assertEqual(preview.size, (80, 120))
        self.assertIn('data:image/jpeg;base64,', render_svg(expanded))
        self.assertEqual(path.read_bytes(), original)

        (self.root / 'copy.heif').write_bytes(original)
        copy = self.store.command('demo', {'op': 'add', 'node': {'file': 'copy.heif'}})['nodes'][-1]
        self.assertAlmostEqual(copy['width'] / copy['height'], 2 / 3)
        path.write_bytes(b'invalid')
        status, _, error = self.request(path='/api/source?id=' + card['id'])
        self.assertEqual((status, error['error']['code']), (422, 'IMAGE_PREVIEW_UNAVAILABLE'))

    def test_new_image_support_reaches_picker_saved_card_and_preview(self):
        path = self.root / 'photo.new'
        path.write_bytes(b'image bytes')
        card = self.store.command('demo', {'op': 'add', 'node': {'file': path.name}})['nodes'][0]
        self.assertFalse(card['expandable'])
        with patch.dict('chalkboard.store.IMAGE_TYPES', {'.new': 'image/png'}):
            self.assertEqual(self.request(path='/api/files')[2]['entries'][0]['kind'], 'image')
            node = self.request()[2]['nodes'][0]
            self.assertTrue(node['collapsed'] and node['expandable'])
            self.assertEqual(node['type'], 'image')
            self.assertEqual(node['source']['kind'], 'image')
            expanded = self.store.command('demo', {'op': 'expand', 'ids': [card['id']]})
            self.assertEqual(expanded['nodes'][0]['type'], 'image')
            status, headers, body = self.request(path='/api/source?id=' + card['id'])
            self.assertEqual((status, headers['Content-Type'], body), (200, 'image/png', path.read_bytes()))

    def test_replaced_workspace_path_cannot_redirect_node_preview(self):
        with tempfile.TemporaryDirectory() as other:
            source = self.root / 'note.txt'
            source.write_text('local')
            node = self.store.command('demo', {'op': 'add', 'node': {'file': source.name}})['nodes'][0]
            external = Path(other) / 'note.txt'
            external.write_text('outside')
            source.unlink()
            try:
                source.symlink_to(external)
            except OSError as error:
                self.skipTest(str(error))
            self.assertFalse(self.request()[2]['nodes'][0]['source']['exists'])
            self.assertEqual(self.request(path='/api/source?id=' + node['id'])[0], 404)

    def test_workspace_paths_for_linking_csv_nodes(self):
        with tempfile.TemporaryDirectory() as external:
            paths = [self.root / 'data' / 'net.csv', self.root / '.chalkboard' / 'private.csv',
                     Path(external) / 'net.csv']
            for path in paths:
                path.parent.mkdir(exist_ok=True)
                path.write_text('day,net\n1,2\n')
                self.store.command('demo', dict(op='add', node=dict(file=str(path))))
            nodes = self.request()[2]['nodes']
            self.assertEqual(nodes[0]['source']['workspace_path'], 'data/net.csv')
            self.assertNotIn('workspace_path', nodes[1]['source'])
            self.assertNotIn('workspace_path', nodes[2]['source'])
            entry = self.request(path='/api/files?path=data')[2]['entries'][0]
            self.assertEqual(entry['workspace_path'], nodes[0]['source']['workspace_path'])

    def test_files_picker_returns_paths_without_importing_file_data(self):
        nested = self.root / 'nested'
        nested.mkdir()
        source = self.root / 'my file.txt'
        source.write_text('never upload')
        status, _, body = self.request(path='/api/files')
        self.assertEqual(status, 200)
        by_name = {entry['name']: entry for entry in body['entries']}
        self.assertTrue(by_name['nested']['directory'])
        self.assertFalse(by_name['my file.txt']['directory'])
        self.assertEqual(Path(by_name['my file.txt']['path']), source.resolve())
        self.assertNotIn('.chalkboard', by_name)
        self.assertEqual(self.store.get_board('demo')['nodes'], [])


if __name__ == '__main__':
    unittest.main()
