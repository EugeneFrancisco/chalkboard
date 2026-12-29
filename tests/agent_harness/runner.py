"""Disposable Linux workspaces for the interactive agent test."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAMES = ('general-directory', 'code-directory', 'paper-directory')


def sandbox_binary():
    return shutil.which('bwrap') or ROOT / '.tools/usr/bin/bwrap'


def sandbox(root):
    # Preserve absolute source references between the CLI and the viewer.
    args = [sandbox_binary(), '--new-session', '--unshare-all',
            '--unshare-user', '--share-net', '--clearenv',
            '--setenv', 'HOME', '/tmp/home', '--setenv', 'PATH', '/opt/bin:/usr/bin',
            '--setenv', 'LANG', 'C.UTF-8', '--tmpfs', '/tmp', '--dir', '/tmp/home',
            # Ignore the host's bytecode, even for same-size edits in one second.
            '--setenv', 'PYTHONPYCACHEPREFIX', '/tmp/pycache',
            '--proc', '/proc', '--dev', '/dev', '--ro-bind', '/usr', '/usr',
            '--ro-bind', ROOT / 'chalkboard', '/opt/chalkboard',
            '--ro-bind', ROOT / 'bin/chalkboard', '/opt/bin/chalkboard']
    for name in ('lib', 'lib64', 'bin', 'sbin'):
        args.extend(['--symlink', 'usr/' + name, '/' + name])
    for name in ('hosts', 'resolv.conf', 'nsswitch.conf', 'ssl/certs/ca-certificates.crt'):
        args.extend(['--ro-bind', Path('/etc', name).resolve(), '/etc/' + name])
    return args + ['--bind', root, root, '--chdir', root]


def run_agent(root, model, prompt):
    home = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex'))
    # The CLI needs its login. Deny the whole private CLI home to its tools.
    codex = Path(shutil.which('codex') or 'codex').resolve()
    args = sandbox(root) + ['--die-with-parent', '--ro-bind', sandbox_binary(), '/opt/bin/bwrap']
    for name in ('codex', 'codex-code-mode-host', 'codex-exec-server'):
        binary = codex.with_name(name)
        if binary.exists():
            args.extend(['--ro-bind', binary, '/opt/bin-tools/' + name])
    args.extend([
        '--ro-bind', home / 'auth.json', '/tmp/home/.codex/auth.json',
        '/opt/bin-tools/codex', 'exec', '--ephemeral', '--ignore-user-config', '--skip-git-repo-check',
        '-c', 'default_permissions="lab"',
        '-c', 'permissions.lab.filesystem={":root"="read",":project_roots"="write","/tmp"="write","/tmp/home/.codex"="deny"}',
        '-c', 'permissions.lab.network.enabled=true', '--model', model, '-'])
    result = subprocess.run(args, input=prompt, text=True, capture_output=True, timeout=900)
    if result.returncode:
        raise RuntimeError(result.stderr[-1600:] or 'Codex exited without a reply.')
    return result.stdout.strip()


class Workspace:
    def __init__(self, name):
        self.name = name
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        temp = tempfile.TemporaryDirectory(dir='/tmp')
        root = Path(temp.name) / self.name
        shutil.copytree(HERE.parent / 'fixtures' / self.name, root,
                        ignore=shutil.ignore_patterns('.chalkboard', '__pycache__'))
        # Run the checkout's CLI afresh so a long-lived server never reuses
        # imported export code. The agent sees the same launcher and paths.
        for command in (['init'], ['new', 'default', '--no-open']):
            result = subprocess.run(sandbox(root) + ['chalkboard', *command],
                                    capture_output=True, text=True)
            if result.returncode:
                temp.cleanup()
                raise RuntimeError(result.stderr.strip() or f'Chalkboard {command[0]} failed.')
        viewer = subprocess.Popen(sandbox(root) + [
            'python3', '-c', """
import sys
import threading
sys.path.insert(0, '/opt')
from chalkboard.server import ViewerServer
from pathlib import Path
server = ViewerServer(Path.cwd(), 'default', 0)
print(server.server_port, server.token, flush=True)
def watch_parent():
    sys.stdin.read()
    server.shutdown()
threading.Thread(target=watch_parent, daemon=True).start()
server.serve_forever()
"""], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        line = viewer.stdout.readline()
        if not line:
            viewer.wait()
            viewer.stdin.close()
            viewer.stdout.close()
            temp.cleanup()
            raise RuntimeError('Sandboxed viewer failed to start. Check Bubblewrap and user namespaces.')
        port, token = line.split()
        self.close()
        self.token = token
        self.port = int(port)
        self.viewer = viewer
        self.temp = temp
        self.root = root
        self.status = dict(state='Ready', reply='', prompt='', generation=temp.name)

    def close(self):
        if hasattr(self, 'viewer'):
            self.viewer.stdin.close()
            self.viewer.wait(timeout=10)
            self.viewer.stdout.close()
            self.temp.cleanup()

    def read(self, path):
        conn = HTTPConnection('127.0.0.1', self.port, timeout=15)
        try:
            conn.request('GET', path, headers={'Authorization': 'Bearer ' + self.token})
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError('Could not read boards from the viewer.')
            return json.load(response)
        finally:
            conn.close()

    def revisions(self):
        return {board['name']: board for board in self.read('/api/boards')}

    def run(self, prompt, model):
        try:
            before = self.revisions()
            reply = run_agent(self.root, model, prompt)
            after = self.revisions()
            changed = [item for name, item in after.items() if before.get(name) != item]
            if changed:
                board = max(changed, key=lambda item: item['updated_at'])
                self.status.update(board=board['name'])
            name = self.status.get('board', 'default')
            nodes = self.read('/api/board?' + urlencode({'board': name}))['nodes']
            self.status.update(state='Done', reply=reply, board=name, count=len(nodes))
        except Exception as exc:
            self.status.update(state='Failed', reply=str(exc))
        finally:
            self.lock.release()
