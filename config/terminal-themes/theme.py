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


def apply_nvim(theme):
    # Use the same atomic writer here and on receiving hosts.
    try:
        summary = theme_transport.run(["bash", str(ROOT / "write-nvim-theme.sh"), theme["id"]])
    except (ValueError, subprocess.TimeoutExpired) as exc:
        raise ThemeError(str(exc)) from exc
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


def local_rex(theme=None):
    """Find one managed local app. Only import a palette when explicitly supplied."""
    managed = ROOT.parent / "rex/init.lua"
    local = config_home() / "rex/init.lua"
    if sys.platform != "darwin" or not local.is_file() or local.resolve() != managed.resolve():
        return False
    binary = shutil.which("rex")
    if not binary:
        print("Rex: CLI not installed; skipped.")
        return False

    # A shell inside Rex can inherit another server's address and pane ID.
    env = {key: value for key, value in os.environ.items() if not key.startswith("REX_")}
    command = [binary, "--autostart=false", "--timeout=3s"]

    def run(*args):
        try:
            return subprocess.run([*command, *args], env=env, text=True,
                                  capture_output=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ThemeError(f"Rex CLI did not complete: {exc}") from exc

    result = run("client", "ls", "--json")
    if result.returncode:
        print("Rex: could not list local clients; skipped.")
        return False
    try:
        apps = [client for client in json.loads(result.stdout)["clients"]
                if client.get("connection_state") == "connected"
                and (client.get("info") or {}).get("kind") == "app"
                and (client.get("info") or {}).get("platform") == "macos"
                and (client.get("principal") or {}).get("kind") == "peer"]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ThemeError("unrecognized Rex client list") from exc
    if len(apps) != 1:
        reason = "no local app connected" if not apps else "multiple local apps connected"
        print(f"Rex: {reason}; skipped.")
        return False

    app = apps[0]
    if not app.get("client_id"):
        raise ThemeError("missing Rex client ID")
    if theme is None:
        return app
    path = rex_palette(theme)
    result = run("-C", app["client_id"], "do", "client.theme.import", f"path={path}")
    if result.returncode:
        raise ThemeError(result.stderr.strip() or result.stdout.strip() or "theme import failed")
    print(f"Rex: imported and selected {theme['name']}.")
    return app


def over_ssh():
    return bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY"))


def relay_editors(theme, app, *, diagnose=False):
    label = app and app["info"].get("label")
    if diagnose and app and not label:
        print("Rex: missing client label; cannot match remote sessions.", file=sys.stderr)
    if diagnose:
        return theme_transport.relay(theme["id"], state_path().parent, label, diagnose=True)
    return theme_transport.relay(theme["id"], state_path().parent, label)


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
        apply_nvim(current)
        return 0 if relay_editors(current, local_rex()) else 1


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
        ok = relay_editors(current, app, diagnose=True) and ok
    print('Checks saved state, not rendered colors.')
    return 0 if ok else 1


def pick(themes, lookup):
    if over_ssh():
        raise ThemeError("Run theme pick on the host, not over SSH.")
    with selection_lock():
        original = require_selection(lookup)
        selection_targets(original)
        return theme_picker.pick(themes, original["id"], apply_selection, relay_editors)


def selection_targets(theme):
    wezterm, ghostty = adapters()
    if ghostty:
        validate_ghostty(theme)
    return wezterm, ghostty


def select_theme(theme):
    # Reject missing palettes before creating a state directory or lock file.
    targets = selection_targets(theme)
    with selection_lock():
        return apply_selection(theme, relay_editors, targets)


def apply_selection(theme, broadcast, targets=None):
    """Apply locally under the caller's selection lock, then dispatch editor updates."""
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

    print(f"Saved: {theme['id']} ({theme['name']}, {theme['mode']})")
    reload_failed = False
    # Apply the live palette under the same lock to preserve selection order.
    # A client failure cannot undo the already-saved shared state.
    try:
        rex_applied = local_rex(theme)
    except ThemeError as exc:
        print(f"Rex: selection saved, but palette could not be applied: {exc}", file=sys.stderr)
        rex_applied = False
        reload_failed = True

    try:
        apply_nvim(theme)
    except (ThemeError, OSError) as exc:
        print(f"Neovim: {exc}", file=sys.stderr)
        reload_failed = True

    if not over_ssh() and not broadcast(theme, rex_applied):
        reload_failed = True

    if wezterm:
        try:
            # The main config is always watched. Touching it handles both the
            # first state-file creation and atomic replacements without relying
            # on a watcher still pointing at the replaced state inode.
            os.utime(wezterm, None)
            print("WezTerm: configuration reload requested (file timestamp only).")
        except OSError as exc:
            print(f"WezTerm: selection saved, but reload could not be requested: {exc}", file=sys.stderr)
            print("Reload WezTerm configuration manually.", file=sys.stderr)
            reload_failed = True
    else:
        print("WezTerm: no local managed configuration; skipped.")
    if ghostty:
        print("Macuake/Ghostty: configuration updated; use Settings > Terminal Appearance > Reload Config.")
    else:
        print("Macuake/Ghostty: no local managed configuration; skipped.")
    if not wezterm and not ghostty and not rex_applied:
        print("Saved locally only; no terminal was changed. Palette-following Zsh needs no per-theme switch.")
    if over_ssh():
        print("SSH: this selection affects this machine only, not the host terminal. Run theme on the host to change its palette.")
    return 1 if reload_failed else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    completion = argv == ["_complete"]
    parser = argparse.ArgumentParser(prog="theme", description=__doc__)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("list", help="List curated palettes and aliases")
    sub.add_parser("current", help="Show the saved selection, not unverified live colors")
    sub.add_parser("pick", help="Browse live themes on all hosts; Esc restores the starting theme")
    sub.add_parser("sync", help="Resend the saved theme to local and remote editors")
    sub.add_parser("doctor", help="Check local adapters and compare saved editor selections")
    setter = sub.add_parser("set", help="Save a palette for local WezTerm, Ghostty and Rex configurations")
    setter.add_argument("id", help="Palette ID or alias from theme list")
    args = parser.parse_args([] if completion else argv)
    try:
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
