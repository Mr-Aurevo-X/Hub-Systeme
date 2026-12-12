# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""IconCache — rebuild Explorer icon cache.

The cache files sit in the user's own folders, where any program of the session can put a
junction: the whole rebuild (stopping Explorer in this session, deleting the cache files,
ie4uinit -show, starting Explorer again) runs without admin rights, in user_worker
(action ``iconCache`` of api/Invoke-WinCleanUserApi.ps1).
"""
from __future__ import annotations

from typing import Any

from tools.wincleaner import user_worker


def rebuild_icon_cache() -> dict[str, Any]:
    res = user_worker.call("iconCache", timeout=300)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "Échec", "errorKey": res.get("errorKey") or ""}
    deleted = user_worker.count((res.get("data") or {}).get("deleted"))
    log = [str(x) for x in res.get("log") or []]
    return {"ok": True, "deleted": deleted, "output": "\n".join(log + [f"{deleted} fichier(s) de cache supprimé(s)"])}
