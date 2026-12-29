"""Run from the checkout with python3 tests/agent_harness/serve.py."""
import argparse
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sys
import threading
import time
from urllib.request import urlopen
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from runner import HERE, NAMES, Workspace
from chalkboard.server import ViewerHandler, secure_equal
from chalkboard.store import ChalkboardError
from chalkboard.tunnel import QuickTunnel


class Handler(ViewerHandler):
    def send_header(self, key, value):
        if key == 'Content-Security-Policy':
            value = value.replace("frame-ancestors 'none'", "frame-ancestors 'self'")
        super().send_header(key, value)

    def do_GET(self):
        try:
            path, query = self.request_context()
            if path == '/health':
                self.respond(self.server.probe, content_type='text/plain')
                return
            if path == '/login' and secure_equal(query.get('token', [''])[0], self.server.token):
                secure = '; Secure' if self.headers.get('X-Forwarded-Proto') == 'https' else ''
                cookie = f'{self.server.cookie_name}={self.server.token}; HttpOnly; SameSite=Lax; Path=/{secure}'
                self.respond('', 303, headers={'Location': '/', 'Set-Cookie': cookie})
                return
            if not self.authenticated():
                self.error('UNAUTHORIZED', 'Open the full harness login link.', 401)
                return
            if path == '/' and 'board' not in query:
                self.respond((HERE / 'index.html').read_bytes(), content_type='text/html; charset=utf-8')
            elif path == '/harness.js':
                self.respond((HERE / 'harness.js').read_bytes(), content_type='text/javascript')
            elif path == '/status':
                self.respond({name: tab.status.copy() for name, tab in self.server.tabs.items()})
            else:
                self.forward(path, query)
        except ChalkboardError as exc:
            self.error(exc.code, str(exc), exc.status)

    def do_POST(self):
        try:
            path, query = self.request_context()
            origin = self.headers.get('Origin')
            allowed = {'http://' + self.headers['Host']}
            if self.server.public_origin:
                allowed.add(self.server.public_origin)
            if not self.authenticated() or origin not in allowed:
                self.error('UNAUTHORIZED', 'Open the harness login link.', 403)
                return
            if path in ('/api/command', '/api/markdown'):
                self.forward(path, query)
                return
            if path not in ('/run', '/reset') or self.headers.get_content_type() != 'application/json':
                self.error('INVALID_REQUEST', 'Expected a JSON harness action.')
                return
            data = json.loads(self.body())
            tab = self.server.tabs[data['name']]
            if not tab.lock.acquire(blocking=False):
                self.respond({'error': 'This workspace is busy.'}, 409)
                return
            try:
                if path == '/reset':
                    tab.reset()
                else:
                    prompt = data['prompt']
                    model = data['model'].strip()
                    if not prompt.strip() or not model or model.startswith('-'):
                        raise ValueError('Enter a prompt and model.')
                    tab.status.update(state='Running', prompt=prompt, reply='', model=model)
                    threading.Thread(target=tab.run, args=(prompt, model), daemon=True).start()
                    tab = None  # Worker owns the lock until Codex exits.
            finally:
                if tab:
                    tab.lock.release()
            self.respond({})
        except (KeyError, AttributeError, TypeError, ValueError, OSError, RuntimeError, ChalkboardError) as exc:
            self.respond({'error': str(exc)}, 400)

    def body(self):
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 < size <= 4_194_304:
            raise ValueError('Invalid request length.')
        return self.rfile.read(size)

    def forward(self, path, query):
        # The viewer already tags every API request with its board name.
        name = query.get('board', [NAMES[0]])[0]
        tab = self.server.tabs.get(name)
        if not tab or path.startswith('//'):
            self.error('NOT_FOUND', 'Unknown workspace.', 404)
            return
        query['board'] = [tab.status.get('board', 'default')]
        headers = {'Authorization': 'Bearer ' + tab.token, 'Content-Type': 'application/json'}
        headers['Origin'] = f'http://127.0.0.1:{tab.port}'
        if 'Range' in self.headers:
            headers['Range'] = self.headers['Range']
        conn = HTTPConnection('127.0.0.1', tab.port, timeout=30)
        try:
            conn.request(self.command, path + '?' + urlencode(query, doseq=True),
                         self.body() if self.command == 'POST' else None, headers)
            response = conn.getresponse()
            extra = {k: v for k, v in response.getheaders() if k in ('Content-Range', 'Accept-Ranges')}
            self.respond(response.read(), response.status, response.getheader('Content-Type'), extra)
        except OSError:
            self.error('VIEWER_ERROR', 'Viewer unavailable.', 502)
        finally:
            conn.close()


def announce_tunnel(server, tunnel, timeout=180):
    # A registered connector can still have an unpublished DNS record.
    # Check this exact instance without sending a login token to an unverified host.
    try:
        origin = tunnel.start()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                with urlopen(origin + '/health', timeout=5) as response:
                    if response.read(100) == server.probe.encode():
                        server.public_origin = origin
                        print(f'{origin}/login?token={server.token}', flush=True)
                        return
            except OSError:
                pass
            time.sleep(2)
        print('Public preview unreachable. Use the local login URL over SSH.', flush=True)
    except ChalkboardError as exc:
        print(f'Tunnel unavailable: {exc}', flush=True)
    tunnel.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8750)
    parser.add_argument('--tunnel', action='store_true')
    args = parser.parse_args()
    with ExitStack() as stack:
        server = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', args.port), Handler))
        server.token = secrets.token_urlsafe(32)
        server.probe = secrets.token_hex(16)
        server.cookie_name = 'agent_test_' + str(server.server_port)
        server.public_origin = None
        server.tabs = {}
        for name in NAMES:
            tab = Workspace(name)
            stack.callback(tab.close)
            server.tabs[name] = tab
        local = f'http://127.0.0.1:{server.server_port}'
        print(f'{local}/login?token={server.token}', flush=True)
        if args.tunnel:
            tunnel = QuickTunnel(local)
            stack.callback(tunnel.stop)
            threading.Thread(target=announce_tunnel, args=(server, tunnel), daemon=True).start()
        server.serve_forever()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
