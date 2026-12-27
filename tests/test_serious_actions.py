# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Mr-Aurevo-X

"""A serious action happens only after a Yes in the Windows box, even with a valid page token."""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "backend"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from backend import bridge  # noqa: E402
import grave_actions  # noqa: E402
import native_confirm  # noqa: E402


class SeriousActions(unittest.TestCase):
    def setUp(self):
        self.texts: list[str] = []
        self.answer = True
        for patch in (
            mock.patch.object(native_confirm, "_message_box", self._box),
            mock.patch.object(native_confirm, "MIN_ANSWER_SECONDS", 0),
            mock.patch.object(grave_actions, "resolve_suite_language", lambda: "en"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.api = bridge.Api()

    def _box(self, _owner, text, _title):
        self.texts.append(text)
        return self.answer

    def check(self, gate, action, payload, call, target, shown):
        """``call(token)`` reaches ``target`` (module, name) after a Yes, never after a No."""
        with mock.patch.object(*target, return_value={"ok": True}) as real:
            self.answer = False
            self.texts.clear()
            res = call(gate.prepare(action, payload))
            self.assertEqual((res["ok"], res["error"]), (False, "Cancelled"), action)
            real.assert_not_called()
            self.assertEqual(len(self.texts), 1, action)
            for text in shown:
                self.assertIn(text, self.texts[0])
            self.answer = True
            self.assertTrue(call(gate.prepare(action, payload))["ok"], action)
            real.assert_called_once()

    def test_programs_and_services(self):
        ph, gate, parent = self.api.processhub, self.api._confirm, os.getppid()
        with mock.patch.object(ph, "_is_protected_process", return_value=False), \
                mock.patch.object(bridge.psutil.Process, "wait"):
            self.check(gate, "kill_process", {"pid": parent}, lambda t: ph.kill_process(parent, t),
                       (bridge.psutil.Process, "terminate"), [f"(PID {parent})"])
        self.answer = False
        rc = self.api.ramcleaner
        with mock.patch.object(bridge.psutil.Process, "terminate") as stop:
            res = rc.kill_selected([parent], gate.prepare("kill_selected", {"pids": [parent]}))
            self.assertEqual(res["error"], "Cancelled")
            stop.assert_not_called()
        self.check(gate, "service_action", {"name": "Spooler", "action": "stop"},
                   lambda t: ph.service_action("Spooler", "stop", t),
                   (bridge.mod_svc, "service_action"), ["Stop this Windows service", "Spooler"])
        self.texts.clear()
        with mock.patch.object(bridge.mod_svc, "service_action", return_value={"ok": True}):
            token = gate.prepare("service_action", {"name": "Spooler", "action": "start"})
            self.assertTrue(ph.service_action("Spooler", "start", token)["ok"])
        self.assertEqual(self.texts, [])

    def test_start_at_logon_shows_the_real_program(self):
        ph = self.api.processhub
        asked = "C:\\Windows\\Temp\\..\\System32\\ping.exe"
        payload = {"task_name": "My task", "program": asked, "arguments": "-n 1"}
        self.check(self.api._confirm, "create_at_logon", payload,
                   lambda t: ph.create_at_logon("My task", asked, "-n 1", t),
                   (bridge.mod_cron, "create_at_logon"),
                   ["every time you sign in", str(Path(asked).resolve()), "-n 1", "My task"])

    def test_uninstall_shows_the_command_that_runs(self):
        ux = self.api.uninstx
        ux._catalog, ux._names = {"a": ("C:\\x\\unins.exe /S", True)}, {"a": "My App"}
        with mock.patch.object(bridge, "parse_uninstall_command", return_value=(["x"], "")):
            self.check(self.api._confirm, "uninstall_app", {"app_id": "a"}, lambda t: ux.uninstall_app("a", t),
                       (bridge, "launch_uninstaller"), ["My App", "unins.exe /S"])

    def test_deletions(self):
        gate, sc = self.api._confirm, self.api.systemclean
        for api, mod in ((sc, bridge), (sc.diskmap, sys.modules[type(sc.diskmap).__module__])):
            self.check(gate, "delete_large_file", {"path": "D:\\a.iso"}, lambda t: api.delete_large_file("D:\\a.iso", t),
                       (mod.mod_bigfiles, "delete_file"), ["D:\\a.iso"])
            self.check(gate, "delete_empty_folder", {"path": "D:\\e"}, lambda t: api.delete_empty_folder("D:\\e", t),
                       (mod.mod_empty, "delete_folder"), ["D:\\e"])
            self.check(gate, "trash_dup_paths", {"paths": ["D:\\1", "D:\\2"]},
                       lambda t: api.trash_dup_paths(["D:\\1", "D:\\2"], t),
                       (mod.mod_duplicates, "trash_paths"), ["(2)", "D:\\1", "D:\\2"])
        for api, mod in ((sc, bridge), (sc.wincleaner, sys.modules[type(sc.wincleaner).__module__])):
            self.check(gate, "empty_recycle_bin", {}, api.empty_recycle_bin, (mod.mod_recycle, "empty_recycle_bin"),
                       ["permanently"])

    def test_cleaner_both_ways_in(self):
        gate, wc = self.api._confirm, self.api.systemclean.wincleaner
        cases = {
            "runClean": ({"IDS": ["Prefetch", "Other"]}, ["Prefetch", "Other"]),
            "removeBloat": ({"names": ["Some.App"]}, ["Some.App"]),
            "officialUninstall": ({"keyword": "abc", "picks": [0], "names": ["Abc 1"]}, ["Abc 1"]),
            "purgeLeftovers": ({"keyword": "abc", "picks": [1, 2], "names": ["C:\\\\a", "C:\\\\b"]}, ["C:\\\\a", "C:\\\\b"]),
            "runOptimizations": ({"privacy": True}, ["services"]),
        }
        for action, (payload, shown) in cases.items():
            for call in (lambda t: wc.run(action, payload, t), lambda t: self._job(wc, action, payload, t)):
                self.check(gate, action, payload, call, (wc, "_dispatch"), shown)

    @staticmethod
    def _job(wc, action, payload, token):
        res = wc.start_action(action, payload, token)
        if res["ok"]:
            wc._job_thread.join(10)
        return res

    def test_every_cleaner_category_has_a_name(self):
        ps1 = ROOT / "backend/tools/winclean_runtime/modules/Cleanup.Categories.ps1"
        ids = set(re.findall(r"^\s+Id\s+= '(\w+)'", ps1.read_text(encoding="utf-8-sig"), re.M))
        self.assertGreater(len(ids), 10)
        self.assertEqual(ids - set(grave_actions.CLEAN_LABELS), set())

    def test_other_actions_show_no_box(self):
        gate = self.api._confirm
        for action, payload in (("runOptimizations", {"services": False}), ("clear_recent_files", {}),
                                ("scanClean", {"ids": []}), ("sfcScan", {})):
            self.assertTrue(gate.consume(gate.prepare(action, payload), action, payload))
        self.assertEqual(self.texts, [])


if __name__ == "__main__":
    unittest.main()
