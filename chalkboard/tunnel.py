"""Temporary Cloudflare Quick Tunnels for loopback development servers.

No account, tunnel credentials, or bootstrap tokens are stored by this module.
cloudflared is an optional external executable, never a runtime dependency of
local-only viewing. The caller owns the process and must stop it on exit.
"""
from __future__ import annotations

from collections import deque
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time
from urllib.parse import urlsplit, urlunsplit

from .store import ChalkboardError

PUBLIC_HOST = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.trycloudflare\.com')
PUBLIC_URL = re.compile(r'https://[a-z0-9-]+\.trycloudflare\.com(?![a-zA-Z0-9_.:-])')


def validate_public_origin(url):
    try:
        parsed = urlsplit(url)
        valid = (parsed.scheme == 'https' and parsed.hostname is not None and
                 PUBLIC_HOST.fullmatch(parsed.hostname) and parsed.username is None and
                 parsed.password is None and parsed.port is None and
                 parsed.path in ('', '/') and not parsed.query and not parsed.fragment)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ChalkboardError('INVALID_TUNNEL_ORIGIN', 'Expected an exact HTTPS trycloudflare.com tunnel origin.')
    return f'https://{parsed.hostname}'


def local_origin(url):
    try:
        parsed = urlsplit(url)
        valid = (parsed.scheme in ('http', 'https') and parsed.hostname in ('localhost', '127.0.0.1', '::1')
                 and parsed.username is None and parsed.password is None and (parsed.port is None or 1 <= parsed.port <= 65535))
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ChalkboardError('INVALID_TUNNEL_TARGET', 'Tunnel targets must be HTTP(S) URLs on localhost or a loopback address.')
    return urlunsplit((parsed.scheme, parsed.netloc, '', '', ''))


def find_cloudflared(binary=None):
    requested = binary or os.environ.get('CLOUDFLARED_PATH')
    if requested:
        candidate = shutil.which(str(requested))
        if candidate:
            return candidate
        raise ChalkboardError('CLOUDFLARED_NOT_FOUND', f'Cannot execute cloudflared at {requested}.')
    candidate = shutil.which('cloudflared')
    if candidate:
        return candidate
    bundled = Path(__file__).resolve().parent.parent / '.tools' / ('cloudflared.exe' if os.name == 'nt' else 'cloudflared')
    if bundled.is_file() and os.access(bundled, os.X_OK):
        return str(bundled)
    raise ChalkboardError('CLOUDFLARED_NOT_FOUND', 'Install cloudflared, run python3 scripts/install_cloudflared.py from the development repository, or set CLOUDFLARED_PATH.')


class QuickTunnel:
    def __init__(self, local_url, binary=None, timeout=45):
        self.local_url = local_origin(local_url)
        self.binary = binary
        self.timeout = timeout
        self.process = None
        self.public_origin = None
        self.logs = deque(maxlen=30)
        self._reader = None

    def start(self):
        if self.process is not None:
            raise ChalkboardError('TUNNEL_RUNNING', 'This tunnel has already been started.')
        binary = find_cloudflared(self.binary)
        host = urlsplit(self.local_url).netloc
        args = [binary, 'tunnel', '--no-autoupdate', '--url', self.local_url,
                '--http-host-header', host, '--protocol', 'http2', '--metrics', '127.0.0.1:0']
        try:
            self.process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            text=True, encoding='utf-8', errors='replace', bufsize=1)
        except OSError as exc:
            raise ChalkboardError('TUNNEL_START_FAILED', f'Could not start cloudflared: {exc}') from exc
        events = queue.Queue()
        ready = threading.Event()
        def consume():
            try:
                for line in self.process.stdout:
                    line = line.rstrip()[:8000]
                    self.logs.append(line)
                    # After startup, keep draining output without growing a queue.
                    if ready.is_set():
                        continue
                    match = PUBLIC_URL.search(line)
                    if match:
                        events.put(('url', match.group(0)))
                    if 'Registered tunnel connection' in line:
                        events.put(('connected', None))
            finally:
                events.put(('closed', None))
        self._reader = threading.Thread(target=consume, name='cloudflared-output', daemon=True)
        self._reader.start()
        deadline, connected = time.monotonic() + self.timeout, False
        try:
            while time.monotonic() < deadline:
                try:
                    event, value = events.get(timeout=min(.25, max(.001, deadline-time.monotonic())))
                except queue.Empty:
                    if self.process.poll() is not None:
                        break
                    continue
                if event == 'url':
                    self.public_origin = validate_public_origin(value)
                elif event == 'connected':
                    connected = True
                elif event == 'closed':
                    break
                if self.public_origin and connected:
                    ready.set()
                    return self.public_origin
            if self.process.poll() is None:
                raise ChalkboardError('TUNNEL_TIMEOUT', 'Cloudflare did not establish a tunnel in time. Check outbound network access and retry. ' + '\n'.join(list(self.logs)[-3:])[-1200:])
            detail = '\n'.join(list(self.logs)[-6:])[-3000:]
            raise ChalkboardError('TUNNEL_START_FAILED', f'cloudflared exited before connecting. {detail}')
        except BaseException:
            self.stop()
            raise

    def stop(self):
        process = self.process
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if self._reader:
            self._reader.join(timeout=1)
        if process.stdout:
            process.stdout.close()
        self.process = None
