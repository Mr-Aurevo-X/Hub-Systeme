# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""SystemClean splits its deletes: the user's own files without admin rights, the rest as admin.

- unelevated.start_as_user starts the worker with the desktop's own token (checked: same
  user, same session, not elevated, medium integrity); without it, nothing is deleted in the
  user's folders and the page gets a message.
- host_api sends the user's categories, Startup entries and leftovers to the worker
  (api/Invoke-WinCleanUserApi.ps1) and only the admin ones to the admin PowerShell.
- The admin PowerShell cleans only folders that just administrators can change
  (Test-WinCleanAdminOnlyFolder), and never enters another one.

The real worker is only run on actions that read, or on paths created for the test: it works on
the folders Windows gives it (Recent, Recycle Bin, Startup), whatever the environment says.
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
MODULES = ROOT / "backend" / "tools" / "winclean_runtime" / "modules"

import unelevated  # noqa: E402
from tools.diskmap import bigfiles, duplicates  # noqa: E402
from tools.wincleaner import host_api, user_worker  # noqa: E402

# Worker actions these tests may run for real: they read, or touch only paths given to them.
SAFE_REAL_ACTIONS = {"ping", "scan", "clean", "purge", "recycle", "startupToggle", "listTraces"}


TOO_BIG = "Trop gros pour la corbeille : rien n'a été supprimé"
NO_BIN = "Pas de corbeille pour ce disque : rien n'a été supprimé"


def ps_quote(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def run_ps(body: str) -> object:
    lines = [
        "$ErrorActionPreference = 'Stop'",
        *(f". ([scriptblock]::Create([IO.File]::ReadAllText({ps_quote(MODULES / m)}, [Text.Encoding]::UTF8)))"
          for m in ("Core.ps1", "Cleanup.Categories.ps1", "Cleanup.Scanner.ps1", "Cleanup.Cleaner.ps1", "Purge.ps1")),
        "function Get-WinCleanUserExclusions { @() }",
        body,
    ]
    out = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "\n".join(lines)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False,
    )
    if out.returncode != 0:
        raise AssertionError(out.stderr)
    text = out.stdout.strip().splitlines()
    return json.loads(text[-1]) if text else None


def junction(link: Path, target: Path) -> bool:
    return subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True).returncode == 0


def make_huge_sparse(path: Path, size: int = 2 << 40) -> None:
    """A file of `size` logical bytes that takes no room on disk: too big for any Recycle Bin."""
    import msvcrt
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                    ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    k32.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong, ctypes.c_void_p, wintypes.DWORD]
    k32.SetEndOfFile.argtypes = [wintypes.HANDLE]
    with open(path, "wb") as f:
        handle = msvcrt.get_osfhandle(f.fileno())
        done = wintypes.DWORD()
        sparse = 0x000900C4  # FSCTL_SET_SPARSE
        if not (k32.DeviceIoControl(handle, sparse, None, 0, None, 0, ctypes.byref(done), None)
                and k32.SetFilePointerEx(handle, size, None, 0) and k32.SetEndOfFile(handle)):
            raise ctypes.WinError(ctypes.get_last_error())


def bin_entries(original: Path) -> list[tuple[Path, Path]]:
    """The ($I, $R) pairs of the Recycle Bin that came from `original`, a path the test made."""
    found = []
    for info in Path(original.anchor, "$Recycle.Bin").glob("*/$I*"):
        try:
            raw = info.read_bytes()
        except OSError:
            continue
        # $I, version 2: 8 bytes version, size, date, then the length and the UTF-16 path.
        if raw[:8] == b"\x02\0\0\0\0\0\0\0" and raw[28:].decode("utf-16-le", "replace").rstrip("\0").lower() == str(original).lower():
            found.append((info, info.with_name("$R" + info.name[2:])))
    return found


def drop_from_bin(original: Path) -> None:
    for info, data in bin_entries(original):
        if data.is_dir():
            shutil.rmtree(data, True)
        else:
            data.unlink(missing_ok=True)
        info.unlink(missing_ok=True)


class _TempBase(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(self._cleanup)

    def _cleanup(self) -> None:
        for p in self.base.rglob("*"):
            try:
                if p.is_junction():
                    os.rmdir(p)
            except OSError:
                pass
        shutil.rmtree(self.base, True)


class ShellTokenTests(unittest.TestCase):
    OWN = {"sid": "S-1-5-21-1-2-3-1001", "session": 1, "elevated": True, "integrity": 0x3000}

    def shell(self, **kw) -> dict:
        facts = {"sid": "S-1-5-21-1-2-3-1001", "session": 1, "elevated": False, "integrity": 0x2000}
        facts.update(kw)
        return facts

    def test_checks(self) -> None:
        check = unelevated.check_shell_token
        self.assertIsNone(check(self.shell(), self.OWN))
        self.assertIsNone(check(self.shell(integrity=0x2100), self.OWN))  # medium plus
        self.assertEqual(check(self.shell(sid="S-1-5-21-9-9-9-500"), self.OWN), "other-user")
        self.assertEqual(check(self.shell(sid=""), self.OWN), "other-user")
        self.assertEqual(check(self.shell(session=2), self.OWN), "other-session")
        self.assertEqual(check(self.shell(elevated=True), self.OWN), "elevated")  # UAC off
        self.assertEqual(check(self.shell(integrity=0x3000), self.OWN), "integrity")
        self.assertEqual(check(self.shell(integrity=0x1000), self.OWN), "integrity")

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_refused_shell_token_starts_nothing(self) -> None:
        with (
            mock.patch.object(unelevated, "is_elevated", return_value=True),
            mock.patch.object(unelevated, "check_shell_token", return_value="elevated"),
            mock.patch.object(unelevated, "_start_with_token") as start,
        ):
            with self.assertRaises(unelevated.UnelevatedUnavailable) as ctx:
                unelevated.start_as_user([sys.executable, "-c", "pass"])
            self.assertEqual(str(ctx.exception), "elevated")
            start.assert_not_called()
            got = user_worker.call("ping")
        self.assertFalse(got["ok"])
        self.assertTrue(got["unavailable"])
        self.assertEqual(got["errorKey"], user_worker.UNAVAILABLE_KEY)

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_real_shell_token(self) -> None:
        if unelevated.is_elevated():
            self.skipTest("run without admin rights")
        try:
            tok = unelevated.shell_user_token()
        except unelevated.UnelevatedUnavailable as exc:
            self.skipTest(f"no desktop shell: {exc}")
        try:
            facts = unelevated.token_facts(tok)
        finally:
            import ctypes

            ctypes.windll.kernel32.CloseHandle(tok)
        self.assertFalse(facts["elevated"])
        self.assertTrue(0x2000 <= facts["integrity"] < 0x3000)
        # Without admin rights there is no SeImpersonatePrivilege: the start must fail cleanly.
        with mock.patch.object(unelevated, "is_elevated", return_value=True):
            with self.assertRaises(unelevated.UnelevatedUnavailable) as ctx:
                unelevated.start_as_user([sys.executable, "-c", "pass"])
        self.assertTrue(str(ctx.exception).startswith("start:"), str(ctx.exception))


class PipeTests(unittest.TestCase):
    def test_round_trip_and_limits(self) -> None:
        code = "import sys; d=sys.stdin.buffer.read(); sys.stdout.buffer.write(d[::-1]); sys.stderr.write('e'); sys.exit(3)"
        got = unelevated.run_as_user([sys.executable, "-c", code], b"abc\xe9", timeout=60)
        self.assertEqual(got, (3, b"\xe9cba", b"e"))
        big = "import sys; sys.stdout.write('x' * 100000)"
        code_, out, _ = unelevated.run_as_user([sys.executable, "-c", big], timeout=60, max_output=1000)
        self.assertEqual((code_, len(out)), (0, 1000))

    def test_timeout_kills(self) -> None:
        seen = []
        with self.assertRaises(subprocess.TimeoutExpired):
            unelevated.run_as_user([sys.executable, "-c", "import time; time.sleep(60)"], timeout=1, on_start=seen.append)
        self.assertIsNotNone(seen[0].poll())

    def test_answer_shape(self) -> None:
        self.assertTrue(user_worker.parse_answer(b'\xef\xbb\xbf{"ok": true, "log": ["a"]}', b"", 0)["ok"])
        self.assertFalse(user_worker.parse_answer(b"", b"boom", 1)["ok"])
        self.assertFalse(user_worker.parse_answer(b"[1]", b"", 0)["ok"])
        self.assertFalse(user_worker.parse_answer(b'{"ok": "yes"}', b"", 0)["ok"])
        self.assertEqual(user_worker.parse_answer(b'{"ok": true, "log": "x"}', b"", 0)["log"], [])
        self.assertEqual(user_worker.count("-5"), 0)
        self.assertEqual(user_worker.count("12"), 12)
        self.assertEqual(user_worker.count(None), 0)


@unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
class RealWorkerTests(_TempBase):
    """The real worker script, started as a plain child: this test runs without admin rights."""

    def setUp(self) -> None:
        super().setUp()
        if unelevated.is_elevated():
            self.skipTest("run without admin rights")
        self.temp = self.base / "Temp"
        self.local = self.base / "Local"
        self.temp.mkdir()
        self.local.mkdir()
        env = {"TEMP": str(self.temp), "TMP": str(self.temp), "LOCALAPPDATA": str(self.local)}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, action: str, payload: dict | None = None) -> dict:
        self.assertIn(action, SAFE_REAL_ACTIONS)
        got = user_worker.call(action, payload, timeout=180)
        self.assertNotIn("unavailable", got, got)
        return got

    def test_ping_runs_without_admin_rights(self) -> None:
        got = self.call("ping")
        self.assertTrue(got["ok"], got)
        self.assertFalse(got["data"]["admin"])

    def test_traces_are_listed_without_admin_rights(self) -> None:
        got = self.call("listTraces", {"ids": ["ClipboardHistory", "Prefetch", "Nope"]})
        self.assertTrue(got["ok"], got.get("error"))
        self.assertEqual([c["id"] for c in got["data"]["categories"]], ["ClipboardHistory"])
        got = self.call("listTraces", {"ids": ["Prefetch"]})
        self.assertEqual(got["data"]["categories"], [])

    def test_admin_categories_are_refused(self) -> None:
        got = self.call("scan", {"ids": ["UserTemp", "Prefetch", "WindowsUpdate", "Nope"]})
        self.assertTrue(got["ok"], got)
        self.assertEqual([c["Id"] for c in got["data"]["categories"]], ["UserTemp"])
        self.assertEqual(sorted(got["data"]["refused"]), ["Nope", "Prefetch", "WindowsUpdate"])
        got = self.call("clean", {"ids": ["Prefetch", "SystemCrashDumps"]})
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["data"]["cleaned"], [])
        self.assertEqual(got["data"]["FreedBytes"], 0)

    def test_purge_deletes_given_paths_with_the_users_rights(self) -> None:
        left = self.base / "LeftoverApp"
        (left / "sub").mkdir(parents=True)
        (left / "sub" / "a.bin").write_bytes(b"x" * 10)
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_bytes(b"keep")
        if not junction(left / "link", outside):
            self.skipTest("junction not available")
        hits = [
            {"Verdict": "Safe", "Kind": "Folder", "Name": "LeftoverApp", "Path": str(left), "Bytes": 10},
            {"Verdict": "Safe", "Kind": "Process", "Name": "explorer", "Path": "", "Bytes": 0},
        ]
        got = self.call("purge", {"hits": hits})
        self.assertTrue(got["ok"], got)
        self.assertFalse(left.exists())
        self.assertEqual((outside / "keep.txt").read_bytes(), b"keep")
        self.assertEqual(got["data"]["Removed"], 1)

    def test_recycle_reports_each_path(self) -> None:
        missing = self.base / "missing.txt"
        got = self.call("recycle", {"paths": [str(missing), "relative.txt"]})
        self.assertTrue(got["ok"], got)
        self.assertEqual([r["ok"] for r in got["data"]["results"]], [False, False])

    def test_recycle_never_deletes_what_the_bin_cannot_take(self) -> None:
        huge = self.base / "huge.bin"
        make_huge_sparse(huge)
        folder = self.base / "holder"
        folder.mkdir()
        (folder / "note.txt").write_bytes(b"note")
        make_huge_sparse(folder / "huge.bin")
        small = self.base / "small.txt"
        small.write_bytes(b"small")
        self.addCleanup(drop_from_bin, small)
        # The refused ones first: they must not stop the ones after them.
        got = self.call("recycle", {"paths": [str(huge), str(folder), str(small)]})
        self.assertTrue(got["ok"], got)
        self.assertTrue(huge.exists(), "the huge file was permanently deleted")
        self.assertTrue((folder / "huge.bin").exists(), "the huge file of the folder was permanently deleted")
        self.assertTrue((folder / "note.txt").exists())
        rows = got["data"]["results"]
        self.assertEqual([r["ok"] for r in rows], [False, False, True], rows)
        self.assertEqual([r["error"] for r in rows[:2]], [TOO_BIG] * 2)
        self.assertFalse(small.exists())
        self.assertEqual(len(bin_entries(small)), 1, "the small file is not in the Recycle Bin")

    def test_recycle_bin_turned_off_or_too_small(self) -> None:
        """The user's bin settings are only read: here they are replaced, never written."""
        f = self.base / "two_megabytes.bin"
        f.write_bytes(b"x" * (2 << 20))
        recycle = ". ([scriptblock]::Create([IO.File]::ReadAllText(" + ps_quote(MODULES / "Recycle.ps1") + ", [Text.Encoding]::UTF8)))"
        for settings, why in (("@{ Off = $true; MaxMB = 100000 }", NO_BIN), ("@{ Off = $false; MaxMB = 1 }", TOO_BIG)):
            got = run_ps("\n".join([
                "[Console]::OutputEncoding = [Text.Encoding]::UTF8",
                recycle,
                "function Get-WinCleanBinSettings { param($Volume) " + settings + " }",
                "ConvertTo-Json (Move-WinCleanToRecycleBin -Path " + ps_quote(f) + ")",
            ]))
            self.assertEqual(got, why, settings)
            self.assertTrue(f.exists(), settings)

    def test_startup_toggle_takes_a_bare_name(self) -> None:
        for bad in ("..\\x.lnk", "C:\\x.lnk", "a/b.lnk", "..", ""):
            got = self.call("startupToggle", {"name": bad, "enable": False})
            self.assertEqual(got["error"], "Nom invalide", bad)
        got = self.call("startupToggle", {"name": "no-such-entry-7f3a.lnk", "enable": False})
        self.assertFalse(got["ok"])


class RoutingTests(unittest.TestCase):
    """host_api: the user's own work never reaches the admin PowerShell."""

    def setUp(self) -> None:
        self.api = host_api.WinCleanerHostApi()
        self.ps: list[tuple[str, dict]] = []
        self.user: list[tuple[str, dict]] = []
        self.user_answer: dict = {"ok": True, "data": {}}
        self.ps_answer: dict = {"ok": True, "data": {}}

        def fake_ps(action, payload):
            self.ps.append((action, payload))
            return self.ps_answer

        def fake_user(action, payload=None, **kw):
            self.user.append((action, payload))
            on_start = kw.get("on_start")
            if on_start:
                on_start(mock.Mock())
            return self.user_answer

        for p in (
            mock.patch.object(self.api, "_run_ps", side_effect=fake_ps),
            mock.patch.object(host_api.user_worker, "call", side_effect=fake_user),
        ):
            p.start()
            self.addCleanup(p.stop)

    def test_traces_are_listed_by_who_deletes_them(self) -> None:
        self.user_answer = {"ok": True, "data": {"categories": [{"id": "Recent", "count": 2, "bytes": 10},
                                                               {"id": "ClipboardHistory", "count": 1, "bytes": 5}]}}
        self.ps_answer = {"ok": True, "data": {"categories": [{"id": "Prefetch", "count": 4, "bytes": 100}]}}
        data = self.api._dispatch("listTraces", {})["data"]
        self.assertNotIn("Prefetch", self.user[0][1]["ids"])
        self.assertEqual(self.ps, [("listTraces", {"ids": ["Prefetch"]})])
        self.assertEqual([c["id"] for c in data["categories"]], ["Recent", "Prefetch", "ClipboardHistory"])
        self.assertEqual((data["totalCount"], data["totalBytes"]), (7, 115))
        # Without the worker, no half list.
        self.ps.clear()
        self.user_answer = user_worker.unavailable("no-shell")
        got = self.api._dispatch("listTraces", {"ids": ["Recent"]})
        self.assertEqual((got["ok"], got["errorKey"], self.ps), (False, user_worker.UNAVAILABLE_KEY, []))

    def test_trace_ids_match_the_powershell(self) -> None:
        got = run_ps(
            ". ([scriptblock]::Create([IO.File]::ReadAllText(" + ps_quote(MODULES / "Traces.ps1") + ", [Text.Encoding]::UTF8)))\n"
            "ConvertTo-Json -Compress @(Get-WinCleanTraceCategoryIds)"
        )
        self.assertEqual(tuple(got), host_api.TRACE_CATEGORY_IDS)

    def test_scope_lists_match_the_powershell(self) -> None:
        got = run_ps(
            "$c = Get-WinCleanCategories\n"
            "@{ admin = @(Get-WinCleanAdminCategoryIds);"
            " scoped = @($c.Values | Where-Object { $_.Scope -eq 'Admin' } | ForEach-Object { $_.Id });"
            " noscope = @($c.Values | Where-Object { $_.Scope -notin @('Admin','User') } | ForEach-Object { $_.Id }) }"
            " | ConvertTo-Json -Compress"
        )
        self.assertEqual(set(got["admin"]), set(host_api.ADMIN_CATEGORY_IDS))
        self.assertEqual(set(got["scoped"]), set(host_api.ADMIN_CATEGORY_IDS))
        self.assertEqual(got["noscope"], [])

    def test_clean_splits_and_strips_page_counts(self) -> None:
        self.user_answer = {"ok": True, "data": {"FreedBytes": 2048}}
        self.ps_answer = {"ok": True, "data": {"FreedBytes": 1024}}
        got = self.api._dispatch("runClean", {"ids": ["UserTemp", "Prefetch", "SystemTemp", "UserTemp"], "userFreedBytes": 10 ** 12})
        self.assertTrue(got["ok"], got)
        self.assertEqual(self.user, [("clean", {"ids": ["UserTemp", "SystemTemp"], "tracesOnly": False})])
        self.assertEqual(self.ps, [("runClean", {"ids": ["Prefetch"], "tracesOnly": False, "userFreedBytes": 2048})])
        self.assertEqual(got["data"]["FreedBytes"], 3072)
        self.assertIn("Rows", got["data"]["diskDelta"])
        self.assertIsNone(self.api._current_proc)

    def test_worker_missing_cleans_nothing_as_admin(self) -> None:
        self.user_answer = user_worker.unavailable("no-shell")
        got = self.api._dispatch("runClean", {"ids": ["UserTemp", "RecycleBin"]})
        self.assertFalse(got["ok"])
        self.assertEqual(got["errorKey"], user_worker.UNAVAILABLE_KEY)
        self.assertEqual(self.ps, [])
        got = self.api._dispatch("runClean", {"ids": ["UserTemp", "WindowsLogs"]})
        self.assertTrue(got["ok"])
        self.assertEqual(got["data"]["userNotice"]["errorKey"], user_worker.UNAVAILABLE_KEY)
        self.assertEqual([p["ids"] for _a, p in self.ps], [["WindowsLogs"]])
        got = self.api._dispatch("scanClean", {"ids": ["UserTemp"]})
        self.assertFalse(got["ok"])

    def test_scan_merges(self) -> None:
        self.user_answer = {"ok": True, "data": {"categories": [
            {"Id": "UserTemp", "Label": "T", "Bytes": 5, "Count": 1, "SizeText": "5 B"},
            {"Id": "Prefetch", "Label": "smuggled", "Bytes": 99, "Count": 1, "SizeText": "99 B"},
        ]}}
        self.ps_answer = {"ok": True, "data": {"categories": [{"Id": "Prefetch", "Bytes": 7}]}}
        got = self.api._dispatch("scanClean", {"ids": ["UserTemp", "Prefetch"], "userBytes": 10 ** 9})
        self.assertEqual([c["Id"] for c in got["data"]["categories"]], ["UserTemp", "Prefetch"])
        self.assertEqual(got["data"]["totalBytes"], 12)
        self.assertEqual(self.ps, [("scanClean", {"ids": ["Prefetch"], "userBytes": 5})])

    def test_startup_split_by_source(self) -> None:
        self.user_answer = {"ok": True, "data": {"Disabled": 1, "Failed": 0}}
        self.ps_answer = {"ok": True, "data": {"Disabled": 2, "Failed": 1}}
        items = [
            {"name": "a", "source": "Registry User", "kind": "Registry"},
            {"name": "b", "source": "UserStartup", "kind": "Folder"},
            {"name": "c", "source": "Registry Machine", "kind": "Registry"},
            {"name": "d", "source": "CommonStartup", "kind": "Folder"},
            {"name": "e", "source": "Other", "kind": "Folder"},
        ]
        got = self.api._dispatch("disableStartup", {"items": items})
        self.assertEqual([i["name"] for i in self.user[0][1]["items"]], ["a", "b"])
        self.assertEqual([i["name"] for i in self.ps[0][1]["items"]], ["c", "d"])
        self.assertEqual((got["data"]["Disabled"], got["data"]["Failed"]), (3, 1))

    def test_purge_user_hits_go_to_the_worker(self) -> None:
        hit = {"Verdict": "Safe", "Kind": "Folder", "Name": "x", "Path": r"C:\Users\u\AppData\Local\x", "Bytes": 1, "Extra": "drop"}
        self.ps_answer = {"ok": True, "data": {"Removed": 1, "Skipped": 0, "Failed": 0, "userHits": [hit]}}
        self.user_answer = {"ok": True, "data": {"Removed": 1, "Skipped": 0, "Failed": 0}}
        got = self.api._dispatch("purgeLeftovers", {"keyword": "x", "picks": [0, 1]})
        self.assertEqual(self.user, [("purge", {"hits": [{k: v for k, v in hit.items() if k != "Extra"}]})])
        self.assertEqual(got["data"]["Removed"], 2)
        self.assertNotIn("userHits", got["data"])

    def test_cancel_stops_the_worker(self) -> None:
        proc = mock.Mock()
        proc.poll.return_value = None

        def slow(action, payload=None, **kw):
            kw["on_start"](proc)
            self.api.cancel_action()
            return {"ok": False, "error": "killed"}

        with mock.patch.object(host_api.user_worker, "call", side_effect=slow):
            self.api._dispatch("runClean", {"ids": ["UserTemp"]})
        proc.kill.assert_called_once()

    def _close_window(self) -> None:
        """Fake window: the handlers given to events.closed run when the test closes it."""
        handlers: list = []

        class Events:
            def __getattr__(self, name):
                return self

            def __iadd__(self, handler):
                handlers.append(handler)
                return self

        window = mock.Mock(events=Events())
        self.api._set_window(window)
        for h in handlers:
            h()

    def test_closing_the_window_stops_the_running_process(self) -> None:
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(proc.kill)
        self.api._register_proc(proc)
        self._close_window()
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(self.api._current_proc)

    def test_process_started_after_the_window_closed_is_stopped(self) -> None:
        self._close_window()
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(proc.kill)
        self.api._register_proc(proc)
        self.assertIsNotNone(proc.poll())

    def test_diskmap_goes_to_the_worker(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "dup.bin"
            f.write_bytes(b"x")
            self.user_answer = {"ok": True, "data": {"results": [{"path": str(f), "ok": True}]}}
            got = duplicates.trash_paths([str(f), str(Path(d) / "none.bin")])
            self.assertEqual(got["trashed"], [str(f)])
            self.assertEqual(len(got["errors"]), 1)
            self.assertEqual(self.user, [("recycle", {"paths": [str(f)]})])
            self.assertTrue(f.exists())  # moved by the worker only
            self.user_answer = user_worker.unavailable("no-shell")
            ok, err = bigfiles.recycle_path(f)
            self.assertFalse(ok)
            self.assertEqual(err, user_worker.UNAVAILABLE_ERROR)


@unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
class AdminOnlyFolderTests(_TempBase):
    # O: owner, D: DACL. BA Administrators, SY SYSTEM, BU Users, AU Authenticated Users,
    # CO Creator Owner, a user SID for the account.
    USER = "S-1-5-21-1-2-3-1001"

    def check(self, sddl: str, strict: bool) -> bool:
        return run_ps(
            "$s = New-Object System.Security.AccessControl.DirectorySecurity\n"
            f"$s.SetSecurityDescriptorSddlForm({ps_quote(sddl)})\n"
            f"[bool](Test-WinCleanAdminOnlySecurity -Security $s -Strict:${str(strict).lower()}) | ConvertTo-Json"
        )

    def test_security_rules(self) -> None:
        base = "O:BAG:SYD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
        cases = [
            (base + "(A;OICI;0x1200a9;;;BU)", True, True),                  # users read / run
            (base + "(A;OICIIO;GA;;;CO)", True, True),                      # creator owner
            ("O:" + self.USER + "G:SYD:PAI(A;OICI;FA;;;BA)", False, False),  # owned by a user
            (base + "(A;;0x6;;;BU)", True, False),                          # users add files / folders
            (base + "(A;CIIO;0x6;;;BU)", True, False),                      # handed down only
            (base + "(A;;0x10000;;;BU)", False, False),                     # users delete
            (base + "(A;;0x40;;;" + self.USER + ")", False, False),              # delete child
            (base + "(A;;0x40000;;;AU)", False, False),                     # change permissions
            (base + "(A;;0x80000;;;AU)", False, False),                     # take ownership
            (base + "(A;;GA;;;BU)", False, False),
            (base + "(A;;GW;;;BU)", False, False),
            (base + "(A;OICIIO;FA;;;BU)", True, False),                     # inherit only, full
            (base + "(D;;FA;;;BU)", True, True),                            # deny is fine
            (base + "(A;;FA;;;S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464)", True, True),
            (base + "(A;;0x100;;;BU)", True, False),                        # write attributes
        ]
        for sddl, normal, strict in cases:
            with self.subTest(sddl=sddl):
                self.assertEqual(self.check(sddl, False), normal)
                self.assertEqual(self.check(sddl, True), strict)

    def test_every_folder_above_is_checked(self) -> None:
        child = self.base / "parent" / "child"
        child.mkdir(parents=True)
        admin = "O:BAG:SYD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)"
        user_delete = "O:BAG:SYD:PAI(A;OICI;FA;;;BA)(A;;0x40;;;BU)"  # users may delete what it holds
        got = run_ps(
            "function Get-WinCleanFolderSecurity { param([string]$Path)\n"
            "  $s = New-Object System.Security.AccessControl.DirectorySecurity\n"
            f"  $sd = if ($Path -eq {ps_quote(child.parent)}) {{ {ps_quote(user_delete)} }} else {{ {ps_quote(admin)} }}\n"
            "  $s.SetSecurityDescriptorSddlForm($sd); $s }\n"
            "@{"
            f" chain = [bool](Test-WinCleanAdminOnlyFolder -Path {ps_quote(child)} -Strict);"
            f" self = [bool](Test-WinCleanAdminOnlyFolder -Path {ps_quote(child)} -Strict -SelfOnly)"
            " } | ConvertTo-Json -Compress"
        )
        self.assertEqual(got, {"chain": False, "self": True})

    def test_real_folders(self) -> None:
        win = os.environ.get("SystemRoot", r"C:\Windows")
        made = self.base / "mine"
        made.mkdir()
        got = run_ps(
            "@{"
            f" logs = [bool](Test-WinCleanAdminOnlyFolder -Path {ps_quote(win + chr(92) + 'Logs')} -Strict);"
            f" temp = [bool](Test-WinCleanAdminOnlyFolder -Path {ps_quote(win + chr(92) + 'Temp')});"
            f" mine = [bool](Test-WinCleanAdminOnlyFolder -Path {ps_quote(made)});"
            f" below = [bool](Test-WinCleanAdminOnlyFolder -Path {ps_quote(made / 'x')})"
            " } | ConvertTo-Json -Compress"
        )
        # Windows\Temp takes new files and folders from every account: not admin-only.
        self.assertEqual(got, {"logs": True, "temp": False, "mine": False, "below": False})

    def test_admin_mode_refuses_user_folders(self) -> None:
        home = self.base / "profile"
        temp = home / "Temp"
        (temp / "d").mkdir(parents=True)
        (temp / "d" / "f.tmp").write_bytes(b"x")
        (temp / "g.tmp").write_bytes(b"x")
        win = os.path.dirname(os.environ.get("SystemRoot", r"C:\Windows") + "\\x")
        got = run_ps(
            f"$script:WinCleanTrustedBases = @({ps_quote(win)}, {ps_quote(home)})\n"
            "$Global:WinCleanAdminOnlyMode = $true\n"
            f"$root = [bool](Test-WinCleanCleanRoot -Path {ps_quote(temp)})\n"
            f"$cleared = Clear-WinCleanDirectoryContents -Path {ps_quote(temp)}\n"
            "$tree = $null\n"
            f"try {{ Remove-WinCleanTree -Path {ps_quote(temp / 'd')}; $tree = 'deleted' }} catch {{ $tree = 'refused' }}\n"
            "$cats = @{ T = @{ Id = 'T'; Label = 'T'; Scope = 'User'; Paths = @(" + ps_quote(temp) + ") } }\n"
            "$r = Invoke-WinCleanCleanup -CategoryIds @('T') -Categories $cats\n"
            "@{ root = $root; tree = $tree; freed = [long]$r.FreedBytes } | ConvertTo-Json -Compress"
        )
        self.assertEqual(got, {"root": False, "tree": "refused", "freed": 0})
        self.assertTrue((temp / "d" / "f.tmp").exists())
        self.assertTrue((temp / "g.tmp").exists())

    def test_admin_scope_only_in_admin_mode(self) -> None:
        home = self.base / "profile"
        (home / "Temp").mkdir(parents=True)
        (home / "Temp" / "g.tmp").write_bytes(b"x")
        win = os.path.dirname(os.environ.get("SystemRoot", r"C:\Windows") + "\\x")
        cats = "$cats = @{ T = @{ Id = 'T'; Label = 'T'; Scope = 'Admin'; Paths = @(" + ps_quote(home / "Temp") + ") } }\n"
        got = run_ps(
            f"$script:WinCleanTrustedBases = @({ps_quote(win)}, {ps_quote(home)})\n" + cats +
            "$r = Invoke-WinCleanCleanup -CategoryIds @('T') -Categories $cats\n"
            "[long]$r.FreedBytes | ConvertTo-Json"
        )
        self.assertEqual(got, 0)  # the worker never cleans an admin category
        self.assertTrue((home / "Temp" / "g.tmp").exists())

    def test_file_walk_never_follows_a_link(self) -> None:
        root = self.base / "root"
        (root / "a").mkdir(parents=True)
        (root / "a" / "x.log").write_bytes(b"x")
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "y.log").write_bytes(b"y")
        if not junction(root / "link", outside):
            self.skipTest("junction not available")
        got = run_ps(
            f"@(Get-WinCleanFilesNoLink -Path {ps_quote(root)} -Filter '*.log' | ForEach-Object {{ $_.Name }}) | ConvertTo-Json -Compress"
        )
        self.assertEqual(got if isinstance(got, list) else [got], ["x.log"])
        got = run_ps(
            "$Global:WinCleanAdminOnlyMode = $true\n"
            f"@(Get-WinCleanFilesNoLink -Path {ps_quote(root)} -Filter '*.log' | ForEach-Object {{ $_.Name }}) | ConvertTo-Json -Compress"
        )
        self.assertIn(got, (None, []))  # 'a' can be changed by this account: not entered as admin

    def test_purge_split(self) -> None:
        win = os.environ.get("SystemRoot", r"C:\Windows")
        got = run_ps(
            "@{"
            f" mine = [bool](Test-WinCleanAdminOnlyHit -Path {ps_quote(self.base)});"
            f" file = [bool](Test-WinCleanAdminOnlyHit -Path {ps_quote(self.base / 'f.txt')});"
            f" logs = [bool](Test-WinCleanAdminOnlyHit -Path {ps_quote(win + chr(92) + 'Logs' + chr(92) + 'x.log')})"
            " } | ConvertTo-Json -Compress"
        )
        self.assertEqual(got, {"mine": False, "file": False, "logs": True})


@unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
class TraceListTests(_TempBase):
    """The traces list shows what the cleanup deletes: the same files, counted and sized."""

    def list_then_clean(self, folder: Path, patterns: str) -> dict:
        return run_ps("\n".join([
            "[Console]::OutputEncoding = [Text.Encoding]::UTF8",
            ". ([scriptblock]::Create([IO.File]::ReadAllText(" + ps_quote(MODULES / "Traces.ps1") + ", [Text.Encoding]::UTF8)))",
            # The temporary folder of the test stands for the user's profile.
            "function Get-WinCleanTrustedBases { @([Environment]::SystemDirectory, " + ps_quote(self.base) + ") }",
            "$cat = @{ Id = 'X'; Label = 'X'; Scope = 'User'; Paths = @(" + ps_quote(folder) + ")" + patterns + " }",
            "$list = Get-WinCleanTraceFileList -Cat $cat",
            "Invoke-WinCleanCleanup -CategoryIds 'X' -Categories @{ X = $cat } -LogPath $null | Out-Null",
            "ConvertTo-Json -Compress @{ count = $list.Count; bytes = $list.Bytes; "
            "paths = @($list.Items | ForEach-Object { $_.path }) }",
        ]))

    def fill(self, folder: Path, files: dict[str, int]) -> list[Path]:
        made = []
        for name, size in files.items():
            f = folder / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"x" * size)
            made.append(f)
        return made

    def check(self, got: dict, deleted: list[Path], sizes: int) -> None:
        self.assertEqual([p for p in deleted if p.exists()], [], "the cleanup left a file")
        self.assertEqual(sorted(got["paths"]), sorted(str(p) for p in deleted))
        self.assertEqual((got["count"], got["bytes"]), (len(deleted), sizes))

    def test_a_whole_folder_lists_its_subfolders(self) -> None:
        clip = self.base / "Clipboard"
        deleted = self.fill(clip, {"root.bin": 3, "Pinned\\a\\data.bin": 5, "HistoryData\\b.txt": 7})
        outside = self.base / "outside"
        self.fill(outside, {"keep.txt": 4})
        if not junction(clip / "link", outside):
            self.skipTest("junction not available")
        self.check(self.list_then_clean(clip, ""), deleted, 15)
        self.assertTrue((outside / "keep.txt").exists())

    def test_patterns_are_listed_in_subfolders_too(self) -> None:
        shots = self.base / "Screenshots"
        deleted = self.fill(shots, {"a.png": 1, "old\\b.png": 2})
        kept = self.fill(shots, {"old\\notes.txt": 9})
        self.check(self.list_then_clean(shots, "; FilePatterns = @('*.png')"), deleted, 3)
        self.assertTrue(kept[0].exists())


if __name__ == "__main__":
    unittest.main()
