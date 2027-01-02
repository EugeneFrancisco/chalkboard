"""Portable command line entry point for humans and agents."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
import sys

from . import __version__
from .store import ChalkboardError, Store, numpy_preview, parse_command_json


def common(parser):
    parser.add_argument('-C', '--directory', default=argparse.SUPPRESS, help='Working directory containing .chalkboard')
    parser.add_argument('--board', default=argparse.SUPPRESS, help='Named board (required for board commands)')
    parser.add_argument('--json', action='store_true', default=argparse.SUPPRESS, help='Machine-readable response')
    return parser


def parser():
    root = argparse.ArgumentParser(prog='chalkboard', description='A local spatial workspace for files.')
    common(root)
    root.add_argument('--version', action='version', version=f'chalkboard {__version__}')
    commands = root.add_subparsers(dest='action', required=True)

    def add(name, help_text):
        return common(commands.add_parser(name, help=help_text))

    setup = commands.add_parser('setup', help='Install the Chalkboard skill for the current user',
                                description='Install user-level agent skills without sudo. Run init separately in each project.')
    setup.add_argument('--json', action='store_true', default=argparse.SUPPRESS, help='Machine-readable response')
    guide = commands.add_parser('guide', help='Print the installed agent guide without opening a workspace')
    guide.add_argument('--json', action='store_true', default=argparse.SUPPRESS, help='Machine-readable response')
    add('init', 'Initialize or upgrade the workspace and add missing Git ignore rules')
    add('ls', 'List named boards')
    for name in ('new', 'view'):
        child = add(name, 'Create and open a board' if name == 'new' else 'Open a board in the local viewer')
        child.add_argument('name')
        child.add_argument('--background', action='store_true', help='Keep the preview running after this terminal exits')
        child.add_argument('--port', type=int,
                           help='Use a specific port (0 for any free port). By default try 8743, then any free port.')
        child.add_argument('--tunnel', action='store_true', help='Open a temporary authenticated Cloudflare link')
        child.add_argument('--cloudflared', help='Path to the optional cloudflared executable')
        child.add_argument('--no-browser', action='store_true', help='Print URL without opening a browser')
        if name == 'new':
            child.add_argument('--no-open', action='store_true', help='Create the board without starting the viewer')
    preview = add('preview', 'Inspect or stop a managed background viewer')
    preview_commands = preview.add_subparsers(dest='preview_action', required=True)
    for name in ('status', 'stop'):
        common(preview_commands.add_parser(name))
    desc = add('describe', 'Read or set a board description')
    desc.add_argument('description', nargs='?')
    cmd = add('command', 'Run one shared API command or an atomic batch')
    cmd.add_argument('payload', help='JSON object, @filename, or - for stdin')
    cmd.add_argument('--expected-revision', type=int)
    for name in ('undo', 'redo'):
        add(name, name.capitalize() + ' a board operation')
    snap = add('snapshot', 'Export structural JSON or a standalone SVG image')
    snap.add_argument('--output', help='Output .json or .svg file; omit to print JSON')
    nodes = add('nodes', 'Inspect or manipulate node instances')
    subs = nodes.add_subparsers(dest='node_action', required=True)

    def node_command(name, **kwargs):
        return common(subs.add_parser(name, **kwargs))

    node_command('list')
    item = node_command('metrics', help='Inspect scalar tags and latest values in a TensorBoard or W&B log')
    item.add_argument('--id', required=True, help='Log node ID')
    item.add_argument('--tag', help='Return preview points for this exact tag')
    item = node_command('numpy', help='Inspect a NumPy node or preview another slice without editing the board')
    item.add_argument('--id', required=True, help='NumPy node ID')
    item.add_argument('--numpy', help='JSON slice settings to preview instead of the saved settings')
    item.add_argument('--row', type=int, default=0, help='First row (zero-based)')
    item.add_argument('--column', type=int, default=0, help='First column (zero-based)')
    item.add_argument('--plot', action='store_true', help='Return numeric graph rows instead of a page of labels')
    item = node_command('add')
    item.add_argument('--numpy', help='JSON slice settings for an .npy or .npz file')
    choice = item.add_mutually_exclusive_group(required=True)
    choice.add_argument('--file', help='Source path (reference only; never copied)')
    choice.add_argument('--text', help='Board-owned text')
    choice.add_argument('--shape', choices=('rectangle', 'ellipse', 'diamond'))
    item.add_argument('--label', default='', help='Text inside a shape')
    for field in ('x', 'y', 'width', 'height', 'font-size'):
        item.add_argument('--' + field, type=float)
    item.add_argument('--color')
    for name in ('move', 'resize', 'update'):
        item = node_command(name)
        item.add_argument('--id', required=True)
        if name == 'move':
            item.add_argument('--x', type=float, required=True)
            item.add_argument('--y', type=float, required=True)
        elif name == 'resize':
            item.add_argument('--width', type=float, required=True)
            item.add_argument('--height', type=float, required=True)
        else:
            item.add_argument('--changes', required=True, help='JSON presentation/content changes')
    for name in ('remove', 'collapse', 'expand', 'group', 'ungroup', 'reorder'):
        item = node_command(name)
        item.add_argument('--id', required=True, nargs='+', dest='ids')
        if name == 'reorder':
            item.add_argument('--direction', required=True, choices=('up', 'down', 'front', 'back'))
    return root


def load_payload(value):
    try:
        if value == '-':
            value = sys.stdin.read()
        elif value.startswith('@'):
            value = Path(value[1:]).read_text(encoding='utf-8')
        return parse_command_json(value)
    except (ValueError, OSError) as exc:
        raise ChalkboardError('INVALID_JSON', f'Cannot read JSON: {exc}') from exc


def open_board(store, args):
    no_open = args.action == 'new' and args.no_open
    if no_open and (args.tunnel or args.cloudflared or args.background):
        raise ChalkboardError('INVALID_OPTION', '--tunnel/--cloudflared/--background cannot be used with --no-open.')
    if args.cloudflared and not args.tunnel:
        raise ChalkboardError('INVALID_OPTION', '--cloudflared requires --tunnel.')
    if args.tunnel:
        from .tunnel import find_cloudflared
        find_cloudflared(args.cloudflared)  # Validate before creating a board.
    if getattr(args, 'json', False) and not (args.background or no_open):
        raise ChalkboardError('INVALID_OPTION', 'Use new --no-open --json for creation, or omit --json to start the viewer.')
    if args.port is not None and not 0 <= args.port <= 65535:
        raise ChalkboardError('INVALID_PORT', 'Port must be between 0 and 65535.')
    if store.db_path.is_file():
        store.init()
    if args.action == 'new':
        board = store.create_board(args.name)
        if no_open:
            return board
    # Both viewer paths validate the board before starting a listener.
    if args.background:
        from .preview import start
        return start(store.root, args.name, args.port, tunnel=args.tunnel, cloudflared=args.cloudflared)
    from .server import serve
    serve(store.root, args.name, args.port, open_browser=not args.no_browser, tunnel=args.tunnel, cloudflared=args.cloudflared)


def write_snapshot(store, board, filename):
    requested_output = Path(filename).expanduser()
    if requested_output.is_symlink():
        raise ChalkboardError('INVALID_OUTPUT', 'Snapshot output cannot be a symbolic link.')
    output = requested_output.resolve()
    # Snapshots may contain previews; never put them in the source-reference store.
    if store.directory.resolve() in output.parents:
        raise ChalkboardError('INVALID_OUTPUT', 'Save snapshots outside .chalkboard/.')
    if output.suffix.lower() == '.svg':
        from .snapshot import render_svg
        data = render_svg(board)
    elif output.suffix.lower() == '.json':
        data = json.dumps(board, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    else:
        raise ChalkboardError('UNSUPPORTED_FORMAT', 'Prototype snapshots support .json and .svg output.')
    # Do not overwrite a referenced source even if the user accidentally chose it.
    sources = {Path(n['source']['path']).resolve() for n in board['nodes'] if n.get('source')}
    if output in sources:
        raise ChalkboardError('INVALID_OUTPUT', 'A snapshot cannot overwrite a referenced source file.')
    with output.open('x', encoding='utf-8') as stream:
        stream.write(data)
    return {'output': str(output), 'revision': board['revision']}


def inspect_metrics(node, tag):
    from .server import metrics_preview, source_info
    preview = metrics_preview(source_info(node))
    series = []
    for entry in preview['series']:
        if tag is None or tag == entry['tag']:
            points = entry['points']
            item = {'tag': entry['tag'], 'count': entry['count'], 'latest': points[-1] if points else None}
            if tag is not None:
                item['points'] = points
            series.append(item)
    if tag is not None and not series:
        raise ChalkboardError('METRIC_NOT_FOUND', 'This metric tag is unavailable in the current log preview.', 404)
    return {**preview, 'series': series}


def run(args):
    if args.action == 'guide':
        return Path(__file__).with_name('AGENTS.md').read_text(encoding='utf-8')
    if args.action == 'setup':
        from .skills import install_skills
        return install_skills()
    store = Store(getattr(args, 'directory', '.'))
    if args.action == 'init':
        return store.init()
    if args.action == 'ls':
        return store.list_boards()
    if args.action in ('new', 'view'):
        return open_board(store, args)
    name = getattr(args, 'board', None)
    if not name:
        raise ChalkboardError('BOARD_REQUIRED', 'Select a board with --board NAME.')
    if args.action == 'preview':
        from . import preview
        return getattr(preview, args.preview_action)(store.root, name)
    if args.action == 'snapshot':
        from .server import public_board
        board = public_board(store.get_board(name), store.root)
        return write_snapshot(store, board, args.output) if args.output else board
    if args.action == 'describe':
        if args.description is None:
            board = store.get_board(name)
            return {'id': board['id'], 'name': board['name'], 'description': board['description']}
        return store.command(name, {'op': 'describe', 'description': args.description})
    if args.action in ('undo', 'redo'):
        return store.command(name, {'op': args.action})
    if args.action == 'command':
        return store.command(name, load_payload(args.payload), expected_revision=args.expected_revision)
    if args.node_action == 'list':
        return store.get_board(name)['nodes']
    if args.node_action == 'metrics':
        return inspect_metrics(store.get_node(name, args.id), args.tag)
    if args.node_action == 'numpy':
        node = store.get_node(name, args.id)
        if node['type'] != 'numpy':
            raise ChalkboardError('UNSUPPORTED_PREVIEW', 'Choose a NumPy node.', 415)
        settings = load_payload(args.numpy) if args.numpy is not None else node['numpy']
        return numpy_preview(Path(node['source']['path']), settings, row=args.row,
                             column=args.column, plot=args.plot)
    if args.node_action == 'add':
        node = {field: getattr(args, field) for field in ('x', 'y', 'width', 'height', 'font_size', 'color') if getattr(args, field) is not None}
        if args.numpy is not None:
            node['numpy'] = load_payload(args.numpy)
        if args.file is not None:
            node['file'] = args.file
        elif args.text is not None:
            node.update(type='text', text=args.text)
        else:
            node.update(type='shape', shape=args.shape, text=args.label)
        result = store.command(name, {'op': 'add', 'node': node})
        return {'node': result['nodes'][-1], 'revision': result['revision']}
    if args.node_action in ('move', 'resize', 'update'):
        if args.node_action == 'move':
            changes = {'x': args.x, 'y': args.y}
        elif args.node_action == 'resize':
            changes = {'width': args.width, 'height': args.height}
        else:
            changes = load_payload(args.changes)
        result = store.command(name, {'op': 'update', 'id': args.id, 'changes': changes})
        return {'node': next(n for n in result['nodes'] if n['id'] == args.id), 'revision': result['revision']}
    change = {'op': args.node_action, 'ids': args.ids}
    if args.node_action == 'reorder':
        change['direction'] = args.direction
    return store.command(name, change)


def report_setup(integrations, as_json):
    failed = any(item['status'] == 'failed' for item in integrations)
    if as_json:
        result = {'integrations': integrations}
        if failed:
            result.update(code='SETUP_FAILED', message='Some agent skills could not be installed.')
        print(json.dumps({'ok': not failed, 'error' if failed else 'data': result}))
    else:
        for item in integrations:
            label = f"{item['agent']} [{item['status']}] {item['path']}"
            if item['status'] == 'failed':
                print(f"{label} ({item['message']})", file=sys.stderr)
            else:
                print(f"{label} (invoke with {item['invocation']})")
    return int(failed)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = run(args)
        if args.action == 'setup':
            return report_setup(result, getattr(args, 'json', False))
        if result is not None:
            if getattr(args, 'json', False):
                print(json.dumps({'ok': True, 'data': result}, ensure_ascii=False, allow_nan=False))
            elif args.action == 'guide':
                sys.stdout.write(result)
            elif args.action == 'init':
                print('Initialized ' + result['directory'])
            elif args.action == 'ls':
                for board in result:
                    print(board['name'] + (' — ' + board['description'] if board.get('description') else ''))
            else:
                print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    except (ChalkboardError, OSError, sqlite3.Error) as exc:
        code = getattr(exc, 'code', 'STORAGE_ERROR' if isinstance(exc, sqlite3.Error) else 'IO_ERROR')
        message = 'Board storage could not be read or committed.' if isinstance(exc, sqlite3.Error) else getattr(exc, 'message', str(exc))
        if getattr(args, 'json', False):
            print(json.dumps({'ok': False, 'error': {'code': code, 'message': message}}))
        else:
            print(f'{code}: {message}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
