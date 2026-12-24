"""Picker tests run the real selector against disposable state and fake adapters."""

import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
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
        self.app = {'info': {'label': 'test-mac'}}

    def relay(self, name, directory, label):
        self.sent.append((name, label))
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

    def test_cancel_or_interrupt_restores_locally_without_remote_writes(self):
        for interrupt in (False, True):
            self.sent.clear()

            def simulate(fzf, choices, original, preview):
                self.assertEqual(original, 'nord')
                preview('nord')
                for name in ('dawnfox', 'nightfox', 'carbonfox'):
                    preview(name)
                    self.assertEqual(self.sent, [])
                self.assertEqual(self.editor.read_text(), 'carbonfox\n')
                self.assertEqual(self.current.read_text(), 'carbonfox\n')
                self.assertIn('theme = Carbonfox', self.include.read_text())
                if interrupt:
                    raise KeyboardInterrupt
                return None

            self.assertEqual(self.picker(simulate), (0, ['dawnfox', 'nightfox', 'carbonfox', 'nord']))
            self.assertEqual(self.sent, [])
            self.assertEqual(self.current.read_text(), 'nord\n')
            self.assertEqual(self.editor.read_text(), 'nord\n')
            self.assertIn('theme = Nord', self.include.read_text())

    def test_enter_broadcasts_only_the_final_row(self):
        def simulate(fzf, choices, original, preview):
            preview('nightfox')
            self.assertEqual(self.sent, [])
            return 'carbonfox'
        self.assertEqual(self.picker(simulate), (0, ['nightfox', 'carbonfox']))
        self.assertEqual(self.current.read_text(), 'carbonfox\n')
        self.assertEqual(self.sent, [('carbonfox', 'test-mac')])

    def test_enter_on_starting_row_still_broadcasts_once(self):
        self.assertEqual(self.picker(lambda *args: 'nord'), (0, ['nord']))
        self.assertEqual(self.sent, [('nord', 'test-mac')])

    def test_cancel_without_preview_does_not_apply_or_broadcast(self):
        self.assertEqual(self.picker(lambda *args: None), (0, []))
        self.assertEqual(self.sent, [])

    def test_picker_failure_restores_and_reports_error(self):
        def simulate(fzf, choices, original, preview):
            preview('nightfox')
            raise ValueError('fzf failed')
        self.assertEqual(self.picker(simulate), (1, ['nightfox', 'nord']))
        self.assertEqual(self.sent, [])

    def test_requires_saved_selection_and_host(self):
        with mock.patch.dict(os.environ, {'SSH_TTY': 'tty'}):
            self.assertEqual(self.picker(None), (1, []))
        self.current.unlink()
        self.assertEqual(self.picker(None), (1, []))
        self.assertFalse(self.current.exists())

    def drive_focus(self, events, rows, *, accepted='carbonfox', code=0):
        proc = mock.MagicMock()
        proc.stdout = io.BytesIO((accepted + '\n').encode() if accepted else b'')
        proc.wait.return_value = code
        proc.poll.return_value = code
        proc.__enter__.return_value = proc
        events = iter(events)
        timeouts = []

        def ready(readers, writes, errors, timeout):
            timeouts.append(timeout)
            event = next(events)
            return ([readers[0]] if event == 'focus' else
                    [proc.stdout] if event == 'exit' else []), [], []

        previews = []
        with mock.patch.object(theme_picker.subprocess, 'Popen', return_value=proc), \
             mock.patch.object(theme_picker.select, 'select', side_effect=ready), \
             mock.patch.object(theme_picker.os, 'read', side_effect=rows), \
             mock.patch.object(theme_picker.time, 'monotonic', return_value=10):
            selected = theme_picker.choose('/fake/fzf', {name: {'id': name, 'mode': 'dark', 'description': name} for name in
                                           ('nord', 'dawnfox', 'nightfox', 'carbonfox')},
                                           'nord', previews.append)
        return selected, previews, timeouts

    def test_focus_burst_is_debounced_until_idle_and_enter_discards_pending(self):
        selected, previews, timeouts = self.drive_focus(
            ['focus', 'focus', 'idle', 'focus', 'exit'],
            [b'nord\n', b'nightfox\ndawnfox\n', b'carbonfox\n'])
        self.assertEqual(selected, 'carbonfox')
        self.assertEqual(previews, ['dawnfox'])
        self.assertEqual(timeouts[0], None)
        self.assertAlmostEqual(timeouts[1], theme_picker.PREVIEW_DELAY)
        self.assertAlmostEqual(timeouts[2], theme_picker.PREVIEW_DELAY)
        self.assertEqual(timeouts[3], None)
        self.assertAlmostEqual(timeouts[4], theme_picker.PREVIEW_DELAY)

    def test_escape_discards_pending_preview_without_waiting(self):
        selected, previews, _ = self.drive_focus(['focus', 'exit'], [b'dawnfox\n'], accepted='', code=130)
        self.assertIsNone(selected)
        self.assertEqual(previews, [])

    def test_preview_failure_restores_locally_without_broadcast(self):
        real_apply = theme.apply_selection

        def fail(entry, relay):
            status = real_apply(entry, relay)
            return 1 if entry['id'] == 'nightfox' else status

        def simulate(fzf, choices, original, preview):
            preview('nightfox')
            self.fail('a failed preview must stop selection')

        with mock.patch.object(theme, 'apply_selection', side_effect=fail):
            self.assertEqual(self.picker(simulate), (1, ['nightfox', 'nord']))
        self.assertEqual(self.sent, [])
        self.assertEqual(self.current.read_text(), 'nord\n')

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
