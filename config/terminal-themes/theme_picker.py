"""Live fzf selection. All workers and the focus pipe live only for one pick."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import tempfile


def choose(fzf, choices, original, preview):
    # The focus action only writes an ID. fzf stays responsive while an adapter
    # is busy, and the reader can collapse a burst of key presses to its last ID.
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
                   "--header", f"Live on all hosts   Enter: keep   Esc / Ctrl-C: restore {original}",
                   "--bind", r'''focus:execute-silent(printf '%s\n' {1} > "$THEME_FOCUS")''']
        fd = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
        try:
            with subprocess.Popen(command, stdin=rows, stdout=subprocess.PIPE, env=env) as proc:
                try:
                    while True:
                        ready, _, _ = select.select([fd, proc.stdout], [], [])
                        if proc.stdout in ready:
                            result = proc.stdout.read().decode().split()
                            status = proc.wait()
                            if status in (1, 130, -signal.SIGINT):
                                return None
                            if status or not result or result[0] not in choices:
                                raise ValueError(f"fzf failed (exit {status})")
                            return result[0]
                        ids = os.read(fd, 65536).decode().splitlines()
                        if ids and ids[-1] in choices:
                            preview(ids[-1])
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
    pending = None
    touched = False
    failed = False
    pool = ThreadPoolExecutor(max_workers=1)

    def enqueue(entry, app):
        nonlocal pending
        if pending:
            pending.cancel()  # Never interrupt a delivery that already started.
        pending = pool.submit(relay, entry, app)
        return True

    def preview(name):
        nonlocal current, touched
        if name == current:
            return
        touched = True
        if apply(choices[name], enqueue):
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
            # A second Ctrl-C must not strand a temporary selection. Drain any
            # in-flight remote write before sending the definitive ID last.
            previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
            try:
                if pending:
                    pending.cancel()
                with redirect_stdout(log), redirect_stderr(log):
                    pool.shutdown(wait=True)
                if failed:
                    log.seek(0)
                    print(log.read()[-1200:].strip(), file=sys.stderr)
                if selected is not None or touched:
                    if selected is None:
                        print(f"Restoring {original}.")
                    failed = bool(apply(choices[selected or original], relay)) or failed
            finally:
                signal.signal(signal.SIGINT, previous)
    return int(failed)
