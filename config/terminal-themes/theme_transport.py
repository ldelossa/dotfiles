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
CONFIG = '${XDG_CONFIG_HOME:-$HOME/.config}/terminal-themes'
HELPER = f'bash "{CONFIG}/write-nvim-theme.sh"'
# Linux receivers still only need their existing Bash editor writer. On a Mac,
# resolve and import the palette there, not from a path on the sending machine.
REX_HELPER = f'''editor=0; palette=0
{HELPER} "$1" || editor=$?
if [ "$(uname -s)" = Darwin ]; then
    python3 "{CONFIG}/theme.py" _apply-rex "$1" || palette=$?
fi
[ "$editor" -eq 0 ] && [ "$palette" -eq 0 ]'''
REX_SCRIPT = Path(__file__).with_name("rex_apply_nvim.lua")
HOST_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
ERRORS = (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError)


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


def helper_summary(output, prefix="Neovim: ", default="synced."):
    # Only display helper lines on success, not shell banners or terminal escapes.
    lines = [line[len(prefix):] for line in output.splitlines() if line.startswith(prefix)]
    return "".join(c for c in lines[-1] if c.isprintable()) if lines else default


def rex_json(*args, timeout=5, request_timeout="3s"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("REX_")}
    return json.loads(run(["rex", "--autostart=false", f"--timeout={request_timeout}", *args, "--json"],
                          env=env, timeout=timeout))


def rex_hosts():
    return list(dict.fromkeys(item["host"]["label"] for item in rex_json("hosts")["hosts"] or []
                              if item["host"]["label"] and not item.get("held")))


def rex_host_id(host=None):
    args = ("-S", host) if host else ()
    host_id = rex_json(*args, "whoami")["host_id"]
    if not isinstance(host_id, str) or not HOST_ID.fullmatch(host_id):
        raise ValueError("Rex did not return a stable server host ID")
    return host_id


def read_exclusions(state_dir):
    path = state_dir / "rex-exclusions.json"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Not a regular managed file: {path}")
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or any(not HOST_ID.fullmatch(key) or not isinstance(label, str)
                                         or not label.isprintable() for key, label in data.items()):
        raise ValueError(f"Invalid Rex exclusions: {path}")
    return data


def send_rex(host, host_id, label, theme_id, *, diagnose=False):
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
    command = (f"exec {HELPER} --status" if diagnose else REX_HELPER)
    args = json.dumps({"host_id": host_id, "command": ["sh", "-c", command, "theme-sync", theme_id]})
    # Allow time for the nested local Rex import, capture, and block cleanup.
    result = rex_json("-S", host, "do", "-s", session, str(REX_SCRIPT), "--args", args,
                      timeout=20, request_timeout="16s")
    output = (result.get("output") or "").strip()
    if result["exit_code"] != 0:
        reason = result.get("error") or f"exit {result['exit_code']}"
        detail = " | ".join("".join(c for c in line if c.isprintable()) for line in output.splitlines())
        raise ValueError(f"remote theme helper failed ({reason}): {detail or 'no output'}")
    return helper_summary(output), helper_summary(output, "Rex: ", None)


def rex_targets(pool, state_dir, *, diagnose):
    excluded = read_exclusions(state_dir)
    local = rex_host_id()
    hosts = rex_hosts()
    lookups = {host: pool.submit(rex_host_id, host) for host in hosts}
    seen = {local}
    for host, job in lookups.items():
        try:
            host_id = job.result()
        except ERRORS as exc:
            yield host, None, exc
            continue
        if host_id in seen:
            continue
        seen.add(host_id)
        if host_id in excluded:
            if diagnose:
                print(f"SKIP Rex {host} [{host_id}]: excluded")
            continue
        yield host, host_id, None


def relay(theme_id, state_dir, rex_label, *, diagnose=False):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", theme_id):
        raise ValueError("Invalid theme ID")
    ok = True
    argument = "--status" if diagnose else theme_id
    reached = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = {pool.submit(send_ssh, path, argument): (f"SSH {path}", False)
                for path in set(ssh_sockets(state_dir / "connections"))}
        if rex_label:
            try:
                for host, host_id, error in rex_targets(pool, state_dir, diagnose=diagnose):
                    if error is not None:
                        print(f"Rex {host}: could not identify host: {error}", file=sys.stderr)
                        ok = False
                        continue
                    target = f"Rex {host}" + (f" [{host_id}]" if diagnose else "")
                    job = pool.submit(send_rex, host, host_id, rex_label, theme_id, diagnose=diagnose)
                    jobs[job] = (target, True)
            except ERRORS as exc:
                print(f"Rex host discovery failed: {exc}", file=sys.stderr)
                ok = False
        for job, (target, is_rex) in jobs.items():
            try:
                result = job.result()
                if not result:
                    if diagnose:
                        print(f"SKIP {target}: no matching attached client")
                    continue
                reached += 1
                summary, palette = result if is_rex else (result, None)
                if diagnose:
                    matches = summary == theme_id
                    ok = ok and matches
                    print(f"{'OK' if matches else 'WARN'} {target}: {summary}"
                          + ("" if matches else f" (expected {theme_id}; run theme sync)"))
                else:
                    print(f"Neovim: {target}: {summary}")
                    if palette:
                        print(f"{target}: {palette}")
            except ERRORS as exc:
                print(f"{target}: {exc}", file=sys.stderr)
                ok = False
    if diagnose and not reached:
        print("Remote: no eligible editor accounts checked.")
    return ok
