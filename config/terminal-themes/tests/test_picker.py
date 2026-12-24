"""Picker tests run the real selector against disposable state and fake adapters."""

import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import theme
import theme_picker
import theme_transport


class PickerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        env = mock.patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": str(home / 'config'),
                                          "XDG_STATE_HOME": str(home / 'state'), "SSH_CONNECTION": "", "SSH_TTY": ""})
        env.start()
        self.addCleanup(env.stop)
        self.current = theme.state_path()
        self.editor = self.current.with_name('nvim')
        self.current.parent.mkdir(parents=True)
        self.current.write_text('nord\n')
        self.include = home / 'config/ghostty/current-theme.conf'
        self.include.parent.mkdir(parents=True)
        (self.include.parent / 'config').write_text(theme.GHOSTTY_INCLUDE + '\n')
        self.sent = []
        self.started = threading.Event()
        self.release = threading.Event()
        self.app = {'info': {'label': 'test-mac'}}

    def relay(self, name, directory, label):
        self.sent.append((name, label))
        if name == 'dawnfox':
            self.started.set()
            self.release.wait(3)
        return True

    def picker(self, simulate):
        with mock.patch.object(theme_picker.shutil, 'which', return_value='/test/fzf'), \
             mock.patch.object(theme_picker, 'choose', side_effect=simulate), \
             mock.patch.object(theme, 'local_rex', return_value=self.app), \
             mock.patch.object(theme, 'apply_rex_palette') as rex, \
             mock.patch.object(theme_transport, 'relay', side_effect=self.relay), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = theme.main(['pick'])
            return status, [call.args[0]['id'] for call in rex.call_args_list]

    def test_cancel_or_interrupt_restores_everywhere_after_inflight_delivery(self):
        for interrupt in (False, True):
            self.started.clear()
            self.release.clear()
            self.sent.clear()

            def simulate(fzf, choices, original, preview):
                self.assertEqual(original, 'nord')
                preview('nord')
                preview('dawnfox')
                self.assertTrue(self.started.wait(2))
                preview('nightfox')
                preview('carbonfox')
                self.assertEqual(self.editor.read_text(), 'carbonfox\n')
                self.assertEqual(self.current.read_text(), 'carbonfox\n')
                self.assertIn('theme = Carbonfox', self.include.read_text())
                if interrupt:
                    raise KeyboardInterrupt
                return None

            # Let the picker cancel the queued changes, then complete the
            # outstanding delivery before it can broadcast the restoration.
            original_shutdown = theme_picker.ThreadPoolExecutor.shutdown

            def release_on_shutdown(pool, *args, **kwargs):
                self.release.set()
                return original_shutdown(pool, *args, **kwargs)

            with mock.patch.object(theme_picker.ThreadPoolExecutor, 'shutdown', release_on_shutdown):
                result = self.picker(simulate)
            self.assertEqual(result, (0, ['dawnfox', 'nightfox', 'carbonfox', 'nord']))
            self.assertEqual(self.sent, [('dawnfox', 'test-mac'), ('nord', 'test-mac')])
            self.assertEqual(self.current.read_text(), 'nord\n')
            self.assertEqual(self.editor.read_text(), 'nord\n')
            self.assertIn('theme = Nord', self.include.read_text())

    def test_enter_commits_final_row_even_if_focus_was_still_queued(self):
        def simulate(fzf, choices, original, preview):
            preview('nightfox')
            return 'carbonfox'
        self.assertEqual(self.picker(simulate), (0, ['nightfox', 'carbonfox']))
        self.assertEqual(self.current.read_text(), 'carbonfox\n')
        self.assertEqual(self.sent[-1], ('carbonfox', 'test-mac'))

    def test_picker_failure_restores_and_reports_error(self):
        def simulate(fzf, choices, original, preview):
            preview('nightfox')
            raise ValueError('fzf failed')
        self.assertEqual(self.picker(simulate), (1, ['nightfox', 'nord']))
        self.assertEqual(self.sent[-1], ('nord', 'test-mac'))

    def test_requires_saved_selection_and_host(self):
        with mock.patch.dict(os.environ, {'SSH_TTY': 'tty'}):
            self.assertEqual(self.picker(None), (1, []))
        self.current.unlink()
        self.assertEqual(self.picker(None), (1, []))
        self.assertFalse(self.current.exists())

    def test_doctor_queries_remotes_without_writing_selection(self):
        host_id = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb'
        with mock.patch.object(theme_transport, 'rex_targets', return_value=[('linux', host_id, None)]), \
             mock.patch.object(theme_transport, 'send_rex', return_value=('dawnfox', None)) as rex, \
             mock.patch.object(theme_transport, 'ssh_sockets', return_value=['control']), \
             mock.patch.object(theme_transport, 'send_ssh', return_value='nord') as ssh, \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(theme_transport.relay('nord', self.current.parent, 'mac', diagnose=True))
            rex.assert_called_once_with('linux', host_id, 'mac', 'nord', diagnose=True)
            ssh.assert_called_once_with('control', '--status')
            self.assertIn(f'WARN Rex linux [{host_id}]: dawnfox', out.getvalue())
            self.assertIn('OK SSH control: nord', out.getvalue())
