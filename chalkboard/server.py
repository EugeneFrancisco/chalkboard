"""Loopback-only viewer service. UI and CLI share Store.command operations."""
from __future__ import annotations

import copy
import errno
import hashlib
import tempfile
import shutil
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sqlite3
import re
import stat
import threading
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlencode, urlsplit

from .images import IMAGE_LIMIT, browser_image
from .metrics import read_metrics
from .office import MAX_PACKAGE_BYTES, OFFICE_SUFFIXES, OfficePreviewError, read_preview
from .store import (EXCLUDED_DIRECTORIES, IMAGE_TYPES, METRIC_TYPES, VIDEO_TYPES, ChalkboardError, Store,
                    excluded_path, numpy_preview, open_preview, parse_command_json, preview_kind)
from .tunnel import validate_public_origin

WEB = Path(__file__).parent / 'web'
TEXT_LIMIT = 1024 * 1024  # A Markdown edit must be based on a complete text preview.
MARKDOWN_LOCK = threading.Lock()
MAX_BODY = 2 * 1024 * 1024
CLIENT_DISCONNECT = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)


def source_info(node):
    source = node.get('source')
    if not source:
        raise ChalkboardError('NO_SOURCE', 'This node has no file reference.', 400)
    path = Path(source['path'])
    info = {**source, 'exists': False, 'kind': 'file', 'size': 0, 'version': 'missing'}
    try:
        # A replacement symlink must not redirect a canonical node reference.
        if 'id' in source and path.resolve(strict=True) != path:
            return info
        status = path.stat()
        info.update(exists=True, size=status.st_size, modified=status.st_mtime,
                    version=f'{status.st_mtime_ns}-{status.st_size}-{status.st_ino}')
        info['kind'] = ('folder' if stat.S_ISDIR(status.st_mode) else 'special' if not stat.S_ISREG(status.st_mode) else
                        preview_kind(path))
    except (OSError, ValueError, RuntimeError):
        pass
    return info


def metrics_preview(info):
    if not info['exists']:
        raise ChalkboardError('SOURCE_MISSING', 'The source file cannot be found.', 404)
    if info['kind'] not in METRIC_TYPES:
        raise ChalkboardError('UNSUPPORTED_PREVIEW', 'Choose a TensorBoard or W&B log.', 415)
    try:
        data = read_metrics(Path(info['path']), info['kind'])
    except ValueError as exc:
        raise ChalkboardError('METRICS_UNAVAILABLE', str(exc), 422) from exc
    return {'kind': info['kind'], 'version': info['version'], **data}


def public_board(board, root):
    board = copy.deepcopy(board)
    for node in board['nodes']:
        if node.get('graph', {}).get('file'):
            path = root / node['graph']['file']
            node['csv_version'] = source_info({'source': {'path': str(path)}})['version']
        if node.get('source'):
            info = node['source'] = source_info(node)
            path = Path(info['path'])
            if path.is_relative_to(root) and not excluded_path(relative := path.relative_to(root)):
                info['workspace_path'] = str(relative)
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
    with open_preview(path) as stream:
        return stream.read(limit + 1)


def complete_preview(path, size, limit, message):
    # Reject oversized files before reading and catch growth since the stat.
    if size > limit or len(data := preview_bytes(path, limit)) > limit:
        raise ChalkboardError('SOURCE_TOO_LARGE', message, 413)
    return data


def markdown_version(data):
    return hashlib.sha256(data).hexdigest()


def save_markdown(root, node, command):
    source = Path(node.get('source', {}).get('path', ''))
    if (source.suffix.lower() != '.md' or preview_kind(source) != 'text' or not source.is_relative_to(root)
            or excluded_path(source.relative_to(root))):
        raise ChalkboardError('INVALID_SOURCE', 'Only workspace Markdown files can be edited.', 403)
    text = command.get('text')
    if not isinstance(text, str) or '\x00' in text:
        raise ChalkboardError('INVALID_TEXT', 'Expected a Markdown text document.')
    with MARKDOWN_LOCK:
        temporary = None
        try:
            if source.resolve(strict=True) != source:
                raise ChalkboardError('SOURCE_CHANGED', 'The file location changed. Copy your draft and reload.', 409)
            status = source.stat()
            if status.st_nlink != 1 or (hasattr(os, 'geteuid') and status.st_uid != os.geteuid()) or not os.access(source, os.W_OK) or not status.st_mode & 0o222:
                raise ChalkboardError('READ_ONLY', 'This file is read-only or shared through hard links.', 403)
            original = preview_bytes(source, TEXT_LIMIT)
            if len(original) > TEXT_LIMIT or markdown_version(original) != command.get('version'):
                raise ChalkboardError('SOURCE_CHANGED', 'File changed on disk. Copy your draft before reloading.', 409)
            decoded = original.decode('utf-8-sig')
            other_lines = decoded.replace('\r\n', '')
            if '\x00' in decoded or '\r' in other_lines or ('\r\n' in decoded and '\n' in other_lines):
                raise ChalkboardError('INVALID_TEXT', 'Binary or mixed line endings. Copy your draft before reloading.', 415)
            if '\r\n' in decoded:
                text = text.replace('\r\n', '\n').replace('\n', '\r\n')
            data = text.encode('utf-8-sig' if original.startswith(b'\xef\xbb\xbf') else 'utf-8')
            if len(data) > TEXT_LIMIT:
                raise ChalkboardError('TOO_LARGE', 'Markdown editing is limited to 1 MiB.', 413)
            with tempfile.NamedTemporaryFile(dir=source.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                shutil.copymode(source, temporary)
                os.fsync(stream.fileno())
            if source.resolve(strict=True) != source or source.stat() != status or preview_bytes(source, TEXT_LIMIT) != original:
                raise ChalkboardError('SOURCE_CHANGED', 'File changed on disk. Copy your draft before reloading.', 409)
            os.replace(temporary, source)
            temporary = None
            return {'version': markdown_version(data)}
        except UnicodeError as exc:
            raise ChalkboardError('INVALID_TEXT', 'Markdown editing requires UTF-8.', 415) from exc
        except (OSError, RuntimeError) as exc:
            raise ChalkboardError('SAVE_FAILED', 'Could not save the file. Your draft is still open.', 409) from exc
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR can let two live listeners share a port.
    allow_reuse_address = os.name != 'nt'

    def __init__(self, root, board, port=None, management_token=None):
        self.store = Store(Path(root))
        self.store.get_board(board)  # fail before binding if board is invalid
        self.board = board
        self.public_origin = None
        self.management_token = management_token
        self.token = secrets.token_urlsafe(32)
        try:
            super().__init__(('127.0.0.1', 8743 if port is None else port), ViewerHandler)
        except OSError as exc:
            if port is not None or exc.errno != errno.EADDRINUSE:
                raise
            # Bind directly to port zero so concurrent launches cannot race for a free port.
            super().__init__(('127.0.0.1', 0), ViewerHandler)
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
        try:
            self.send_headers(status, content_type, len(body), headers)
            self.wfile.write(body)
        except CLIENT_DISCONNECT:
            # A cancelled fetch has no client left to receive an IO_ERROR response.
            self.close_connection = True

    def send_headers(self, status, content_type, length, headers):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(length))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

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

    def board_name(self, query):
        return query.get('board', [self.server.board])[0]

    def node(self, query):
        return self.server.store.get_node(self.board_name(query), query.get('id', [''])[0])

    def send_video(self, source):
        with open_preview(source) as stream:
            size = os.fstat(stream.fileno()).st_size
            start, end = 0, size - 1
            headers = {'Accept-Ranges': 'bytes'}
            # Browsers request single byte ranges for metadata and seeking.
            match = re.fullmatch(r'bytes=([0-9]{0,20})-([0-9]{0,20})', self.headers.get('Range', ''))
            if match and any(match.groups()):
                first, last = match.groups()
                start = int(first) if first else max(0, size - int(last))
                if first and last:
                    end = min(end, int(last))
                if start > end:
                    self.respond(b'', 416, headers={'Content-Range': f'bytes */{size}'})
                    return
                headers['Content-Range'] = f'bytes {start}-{end}/{size}'
            remaining = end - start + 1
            stream.seek(start)
            try:
                self.send_headers(206 if 'Content-Range' in headers else 200,
                                  VIDEO_TYPES[source.suffix.lower()], remaining, headers)
                while remaining:
                    chunk = stream.read(min(remaining, 256 * 1024))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except CLIENT_DISCONNECT:
                # Seeking or closing a player cancels the previous request.
                self.close_connection = True

    def send_preview(self, source, info, query, slide=1, numpy=None):
        if not info['exists']:
            raise ChalkboardError('SOURCE_MISSING', 'The source file cannot be found.', 404)
        if info['kind'] == 'video':
            self.send_video(source)
        elif info['kind'] == 'pdf':
            data = complete_preview(source, info['size'], 64 * 1024 * 1024, 'PDF previews are limited to 64 MB.')
            self.respond(data, content_type='application/pdf', headers={'Content-Disposition': 'attachment'})
        elif info['kind'] == 'image':
            data = complete_preview(source, info['size'], IMAGE_LIMIT, 'Image preview is limited to 32 MB.')
            try:
                data, mime = browser_image(source, data)
            except ValueError as exc:
                raise ChalkboardError('IMAGE_PREVIEW_UNAVAILABLE', str(exc), 422) from exc
            self.respond(data, content_type=mime)
        elif info['kind'] == 'text':
            data = preview_bytes(source, TEXT_LIMIT)
            text = data[:TEXT_LIMIT].decode('utf-8', errors='replace')
            headers = {}
            if len(data) > TEXT_LIMIT:
                text += '\n\n[Preview truncated at 1 MB]'
            elif source.suffix.lower() == '.md':
                try:
                    decoded = data.decode('utf-8-sig')
                    if '\x00' not in decoded:
                        headers['X-Markdown-Version'] = markdown_version(data)
                except UnicodeError:
                    pass
            self.respond(text, content_type='text/plain; charset=utf-8', headers=headers)
        elif info['kind'] == 'numpy':
            try:
                settings = parse_command_json(query['numpy'][0]) if 'numpy' in query else numpy or {}
                row = int(query.get('row', ['0'])[0])
                column = int(query.get('column', ['0'])[0])
                plot = query.get('plot', ['0'])[0]
                if plot not in ('0', '1'):
                    raise ValueError
            except (ValueError, RecursionError) as exc:
                raise ChalkboardError('INVALID_NUMPY', 'Use JSON numpy settings, integer offsets and plot=0 or 1.') from exc
            self.respond(numpy_preview(source, settings, row=row, column=column, plot=plot == '1'))
        elif info['kind'] in METRIC_TYPES:
            self.respond(metrics_preview(info))
        elif info['kind'] in OFFICE_SUFFIXES.values():
            if info['kind'] == 'powerpoint':
                value = query.get('slide', [str(slide)])[0]
                if not re.fullmatch(r'[0-9]{1,10}', value) or not 1 <= int(value) <= 2**31 - 1:
                    raise ChalkboardError('INVALID_SLIDE', 'Choose a positive slide number.', 400)
                slide = int(value)
            sheet = query.get('sheet', ['0'])[0] if info['kind'] == 'excel' else '0'
            if not (sheet.isascii() and sheet.isdecimal() and len(sheet) <= 6):
                raise ChalkboardError('INVALID_SHEET', 'Choose a worksheet from the workbook.', 400)
            data = complete_preview(source, info['size'], MAX_PACKAGE_BYTES, 'Office previews are limited to 32 MB.')
            try:
                self.respond(read_preview(data, info['kind'], int(sheet), slide=slide))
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
                location = '/?' + urlencode({'board': self.board_name(query)})
                public_host = urlsplit(self.server.public_origin).netloc if self.server.public_origin else None
                tunneled = public_host and (self.headers.get('Host') == public_host or self.headers.get('X-Forwarded-Proto') == 'https')
                secure = '; Secure' if tunneled else ''
                self.respond(b'', 303, headers={'Location': location, 'Set-Cookie': f'{self.server.cookie_name}={self.server.token}; HttpOnly; SameSite=Lax; Path=/{secure}'})
                return
            if not self.authenticated():
                raise ChalkboardError('UNAUTHORIZED', 'Open the complete viewer URL printed by chalkboard view.', 401)
            if re.fullmatch(r'/vendor/[a-zA-Z0-9_.-]+\.(js|mjs|css|woff2)', path):
                asset = WEB / path[1:]
                if not asset.is_file():
                    raise ChalkboardError('NOT_FOUND', 'Unknown asset.', 404)
                self.respond(asset.read_bytes(), content_type={'.js':'text/javascript', '.mjs':'text/javascript', '.css':'text/css', '.woff2':'font/woff2'}[asset.suffix])
            elif path in ('/', '/markdown.js', '/office.js', '/pager.js', '/powerpoint.js', '/pdf.js',
                          '/find.js', '/find.css', '/numpy.js', '/numpy.css',
                          '/cardstock-geometry.js', '/cardstock-worker.js',
                          '/app.js', '/design.js', '/graphs.js', '/metrics.js', '/arrows.js', '/toolbar.js', '/style.css', '/pages.css'):
                asset = WEB / ('index.html' if path == '/' else path[1:])
                types = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css'}
                self.respond(asset.read_bytes(), content_type=types[asset.suffix] + '; charset=utf-8')
            elif path.startswith('/icons/'):
                name = path[len('/icons/'):]
                if not re.fullmatch(r'[a-zA-Z0-9_-]+\.(png|svg)', name):
                    raise ChalkboardError('NOT_FOUND', 'Unknown icon.', 404)
                asset = WEB / 'icons' / name
                if not asset.is_file():
                    raise ChalkboardError('NOT_FOUND', 'Unknown icon.', 404)
                content_type = 'image/svg+xml' if asset.suffix == '.svg' else 'image/png'
                self.respond(asset.read_bytes(), content_type=content_type)
            elif path == '/api/board':
                board = self.server.store.get_board(self.board_name(query))
                self.respond(public_board(board, self.server.store.root))
            elif path == '/api/boards':
                self.respond(self.server.store.list_boards())
            elif path == '/api/source-info':
                self.respond(source_info(self.node(query)))
            elif path == '/api/source':
                node = self.node(query)
                info = source_info(node)
                self.send_preview(Path(info['path']), info, query, node.get('slide', 1), node.get('numpy'))
            elif path == '/api/file-preview':
                # A pending node needs source content before its add command has
                # committed. Limit this path-based preview to the visible workspace.
                root = self.server.store.root
                supplied = query.get('path', [''])[0]
                if not supplied:
                    raise ChalkboardError('INVALID_SOURCE', 'A workspace file path is required.', 400)
                if 'relative_to' in query:
                    reference = self.node({**query, 'id': query['relative_to']})
                    if not reference.get('source', {}).get('name', '').lower().endswith('.md'):
                        raise ChalkboardError('INVALID_SOURCE', 'Expected a Markdown node.', 400)
                    if Path(supplied).suffix.lower() not in IMAGE_TYPES or Path(supplied).is_absolute():
                        raise ChalkboardError('INVALID_SOURCE', 'Expected a relative image path.', 400)
                    candidate = Path(reference['source']['path']).parent / supplied
                else:
                    candidate = Path(supplied).expanduser()
                if not candidate.is_absolute():
                    candidate = root / candidate
                try:
                    source = candidate.resolve()
                except (OSError, RuntimeError) as exc:
                    raise ChalkboardError('INVALID_SOURCE', 'This file path cannot be resolved.', 400) from exc
                if not source.is_relative_to(root):
                    raise ChalkboardError('OUTSIDE_WORKSPACE', 'Preview files inside this Chalkboard directory.', 403)
                if excluded_path(source.relative_to(root)):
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
                    if child.name in EXCLUDED_DIRECTORIES:
                        continue
                    try:
                        if child.resolve().is_relative_to(root):
                            is_dir = child.is_dir()
                            entries.append({'name': child.name, 'path': str(child), 'directory': is_dir,
                                            'workspace_path': str(child.relative_to(root)),
                                            'kind': 'folder' if is_dir else preview_kind(child)})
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
            if path not in ('/api/command', '/api/markdown'):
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
                command = parse_command_json(self.rfile.read(length))
            except ValueError:
                raise ChalkboardError('INVALID_JSON', 'The command body must be valid JSON.', 400)
            if not isinstance(command, dict):
                raise ChalkboardError('INVALID_COMMAND', 'A command must be a JSON object.', 400)
            if path == '/api/markdown':
                if not origin:
                    raise ChalkboardError('INVALID_ORIGIN', 'A viewer origin is required.', 403)
                node = self.node(query)
                result = save_markdown(self.server.store.root, node, command)
                # Capture the replacement inode before acknowledging the save.
                self.server.store.refresh_after_save([node], replaced=True)
                self.respond(result)
                return
            revision = command.pop('expected_revision', None)
            result = self.server.store.command(self.board_name(query), command, expected_revision=revision)
            self.respond(public_board(result, self.server.store.root))
        except ChalkboardError as exc:
            self.error(exc.code, exc.message, exc.status)
        except sqlite3.Error:
            self.error('STORAGE_ERROR', 'Board storage could not be read or committed.', 503)
        except (OSError, ValueError) as exc:
            self.error('IO_ERROR', str(exc), 400)


def serve(root, board, port=None, open_browser=False, tunnel=False, cloudflared=None, management_token=None, ready_callback=None):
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
