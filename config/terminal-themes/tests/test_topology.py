"""Isolated, read-only Rex discovery contract tests; never invoke Rex itself."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "rex_theme_sessions.lua"
LUA = shutil.which("lua")
HOST_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
OTHER_HOST_ID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
TERMINAL = "com.superlogical.terminal"


def lua_literal(value):
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "{" + ",".join(lua_literal(item) for item in value) + "}"
    if isinstance(value, dict):
        return "{" + ",".join(f"[{lua_literal(key)}]={lua_literal(item)}"
                              for key, item in value.items()) + "}"
    raise TypeError(type(value))


def block(block_id, host=HOST_ID, creator=TERMINAL):
    return {"block_id": block_id, "creator_name": creator, "host_id": host}


def view(*blocks):
    return {"windows": [{"label": "main", "window_id": "window-id",
                         "layers": [{"blocks": list(blocks)}]}]}


def session(session_id, editors=None, unavailable=0, label=None):
    return {"session_id": session_id, "label": label or session_id,
            "editors": editors or [], "unavailable": unavailable}


def editor(block_id, pid, pane=1, window="main"):
    return {"block_id": block_id, "pid": pid, "pane": pane, "window": window}


@unittest.skipUnless(LUA, "Lua unavailable")
class RexThemeSessionsTests(unittest.TestCase):
    def run_discovery(self, sessions, views, processes, *, expected=None,
                      assertions="", host_id=HOST_ID, server_host_id=HOST_ID,
                      rejected=False):
        fixtures = {
            "server": {"host_id": server_host_id}, "listed": {"sessions": sessions},
            "views": views, "processes": processes,
        }
        source = r'''
local fixtures = FIXTURES
local calls = {}
local violations = {}
local function check(condition, message)
  if not condition then
    table.insert(violations, message)
    error(message)
  end
end
local function equal(actual, expected)
  check(type(actual) == type(expected), "different types: " .. type(actual) .. " / " .. type(expected))
  if type(actual) ~= "table" then
    check(actual == expected, tostring(actual) .. " ~= " .. tostring(expected))
    return
  end
  for key, value in pairs(expected) do equal(actual[key], value) end
  for key in pairs(actual) do check(expected[key] ~= nil, "unexpected key: " .. tostring(key)) end
end
local subscribed = false
local allowed = {
  ["server.status"] = true, ["session.attach_all"] = true, ["session.view"] = true,
  ["com.superlogical.terminal.process"] = true,
}
rex = { args = { host_id = EXPECTED_HOST } }
rex.call = function(method, args)
  check(allowed[method], "non-read-only call: " .. tostring(method))
  check(type(args) == "table", "missing arguments")
  table.insert(calls, { method = method, session_id = args.session_id, block_id = args.block_id })
  local response
  if method == "server.status" then
    check(next(args) == nil, "unexpected status arguments")
    response = fixtures.server
  elseif method == "session.attach_all" then
    equal(args, {event_scope = "session"})
    subscribed = true
    response = fixtures.listed
  elseif method == "session.view" then
    check(subscribed, "view requires subscription to all sessions")
    equal(args, { session_id = args.session_id })
    check(type(args.session_id) == "string", "missing session ID")
    response = fixtures.views[args.session_id]
  else
    check(subscribed, "process requires subscription to all sessions")
    equal(args, { session_id = args.session_id, block_id = args.block_id, args = {} })
    check(type(args.session_id) == "string" and type(args.block_id) == "string", "missing process IDs")
    response = (fixtures.processes[args.session_id] or {})[args.block_id]
  end
  check(response ~= nil, "unexpected request IDs for " .. method)
  if response.failure == "throw" then error("transient failure") end
  if response.failure == "nil" then return nil, "transient failure" end
  return response
end
local ok, result = pcall(assert(loadfile(SCRIPT_PATH)))
equal(violations, {})
ASSERTIONS
print("ok")
'''
        if rejected:
            checks = '''assert(not ok, "host mismatch must fail")
assert(tostring(result):find("host identity", 1, true), tostring(result))
equal(calls, {{method = "server.status"}})
'''
        else:
            checks = "assert(ok, tostring(result))\n"
            if expected is not None:
                checks += f"equal(result, {lua_literal(expected)})\n"
        replacements = {
            "FIXTURES": lua_literal(fixtures), "EXPECTED_HOST": lua_literal(host_id),
            "SCRIPT_PATH": lua_literal(str(SCRIPT)), "ASSERTIONS": checks + assertions,
        }
        for key, value in replacements.items():
            source = source.replace(key, value)
        completed = subprocess.run(["lua", "-"], input=source, text=True,
                                   capture_output=True, timeout=5)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "ok")

    def test_exact_executables_placed_host_blocks_and_session_branches(self):
        duplicate = block("b1")
        first_view = {
            # This detached block must never be queried.
            "blocks": [block("unplaced")],
            "windows": [
                {"label": "main", "window_id": "not-a-label", "layers": [
                    {"blocks": [block("foreign", host=OTHER_HOST_ID),
                                block("wrong-creator", creator="nvim"),
                                block("missing-host", host=None),
                                duplicate, duplicate, block("false-positives")]},
                    {"blocks": [block("path-editor")]},
                ]},
                {"label": "other", "layers": [{"blocks": [block("same-pid")]}]},
            ],
        }
        processes = {
            "s1": {
                "b1": {"foreground": {"pid": 101, "name": "nvim"},
                       "ancestors": [{"pid": 101, "path": "/opt/bin/nvim"},
                                     {"pid": 102, "name": "/usr/bin/nvim"}],
                       "child": {"pid": 103, "name": "other", "path": "/opt/nvim"}},
                "false-positives": {
                    "foreground": {"pid": 201, "name": "nvim-helper", "argv0": "nvim"},
                    "ancestors": [
                        {"pid": 202, "name": "vim"},
                        {"pid": 203, "name": "gnvim", "path": "/bin/not-nvim"},
                        {"pid": 204, "name": "nvim --headless", "path": "/nvim/bin/bash"},
                        {"pid": 205, "name": "bash", "argv0": "/usr/bin/nvim",
                         "args": ["nvim"], "label": "nvim"},
                        {"pid": 206, "name": "NVIM", "path": "/bin/nvim-old"},
                        {"pid": "207", "name": "nvim"},
                        {"name": "nvim"},
                    ],
                    "child": {"pid": 208, "argv0": "nvim"},
                },
                "path-editor": {"foreground": {"pid": 104, "path": "/usr/local/bin/nvim"},
                                "child": {"pid": 104, "name": "nvim"}},
                "same-pid": {"child": {"pid": 101, "name": "nvim"}},
            },
            "s3": {"new-block": {"ancestors": [{"pid": 101, "path": "nvim"}]}},
        }
        expected = {"sessions": [
            session("s1", [editor("b1", 101), editor("b1", 102), editor("b1", 103),
                           editor("path-editor", 104, pane=3),
                           editor("same-pid", 101, window="other")], label="nvim workspace"),
            session("s2", label="nvim empty"),
            session("s3", [editor("new-block", 101)]),
        ], "truncated": False}
        self.run_discovery(
            [{"session_id": "s1", "label": "nvim workspace"},
             {"session_id": "s2", "label": "nvim empty"},
             {"session_id": "s3", "label": "s3"}],
            {"s1": first_view, "s2": {}, "s3": view(duplicate, block("new-block"))},
            processes, expected=expected,
            assertions='''equal(#calls, 10)
local count = 0
for _, call in ipairs(calls) do
  if call.block_id == "b1" then count = count + 1; equal(call.session_id, "s1") end
end
equal(count, 1)
''')

    def test_transient_view_and_process_failures_continue_independently(self):
        self.run_discovery(
            [{"session_id": sid, "label": sid} for sid in ("view-throw", "view-nil", "partial", "live")],
            {"view-throw": {"failure": "throw"}, "view-nil": {"failure": "nil"},
             "partial": view(block("throw"), block("nil"), block("ok")),
             "live": view(block("still-live"))},
            {"partial": {"throw": {"failure": "throw"}, "nil": {"failure": "nil"},
                         "ok": {"foreground": {"pid": 7, "name": "nvim"}}},
             "live": {"still-live": {"foreground": {"pid": 8, "name": "nvim"}}}},
            expected={"sessions": [session("view-throw", unavailable=1),
                                   session("view-nil", unavailable=1),
                                   session("partial", [editor("ok", 7, pane=3)], unavailable=2),
                                   session("live", [editor("still-live", 8)])], "truncated": False},
            assertions="equal(#calls, 10)")

    def test_empty_or_null_arrays_and_no_editor_sessions(self):
        for sessions in ([], {}, None):
            with self.subTest(sessions=sessions):
                self.run_discovery(sessions, {}, {}, expected={"sessions": [], "truncated": False},
                                   assertions="equal(#calls, 2)")
        for windows in ([], {}, None):
            with self.subTest(windows=windows):
                self.run_discovery([{"session_id": "empty", "label": "empty"}],
                                   {"empty": {"windows": windows}}, {},
                                   expected={"sessions": [session("empty")], "truncated": False})
        self.run_discovery(
            [{"session_id": "empty", "label": "empty"}],
            {"empty": {"windows": [{"layers": None}, {"layers": [{"blocks": None}]},
                                   {"label": "main", "layers": [{"blocks": [block("shell")]}]}]}},
            {"empty": {"shell": {"foreground": None, "ancestors": None, "child": None}}},
            expected={"sessions": [session("empty")], "truncated": False})

    def test_host_mismatch_or_missing_identity_rejects_before_session_listing(self):
        for host_id, server_host_id in ((OTHER_HOST_ID, HOST_ID), (None, HOST_ID),
                                        (None, None), ("", "")):
            with self.subTest(host_id=host_id, server_host_id=server_host_id):
                self.run_discovery([], {}, {}, host_id=host_id, server_host_id=server_host_id,
                                   rejected=True)

    def test_session_limit_and_exact_boundary(self):
        for count in (16, 17, 40):
            with self.subTest(count=count):
                sessions = [{"session_id": f"s{i}", "label": f"session {i}"} for i in range(count)]
                self.run_discovery(
                    sessions, {f"s{i}": {} for i in range(16)}, {},
                    expected={"sessions": [session(f"s{i}", label=f"session {i}") for i in range(16)],
                              "truncated": count > 16},
                    assertions="equal(#calls, 18)")

    def test_block_limit_is_global_deduplicated_and_exact_boundary_is_not_truncated(self):
        for count in (64, 65, 100):
            with self.subTest(count=count):
                views = {"s1": view(*(block(f"b{i}") for i in range(32))),
                         "s2": view(*(block(f"b{i}") for i in range(32, 64))),
                         "s3": view(block("b0"), block("foreign", host=OTHER_HOST_ID),
                                    block("not-terminal", creator="other"),
                                    *(block(f"b{i}") for i in range(64, count))),
                         "s4": {"failure": "throw"}}
                processes = {
                    sid: {f"b{i}": {"foreground": {"pid": 1000 + i, "name": "nvim"}}
                          for i in indices}
                    for sid, indices in (("s1", range(32)), ("s2", range(32, 64)))
                }
                self.run_discovery(
                    [{"session_id": f"s{i}", "label": f"s{i}"} for i in range(1, 5)],
                    views, processes,
                    expected={"sessions": [
                        session("s1", [editor(f"b{i}", 1000 + i, pane=i + 1) for i in range(32)]),
                        session("s2", [editor(f"b{i}", 1000 + i, pane=i - 31) for i in range(32, 64)]),
                        session("s3"), session("s4", unavailable=1),
                    ], "truncated": count > 64},
                    assertions="equal(#calls, 70)")

    def test_failed_process_requests_also_consume_global_block_budget(self):
        self.run_discovery(
            [{"session_id": "failed", "label": "failed"}],
            {"failed": view(*(block(f"b{i}") for i in range(65)))},
            {"failed": {f"b{i}": {"failure": "throw"} for i in range(64)}},
            expected={"sessions": [session("failed", unavailable=64)], "truncated": True},
            assertions="equal(#calls, 67)")


if __name__ == "__main__":
    unittest.main()
