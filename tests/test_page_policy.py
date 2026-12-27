# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Mr-Aurevo-X

"""The page runs only its own files: no code that a file name or a web answer could carry."""
from __future__ import annotations

import base64
import hashlib
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / "ui"


class PagePolicy(unittest.TestCase):
    def test_policy_allows_the_inline_script_and_no_other(self):
        html = (UI / "index.html").read_text(encoding="utf-8")
        policy = re.search(r'Content-Security-Policy" content="([^"]+)"', html).group(1)
        scripts = re.search(r"script-src ([^;]+)", policy).group(1).split()
        inline = re.findall(r"<script>(.*?)</script>", html, re.S)
        digests = [base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in inline]
        self.assertEqual(scripts, ["'self'", "'unsafe-eval'", *(f"'sha256-{d}'" for d in digests)])
        self.assertLess(html.index("Content-Security-Policy"), html.index("<script"))

    def test_no_inline_handler_that_the_policy_would_block(self):
        for path in UI.rglob("*"):
            if path.suffix in (".js", ".html"):
                text = path.read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"<[a-z][^<>]*\son[a-z]+=[\"']", text), path.name)


if __name__ == "__main__":
    unittest.main()
