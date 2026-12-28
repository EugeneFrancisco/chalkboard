"""Loopback-only viewer service. UI and CLI share Store.command operations."""
from __future__ import annotations

import copy
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sqlite3
import stat
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit

from .store import ChalkboardError, Store, TEXT_SUFFIXES, TEXT_NAMES

WEB = Path(__file__).parent / 'web'
IMAGE_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp', '.bmp': 'image/bmp'}
MAX_BODY = 2 * 1024 * 1024


def source_info(node):
    source = node.get('source')
    if not source:
        raise ChalkboardError('NO_SOURCE', 'This node has no file reference.', 400)
    path = Path(source['path'])
    info = {**source, 'exists': False, 'kind': 'file', 'size': 0, 'version': 'missing'}
    try:
        status = path.stat()
        info.update(exists=True, size=status.st_size, modified=status.st_mtime,
                    version=f'{status.st_mtime_ns}-{status.st_size}-{status.st_ino}')
        info['kind'] = ('folder' if stat.S_ISDIR(status.st_mode) else 'special' if not stat.S_ISREG(status.st_mode) else
                        'image' if path.suffix.lower() in IMAGE_TYPES else
                        'text' if (path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES) else 'file')
    except (OSError, ValueError):
        pass
    return info


def public_board(board):
    board = copy.deepcopy(board)
    for node in board['nodes']:
        if node.get('source'):
            node['source'] = source_info(node)
    board['coordinates'] = {'unit': 'lattice', 'pixels_per_unit': 24, 'anchor': 'top-left', 'x_direction': 'right', 'y_direction': 'down', 'infinite': True}
    return board


def secure_equal(value, expected):
    if not isinstance(value, str):
        return False
    try:
        return secrets.compare_digest(value.encode('utf-8'), expected.encode('utf-8'))
    except UnicodeError:
        return False


def preview_bytes(path, limit):
    # O_NONBLOCK closes the stat/open FIFO race on platforms with special files.
    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(descriptor, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ChalkboardError('UNSUPPORTED_PREVIEW', 'Only regular files can be previewed.', 415)
        return stream.read(limit + 1)


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, root, board, port=8743):
        self.store = Store(Path(root))
        self.store.get_board(board)  # fail before binding if board is invalid
        self.board = board
        self.token = secrets.token_urlsafe(32)
        super().__init__(('127.0.0.1', port), ViewerHandler)
        self.cookie_name = f'chalkboard_session_{self.server_port}'

    @property
    def url(self):
        return f'http://localhost:{self.server_port}/?{urlencode({"board": self.board, "token": self.token})}'


class ViewerHandler(BaseHTTPRequestHandler):
    server_version = 'Chalkboard/0.1'

    def log_message(self, *_args):
        pass  # Never log token-bearing bootstrap URLs.

    def respond(self, body, status=200, content_type='application/json; charset=utf-8', headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def error(self, code, message, status=400):
        self.respond({'error': {'code': code, 'message': message}}, status)

    def request_context(self):
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        host = self.headers.get('Host', '')
        try:
            hostname = urlsplit('http://' + host).hostname
        except ValueError:
            hostname = None
        if hostname not in ('localhost', '127.0.0.1', '::1'):
            raise ChalkboardError('INVALID_HOST', 'Use the localhost viewer address.', 403)
        return parsed.path, query

    def authenticated(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except Exception:
            return False
        value = cookie.get(self.server.cookie_name)
        bearer = self.headers.get('Authorization', '')
        return (value is not None and secure_equal(value.value, self.server.token)) or secure_equal(bearer, 'Bearer ' + self.server.token)

    def selected_board(self, query):
        return self.server.store.get_board(query.get('board', [self.server.board])[0])

    def node(self, query):
        board = self.selected_board(query)
        node_id = query.get('id', [''])[0]
        for node in board['nodes']:
            if node['id'] == node_id:
                return node
        raise ChalkboardError('NODE_NOT_FOUND', 'The referenced node does not exist.', 404)

    def do_GET(self):
        try:
            path, query = self.request_context()
            if path == '/' and 'token' in query:
                if not secure_equal(query['token'][0], self.server.token):
                    raise ChalkboardError('UNAUTHORIZED', 'Open the complete viewer URL printed by chalkboard view.', 401)
                location = '/?' + urlencode({'board': query.get('board', [self.server.board])[0]})
                self.respond(b'', 303, headers={'Location': location, 'Set-Cookie': f'{self.server.cookie_name}={self.server.token}; HttpOnly; SameSite=Strict; Path=/'})
                return
            if not self.authenticated():
                raise ChalkboardError('UNAUTHORIZED', 'Open the complete viewer URL printed by chalkboard view.', 401)
            if path in ('/', '/app.js', '/style.css'):
                asset = WEB / ('index.html' if path == '/' else path[1:])
                types = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css'}
                self.respond(asset.read_bytes(), content_type=types[asset.suffix] + '; charset=utf-8')
            elif path == '/api/board':
                self.respond(public_board(self.selected_board(query)))
            elif path == '/api/boards':
                self.respond(self.server.store.list_boards())
            elif path == '/api/source-info':
                self.respond(source_info(self.node(query)))
            elif path == '/api/source':
                node = self.node(query)
                info = source_info(node)
                if not info['exists']:
                    raise ChalkboardError('SOURCE_MISSING', 'The source file cannot be found.', 404)
                source = Path(info['path'])
                if info['kind'] == 'image':
                    if info['size'] > 32 * 1024 * 1024:
                        raise ChalkboardError('SOURCE_TOO_LARGE', 'Image preview is limited to 32 MB.', 413)
                    data = preview_bytes(source, 32 * 1024 * 1024)
                    if len(data) > 32 * 1024 * 1024:
                        raise ChalkboardError('SOURCE_TOO_LARGE', 'Image preview is limited to 32 MB.', 413)
                    self.respond(data, content_type=IMAGE_TYPES[source.suffix.lower()])
                elif info['kind'] == 'text':
                    data = preview_bytes(source, 1024 * 1024)
                    text = data[:1024 * 1024].decode('utf-8', errors='replace')
                    if len(data) > 1024 * 1024:
                        text += '\n\n[Preview truncated at 1 MB]'
                    self.respond(text, content_type='text/plain; charset=utf-8')
                else:
                    raise ChalkboardError('UNSUPPORTED_PREVIEW', 'This file type has no preview in the prototype.', 415)
            elif path == '/api/files':
                directory = Path(query.get('path', [str(self.server.store.root)])[0]).expanduser().resolve()
                if not directory.is_dir():
                    raise ChalkboardError('NOT_A_DIRECTORY', 'Select an existing directory.', 400)
                entries = []
                for child in directory.iterdir():
                    if child.name in ('.chalkboard', '.git', '__pycache__'):
                        continue
                    try:
                        entries.append({'name': child.name, 'path': str(child), 'directory': child.is_dir()})
                    except OSError:
                        continue
                entries.sort(key=lambda item: (not item['directory'], item['name'].casefold()))
                self.respond({'path': str(directory), 'parent': str(directory.parent), 'entries': entries[:2000], 'truncated': len(entries) > 2000})
            elif path == '/favicon.ico':
                self.respond(b'', 204, 'image/x-icon')
            else:
                self.error('NOT_FOUND', 'This endpoint does not exist.', 404)
        except ChalkboardError as exc:
            self.error(exc.code, exc.message, exc.status)
        except sqlite3.Error:
            self.error('STORAGE_ERROR', 'Board storage could not be read or committed.', 503)
        except (OSError, ValueError) as exc:
            self.error('IO_ERROR', str(exc), 400)

    def do_POST(self):
        try:
            path, query = self.request_context()
            if not self.authenticated():
                raise ChalkboardError('UNAUTHORIZED', 'Viewer authentication is required.', 401)
            origin = self.headers.get('Origin')
            if origin and origin != 'http://' + self.headers.get('Host', ''):
                raise ChalkboardError('INVALID_ORIGIN', 'Cross-origin changes are not allowed.', 403)
            if path != '/api/command':
                raise ChalkboardError('NOT_FOUND', 'This endpoint does not exist.', 404)
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise ChalkboardError('INVALID_CONTENT_TYPE', 'Send commands as application/json.', 415)
            try:
                length = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                raise ChalkboardError('INVALID_BODY', 'Command body must be between 1 byte and 2 MB.', 413)
            try:
                command = json.loads(self.rfile.read(length), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
            except (ValueError, UnicodeError):
                raise ChalkboardError('INVALID_JSON', 'The command body must be valid JSON.', 400)
            if not isinstance(command, dict):
                raise ChalkboardError('INVALID_COMMAND', 'A command must be a JSON object.', 400)
            revision = command.pop('expected_revision', None)
            board = self.selected_board(query)
            result = self.server.store.command(board['name'], command, expected_revision=revision)
            self.respond(public_board(result))
        except ChalkboardError as exc:
            self.error(exc.code, exc.message, exc.status)
        except sqlite3.Error:
            self.error('STORAGE_ERROR', 'Board storage could not be read or committed.', 503)
        except (OSError, ValueError) as exc:
            self.error('IO_ERROR', str(exc), 400)


def serve(root, board, port=8743, open_browser=False):
    import webbrowser
    server = ViewerServer(root, board, port)
    print(f'Chalkboard: {board}', flush=True)
    print(server.url, flush=True)
    print('Listening on 127.0.0.1. Press Ctrl+C to stop.', flush=True)
    if open_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
