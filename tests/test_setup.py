"""Exercise user-level skill installation without touching a real agent profile."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
SKILL = (REPO / 'chalkboard' / 'SKILL.md').read_bytes()


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / 'test home'
        self.project = Path(temp.name) / 'project'
        self.home.mkdir()
        self.project.mkdir()
        self.codex = self.home / '.agents/skills/chalkboard/SKILL.md'
        self.claude = self.home / '.claude/skills/chalkboard/SKILL.md'
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), PYTHONIOENCODING='utf-8')
        self.env.pop('SUDO_USER', None)
        self.env.pop('SUDO_UID', None)

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, str(REPO / 'bin/chalkboard'), *args],
                                cwd=self.project, env=self.env, capture_output=True, encoding='utf-8', timeout=10)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        return result

    def test_user_install_and_refresh_are_independent_of_init(self):
        output = self.cli('setup').stdout
        self.assertIn('$chalkboard', output)
        self.assertIn('/chalkboard', output)
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertEqual(self.codex.read_bytes(), SKILL)
        self.assertEqual(self.claude.read_bytes(), SKILL)

        # Simulate an older managed skill, a neighboring file and an up-to-date copy.
        self.codex.write_bytes(SKILL + b'old instructions')
        extra = self.codex.with_name('notes.md')
        extra.write_text('keep')
        os.utime(self.claude, (1000000000, 1000000000))
        before = self.claude.stat().st_mtime_ns
        self.cli('init')
        self.assertFalse((self.project / '.chalkboard/AGENTS.md').exists())
        self.assertEqual(self.codex.read_bytes(), SKILL + b'old instructions')
        result = json.loads(self.cli('setup', '--json').stdout)
        self.assertTrue(result['ok'])
        self.assertEqual({i['agent']: i['status'] for i in result['data']['integrations']},
                         {'Codex': 'updated', 'Claude Code': 'unchanged'})
        self.assertEqual(self.codex.read_bytes(), SKILL)
        self.assertEqual(extra.read_text(), 'keep')
        self.assertEqual(self.claude.stat().st_mtime_ns, before)
        self.assertEqual(list(self.project.iterdir()), [self.project / '.chalkboard'])

    def test_guide_tracks_executable_without_setup_or_workspace_refresh(self):
        guide = (REPO / 'chalkboard/AGENTS.md').read_text(encoding='utf-8')
        self.assertEqual(self.cli('guide').stdout, guide)
        self.assertEqual(json.loads(self.cli('guide', '--json').stdout), {'ok': True, 'data': guide})
        self.assertEqual(list(self.project.iterdir()), [])
        self.cli('setup')
        for skill in (self.codex, self.claude):
            self.assertIn(b'`chalkboard guide`', skill.read_bytes())
            self.assertNotIn(b'.chalkboard/AGENTS.md', skill.read_bytes())
        self.cli('init')
        stale = self.project / '.chalkboard/AGENTS.md'
        stale.write_text('legacy copy')
        # Simulate an upgrade that moves the installation.
        upgraded = self.home / 'upgraded'
        shutil.copytree(REPO / 'bin', upgraded / 'bin')
        shutil.copytree(REPO / 'chalkboard', upgraded / 'chalkboard',
                        ignore=shutil.ignore_patterns('web', '__pycache__'))
        (upgraded / 'chalkboard/AGENTS.md').write_text('new guide')
        current = subprocess.check_output([sys.executable, upgraded / 'bin/chalkboard', 'guide'],
                                          cwd=self.project, env=self.env, encoding='utf-8', timeout=10)
        self.assertEqual(current, 'new guide')
        self.assertEqual(stale.read_text(), 'legacy copy')
        self.assertEqual(self.codex.read_bytes(), SKILL)
        self.assertEqual(self.claude.read_bytes(), SKILL)

    def test_unmanaged_skill_does_not_block_other_agent(self):
        self.codex.parent.mkdir(parents=True)
        custom = b'---\nname: chalkboard\n---\nMy own skill'
        self.codex.write_bytes(custom)
        result = json.loads(self.cli('--json', 'setup', expected=1).stdout)
        self.assertFalse(result['ok'])
        self.assertEqual(result['error']['code'], 'SETUP_FAILED')
        states = {i['agent']: i['status'] for i in result['error']['integrations']}
        self.assertEqual(states, {'Codex': 'failed', 'Claude Code': 'installed'})
        self.assertEqual(self.codex.read_bytes(), custom)
        self.assertEqual(self.claude.read_bytes(), SKILL)

    def test_refuses_linked_directory_and_dangling_skill(self):
        self.codex.parent.mkdir(parents=True)
        target = self.project / 'unrelated'
        try:
            self.codex.symlink_to(target)
            (self.home / '.claude').symlink_to(self.project, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        failed = self.cli('setup', expected=1)
        self.assertIn('Codex', failed.stderr)
        self.assertIn('Claude Code', failed.stderr)
        self.assertTrue(self.codex.is_symlink())
        self.assertEqual(list(self.project.iterdir()), [])

    def test_refuses_sudo_before_writing(self):
        self.env['SUDO_USER'] = 'example'
        self.assertIn('without sudo', self.cli('setup', expected=1).stderr)
        self.assertEqual(list(self.home.iterdir()), [])
