"""Local fzf previews. Only an accepted selection is delivered to remotes."""
from contextlib import redirect_stderr, redirect_stdout
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time


PREVIEW_DELAY = 0.15


def choose(fzf, choices, original, preview):
    # The focus action only writes an ID. The reader collapses a burst of
    # key presses to its last ID; no remote work is started while browsing.
    with tempfile.TemporaryDirectory(prefix="theme-pick-") as directory, tempfile.TemporaryFile() as rows:
        pipe = Path(directory) / "focus"
        os.mkfifo(pipe, 0o600)
        env = {**os.environ, "THEME_FOCUS": str(pipe), "SHELL": "/bin/sh"}
        for name in ("FZF_DEFAULT_OPTS", "FZF_DEFAULT_OPTS_FILE"):
            env.pop(name, None)
        for entry in sorted(choices.values(), key=lambda item: item['id'] != original):
            rows.write(f"{entry['id']:<28} {entry['mode']:<6} {entry['description']}\n".encode())
        rows.seek(0)
        command = [fzf, "--layout=reverse", "--no-multi", "--no-mouse", "--prompt=Theme > ",
                   "--header", f"Local preview   Enter: apply everywhere   Esc / Ctrl-C: restore {original} locally",
                   "--bind", r'''focus:execute-silent(printf '%s\n' {1} > "$THEME_FOCUS")''']
        fd = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
        try:
            with subprocess.Popen(command, stdin=rows, stdout=subprocess.PIPE, env=env) as proc:
                try:
                    pending = None
                    deadline = None
                    while True:
                        timeout = max(0, deadline - time.monotonic()) if deadline is not None else None
                        ready, _, _ = select.select([fd, proc.stdout], [], [], timeout)
                        if proc.stdout in ready:
                            result = proc.stdout.read().decode().split()
                            status = proc.wait()
                            if status in (1, 130, -signal.SIGINT):
                                return None
                            if status or not result or result[0] not in choices:
                                raise ValueError(f"fzf failed (exit {status})")
                            return result[0]
                        if fd in ready:
                            ids = os.read(fd, 65536).decode().splitlines()
                            if ids and ids[-1] in choices:
                                pending = ids[-1]
                                deadline = time.monotonic() + PREVIEW_DELAY
                        elif pending is not None:
                            # Trailing-edge debounce: Enter/Escape above discard
                            # pending work instead of applying a stale preview.
                            preview(pending)
                            pending = None
                            deadline = None
                finally:
                    if proc.poll() is None:
                        proc.terminate()
        finally:
            os.close(fd)


def pick(themes, original, apply, relay):
    """Called with the host selection lock held until the final broadcast."""
    fzf = shutil.which("fzf")
    if not fzf:
        raise ValueError("theme pick requires fzf with focus actions")
    choices = {entry['id']: entry for entry in themes}
    current = original
    selected = None
    touched = False
    failed = False

    def local_only(entry, app, **kwargs):
        # Never enqueue remote writes for a preview or a cancelled selection.
        return True

    def preview(name):
        nonlocal current, touched
        if name == current:
            return
        touched = True
        if apply(choices[name], local_only):
            raise ValueError(f"could not preview {name}")
        current = name

    # Do not draw adapter messages over fzf. The final apply reports live
    # errors normally, and local preview failures include their diagnostics.
    with tempfile.TemporaryFile(mode="w+") as log:
        try:
            with redirect_stdout(log), redirect_stderr(log):
                selected = choose(fzf, choices, original, preview)
        except KeyboardInterrupt:
            pass
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"theme pick: {exc}", file=sys.stderr)
            failed = True
        finally:
            # A second Ctrl-C must not strand a temporary local selection.
            # Remote delivery is synchronous and happens only after Enter.
            previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
            try:
                if failed:
                    log.seek(0)
                    print(log.read()[-1200:].strip(), file=sys.stderr)
                if selected is not None or touched:
                    if selected is None:
                        print(f"Restoring {original}.")
                    broadcast = relay if selected is not None else local_only
                    failed = bool(apply(choices[selected or original], broadcast)) or failed
            finally:
                signal.signal(signal.SIGINT, previous)
    return int(failed)
