# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Start a program with the user's normal rights while the Hub runs as admin.

Taken from Hub-Securite (backend/unelevated.py), reduced to what this Hub uses.
A program a normal user can replace must not inherit the Hub's admin token:
whoever wrote it would get admin rights through the Hub.
When the Hub is not elevated, programs start the ordinary way.
"""
from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes

_SAFER_SCOPEID_USER = 2
_SAFER_LEVELID_NORMALUSER = 0x20000
_SAFER_LEVEL_OPEN = 1
_TOKEN_INTEGRITY_LEVEL = 25
_SE_GROUP_INTEGRITY = 0x20
_MEDIUM_INTEGRITY_SID = "S-1-16-8192"


def is_elevated() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


class _SidAndAttributes(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]


def _api():
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.SaferCreateLevel.argtypes = [
        wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p,
    ]
    advapi32.SaferCreateLevel.restype = wintypes.BOOL
    advapi32.SaferComputeTokenFromLevel.argtypes = [
        wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE),
        wintypes.DWORD, ctypes.c_void_p,
    ]
    advapi32.SaferComputeTokenFromLevel.restype = wintypes.BOOL
    advapi32.SaferCloseLevel.argtypes = [wintypes.HANDLE]
    advapi32.SaferCloseLevel.restype = wintypes.BOOL
    advapi32.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.ConvertStringSidToSidW.restype = wintypes.BOOL
    advapi32.GetLengthSid.argtypes = [ctypes.c_void_p]
    advapi32.GetLengthSid.restype = wintypes.DWORD
    advapi32.SetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    advapi32.SetTokenInformation.restype = wintypes.BOOL
    advapi32.CreateProcessAsUserW.argtypes = [
        wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
        ctypes.POINTER(_StartupInfo), ctypes.POINTER(_ProcessInformation),
    ]
    advapi32.CreateProcessAsUserW.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    return advapi32, kernel32


def _normal_user_token() -> int:
    """Copy of the Hub's token without the Administrators group, at medium integrity."""
    advapi32, kernel32 = _api()
    level = wintypes.HANDLE()
    if not advapi32.SaferCreateLevel(
        _SAFER_SCOPEID_USER, _SAFER_LEVELID_NORMALUSER, _SAFER_LEVEL_OPEN, ctypes.byref(level), None
    ):
        raise OSError(ctypes.get_last_error(), "SaferCreateLevel failed")
    token = wintypes.HANDLE()
    try:
        if not advapi32.SaferComputeTokenFromLevel(level, None, ctypes.byref(token), 0, None):
            raise OSError(ctypes.get_last_error(), "SaferComputeTokenFromLevel failed")
    finally:
        advapi32.SaferCloseLevel(level)
    sid = ctypes.c_void_p()
    if not advapi32.ConvertStringSidToSidW(_MEDIUM_INTEGRITY_SID, ctypes.byref(sid)):
        kernel32.CloseHandle(token)
        raise OSError(ctypes.get_last_error(), "ConvertStringSidToSidW failed")
    try:
        label = _SidAndAttributes(sid, _SE_GROUP_INTEGRITY)
        size = ctypes.sizeof(label) + advapi32.GetLengthSid(sid)
        if not advapi32.SetTokenInformation(token, _TOKEN_INTEGRITY_LEVEL, ctypes.byref(label), size):
            kernel32.CloseHandle(token)
            raise OSError(ctypes.get_last_error(), "SetTokenInformation failed")
    finally:
        kernel32.LocalFree(sid)
    return int(token.value)


def spawn(argv: list[str], *, force: bool = False) -> int:
    """Start argv[0] (an absolute path) without admin rights and without waiting; return its pid.

    ``force`` takes the non-admin path even when the Hub is not elevated (tests).
    """
    if not (force or is_elevated()):
        proc = subprocess.Popen(
            argv, shell=False,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return proc.pid
    import _winapi

    advapi32, kernel32 = _api()
    token = _normal_user_token()
    try:
        si = _StartupInfo()
        si.cb = ctypes.sizeof(si)
        pi = _ProcessInformation()
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        if not advapi32.CreateProcessAsUserW(
            token, argv[0], cmdline, None, None, False, 0, None, None, ctypes.byref(si), ctypes.byref(pi)
        ):
            raise OSError(ctypes.get_last_error(), "CreateProcessAsUserW failed")
    finally:
        kernel32.CloseHandle(token)
    _winapi.CloseHandle(pi.hProcess)
    _winapi.CloseHandle(pi.hThread)
    return int(pi.dwProcessId)


def windows_dir() -> str:
    """Windows folder as Windows reports it (WINDIR / SystemRoot can be set by the user)."""
    buf = ctypes.create_unicode_buffer(260)
    try:
        n = ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf, 260)
    except (AttributeError, OSError):
        n = 0
    return buf.value if 0 < n < 260 else r"C:\Windows"


def open_with_shell(target: str, *, select: bool = False) -> None:
    """Open a file, folder or https URL with its default app, without admin rights.

    The app that opens a file type or a link is chosen in the user's own registry (HKCU),
    which any program the user runs can change. explorer.exe hands the request to the
    desktop shell, which runs with the user's normal rights. ``select`` shows the item
    selected in its folder instead of opening it.
    """
    import os

    explorer = os.path.join(windows_dir(), "explorer.exe")
    if select:
        subprocess.Popen([explorer, f"/select,{target}"], shell=False)
        return
    if not is_elevated():
        os.startfile(target)  # type: ignore[attr-defined]
        return
    subprocess.Popen([explorer, target], shell=False)
