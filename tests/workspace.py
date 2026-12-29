"""Create an isolated Chalkboard workspace from a test fixture."""
import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

FIXTURES = Path(__file__).resolve().parent / 'fixtures'
CLI = Path(__file__).resolve().parents[1] / 'bin' / 'chalkboard'


def templates():
    names = (p.name for p in FIXTURES.iterdir()
             if p.is_dir() and not p.is_symlink() and not p.name.startswith(('.', '_')))
    return sorted(names, key=lambda name: (name != 'general-directory', name))


def prepare(name, root, launcher):
    """Copy into a new path and run the current CLI in the caller's environment."""
    if name not in templates():
        raise ValueError(f'Unknown fixture {name!r}')
    source = FIXTURES / name
    if any(path.is_symlink() for path in source.rglob('*')):
        raise ValueError(f'Fixture {name} contains a symlink')
    shutil.copytree(source, root, ignore=shutil.ignore_patterns('.chalkboard', '__pycache__', '.DS_Store'))
    for command in (['init'], ['new', 'default', '--no-open']):
        result = subprocess.run([*launcher, *command], capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or f'Chalkboard {command[0]} failed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('template', nargs='?', choices=templates(), help='omit to list templates')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--view', action='store_true', help='serve locally in the foreground')
    mode.add_argument('--tunnel', action='store_true', help='start a background Cloudflare preview')
    args = parser.parse_args()
    if not args.template:
        if args.view or args.tunnel:
            parser.error('choose a template to serve')
        print(*templates(), sep='\n')
        return
    parent = Path(tempfile.mkdtemp(prefix='chalkboard-')).resolve()
    root = parent / args.template
    cli = [sys.executable, str(CLI), '-C', str(root)]
    try:
        prepare(args.template, root, cli)
    except (OSError, RuntimeError, ValueError) as exc:
        shutil.rmtree(parent)
        parser.error(str(exc))
    print(root, flush=True)
    if args.view or args.tunnel:
        command = [*cli, 'view', 'default', '--no-browser']
        if args.tunnel:
            command.extend(['--tunnel', '--background', '--port', '0'])
            result = subprocess.run(command, stdout=subprocess.PIPE, text=True)
            if result.returncode:
                return result.returncode
            print('Public: ' + json.loads(result.stdout)['public_url'])
            for action in ('status', 'stop'):
                print(shlex.join([*cli, 'preview', action, '--board', 'default']), flush=True)
            return 0
        return subprocess.call(command)


if __name__ == '__main__':
    sys.exit(main())
