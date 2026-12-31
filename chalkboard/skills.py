"""Install the shared workspace guide locator for the current user."""
import os
from pathlib import Path
import stat
import tempfile

from .store import ChalkboardError


# Display name, skills directory relative to home, explicit invocation.
AGENTS = (
    ('Codex', '.agents/skills', '$chalkboard'),
    ('Claude Code', '.claude/skills', '/chalkboard'),
)
MANAGED = b'<!-- Managed by chalkboard setup -->'


def _install(home, path, content):
    directory = home
    for part in path.parent.relative_to(home).parts:
        directory /= part
        if directory.is_symlink():
            raise OSError(f'Refusing to follow symbolic link {directory}')
        directory.mkdir(mode=0o700, exist_ok=True)

    try:
        existing = path.lstat()
    except FileNotFoundError:
        existing = None
    if existing:
        if not stat.S_ISREG(existing.st_mode):
            raise OSError('Expected a regular file, leaving this path untouched.')
        previous = path.read_bytes()
        if previous == content:
            return 'unchanged'
        if MANAGED not in previous.splitlines():
            raise OSError('Existing skill is not managed by Chalkboard. Move it aside before retrying.')

    # Publish a complete file. A first install must never replace a competing file.
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        temporary = Path(staging) / path.name
        temporary.write_bytes(content)
        if existing is None:
            os.link(temporary, path)
            return 'installed'
        if not os.path.samestat(path.lstat(), existing) or path.read_bytes() != previous:
            raise OSError('Skill changed during setup. Run chalkboard setup again.')
        temporary.replace(path)
        return 'updated'


def install_skills():
    if 'SUDO_USER' in os.environ or 'SUDO_UID' in os.environ:
        raise ChalkboardError('INVALID_USER', 'Run chalkboard setup as your own user without sudo.')
    home = Path.home()
    if not home.is_absolute() or not home.is_dir() or os.environ.get('HOME') == '':
        raise ChalkboardError('INVALID_HOME', 'Setup requires an existing, absolute home directory.')
    content = Path(__file__).with_name('SKILL.md').read_bytes()
    results = []
    for agent, location, invocation in AGENTS:
        path = home / location / 'chalkboard' / 'SKILL.md'
        result = {'agent': agent, 'path': str(path), 'invocation': invocation}
        try:
            result['status'] = _install(home, path, content)
        except OSError as exc:
            result.update(status='failed', message=str(exc))
        results.append(result)
    return results
