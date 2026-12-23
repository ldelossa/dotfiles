"""Host-side delivery only. Never forward an editor socket or type into a pane."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


# Only the validated canonical ID is appended. The remote shell expands XDG.
HELPER = 'bash "${XDG_CONFIG_HOME:-$HOME/.config}/terminal-themes/write-nvim-theme.sh"'
REX_SCRIPT = Path(__file__).with_name("rex_apply_nvim.lua")


def run(argv, **kwargs):
    result = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                            timeout=kwargs.pop("timeout", 5), **kwargs)
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"exit status {result.returncode}")
    return result.stdout


def ssh_sockets(directory):
    # Login records are removed by the shell's always block. Ignore records
    # from dead shells and paths which aren't the user's live Unix sockets.
    for record in directory.glob("ssh-*.*"):
        match = re.fullmatch(r"ssh-([1-9][0-9]*)\.[A-Za-z0-9]+", record.name)
        if not match or record.is_symlink() or not record.is_file():
            continue
        try:
            os.kill(int(match[1]), 0)
            path = Path(record.read_text().rstrip("\n"))
            if not path.is_absolute() or "%" in str(path):
                continue
            info = path.lstat()
            if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid():
                yield str(path)
        except (OSError, ValueError, OverflowError):
            continue


def send_ssh(path, theme_id):
    # -S alone falls back to a new login if the master exits. Disable all
    # config and make the only possible fallback a local failing command.
    output = run(["ssh", "-F", "/dev/null", "-S", path, "-o", "ControlMaster=no",
                  "-o", "ProxyCommand=/usr/bin/false", "-o", "BatchMode=yes", "-T", "-n",
                  "theme-mux", f"{HELPER} {theme_id}"])
    return helper_summary(output)


def helper_summary(output):
    # Only display helper lines on success, not shell banners or terminal escapes.
    lines = [line[len("Neovim: "):] for line in output.splitlines() if line.startswith("Neovim: ")]
    return "".join(c for c in lines[-1] if c.isprintable()) if lines else "synced."


def rex_json(*args, timeout=5):
    env = {k: v for k, v in os.environ.items() if not k.startswith("REX_")}
    return json.loads(run(["rex", "--autostart=false", "--timeout=3s", *args, "--json"],
                          env=env, timeout=timeout))


def send_rex(host, label, theme_id):
    # Client IDs differ on each server. Require one attached Mac with our
    # label, not merely a running remote server or a session with a similar name.
    clients = rex_json("-S", host, "client", "ls")["clients"] or []
    matches = []
    for client in clients:
        info = client.get("info") or {}
        if (client.get("connection_state") == "connected" and info.get("kind") == "app"
                and info.get("platform") == "macos" and info.get("label") == label):
            matches.append(client)
    if len(matches) > 1:
        raise ValueError("ambiguous attached Mac label")
    if not matches or not matches[0].get("session_ids"):
        return False
    session = matches[0]["session_ids"][0]
    args = json.dumps({"command": ["sh", "-c", f"exec {HELPER} {theme_id}"]})
    # Allow time for the Lua script to collect output and close the block.
    result = rex_json("-S", host, "do", "-s", session, str(REX_SCRIPT), "--args", args, timeout=12)
    output = (result.get("output") or "").strip()
    if result["exit_code"] != 0:
        reason = result.get("error") or f"exit {result['exit_code']}"
        raise ValueError(f"remote editor helper failed ({reason}): {output or 'no output'}")
    return helper_summary(output)


def relay(theme_id, state_dir, rex_label, *, diagnose=False):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", theme_id):
        raise ValueError("Invalid theme ID")
    errors = (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError)
    ok = True
    argument = "--status" if diagnose else theme_id
    reached = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = {pool.submit(send_ssh, path, argument): f"SSH {path}"
                for path in set(ssh_sockets(state_dir / "connections"))}
        if rex_label:
            try:
                hosts = rex_json("hosts")["hosts"] or []
                for item in hosts:
                    host = item["host"]["label"]
                    if host and not item.get("held"):
                        jobs[pool.submit(send_rex, host, rex_label, argument)] = f"Rex {host}"
            except errors as exc:
                print(f"Neovim: Rex host discovery failed: {exc}", file=sys.stderr)
                ok = False
        for job, target in jobs.items():
            try:
                summary = job.result()
                if not summary:
                    if diagnose:
                        print(f"SKIP {target}: no matching attached client")
                    continue
                reached += 1
                if diagnose:
                    matches = summary == theme_id
                    ok = ok and matches
                    print(f"{'OK' if matches else 'WARN'} {target}: {summary}"
                          + ("" if matches else f" (expected {theme_id}; run theme sync)"))
                else:
                    print(f"Neovim: {target}: {summary}")
            except errors as exc:
                print(f"Neovim: {target}: {exc}", file=sys.stderr)
                ok = False
    if diagnose and not reached:
        print("Remote: no eligible editor accounts checked.")
    return ok
