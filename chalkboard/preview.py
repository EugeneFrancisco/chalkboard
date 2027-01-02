"""Managed background previews independent of the launching terminal.

Runtime records and logs live in a private, ignored .chalkboard/runtime folder.
They contain login links and must not be shared or committed. The separate
management secret never appears in a browser link or normal command output.
"""
from __future__ import annotations

import argparse
from http.client import IncompleteRead
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlencode, urlsplit

from .store import ChalkboardError, Store
from .tunnel import local_origin


_SECRET_ENV = 'CHALKBOARD_PREVIEW_MANAGEMENT'


def _paths(root, board):
    store = Store(root)
    board_id = store.get_board(board)['id']
    directory = store.directory / 'runtime'
    directory.mkdir(mode=0o700, exist_ok=True)
    return store.root, board_id, directory / (board_id + '.json'), directory / (board_id + '.log')


def _read(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, record):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(record, stream, ensure_ascii=False)
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def _request(record, shutdown=False):
    origin = local_origin(record['local_url'])
    if urlsplit(origin).scheme != 'http':
        raise ValueError('Managed preview listener must use loopback HTTP.')
    headers = {'Authorization': 'Bearer ' + record['access_token']}
    if shutdown:
        headers['X-Chalkboard-Management'] = record['management_token']
        request = urllib.request.Request(origin + '/api/shutdown', data=b'', headers=headers, method='POST')
    else:
        request = urllib.request.Request(origin + '/api/board?' + urlencode({'board': record['board']}), headers=headers)
    with urllib.request.urlopen(request, timeout=2) as response:
        result = json.load(response)
    if not shutdown and result.get('id') != record.get('board_id'):
        raise ValueError('A different board is listening at this port.')
    return result


def status(root, board):
    _, _, path, log = _paths(root, board)
    return _status(board, _read(path), log)


def _status(board, record, log):
    if record.get('state') == 'running':
        try:
            _request(record)
            return {'running': True, 'board': board, 'pid': record['pid'],
                    'local_url': record['local_url'], 'public_url': record.get('public_url'), 'log': str(log)}
        except (OSError, ValueError, KeyError, ChalkboardError):
            pass
    return {'running': False, 'board': board, 'log': str(log)}


def start(root, board, port=None, tunnel=False, cloudflared=None, timeout=60):
    root, _, path, log = _paths(root, board)
    existing = _status(board, _read(path), log)
    if existing['running']:
        if bool(existing.get('public_url')) != bool(tunnel):
            raise ChalkboardError('PREVIEW_RUNNING', 'Stop the existing preview before changing its tunnel mode.')
        return existing
    secret = secrets.token_urlsafe(32)
    environment = os.environ.copy()
    environment[_SECRET_ENV] = secret
    environment['PYTHONIOENCODING'] = 'utf-8'  # Private log encoding is fixed across platforms.
    command = [sys.executable, '-m', 'chalkboard.preview', str(root), board]
    if port is not None:
        command.extend(['--port', str(port)])
    if tunnel:
        command.append('--tunnel')
    if cloudflared:
        command.extend(['--cloudflared', str(cloudflared)])
    options = {'start_new_session': True} if os.name != 'nt' else {
        'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
    descriptor = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
        process = subprocess.Popen(command, cwd=Path(__file__).resolve().parent.parent, env=environment,
                                   stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, **options)
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            record = _read(path)
            if record.get('management_token') == secret:
                result = _status(board, record, log)
                if result['running']:
                    return result
            if process.poll() is not None:
                detail = log.read_text(encoding='utf-8', errors='replace')[-2000:]
                raise ChalkboardError('PREVIEW_START_FAILED', f'Preview exited before it was ready. {detail}')
            time.sleep(.15)
        raise ChalkboardError('PREVIEW_TIMEOUT', f'Preview startup timed out; see {log}.')
    except BaseException:
        if process.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
            else:
                # This process group was created specifically for this worker.
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        raise


def stop(root, board):
    _, _, path, log = _paths(root, board)
    record = _read(path)
    if not _status(board, record, log)['running']:
        return {'running': False, 'board': board, 'stopped': False}
    try:
        _request(record, shutdown=True)
    except (OSError, ValueError, KeyError, ChalkboardError) as exc:
        raise ChalkboardError('PREVIEW_STOP_FAILED', 'Could not authenticate the managed preview shutdown.') from exc
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            if not _status(board, _read(path), log)['running']:
                return {'running': False, 'board': board, 'stopped': True}
        except IncompleteRead:
            # The listener can exit between the status headers and body.
            # Check again before reporting that shutdown completed.
            pass
        time.sleep(.1)
    raise ChalkboardError('PREVIEW_STOP_FAILED', 'Preview shutdown did not complete in time.')


def _worker():
    parser = argparse.ArgumentParser()
    parser.add_argument('root')
    parser.add_argument('board')
    parser.add_argument('--port', type=int)
    parser.add_argument('--tunnel', action='store_true')
    parser.add_argument('--cloudflared')
    args = parser.parse_args()
    secret = os.environ.pop(_SECRET_ENV, None)
    if not secret:
        parser.error('Use chalkboard view --background to launch a managed preview.')
    _, board_id, path, _ = _paths(args.root, args.board)
    if os.name != 'nt':
        def interrupted(_signum, _frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, interrupted)
    def ready(server, url):
        _write(path, {'state': 'running', 'board': args.board, 'board_id': board_id,
                      'pid': os.getpid(), 'local_url': server.url,
                      'public_url': url if args.tunnel else None, 'access_token': server.token,
                      'management_token': secret})
    try:
        from .server import serve
        serve(args.root, args.board, args.port, tunnel=args.tunnel, cloudflared=args.cloudflared,
              management_token=secret, ready_callback=ready)
        return 0
    except (ChalkboardError, OSError) as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 1
    finally:
        record = _read(path)
        if record.get('management_token') == secret:
            # Remove expired login and management secrets on graceful shutdown.
            _write(path, {'state': 'stopped', 'board': args.board, 'pid': os.getpid()})


if __name__ == '__main__':
    raise SystemExit(_worker())
