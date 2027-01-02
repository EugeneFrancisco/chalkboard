"""Offline check of the sandbox, viewer, board selection and reset on Linux."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from runner import HERE, NAMES, ROOT, Workspace, sandbox, sandbox_binary


def check_agent_launch(tab):
    # Exercise the real launcher and setup without a login or a model request.
    with tempfile.TemporaryDirectory() as directory:
        codex = Path(directory) / 'codex'
        codex.write_text("""#!/usr/bin/python3
from pathlib import Path
import subprocess
import sys
assert sys.argv[1] == 'exec'
assert sys.argv[sys.argv.index('--model') + 1] == 'gpt-6-luna'
for directory in ('.agents', '.claude'):
    skill = Path.home() / directory / 'skills/chalkboard/SKILL.md'
    assert skill.read_bytes() == Path('/opt/chalkboard/SKILL.md').read_bytes()
    assert not (Path.cwd() / directory).exists()
assert not Path('.chalkboard/AGENTS.md').exists()
assert subprocess.check_output(['chalkboard', 'guide']) == Path('/opt/chalkboard/AGENTS.md').read_bytes()
assert sys.stdin.read() == '$chalkboard Build a board'
subprocess.run(['chalkboard', 'new', 'Review', '--no-open'], check=True, stdout=subprocess.DEVNULL)
print('Created Review.')
""")
        codex.chmod(0o700)
        (Path(directory) / 'auth.json').write_text('{}')
        with patch.dict(os.environ, CODEX_HOME=directory, PATH=directory + os.pathsep + os.environ['PATH']):
            tab.lock.acquire()
            tab.run('$chalkboard Build a board', 'gpt-6-luna')
        assert tab.status.get('reply') == 'Created Review.', tab.status


def check_fresh_export(tab):
    # Prototype an additional export without editing the developer's checkout.
    with tempfile.TemporaryDirectory() as directory:
        checkout = Path(directory)
        shutil.copytree(ROOT / 'bin', checkout / 'bin')
        shutil.copytree(ROOT / 'chalkboard', checkout / 'chalkboard',
                        ignore=shutil.ignore_patterns('__pycache__'))
        with (checkout / 'chalkboard/store.py').open('a') as source:
            source.write("""

class Store(Store):
    def init(self):
        result = super().init()
        (self.directory / 'prototype.txt').write_text('fresh export')
        return result
""")
        binary = sandbox_binary()
        with patch('runner.ROOT', checkout), patch('runner.sandbox_binary', return_value=binary):
            tab.reset()
            bundle = tab.root / '.chalkboard'
            assert (bundle / 'prototype.txt').read_text() == 'fresh export'
            subprocess.run(sandbox(tab.root) + ['grep', '-Fx', 'fresh export',
                                                '.chalkboard/prototype.txt'], check=True)


def main():
    with ExitStack() as stack:
        tabs = []
        for name in NAMES:
            tab = Workspace(name)
            stack.callback(tab.close)
            assert not (HERE.parent / 'fixtures' / name / '.chalkboard').exists()
            assert tab.read('/api/board')['nodes'] == []
            tabs.append(tab)
        first, second, third = tabs[:3]
        subprocess.run(sandbox(first.root) + [
            'python3', '-c', """
from pathlib import Path
import sys
for path in sys.argv[1:]:
    assert not Path(path).exists(), path
Path('probe').write_text('local')
""", second.root, third.root, HERE, Path.home()], check=True)
        assert (first.root / 'probe').read_text() == 'local'
        check_agent_launch(first)
        assert first.status.get('board') == 'Review', first.status
        assert set(second.revisions()) == {'default'}
        # HTTP reset runs on a short-lived request thread.
        request = threading.Thread(target=first.reset)
        request.start()
        request.join()
        assert not (first.root / 'probe').exists()
        assert set(first.revisions()) == {'default'}
        check_fresh_export(first)


if __name__ == '__main__':
    main()
