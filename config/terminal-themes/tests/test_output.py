"""Pure rendering and mocked delivery tests. Never touch a running application."""

import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import theme_output as output
import theme_transport as transport


LOCAL = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
REMOTE = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
THEME = {"id": "catppuccin-latte", "name": "Catppuccin Latte", "mode": "light"}
APP = {"connection_state": "connected", "session_ids": ["s1"],
       "info": {"kind": "app", "platform": "macos", "label": "mac"}}


class OutputTests(unittest.TestCase):
    def sample(self):
        report = output.Report(THEME)
        report.local.label = "Work Mac (this Mac)"
        report.local.status("Rex", "ok", "palette applied")
        report.local.status("Neovim", "saved", "selection saved")
        report.local.status("WezTerm", "reload", "reload requested")
        report.local.status("Ghostty", "manual", "config updated; manual reload")
        node = report.host("Personal Mac", host_id=REMOTE)
        node.status("Neovim", "saved", "selection saved")
        node.status("Rex", "ok", "palette applied")
        node.observed({"sessions": [{"label": "dotfiles", "editors": [
            {"window": "editor", "pane": 2, "pid": 123}]}]})
        report.notes.append("[ !] Macuake: Settings > Terminal Appearance > Reload Config")
        return report

    def test_graph_has_computers_routes_session_editors_and_truthful_counts(self):
        rendered = self.sample().render(width=80, color=False)
        for text in ("Catppuccin Latte / light", ".----------.", "|  >_      |",
                     "'-- Rex -->", "session: dotfiles", "[nvim] editor / pane 2 (detected)",
                     "2 editor selections saved / 2 Rex palettes applied", "manual reload",
                     "Detected editors are not repaint confirmations."):
            self.assertIn(text, rendered)
        self.assertNotIn("\x1b", rendered)

    def test_failure_skip_and_missing_discovery_are_not_successes(self):
        report = self.sample()
        report.hosts[0].status("Rex", "error", "Remote Control is off")
        report.hosts[0].discovery = "session discovery unavailable"
        report.host("Excluded").status("Delivery", "skip", "excluded")
        report.host("Offline").status("Delivery", "error", "offline")
        text = report.render(color=False)
        self.assertIn("2 editor selections saved / 1 Rex palettes applied", text)
        self.assertIn("[!!] 2 delivery error(s)", text)
        self.assertIn("Remote Control is off", text)
        self.assertIn("excluded", text)
        self.assertIn("discovery unavailable", text)

    def test_empty_and_partial_sessions_do_not_claim_absence_or_repaint(self):
        report = output.Report(THEME)
        report.local.observed({"sessions": [
            {"label": "empty", "editors": {}},
            {"label": "unknown", "editors": {}, "unavailable": 1},
            {"label": "partial", "editors": [{"window": "editor", "pane": 1}], "unavailable": 1},
        ], "truncated": True})
        text = report.render(color=False)
        self.assertIn("session: empty (no Neovim observed)", text)
        self.assertIn("session: unknown [??] inspection unavailable", text)
        self.assertIn("some panes could not be inspected", text)
        self.assertIn("discovery limited", text)

    def test_untrusted_text_cannot_inject_terminal_controls(self):
        report = self.sample()
        report.hosts[0].label = "evil\x1b[2J\x1b]0;TITLE\x07\nnew\rline\u202e"
        report.hosts[0].sessions[0]["label"] = "session\x1b[31mred\x1b[0m"
        report.hosts[0].status("Delivery", "error", "oops\x00\x1b[2J\nerror")
        text = report.render(color=False)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\x00", text)
        self.assertNotIn("\r", text)
        self.assertNotIn("\u202e", text)
        self.assertNotIn("TITLE", text)

    def test_narrow_widths_and_wide_labels_stay_within_columns(self):
        report = self.sample()
        report.hosts[0].label = "界" * 70
        report.hosts[0].status("Delivery", "error", "x" * 180)
        for width in (12, 24, 40, 60, 80):
            with self.subTest(width=width):
                text = report.render(width=width, color=False)
                self.assertTrue(all(output.columns(line) <= width for line in text.splitlines()))
                self.assertNotIn("\x1b", text)

    def test_graph_requires_interactive_output_and_honors_no_color(self):
        with mock.patch.object(output.sys, "stdout", io.StringIO()):
            self.assertFalse(output.enabled())
        stream = mock.Mock()
        stream.isatty.return_value = True
        with mock.patch.object(output.sys, "stdout", stream), mock.patch.dict(os.environ, {"TERM": "xterm-256color"}):
            self.assertTrue(output.enabled())
            with mock.patch.dict(os.environ, {"NO_COLOR": ""}):
                self.assertNotIn("\x1b", self.sample().render())
            with mock.patch.dict(os.environ, {"TERM": "dumb"}):
                self.assertFalse(output.enabled())
        self.assertIn("\x1b[", self.sample().render(color=True))

    def test_remote_partial_success_is_retained_when_palette_fails(self):
        report = output.Report(THEME)
        node = report.host("Personal", host_id=REMOTE)
        response = {"exit_code": 1, "output": "Neovim: saved catppuccin-latte.\nRex: Remote Control is off\n"}
        with mock.patch.object(transport, "rex_json", side_effect=[{"clients": [APP]}, response]), \
             mock.patch.object(transport, "observe_sessions") as observe:
            with self.assertRaisesRegex(ValueError, "Remote Control"):
                transport.send_rex("Personal", REMOTE, "mac", THEME["id"], node=node)
        observe.assert_called_once_with(node, "Personal")
        self.assertEqual(node.statuses["Neovim"][0], "saved")
        self.assertEqual(node.statuses["Rex"][0], "error")
        self.assertIn("1 editor selections saved / 0 Rex palettes applied", report.render(color=False))

    def test_editor_failure_does_not_hide_successful_palette_import(self):
        node = output.Host("Personal", host_id=REMOTE)
        response = {"exit_code": 1, "output": "Could not write state: denied\nRex: imported and selected Catppuccin Latte.\n"}
        with mock.patch.object(transport, "rex_json", side_effect=[{"clients": [APP]}, response]), \
             mock.patch.object(transport, "observe_sessions"):
            with self.assertRaises(ValueError):
                transport.send_rex("Personal", REMOTE, "mac", THEME["id"], node=node)
        self.assertNotIn("Neovim", node.statuses)
        self.assertEqual(node.statuses["Rex"][0], "ok")

    def test_missing_client_is_skipped_without_helper_or_session_discovery(self):
        node = output.Host("Personal", host_id=REMOTE)
        with mock.patch.object(transport, "rex_json", return_value={"clients": []}) as rex, \
             mock.patch.object(transport, "observe_sessions") as observe:
            self.assertFalse(transport.send_rex("Personal", REMOTE, "mac", THEME["id"], node=node))
        self.assertEqual(rex.call_count, 1)
        observe.assert_not_called()
        self.assertEqual(node.statuses["Delivery"][0], "skip")

    def test_discovery_failure_is_display_only_and_uses_verified_host(self):
        node = output.Host("Personal", host_id=REMOTE)
        with mock.patch.object(transport, "rex_sessions", side_effect=ValueError("old Rex")) as inspect:
            transport.observe_sessions(node, "Personal")
        inspect.assert_called_once_with("Personal", REMOTE)
        self.assertIn("old Rex", node.discovery)
        self.assertEqual(node.statuses, {})

    def test_discovery_rpc_is_bounded_and_rejects_bad_responses(self):
        result = {"sessions": {}, "truncated": False}
        with mock.patch.object(transport, "rex_json", return_value=result) as rex:
            self.assertEqual(transport.rex_sessions("Personal", REMOTE), result)
        self.assertEqual(rex.call_args.args[:3], ("-S", "Personal", "do"))
        self.assertEqual(json.loads(rex.call_args.args[-1]), {"host_id": REMOTE})
        self.assertEqual(rex.call_args.kwargs, {"timeout": 4, "request_timeout": "2s"})
        for response in (None, {}, {"sessions": [None]}, {"sessions": {"bad": "shape"}},
                         {"sessions": [{"editors": [{"pane": "bad"}]}]}):
            with self.subTest(response=response), mock.patch.object(transport, "rex_json", return_value=response):
                with self.assertRaises(ValueError):
                    transport.rex_sessions("Personal", REMOTE)

    def test_unlabeled_local_app_still_gets_local_session_discovery(self):
        report = output.Report(THEME)
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(transport, "observe_sessions") as observe, \
             mock.patch.object(transport, "rex_hosts") as hosts:
            self.assertTrue(transport.relay(THEME["id"], Path(directory), None, report=report))
        observe.assert_called_once_with(report.local)
        hosts.assert_not_called()

    def test_graph_relay_exclusions_aliases_and_failures_preserve_other_deliveries(self):
        identities = {None: LOCAL, "Personal": REMOTE, "alias": REMOTE, "self": LOCAL}
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(transport, "rex_hosts", return_value=["Personal", "alias", "self"]), \
             mock.patch.object(transport, "rex_host_id", side_effect=lambda host=None: identities[host]), \
             mock.patch.object(transport, "observe_sessions"), \
             mock.patch.object(transport, "send_rex", side_effect=ValueError("offline")) as send:
            report = output.Report(THEME)
            self.assertFalse(transport.relay(THEME["id"], Path(directory), "mac", report=report))
            self.assertEqual(send.call_count, 1)
            self.assertEqual(len(report.hosts), 1)
            self.assertIn("offline", report.render(color=False))
            send.reset_mock()
            (Path(directory) / "rex-exclusions.json").write_text(json.dumps({REMOTE: "Personal"}))
            report = output.Report(THEME)
            self.assertTrue(transport.relay(THEME["id"], Path(directory), "mac", report=report))
            send.assert_not_called()
            self.assertEqual(len(report.hosts), 1)
            self.assertEqual(report.hosts[0].statuses["Delivery"], ("skip", "excluded"))


if __name__ == "__main__":
    unittest.main()
