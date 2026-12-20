# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""A path from the page may only open an existing folder (or select a file), never launch it."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import unelevated  # noqa: E402
from tools.powerplan import batteryreport  # noqa: E402
from tools.wincleaner import tempwatch  # noqa: E402


@pytest.fixture
def shell():
    with mock.patch.object(unelevated, "open_with_shell") as m:
        yield m


def test_existing_dir_accepts_folder(tmp_path):
    assert unelevated.existing_dir(str(tmp_path)) == tmp_path.resolve()


@pytest.mark.parametrize("name", ["tool.exe", "run.bat"])
def test_existing_dir_refuses_files(tmp_path, name):
    f = tmp_path / name
    f.write_text("x")
    assert unelevated.existing_dir(str(f)) is None


@pytest.mark.parametrize("bad", ["", None, "Z:\\nope\\missing", "C:\\Windows\\System32\\notepad.exe"])
def test_existing_dir_refuses_other(bad):
    assert unelevated.existing_dir(bad) is None


@pytest.mark.parametrize("fn", [batteryreport.open_folder, tempwatch.open_folder])
def test_open_folder_accepts_dir(tmp_path, shell, fn):
    assert fn(str(tmp_path))["ok"] is True
    shell.assert_called_once_with(str(tmp_path.resolve()))


@pytest.mark.parametrize("fn", [tempwatch.open_folder])
@pytest.mark.parametrize("name", ["tool.exe", "run.bat", "missing"])
def test_open_folder_refuses(tmp_path, shell, fn, name):
    f = tmp_path / name
    if name != "missing":
        f.write_text("x")
    assert fn(str(f))["ok"] is False
    shell.assert_not_called()


def test_battery_open_folder_never_opens_a_missing_folder(tmp_path, shell):
    assert batteryreport.open_folder(str(tmp_path / "missing"))["ok"] is False
    shell.assert_not_called()


# --- open_document: a file from the page opens only if its type is a known document ---

from tools.diskmap import fastfind  # noqa: E402
from tools.wincleaner import recentfiles  # noqa: E402


@pytest.mark.parametrize("name", ["notes.txt", "photo.JPG", "song.mp3", "report.pdf"])
def test_open_document_opens_known_types(tmp_path, shell, name):
    f = tmp_path / name
    f.write_text("x")
    assert unelevated.open_document(str(f)) == "opened"
    shell.assert_called_once_with(str(f.resolve()))


@pytest.mark.parametrize("name", ["tool.exe", "x.scr", "a.hta", "b.xyz", "c.cpl", "d.diagcab", "noext"])
def test_open_document_only_shows_other_files(tmp_path, shell, name):
    f = tmp_path / name
    f.write_text("x")
    assert unelevated.open_document(str(f)) == "shown"
    shell.assert_called_once_with(str(f.resolve()), select=True)


@pytest.mark.parametrize("bad", ["", None, "Z:\\nope\\missing.txt", "\\\\server\\share\\a.txt", "//server/share/a.txt"])
def test_open_document_refuses(bad, shell):
    assert unelevated.open_document(bad) is None
    shell.assert_not_called()


def test_open_document_refuses_a_folder(tmp_path, shell):
    assert unelevated.open_document(str(tmp_path)) is None
    shell.assert_not_called()


def test_fastfind_open_file_never_launches_an_unknown_type(tmp_path, shell):
    f = tmp_path / "setup.diagcab"
    f.write_text("x")
    with mock.patch.object(fastfind, "is_probably_user_data_path", return_value=True):
        r = fastfind.open_file(str(f))
    assert r == {"ok": True, "mode": "shown"}
    shell.assert_called_once_with(str(f.resolve()), select=True)


def test_recent_open_target_folder_and_file(tmp_path, shell):
    assert recentfiles.open_target(str(tmp_path)) == {"ok": True, "mode": "folder"}
    shell.assert_called_once_with(str(tmp_path.resolve()))
    shell.reset_mock()
    f = tmp_path / "doc.docx"
    f.write_text("x")
    assert recentfiles.open_target(str(f)) == {"ok": True, "mode": "opened"}
    shell.reset_mock()
    g = tmp_path / "odd.wsc"
    g.write_text("x")
    assert recentfiles.open_target(str(g))["mode"] == "shown"
    shell.assert_called_once_with(str(g.resolve()), select=True)
