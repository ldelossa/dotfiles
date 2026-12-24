#!/usr/bin/env python3
"""Host-local terminal palette selection. Python standard library only."""

import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import theme_output
import theme_picker
import theme_transport

ROOT = Path(__file__).resolve().parent
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SCHEME = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*\Z")
GHOSTTY_INCLUDE = "config-file = ?current-theme.conf"


class ThemeError(Exception):
    """An actionable configuration or selection error."""


def load_catalog(path=None):
    try:
        data = json.loads((path or ROOT / "catalog.json").read_text())
    except (OSError, ValueError) as exc:
        raise ThemeError(f"Cannot read theme catalog: {exc}") from exc
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ThemeError("Unsupported theme catalog version")
    themes = data.get("themes")
    if not isinstance(themes, list) or not themes:
        raise ThemeError("Theme catalog must contain a nonempty themes list")
    lookup = {}
    for theme in themes:
        if not isinstance(theme, dict):
            raise ThemeError("Invalid theme catalog entry")
        for key in ("id", "name", "description", "wezterm", "ghostty"):
            value = theme.get(key)
            if not isinstance(value, str) or not value or any(ord(c) < 32 for c in value):
                raise ThemeError(f"Invalid {key} in theme catalog")
        if not isinstance(theme.get("nvim"), str) or not SCHEME.fullmatch(theme["nvim"]):
            raise ThemeError(f"Invalid Neovim scheme for {theme['id']}")
        if theme.get("mode") not in ("dark", "light"):
            raise ThemeError(f"Invalid mode for {theme['id']}")
        # Ghostty entries are names, never paths or config fragments.
        if any(c in theme["ghostty"] for c in '/\\"#='):
            raise ThemeError(f"Unsafe Ghostty theme name for {theme['id']}")
        aliases = theme.get("aliases", [])
        if not isinstance(aliases, list):
            raise ThemeError(f"Invalid aliases for {theme['id']}")
        for name in [theme["id"], *aliases]:
            if not isinstance(name, str) or not ID.fullmatch(name) or name in lookup:
                raise ThemeError(f"Invalid or duplicate theme ID/alias: {name!r}")
            lookup[name] = theme
    return themes, lookup


def config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def state_path():
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return base / "terminal-themes/current"


def read_current(lookup):
    try:
        selected = state_path().read_text().strip()
    except FileNotFoundError:
        return None
    if selected not in lookup or lookup[selected]["id"] != selected:
        raise ThemeError(f"Invalid saved selection at {state_path()}; use theme set <id> to repair it")
    return lookup[selected]


def atomic_write(path, content):
    """Replace a managed file without following a user-supplied symlink."""
    if path.is_symlink():
        raise ThemeError(f"Refusing to replace symlink: {path}")
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def selection_lock():
    directory = state_path().parent
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Keep the lock inode stable while selection files are atomically replaced.
    lock_path = directory / ".lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def apply_nvim(theme, *, announce=True):
    # Use the same atomic writer here and on receiving hosts.
    try:
        summary = theme_transport.run(["bash", str(ROOT / "write-nvim-theme.sh"), theme["id"]])
    except (ValueError, subprocess.TimeoutExpired) as exc:
        raise ThemeError(str(exc)) from exc
    if announce:
        print(summary.strip())


def adapters():
    root = config_home()
    wezterm = root / "wezterm/wezterm.lua"
    helper = root / "wezterm/terminal_theme.lua"
    enabled_wezterm = (
        wezterm if wezterm.is_file() and helper.is_file()
        and "terminal_theme" in wezterm.read_text() else None
    )
    ghostty = root / "ghostty"
    configs = [ghostty / "config", ghostty / "config.ghostty"]
    enabled_ghostty = any(
        p.is_file() and GHOSTTY_INCLUDE in p.read_text().splitlines() for p in configs
    )
    return enabled_wezterm, ghostty / "current-theme.conf" if enabled_ghostty else None


def ghostty_theme_roots():
    yield config_home() / "ghostty/themes"
    if os.environ.get("GHOSTTY_RESOURCES_DIR"):
        yield Path(os.environ["GHOSTTY_RESOURCES_DIR"]) / "themes"
    yield Path("/Applications/Ghostty.app/Contents/Resources/ghostty/themes")
    yield Path("/opt/homebrew/share/ghostty/themes")
    yield Path("/usr/local/share/ghostty/themes")
    yield Path("/usr/share/ghostty/themes")


def validate_ghostty(theme):
    """Validate against installed resources when available, including custom files."""
    user_themes = config_home() / "ghostty/themes"
    installed_roots = [p for p in ghostty_theme_roots() if p.is_dir()]
    if theme.get("custom") or theme.get("bundled"):
        if not (user_themes / theme["ghostty"]).is_file():
            kind = "Custom" if theme.get("custom") else "Bundled"
            raise ThemeError(f"{kind} Ghostty palette is missing: {user_themes / theme['ghostty']}")
    elif any((p / theme["ghostty"]).is_file() for p in installed_roots):
        return
    elif any(p != user_themes for p in installed_roots):
        raise ThemeError(f"Ghostty theme {theme['ghostty']!r} is not installed; update its theme resources")
    # A config-only/headless machine need not have Ghostty installed.


def rex_palette(theme):
    if theme.get("bundled"):
        path = ROOT.parent / "ghostty/themes" / theme["ghostty"]
        if not path.is_file():
            raise ThemeError(f"Bundled Rex palette is missing: {path}")
        return path.resolve()
    for root in (*ghostty_theme_roots(), Path("/Applications/Macuake.app/Contents/Resources/ghostty/themes")):
        path = root / theme["ghostty"]
        if path.is_file():
            return path.resolve()
    if theme["id"] == "everforest":
        return ROOT / "rex-palettes/Everforest Dark Medium"
    raise ThemeError(f"no Ghostty theme file found for {theme['ghostty']!r}")


def run_local_rex(*args):
    # A shell inside Rex can inherit another server's address and pane ID.
    env = {key: value for key, value in os.environ.items() if not key.startswith("REX_")}
    command = [shutil.which("rex") or "rex", "--autostart=false", "--timeout=3s"]
    try:
        return subprocess.run([*command, *args], env=env, text=True, capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ThemeError(f"Rex CLI did not complete: {exc}") from exc


def local_rex_process(principal):
    # An SSH-forwarded app also appears as a Unix peer, but its peer PID is
    # the forwarder. Check the process on this Mac before importing any file.
    pid = principal.get("pid")
    if (principal.get("kind") != "peer" or principal.get("transport") != "unix"
            or principal.get("uid") != os.getuid() or type(pid) is not int or pid <= 0):
        return False
    result = subprocess.run(["/bin/ps", "-ww", "-p", str(pid), "-o", "comm="],
                            text=True, capture_output=True, timeout=2)
    return result.returncode == 0 and Path(result.stdout.strip()).parts[-4:] == (
        "Rex.app", "Contents", "MacOS", "Rex",
    )


def local_rex(*, require_managed=True, announce=True):
    """Find one macOS Rex app running on this machine."""
    if sys.platform != "darwin":
        return False
    if require_managed:
        managed = ROOT.parent / "rex/init.lua"
        local = config_home() / "rex/init.lua"
        if not local.is_file() or local.resolve() != managed.resolve():
            return False
    if not shutil.which("rex"):
        if announce:
            print("Rex: CLI not installed; skipped.")
        return False

    result = run_local_rex("client", "ls", "--json")
    if result.returncode:
        if announce:
            print("Rex: could not list local clients; skipped.")
        return False
    try:
        apps = [client for client in (json.loads(result.stdout)["clients"] or [])
                if client.get("connection_state") == "connected"
                and (client.get("info") or {}).get("kind") == "app"
                and (client.get("info") or {}).get("platform") == "macos"
                and local_rex_process(client.get("principal") or {})]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ThemeError("unrecognized Rex client list") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ThemeError(f"could not verify the local Rex app process: {exc}") from exc
    if len(apps) != 1:
        reason = "no local app connected" if not apps else "multiple local apps connected"
        if announce:
            print(f"Rex: {reason}; skipped.")
        return False

    app = apps[0]
    if not app.get("client_id"):
        raise ThemeError("missing Rex client ID")
    return app


def apply_rex_palette(theme, app, *, announce=True):
    path = rex_palette(theme)
    result = run_local_rex("-C", app["client_id"], "do", "client.theme.import", f"path={path}")
    if result.returncode:
        raise ThemeError(result.stderr.strip() or result.stdout.strip() or "theme import failed")
    # Rex keeps separate light and dark themes and imports into the slot
    # matching the palette. Pin its appearance so an explicit choice is shown
    # even when macOS uses the other mode, like the other terminal adapters.
    result = run_local_rex("-C", app["client_id"], "do",
                           "client.setting.interface.appearance.scheme", f"value={theme['mode']}")
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "setting refused"
        raise ThemeError(f"imported {theme['name']}, but could not switch Rex to {theme['mode']} appearance: {detail}")
    if announce:
        print(f"Rex: imported and selected {theme['name']} ({theme['mode']} appearance).")


def apply_rex_only(args):
    """Receiver for an attached Mac. No saved host selection or further relay."""
    _, lookup = load_catalog()
    if len(args) != 1 or args[0] not in lookup or lookup[args[0]]["id"] != args[0]:
        raise ThemeError("Expected a canonical Rex theme ID from the receiving catalog")
    # The sender already selected this host. The receiver need not replace a
    # user's existing Rex config just to import a palette.
    app = local_rex(require_managed=False)
    if app:
        apply_rex_palette(lookup[args[0]], app)
    else:
        print("Rex: no single local app available; palette skipped.")
    return 0


def over_ssh():
    return bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"))


def relay_selection(theme, app, *, diagnose=False, report=None):
    label = app and app["info"].get("label")
    if diagnose and app and not label:
        print("Rex: missing client label; cannot match remote sessions.", file=sys.stderr)
    if diagnose:
        return theme_transport.relay(theme["id"], state_path().parent, label, diagnose=True)
    options = {"report": report} if report is not None else {}
    return theme_transport.relay(theme["id"], state_path().parent, label, **options)


def require_selection(lookup):
    current = read_current(lookup)
    if not current:
        raise ThemeError("Choose a starting theme with theme set <id> first.")
    return current


def sync(lookup):
    if over_ssh():
        raise ThemeError("Run theme sync on the host, not over SSH.")
    with selection_lock():
        current = require_selection(lookup)
        if not theme_output.enabled():
            apply_nvim(current)
            return 0 if relay_selection(current, local_rex()) else 1
        report = theme_output.Report(current, action="THEME SYNC")
        try:
            apply_nvim(current, announce=False)
        except (ThemeError, OSError) as exc:
            report.local.status("Neovim", "error", str(exc))
            report.show()
            return 1
        report.local.status("Neovim", "saved", "selection saved")
        try:
            app = local_rex(announce=False)
        except (ThemeError, OSError) as exc:
            report.local.status("Rex", "error", str(exc))
            report.show()
            return 1
        if app:
            report.local.label = (app["info"].get("label") or "Rex") + " (this Mac)"
        report.local.status("Rex", "skip", "local palette not reimported by sync")
        ok = relay_selection(current, app, report=report)
        report.show()
        return 0 if ok else 1


def doctor(themes, lookup):
    print(f"OK Catalog: {len(themes)} choices")
    current = read_current(lookup)
    expected = current['id'] if current else None
    print(f"Terminal selection: {expected or 'unset (use theme set <id>)'}")
    path = state_path().with_name('nvim')
    editor = path.read_text().strip() if path.is_file() and not path.is_symlink() else None
    ok = bool(expected and expected == editor)
    print(f"{'OK' if ok else 'WARN'} Local Neovim state: {editor or 'unset'}")
    wezterm, ghostty = adapters()
    print('WezTerm: ' + ('configured' if wezterm else 'not managed'))
    if ghostty and current:
        valid = ghostty.is_file() and f"theme = {current['ghostty']}" in ghostty.read_text().splitlines()
        ok = valid and ok
        print(f"{'OK' if valid else 'WARN'} Ghostty/Macuake include: {ghostty}")
    else:
        print('Ghostty/Macuake: ' + ('configured' if ghostty else 'not managed'))
    print('Picker: ' + (shutil.which('fzf') or 'fzf not found'))
    if current and not over_ssh():
        app = local_rex()
        print('Rex: ' + (f"connected ({app['info'].get('label') or 'unlabelled'})" if app else 'not detected'))
        ok = relay_selection(current, app, diagnose=True) and ok
    print('Checks saved state, not rendered colors.')
    return 0 if ok else 1


def pick(themes, lookup):
    if over_ssh():
        raise ThemeError("Run theme pick on the host, not over SSH.")
    with selection_lock():
        original = require_selection(lookup)
        selection_targets(original)
        return theme_picker.pick(themes, original["id"], apply_selection, relay_selection)


def selection_targets(theme):
    wezterm, ghostty = adapters()
    if ghostty:
        validate_ghostty(theme)
    return wezterm, ghostty


def select_theme(theme):
    # Reject missing palettes before creating a state directory or lock file.
    targets = selection_targets(theme)
    with selection_lock():
        return apply_selection(theme, relay_selection, targets)


def apply_selection(theme, broadcast, targets=None):
    """Apply locally under the caller's selection lock, then dispatch remote updates."""
    wezterm, ghostty = targets or selection_targets(theme)
    content = (
        "# Generated by theme set; do not edit.\n"
        f"theme = {theme['ghostty']}\n"
    ).encode()
    current = state_path()
    # Refuse unexpected managed-file types before changing either output.
    for path in (current, ghostty):
        if path is not None and (path.is_symlink() or (path.exists() and not path.is_file())):
            raise ThemeError(f"Not a regular managed file: {path}")
    old_ghostty = ghostty.read_bytes() if ghostty and ghostty.exists() else None
    changed_ghostty = False
    try:
        if ghostty and old_ghostty != content:
            atomic_write(ghostty, content)
            changed_ghostty = True
        selected = (theme["id"] + "\n").encode()
        if not current.exists() or current.read_bytes() != selected:
            atomic_write(current, selected)
    except (OSError, ThemeError) as exc:
        if changed_ghostty:
            try:
                if old_ghostty is None:
                    ghostty.unlink()
                else:
                    atomic_write(ghostty, old_ghostty)
            except (OSError, ThemeError) as rollback:
                raise ThemeError(f"Selection failed: {exc}; Ghostty rollback also failed: {rollback}") from exc
        raise

    report = theme_output.Report(theme) if theme_output.enabled() else None
    quiet = {"announce": False} if report else {}
    if not report:
        print(f"Saved: {theme['id']} ({theme['name']}, {theme['mode']})")
    reload_failed = False
    # Apply the live palette under the same lock to preserve selection order.
    # A client failure cannot undo the already-saved shared state.
    app = None
    rex_applied = False
    try:
        app = local_rex(**quiet)
        if app:
            if report:
                report.local.label = (app["info"].get("label") or "Rex") + " (this Mac)"
            apply_rex_palette(theme, app, **quiet)
            rex_applied = True
        if report:
            report.local.status("Rex", "ok" if rex_applied else "skip",
                                "palette applied" if rex_applied else "no eligible local app")
    except ThemeError as exc:
        if report:
            report.local.status("Rex", "error", str(exc))
        else:
            print(f"Rex: selection saved, but palette could not be applied: {exc}", file=sys.stderr)
        reload_failed = True

    try:
        apply_nvim(theme, **quiet)
        if report:
            report.local.status("Neovim", "saved", "selection saved")
    except (ThemeError, OSError) as exc:
        if report:
            report.local.status("Neovim", "error", str(exc))
        else:
            print(f"Neovim: {exc}", file=sys.stderr)
        reload_failed = True

    options = {"report": report} if report else {}
    if not over_ssh() and not broadcast(theme, app, **options):
        reload_failed = True

    if wezterm:
        try:
            # The main config is always watched. Touching it handles both the
            # first state-file creation and atomic replacements without relying
            # on a watcher still pointing at the replaced state inode.
            os.utime(wezterm, None)
            if report:
                report.local.status("WezTerm", "reload", "reload requested")
            else:
                print("WezTerm: configuration reload requested (file timestamp only).")
        except OSError as exc:
            if report:
                report.local.status("WezTerm", "error", f"reload manually: {exc}")
            else:
                print(f"WezTerm: selection saved, but reload could not be requested: {exc}", file=sys.stderr)
                print("Reload WezTerm configuration manually.", file=sys.stderr)
            reload_failed = True
    elif report:
        report.local.status("WezTerm", "skip", "no managed configuration")
    else:
        print("WezTerm: no local managed configuration; skipped.")
    if ghostty:
        if report:
            report.local.status("Ghostty", "manual", "config updated; manual reload")
            report.notes.append("[ !] Macuake: Settings > Terminal Appearance > Reload Config")
        else:
            print("Macuake/Ghostty: configuration updated; use Settings > Terminal Appearance > Reload Config.")
    elif report:
        report.local.status("Ghostty", "skip", "no managed configuration")
    else:
        print("Macuake/Ghostty: no local managed configuration; skipped.")
    if not wezterm and not ghostty and not rex_applied:
        message = "No local terminal palette was changed. Palette-following Zsh needs no per-theme switch."
        if report:
            report.notes.append(message)
        else:
            print(message)
    if over_ssh():
        message = "SSH: this selection affects this machine only, not the host terminal. Run theme on the host to change its palette."
        if report:
            report.notes.append(message)
        else:
            print(message)
    if report:
        report.show()
    return 1 if reload_failed else 0


def list_rex_hosts():
    try:
        labels = theme_transport.rex_hosts()
    except theme_transport.ERRORS as exc:
        raise ThemeError(f"Cannot list Rex hosts: {exc}") from exc
    print("\n".join(labels) if labels else "No Rex host labels available.")
    return 0


def exclusions_command(action, target=None):
    directory = state_path().parent
    if action == "exclusions":
        exclusions = theme_transport.read_exclusions(directory)
        if not exclusions:
            print("No Rex hosts excluded.")
        for host_id, label in sorted(exclusions.items(), key=lambda item: (item[1], item[0])):
            print(host_id + (f"  {label}" if label != host_id else ""))
        return 0
    if over_ssh():
        raise ThemeError(f"Run theme {action} on the host that sends updates, not over SSH.")
    with selection_lock():
        exclusions = theme_transport.read_exclusions(directory)
        if theme_transport.HOST_ID.fullmatch(target.lower()):
            host_id = target.lower()
        elif action == "include":
            matches = [host_id for host_id, label in exclusions.items() if label == target]
            if len(matches) != 1:
                raise ThemeError("Use a unique label or stable host ID from theme exclusions.")
            host_id = matches[0]
        else:
            try:
                if not target.isprintable() or target not in theme_transport.rex_hosts():
                    raise ValueError("use an exact label from theme hosts or a stable host ID from theme doctor")
                host_id = theme_transport.rex_host_id(target)
            except theme_transport.ERRORS as exc:
                raise ThemeError(f"Cannot resolve Rex host {target!r}: {exc}") from exc
        if action == "include":
            label = exclusions.pop(host_id, None)
            if label is None:
                print(f"Rex host {host_id} is not excluded.")
                return 0
            print_message = f"Included Rex host {label} ({host_id}). Run theme sync to catch up."
        else:
            label = exclusions.setdefault(host_id, target if target.lower() != host_id else host_id)
            print_message = f"Excluded Rex host {label} ({host_id}) from Rex palette and editor delivery."
        atomic_write(directory / "rex-exclusions.json", (json.dumps(exclusions, indent=2) + "\n").encode())
        print(print_message)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["_apply-rex"]:
        try:
            return apply_rex_only(argv[1:])
        except (ThemeError, OSError, ValueError) as exc:
            print(f"Rex: {exc}", file=sys.stderr)
            return 1
    completion = argv == ["_complete"]
    parser = argparse.ArgumentParser(prog="theme", description=__doc__)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("list", help="List curated palettes and aliases")
    sub.add_parser("current", help="Show the saved selection, not unverified live colors")
    sub.add_parser("pick", help="Preview locally; Enter applies everywhere, Esc restores locally")
    sub.add_parser("sync", help="Resend the saved theme to editors and remote Rex apps")
    sub.add_parser("doctor", help="Check adapters, Rex host IDs and saved editor selections")
    sub.add_parser("hosts", help="List Rex host labels you can pass to theme exclude")
    sub.add_parser("exclusions", help="List Rex hosts excluded from theme delivery")
    sub.add_parser("exclude", help="Skip Rex palette and editor delivery to a host").add_argument(
        "host", help="Exact Rex host label or stable server host ID")
    sub.add_parser("include", help="Re-enable Rex theme delivery to a host").add_argument(
        "host", help="Saved exclusion label or stable server host ID")
    setter = sub.add_parser("set", help="Save a palette and apply it on this host and attached Rex hosts")
    setter.add_argument("id", help="Palette ID or alias from theme list")
    args = parser.parse_args([] if completion else argv)
    try:
        if args.action == "hosts":
            return list_rex_hosts()
        if args.action in ("exclude", "include", "exclusions"):
            return exclusions_command(args.action, getattr(args, "host", None))
        themes, lookup = load_catalog()
        if completion:
            for entry in themes:
                for name in [entry["id"], *entry.get("aliases", [])]:
                    print(f"{name}:{entry['name']} ({entry['mode']})")
        elif args.action == "list":
            width = max(len(entry['id']) for entry in themes)
            print(f"{'ID':<{width}} {'MODE':<6} DESCRIPTION")
            for theme in themes:
                aliases = ", ".join(theme.get("aliases", []))
                suffix = f" (alias: {aliases})" if aliases else ""
                print(f"{theme['id']:<{width}} {theme['mode']:<6} {theme['description']}{suffix}")
        elif args.action == "pick":
            return pick(themes, lookup)
        elif args.action == "sync":
            return sync(lookup)
        elif args.action == "doctor":
            return doctor(themes, lookup)
        elif args.action == "set":
            if args.id not in lookup:
                raise ThemeError(f"Unknown theme: {args.id!r}. Run theme list for available IDs.")
            return select_theme(lookup[args.id])
        else:
            if args.action is None:
                parser.print_help()
                print()
            current = read_current(lookup)
            if current:
                print(f"Saved: {current['id']} ({current['name']}, {current['mode']})")
                print("Saved configuration, not proof that every running terminal has reloaded.")
            else:
                print("No saved selection; existing terminal defaults/appearance rules remain in use.")
        return 0
    except (ThemeError, OSError, ValueError) as exc:
        print(f"theme: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
