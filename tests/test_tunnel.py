"""Offline tests for opt-in Quick Tunnel startup, cleanup and CLI integration."""

import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from chalkboard import cli
from chalkboard.store import ChalkboardError, Store
from chalkboard.tunnel import QuickTunnel


class QuickTunnelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.binary = self.root / ('fake-cloudflared.exe' if os.name == 'nt' else 'fake-cloudflared')
        self.binary.write_text('test fixture; never executed')
        self.binary.chmod(0o755)
        self.local_url = 'http://localhost:43210'
        self.public_url = 'https://example-demo-123.trycloudflare.com'

    def process(self, output=None, exit_code=None):
        process = Mock()
        log = output if output is not None else f'INFO Your quick Tunnel has been created!\n| {self.public_url} |\nINFO Registered tunnel connection connIndex=0\n'
        process.stdout = io.StringIO(log)
        process.stderr = io.StringIO(log)
        process.poll.return_value = exit_code
        process.wait.return_value = 0
        process.terminate.side_effect = lambda: setattr(process.poll, 'return_value', 0)
        return process

    def test_extracts_quick_tunnel_url_and_stops_child_process(self):
        process = self.process()
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process) as spawn:
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=1)
            self.assertEqual(tunnel.start(), self.public_url)
            arguments, options = spawn.call_args
            command = arguments[0]
            self.assertEqual(Path(command[0]), self.binary)
            self.assertIn('--url', command)
            self.assertEqual(command[command.index('--url') + 1], self.local_url)
            self.assertIn('--http-host-header', command)
            self.assertEqual(command[command.index('--http-host-header') + 1], 'localhost:43210')
            self.assertFalse(options.get('shell', False))
            tunnel.stop()
            process.terminate.assert_called_once()
            process.wait.assert_called()
            tunnel.stop()  # Repeated cleanup must be harmless.
            process.terminate.assert_called_once()

    def test_environment_binary_is_used_when_explicit_override_is_absent(self):
        process = self.process()
        with patch.dict(os.environ, {'CLOUDFLARED_PATH': str(self.binary)}), \
                patch('chalkboard.tunnel.subprocess.Popen', return_value=process) as spawn:
            tunnel = QuickTunnel(self.local_url, timeout=1)
            try:
                self.assertEqual(tunnel.start(), self.public_url)
                self.assertEqual(Path(spawn.call_args.args[0][0]), self.binary)
            finally:
                tunnel.stop()

    def test_missing_explicit_binary_is_a_structured_error_without_spawn(self):
        with patch('chalkboard.tunnel.subprocess.Popen') as spawn:
            tunnel = QuickTunnel(self.local_url, binary=str(self.root / 'not-installed'), timeout=.02)
            with self.assertRaises(ChalkboardError):
                tunnel.start()
            spawn.assert_not_called()
            tunnel.stop()

    def test_timeout_cleans_up_child_and_returns_structured_error(self):
        process = self.process(output='INFO Connecting, but no public URL yet\n')
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process):
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=.02)
            with self.assertRaises(ChalkboardError):
                tunnel.start()
            process.terminate.assert_called_once()
            process.wait.assert_called()

    def test_early_child_exit_is_a_structured_failure(self):
        process = self.process(output='ERR unable to establish quick tunnel\n', exit_code=1)
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process):
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=.1)
            with self.assertRaises(ChalkboardError):
                tunnel.start()
            tunnel.stop()

    def test_spawn_failure_is_a_structured_error(self):
        with patch('chalkboard.tunnel.subprocess.Popen', side_effect=OSError('cannot execute')):
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=.1)
            with self.assertRaises(ChalkboardError):
                tunnel.start()
            tunnel.stop()

    def test_cleanup_kills_child_if_graceful_termination_times_out(self):
        process = self.process()
        process.wait.side_effect = [subprocess.TimeoutExpired('fake-cloudflared', 5), 0]
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process):
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=1)
            self.assertEqual(tunnel.start(), self.public_url)
            tunnel.stop()
            process.terminate.assert_called_once()
            process.kill.assert_called_once()
            self.assertEqual(process.wait.call_count, 2)

    def test_url_announcement_without_registered_connection_is_not_ready(self):
        process = self.process(output=f'INFO Public URL {self.public_url}\n')
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process):
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=.02)
            with self.assertRaises(ChalkboardError) as caught:
                tunnel.start()
            self.assertEqual(caught.exception.code, 'TUNNEL_TIMEOUT')
            process.terminate.assert_called_once()

    def test_connection_event_can_precede_url_and_repeated_start_is_rejected(self):
        process = self.process(output=f'INFO Registered tunnel connection\nINFO {self.public_url}\n')
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process) as spawn:
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=1)
            try:
                self.assertEqual(tunnel.start(), self.public_url)
                with self.assertRaises(ChalkboardError) as caught:
                    tunnel.start()
                self.assertEqual(caught.exception.code, 'TUNNEL_RUNNING')
                spawn.assert_called_once()
            finally:
                tunnel.stop()

    def test_non_loopback_tunnel_targets_are_rejected(self):
        for target in ('http://example.com:8743', 'file:///tmp/server',
                       'http://name:password@localhost:8743', 'not-a-url'):
            with self.subTest(target=target):
                with self.assertRaises(ChalkboardError) as caught:
                    QuickTunnel(target, binary=str(self.binary), timeout=.02)
                self.assertEqual(caught.exception.code, 'INVALID_TUNNEL_TARGET')

    def test_longer_host_cannot_be_truncated_into_a_trusted_origin(self):
        process = self.process(output='INFO https://demo.trycloudflare.com.attacker.example\nINFO Registered tunnel connection\n')
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process):
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=.02)
            with self.assertRaises(ChalkboardError):
                tunnel.start()
            process.terminate.assert_called_once()

    def test_unrelated_urls_are_not_accepted_as_public_tunnel_endpoint(self):
        process = self.process(output='INFO Help https://developers.cloudflare.com/\nINFO https://attacker.example/\n')
        with patch('chalkboard.tunnel.subprocess.Popen', return_value=process):
            tunnel = QuickTunnel(self.local_url, binary=str(self.binary), timeout=.02)
            with self.assertRaises(ChalkboardError):
                tunnel.start()
            process.terminate.assert_called_once()


class TunnelCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root)
        self.store.init()
        self.store.create_board('demo')

    def parse(self, *arguments):
        return cli.parser().parse_args(['-C', str(self.root), *arguments])

    def test_view_forwards_explicit_tunnel_and_binary_options(self):
        args = self.parse('view', 'demo', '--tunnel', '--cloudflared', '/custom/cloudflared', '--no-browser')
        with patch('chalkboard.server.serve') as serve, \
                patch('chalkboard.tunnel.find_cloudflared', return_value='/custom/cloudflared'):
            cli.run(args)
        self.assertTrue(serve.call_args.kwargs['tunnel'])
        self.assertEqual(serve.call_args.kwargs['cloudflared'], '/custom/cloudflared')
        self.assertFalse(serve.call_args.kwargs['open_browser'])

    def test_tunnel_and_no_open_is_rejected_before_creating_board(self):
        args = self.parse('new', 'must-not-exist', '--tunnel', '--no-open')
        with self.assertRaises(ChalkboardError) as caught:
            cli.run(args)
        self.assertEqual(caught.exception.code, 'INVALID_OPTION')
        self.assertEqual([board['name'] for board in self.store.list_boards()], ['demo'])

    def test_missing_tunnel_binary_does_not_create_a_board(self):
        args = self.parse('new', 'must-not-exist', '--tunnel')
        with patch('chalkboard.tunnel.find_cloudflared', side_effect=ChalkboardError('CLOUDFLARED_NOT_FOUND', 'Missing')):
            with self.assertRaises(ChalkboardError) as caught:
                cli.run(args)
        self.assertEqual(caught.exception.code, 'CLOUDFLARED_NOT_FOUND')
        self.assertEqual([board['name'] for board in self.store.list_boards()], ['demo'])

    def test_local_view_does_not_start_tunnel(self):
        args = self.parse('view', 'demo', '--no-browser')
        with patch('chalkboard.server.serve') as serve:
            cli.run(args)
        self.assertFalse(serve.call_args.kwargs.get('tunnel', False))


if __name__ == '__main__':
    unittest.main()
