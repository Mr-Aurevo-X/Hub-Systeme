# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""WebView2 profile folder (user data folder) of the elevated Hub.

Same scheme as Dashboard (host/admin_folders.py) and SoftTunes.

WebView2 drops the admin rights of an elevated host for its own processes (it
"de-elevates" on launch, --do-not-de-elevate given through the API did not stop
it), so the folder must stay writable by the user even when the Hub runs as
administrator. In Program Files it cannot write ("cannot read or write to its
data directory").

The elevated Hub must never create, write or delete anything in a folder that
programs without admin rights can change: a junction placed there would turn
that into an admin write elsewhere. So, elevated:
%ProgramData%\\Mr-Aurevo-X\\Hub-Systeme\\WebView2\\<user SID>.
- %ProgramData% comes from the Windows API, not from the environment.
- The folders on the way are created with rights only SYSTEM and administrators
  can change, set at creation. A link, or a folder owned by anyone else, is
  refused. A plain folder the same user created first (any program can create
  folders in %ProgramData%) is taken over: new owner and rights on that folder
  only, opened without following a link.
- Only the last folder lets the user (for WebView2) write inside it; the user
  cannot delete, rename or re-permission it. The Hub itself never writes or
  deletes inside it (host.use_webview_storage turns off pywebview's cleanup).
"""

from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes
from pathlib import Path

APP = "Hub-Systeme"
SYSTEM_SID = "S-1-5-18"
ADMINS_SID = "S-1-5-32-544"
TRUSTED_OWNERS = frozenset({SYSTEM_SID, ADMINS_SID})

# SYSTEM and administrators: full control. Users: read and list only.
PARENT_SDDL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)"
# On the folder itself the user may list, add and delete what is inside
# (0x1201ff: no DELETE, WRITE_DAC or WRITE_OWNER); inside it, modify (0x1301bf).
LEAF_SDDL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;;0x1201ff;;;{sid})(A;OICIIO;0x1301bf;;;{sid})"

_FOLDERID_PROGRAM_DATA = uuid.UUID("62AB5D82-FDC1-4DC3-A9DD-070D1D495D97")
_INVALID_ATTRIBUTES = 0xFFFFFFFF
_DIRECTORY = 0x10
_REPARSE_POINT = 0x400
_ERROR_ALREADY_EXISTS = 183
_SE_FILE_OBJECT = 1
_OWNER_SECURITY_INFORMATION = 1
_DACL_SECURITY_INFORMATION = 4
_PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
_TOKEN_QUERY = 0x8
_TOKEN_USER = 1
_READ_CONTROL = 0x20000
_WRITE_DAC = 0x40000
_WRITE_OWNER = 0x80000
_FILE_READ_ATTRIBUTES = 0x80
_SHARE_ALL = 0x7
_OPEN_EXISTING = 3
_FLAG_BACKUP_SEMANTICS = 0x02000000
_FLAG_OPEN_REPARSE_POINT = 0x00200000
_INVALID_HANDLE = ctypes.c_void_p(-1).value


class FolderError(OSError):
    """A folder cannot be used safely."""


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]


class _FILE_INFO(ctypes.Structure):
    _fields_ = [
        ("attrs", wintypes.DWORD),
        ("created", _FILETIME),
        ("accessed", _FILETIME),
        ("written", _FILETIME),
        ("volume", wintypes.DWORD),
        ("size_hi", wintypes.DWORD),
        ("size_lo", wintypes.DWORD),
        ("links", wintypes.DWORD),
        ("index_hi", wintypes.DWORD),
        ("index_lo", wintypes.DWORD),
    ]


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.LocalFree.argtypes = [ctypes.c_void_p]
    k.LocalFree.restype = ctypes.c_void_p
    k.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    k.GetFileAttributesW.restype = wintypes.DWORD
    k.CreateDirectoryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
    k.CreateDirectoryW.restype = wintypes.BOOL
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    k.CreateFileW.restype = wintypes.HANDLE
    k.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FILE_INFO)]
    return k


def _advapi32():
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
    ]
    a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    a.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    a.GetNamedSecurityInfoW.restype = wintypes.DWORD
    a.GetSecurityInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    a.GetSecurityInfo.restype = wintypes.DWORD
    a.SetKernelObjectSecurity.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p]
    a.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.c_void_p,
    ]
    a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    a.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    return a


def program_data() -> Path:
    """%ProgramData% from the Windows API: the environment variable can be set by the user."""
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    ole32 = ctypes.WinDLL("ole32")
    shell32.SHGetKnownFolderPath.argtypes = [
        ctypes.POINTER(_GUID),
        wintypes.DWORD,
        wintypes.HANDLE,
        ctypes.POINTER(ctypes.c_wchar_p),
    ]
    shell32.SHGetKnownFolderPath.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    guid = _GUID.from_buffer_copy(_FOLDERID_PROGRAM_DATA.bytes_le)
    out = ctypes.c_wchar_p()
    if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0 or not out.value:
        raise FolderError("ProgramData folder not found")
    try:
        return Path(out.value)
    finally:
        ole32.CoTaskMemFree(ctypes.cast(out, ctypes.c_void_p))


def _sid_string(psid: ctypes.c_void_p) -> str:
    text = wintypes.LPWSTR()
    if not _advapi32().ConvertSidToStringSidW(psid, ctypes.byref(text)):
        raise FolderError("SID unreadable")
    try:
        return text.value
    finally:
        _kernel32().LocalFree(ctypes.cast(text, ctypes.c_void_p))


def current_user_sid() -> str:
    k, a = _kernel32(), _advapi32()
    token = wintypes.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)):
        raise FolderError("process token unreadable")
    try:
        size = wintypes.DWORD()
        a.GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not a.GetTokenInformation(token, _TOKEN_USER, buf, size, ctypes.byref(size)):
            raise FolderError("process user unreadable")
        return _sid_string(ctypes.c_void_p.from_buffer(buf).value)
    finally:
        k.CloseHandle(token)


def owner_sid(path: Path) -> str:
    a, k = _advapi32(), _kernel32()
    owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
    err = a.GetNamedSecurityInfoW(
        str(path), _SE_FILE_OBJECT, _OWNER_SECURITY_INFORMATION, ctypes.byref(owner), None, None, None, ctypes.byref(sd)
    )
    if err != 0:
        raise FolderError(f"owner unreadable: {path}")
    try:
        return _sid_string(owner)
    finally:
        k.LocalFree(sd)


def dacl_sddl(path: Path) -> str:
    a, k = _advapi32(), _kernel32()
    sd = ctypes.c_void_p()
    if (
        a.GetNamedSecurityInfoW(
            str(path), _SE_FILE_OBJECT, _DACL_SECURITY_INFORMATION, None, None, None, None, ctypes.byref(sd)
        )
        != 0
    ):
        raise FolderError(f"rights unreadable: {path}")
    text = wintypes.LPWSTR()
    try:
        if not a.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            sd, 1, _DACL_SECURITY_INFORMATION, ctypes.byref(text), None
        ):
            raise FolderError(f"rights unreadable: {path}")
        return text.value
    finally:
        if text:
            k.LocalFree(ctypes.cast(text, ctypes.c_void_p))
        k.LocalFree(sd)


def _create_dir(path: Path, sddl: str) -> None:
    """Create one folder with its rights already set (no window without them)."""
    a, k = _advapi32(), _kernel32()
    sd = ctypes.c_void_p()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None):
        raise FolderError("bad security descriptor")
    try:
        sa = _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), sd, False)
        if not k.CreateDirectoryW(str(path), ctypes.byref(sa)):
            err = ctypes.get_last_error()
            if err != _ERROR_ALREADY_EXISTS:
                raise FolderError(f"cannot create {path} (error {err})")
    finally:
        k.LocalFree(sd)


def take_over_dir(path: Path, sddl: str, user_sid: str, new_owner: str) -> None:
    """Make a folder the user created (by hand or by a program) an administrators' folder.

    Only a plain folder owned by user_sid, opened without following a link. The new
    owner and protected rights are set on that handle only (SetKernelObjectSecurity):
    nothing is propagated to what the folder holds, so a link inside is never followed.
    """
    a, k = _advapi32(), _kernel32()
    h = k.CreateFileW(
        str(path),
        _READ_CONTROL | _WRITE_DAC | _WRITE_OWNER | _FILE_READ_ATTRIBUTES,
        _SHARE_ALL,
        None,
        _OPEN_EXISTING,
        _FLAG_BACKUP_SEMANTICS | _FLAG_OPEN_REPARSE_POINT,
        None,
    )
    if h in (None, _INVALID_HANDLE):
        raise FolderError(f"folder not owned by administrators: {path}")
    try:
        info = _FILE_INFO()
        if not k.GetFileInformationByHandle(h, ctypes.byref(info)) or not info.attrs & _DIRECTORY:
            raise FolderError(f"not a folder: {path}")
        if info.attrs & _REPARSE_POINT:
            raise FolderError(f"link refused: {path}")
        owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
        if (
            a.GetSecurityInfo(
                h, _SE_FILE_OBJECT, _OWNER_SECURITY_INFORMATION, ctypes.byref(owner), None, None, None, ctypes.byref(sd)
            )
            != 0
        ):
            raise FolderError(f"owner unreadable: {path}")
        try:
            current = _sid_string(owner)
        finally:
            k.LocalFree(sd)
        if current != user_sid:
            raise FolderError(f"folder not owned by administrators: {path}")
        new_sd = ctypes.c_void_p()
        if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            f"O:{new_owner}{sddl}", 1, ctypes.byref(new_sd), None
        ):
            raise FolderError("bad security descriptor")
        try:
            flags = _OWNER_SECURITY_INFORMATION | _DACL_SECURITY_INFORMATION | _PROTECTED_DACL_SECURITY_INFORMATION
            if not a.SetKernelObjectSecurity(h, flags, new_sd):
                raise FolderError(f"folder not owned by administrators: {path}")
        finally:
            k.LocalFree(new_sd)
    finally:
        k.CloseHandle(h)


def _protected_dir(
    path: Path, sddl: str, trusted: frozenset[str], user_sid: str | None = None, new_owner: str = "BA"
) -> None:
    """Create path if missing, then check it is a plain folder owned by a trusted SID.

    A folder owned by user_sid (created first by a program of that user) is taken
    over (take_over_dir); any other owner is refused.
    """
    k = _kernel32()
    if k.GetFileAttributesW(str(path)) == _INVALID_ATTRIBUTES:
        _create_dir(path, sddl)
    attrs = k.GetFileAttributesW(str(path))
    if attrs == _INVALID_ATTRIBUTES or not attrs & _DIRECTORY:
        raise FolderError(f"not a folder: {path}")
    if attrs & _REPARSE_POINT:
        raise FolderError(f"link refused: {path}")
    if owner_sid(path) in trusted:
        return
    if user_sid is None:
        raise FolderError(f"folder not owned by administrators: {path}")
    take_over_dir(path, sddl, user_sid, new_owner)
    if owner_sid(path) not in trusted:
        raise FolderError(f"folder not owned by administrators: {path}")


def elevated_profile_dir(
    base: Path | None = None,
    user_sid: str | None = None,
    trusted: frozenset[str] = TRUSTED_OWNERS,
    parent_sddl: str = PARENT_SDDL,
    new_owner: str = "BA",
) -> Path:
    """%ProgramData%\\Mr-Aurevo-X\\Hub-Systeme\\WebView2\\<SID> (see the module docstring)."""
    base = program_data() if base is None else base
    sid = current_user_sid() if user_sid is None else user_sid
    if not sid.startswith("S-1-") or not all(p.isdigit() for p in sid[4:].split("-")):
        raise FolderError("unexpected user SID")
    folder = base
    for part in ("Mr-Aurevo-X", APP, "WebView2"):
        folder = folder / part
        _protected_dir(folder, parent_sddl, trusted, sid, new_owner)
    leaf = folder / sid
    _protected_dir(leaf, LEAF_SDDL.format(sid=sid), trusted, sid, new_owner)
    return leaf
