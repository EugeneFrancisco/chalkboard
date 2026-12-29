"""Loopback-only viewer service. UI and CLI share Store.command operations."""
from __future__ import annotations

import copy
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sqlite3
import stat
import threading
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit

from .office import MAX_PACKAGE_BYTES, OFFICE_SUFFIXES, OfficePreviewError, read_preview
from .store import ChalkboardError, Store, TEXT_SUFFIXES, TEXT_NAMES
from .tunnel import validate_public_origin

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
                        'text' if (path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES) else
                        OFFICE_SUFFIXES.get(path.suffix.lower(), 'file'))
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

    def __init__(self, root, board, port=8743, management_token=None):
        self.store = Store(Path(root))
        self.store.get_board(board)  # fail before binding if board is invalid
        self.board = board
        self.public_origin = None
        self.management_token = management_token
        self.token = secrets.token_urlsafe(32)
        super().__init__(('127.0.0.1', port), ViewerHandler)
        self.cookie_name = f'chalkboard_session_{self.server_port}'

    def configure_public_origin(self, origin):
        self.public_origin = validate_public_origin(origin) if origin is not None else None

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
            parsed_host = urlsplit('http://' + host)
            hostname = parsed_host.hostname
            valid_host = (not parsed_host.username and not parsed_host.password and
                          not parsed_host.path and not parsed_host.query and not parsed_host.fragment and
                          (parsed_host.port is None or 1 <= parsed_host.port <= 65535) and
                          len(self.headers.get_all('Host', [])) == 1)
        except ValueError:
            hostname, valid_host = None, False
        public_host = urlsplit(self.server.public_origin).netloc if self.server.public_origin else None
        if not valid_host or (hostname not in ('localhost', '127.0.0.1', '::1') and host != public_host):
            raise ChalkboardError('INVALID_HOST', 'Use the localhost or configured tunnel viewer address.', 403)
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

    def send_preview(self, source, info, query):
        if not info['exists']:
            raise ChalkboardError('SOURCE_MISSING', 'The source file cannot be found.', 404)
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
        elif info['kind'] in OFFICE_SUFFIXES.values():
            if info['size'] > MAX_PACKAGE_BYTES:
                raise ChalkboardError('SOURCE_TOO_LARGE', 'Office previews are limited to 32 MB.', 413)
            data = preview_bytes(source, MAX_PACKAGE_BYTES)
            if len(data) > MAX_PACKAGE_BYTES:
                raise ChalkboardError('SOURCE_TOO_LARGE', 'Office previews are limited to 32 MB.', 413)
            sheet = query.get('sheet', ['0'])[0]
            if not (sheet.isascii() and sheet.isdecimal() and len(sheet) <= 6):
                raise ChalkboardError('INVALID_SHEET', 'Choose a worksheet from the workbook.', 400)
            try:
                self.respond(read_preview(data, info['kind'], int(sheet)))
            except OfficePreviewError as exc:
                raise ChalkboardError('OFFICE_PREVIEW_UNAVAILABLE', str(exc), 422) from exc
        else:
            raise ChalkboardError('UNSUPPORTED_PREVIEW', 'This file type has no preview in the prototype.', 415)

    def do_GET(self):
        try:
            path, query = self.request_context()
            if path == '/' and 'token' in query:
                if not secure_equal(query['token'][0], self.server.token):
                    raise ChalkboardError('UNAUTHORIZED', 'Open the complete viewer URL printed by chalkboard view.', 401)
                location = '/?' + urlencode({'board': query.get('board', [self.server.board])[0]})
                public_host = urlsplit(self.server.public_origin).netloc if self.server.public_origin else None
                tunneled = public_host and (self.headers.get('Host') == public_host or self.headers.get('X-Forwarded-Proto') == 'https')
                secure = '; Secure' if tunneled else ''
                self.respond(b'', 303, headers={'Location': location, 'Set-Cookie': f'{self.server.cookie_name}={self.server.token}; HttpOnly; SameSite=Lax; Path=/{secure}'})
                return
            if not self.authenticated():
                raise ChalkboardError('UNAUTHORIZED', 'Open the complete viewer URL printed by chalkboard view.', 401)
            if path in ('/', '/app.js', '/toolbar.js', '/office.js', '/style.css'):
                asset = WEB / ('index.html' if path == '/' else path[1:])
                types = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css'}
                self.respond(asset.read_bytes(), content_type=types[asset.suffix] + '; charset=utf-8')
            elif path.startswith('/icons/'):
                name = path[len('/icons/'):]
                if '/' in name or not name.endswith('.png') or not name.replace('-', '').replace('_', '').replace('.png', '').isalnum():
                    raise ChalkboardError('NOT_FOUND', 'Unknown icon.', 404)
                asset = WEB / 'icons' / name
                if not asset.is_file():
                    raise ChalkboardError('NOT_FOUND', 'Unknown icon.', 404)
                self.respond(asset.read_bytes(), content_type='image/png')
            elif path == '/api/board':
                self.respond(public_board(self.selected_board(query)))
            elif path == '/api/boards':
                self.respond(self.server.store.list_boards())
            elif path == '/api/source-info':
                self.respond(source_info(self.node(query)))
            elif path == '/api/source':
                node = self.node(query)
                info = source_info(node)
                self.send_preview(Path(info['path']), info, query)
            elif path == '/api/file-preview':
                # A pending node needs source content before its add command has
                # committed. Limit this path-based preview to the visible workspace.
                root = self.server.store.root
                supplied = query.get('path', [''])[0]
                if not supplied:
                    raise ChalkboardError('INVALID_SOURCE', 'A workspace file path is required.', 400)
                candidate = Path(supplied).expanduser()
                if not candidate.is_absolute():
                    candidate = root / candidate
                try:
                    source = candidate.resolve()
                except (OSError, RuntimeError) as exc:
                    raise ChalkboardError('INVALID_SOURCE', 'This file path cannot be resolved.', 400) from exc
                if not source.is_relative_to(root):
                    raise ChalkboardError('OUTSIDE_WORKSPACE', 'Preview files inside this Chalkboard directory.', 403)
                if any(part in ('.chalkboard', '.git', '__pycache__') for part in source.relative_to(root).parts):
                    raise ChalkboardError('UNSUPPORTED_PREVIEW', 'This application folder cannot be previewed.', 403)
                info = source_info({'source': {'path': str(source), 'name': source.name}})
                self.send_preview(source, info, query)
            elif path == '/api/files':
                root = self.server.store.root
                supplied_path = query.get('path', [''])[0]
                directory = Path(supplied_path).expanduser() if supplied_path else root
                if not directory.is_absolute():
                    directory = root / directory
                try:
                    directory = directory.resolve()
                except (OSError, RuntimeError) as exc:
                    raise ChalkboardError('INVALID_DIRECTORY', 'This directory path cannot be resolved.', 400) from exc
                if not directory.is_relative_to(root):
                    raise ChalkboardError('OUTSIDE_WORKSPACE', 'Browse files inside this Chalkboard directory.', 403)
                if not directory.is_dir():
                    raise ChalkboardError('NOT_A_DIRECTORY', 'Select an existing directory.', 400)
                entries = []
                for child in directory.iterdir():
                    if child.name in ('.chalkboard', '.git', '__pycache__'):
                        continue
                    try:
                        if child.resolve().is_relative_to(root):
                            entries.append({'name': child.name, 'path': str(child), 'directory': child.is_dir()})
                    except (OSError, RuntimeError):
                        continue
                entries.sort(key=lambda item: (not item['directory'], item['name'].casefold()))
                breadcrumbs = [{'name': root.name or str(root), 'path': str(root)}]
                location = root
                for component in directory.relative_to(root).parts:
                    location = location / component
                    breadcrumbs.append({'name': component, 'path': str(location)})
                self.respond({'root': str(root), 'root_name': root.name or str(root), 'path': str(directory),
                              'parent': str(directory.parent) if directory != root else None, 'breadcrumbs': breadcrumbs,
                              'entries': entries[:2000], 'truncated': len(entries) > 2000})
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
            host = self.headers.get('Host', '')
            local = urlsplit('http://' + host).hostname in ('localhost', '127.0.0.1', '::1')
            allowed_origins = {'http://' + host} if local else set()
            if self.server.public_origin:
                allowed_origins.add(self.server.public_origin)
            if origin and origin not in allowed_origins:
                raise ChalkboardError('INVALID_ORIGIN', 'Cross-origin changes are not allowed.', 403)
            if path == '/api/shutdown':
                if not self.server.management_token or not secure_equal(self.headers.get('X-Chalkboard-Management'), self.server.management_token):
                    raise ChalkboardError('UNAUTHORIZED', 'Managed preview authentication is required.', 401)
                self.respond({'stopping': True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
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


def serve(root, board, port=8743, open_browser=False, tunnel=False, cloudflared=None, management_token=None, ready_callback=None):
    import webbrowser
    from .tunnel import QuickTunnel
    server = ViewerServer(root, board, port, management_token=management_token)
    connector = None
    closing = threading.Event()
    try:
        print(f'Chalkboard: {board}', flush=True)
        print('Local: ' + server.url, flush=True)
        url = server.url
        if tunnel:
            print('Connecting Cloudflare tunnel…', flush=True)
            connector = QuickTunnel(f'http://127.0.0.1:{server.server_port}', binary=cloudflared)
            origin = connector.start()
            server.configure_public_origin(origin)
            url = origin + '/?' + urlencode({'board': board, 'token': server.token})
            print('Public: ' + url, flush=True)
            tunnel_process = connector.process
            def monitor():
                tunnel_process.wait()
                if not closing.is_set():
                    print('Cloudflare tunnel stopped. Restart with --tunnel for a new link.', flush=True)
                    server.shutdown()
            threading.Thread(target=monitor, name='cloudflared-monitor', daemon=True).start()
        if ready_callback:
            ready_callback(server, url)
        print('Press Ctrl+C to stop' + (' the viewer and tunnel.' if tunnel else '.'), flush=True)
        if open_browser:
            webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        closing.set()
        if connector:
            connector.stop()
        server.server_close()
