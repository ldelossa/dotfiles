"""A static ASCII delivery graph. Saved state and observed editors are distinct."""

from dataclasses import dataclass, field
import os
import re
import shutil
import sys
import textwrap
import unicodedata


BADGES = {"ok": "[ok]", "saved": "[ok]", "reload": "[>>]", "manual": "[ !]",
          "skip": "[--]", "error": "[!!]", "info": "[..]"}
COLORS = {"ok": 32, "saved": 32, "reload": 36, "manual": 33,
          "skip": 90, "error": 31, "info": 90}
ESCAPES = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


def enabled():
    # Redirected output (including fzf's preview log) keeps the existing text.
    return sys.stdout.isatty() and os.environ.get("TERM") != "dumb"


def clean(value):
    # Host/session labels and captured errors are untrusted terminal text.
    value = ESCAPES.sub("", str(value))
    return "".join(char if char.isprintable() else " " for char in value)


def columns(value):
    return sum(0 if unicodedata.combining(char) else
               2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in value)


def clipped(value, width):
    if columns(value) <= width:
        return value
    suffix = "." * min(3, width)
    result = ""
    for char in value:
        if columns(result + char) > width - len(suffix):
            break
        result += char
    return result + suffix


@dataclass
class Host:
    label: str
    via: str = "Rex"
    host_id: str = ""
    statuses: dict = field(default_factory=dict)
    sessions: list = field(default_factory=list)
    discovery: str = ""
    truncated: bool = False

    def status(self, adapter, state, detail):
        self.statuses[adapter] = (state, clean(detail))

    def observed(self, data):
        self.sessions = data.get("sessions") or []
        self.truncated = bool(data.get("truncated"))


class Report:
    def __init__(self, theme, *, action="THEME DELIVERY"):
        self.theme = theme
        self.action = action
        self.local = Host("This Mac", via="local")
        self.hosts = []
        self.notes = []

    def host(self, label, via="Rex", host_id=""):
        node = Host(clean(label), via, host_id)
        self.hosts.append(node)
        return node

    def render(self, *, width=None, color=None):
        width = max(12, width or shutil.get_terminal_size((80, 24)).columns)
        if color is None:
            color = sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
        lines = []

        def line(prefix="", value="", state=None):
            # Wrap narrow terminals instead of allowing a long host label or
            # diagnostic to destroy the graph. Wide glyphs count as two cells.
            value = clean(value)
            prefix = prefix if len(prefix) < width - 4 else "  "
            available = width - len(prefix)
            chunks = textwrap.wrap(value, width=available, break_long_words=True, break_on_hyphens=False) or [""]
            for chunk in chunks:
                # textwrap counts codepoints, so split wide glyphs once more.
                while columns(chunk) > available:
                    head = ""
                    for char in chunk:
                        if columns(head + char) > available:
                            break
                        head += char
                    lines.append(prefix + head)
                    chunk = chunk[len(head):]
                content = prefix + chunk
                if color and state:
                    content = f"\033[{COLORS[state]}m{content}\033[0m"
                lines.append(content.rstrip())

        def card(node, prefix, first=None):
            icons = [".----------.", "|  >_      |", "|__________|", "  _|__|_", " /______\\"]
            details = [(clean(node.label), None)] + [
                (f"{adapter:<8} {BADGES[state]} {detail}", state)
                for adapter, (state, detail) in node.statuses.items()
            ]
            for index in range(max(len(icons), len(details))):
                icon = icons[index] if index < len(icons) else ""
                detail, state = details[index] if index < len(details) else ("", None)
                actual_prefix = first if index == 0 and first is not None else prefix
                # At small widths keep the tree, but drop the computer column.
                if width - len(actual_prefix) < 35:
                    line(actual_prefix, detail, state)
                else:
                    line(actual_prefix, f"{icon:<15}{detail}", state)

        def sessions(node, prefix, following=False):
            for index, session in enumerate(node.sessions):
                last = index == len(node.sessions) - 1 and not following
                branch = "'-- " if last else "+-- "
                label = session.get("label") or session.get("session_id") or "unnamed"
                editors = session.get("editors") or []
                unavailable = session.get("unavailable", 0)
                suffix = "" if editors else (" [??] inspection unavailable" if unavailable else " (no Neovim observed)")
                line(prefix + branch, "session: " + clean(label) + suffix)
                stem = prefix + ("    " if last else "|   ")
                for position, editor in enumerate(editors):
                    tail = "'-- " if position == len(editors) - 1 else "+-- "
                    window = clean(editor.get("window") or "tab")
                    line(stem + tail, f"[nvim] {window} / pane {editor['pane']} (detected)")
                if unavailable and editors:
                    line(stem, "[??] some panes could not be inspected", "info")
            if node.discovery:
                line(prefix, "[??] " + clean(node.discovery), "info")
            if node.truncated:
                line(prefix, "[..] discovery limited to 16 sessions / 64 panes", "info")

        line()
        line("  ", self.action)
        line("  ", f"{self.theme['name']} / {self.theme['mode']}")
        line("  ", self.theme["id"])
        line("  ", "-" * min(58, width - 2))
        line()
        card(self.local, "  ")
        trunk = "       "
        if self.local.sessions or self.hosts or self.local.discovery:
            line(trunk + "|")
        sessions(self.local, trunk, following=bool(self.hosts))
        for index, node in enumerate(self.hosts):
            last = index == len(self.hosts) - 1
            edge = "'-- " if last else "+-- "
            route = clipped(clean(node.via), 8) + " --> "
            first = trunk + edge + route
            prefix = trunk + ("    " if last else "|   ") + " " * len(route)
            card(node, prefix, first)
            if node.sessions or node.discovery or node.truncated:
                line(prefix + "     |")
                sessions(node, prefix + "     ")
            if not last:
                line(trunk + "|")
        nodes = [self.local, *self.hosts]
        saved = sum(node.statuses.get("Neovim", (None,))[0] == "saved" for node in nodes)
        palettes = sum(node.statuses.get("Rex", (None,))[0] == "ok" for node in nodes)
        errors = sum(state == "error" for node in nodes for state, _ in node.statuses.values())
        line()
        line("  ", f"{saved} editor selections saved / {palettes} Rex palettes applied")
        if errors:
            line("  ", f"[!!] {errors} delivery error(s); selection remains saved locally", "error")
        for note in self.notes:
            line("  ", note)
        if any(node.sessions for node in nodes):
            line("  ", "Detected editors are not repaint confirmations.")
        line()
        return "\n".join(lines)

    def show(self):
        print(self.render())
