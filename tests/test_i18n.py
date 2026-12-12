# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""The app is complete in French and English: ui/i18n.js has the same keys in fr and en.

Run: .venv\\Scripts\\python -m unittest discover -s tests   (needs Node.js on PATH)
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
NODE = shutil.which("node")

_LOAD = """
import { pathToFileURL } from "node:url";
const { DICT } = await import(pathToFileURL(process.argv[1]).href);
process.stdout.write(JSON.stringify(DICT));
"""


def _dict() -> dict[str, dict[str, str]]:
    out = subprocess.run(
        [NODE, "--input-type=module", "-e", _LOAD, str(UI / "i18n.js")],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=True,
    )
    return json.loads(out.stdout)


def _ui_sources() -> list[Path]:
    files = [UI / "index.html", *UI.glob("*.js"), *(UI / "modules").glob("*.js")]
    # support-crypto.js has its own small dictionary and t(): see DonationWindow below.
    return [f for f in files if f.name not in ("i18n.js", "support-crypto.js")]


def _block_keys(text: str, name: str) -> dict[str, list[str]]:
    """Keys of the fr / en parts of `const NAME = { fr: {...}, en: {...} };` in a plain script."""
    start = text.index(f"const {name} = {{")
    body = text[start:text.index("\n  };", start)]
    fr, en = body.split("\n    en: {", 1)
    key = re.compile(r"^ {6}([A-Za-z_]\w*):", re.M)
    return {"fr": key.findall(fr), "en": key.findall(en)}


@unittest.skipUnless(NODE, "Node.js not found")
class FrenchEnglish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = _dict()
        cls.fr, cls.en = cls.d["fr"], cls.d["en"]

    def test_only_fr_and_en(self):
        self.assertEqual(sorted(self.d), ["en", "fr"])

    def test_same_keys(self):
        self.assertEqual(sorted(set(self.fr) - set(self.en)), [], "missing in en")
        self.assertEqual(sorted(set(self.en) - set(self.fr)), [], "missing in fr")

    def test_no_empty_text(self):
        for code, pack in self.d.items():
            empty = [k for k, v in pack.items() if isinstance(v, str) and not v.strip()]
            self.assertEqual(empty, [], f"empty in {code}")

    def test_same_placeholders(self):
        ph = re.compile(r"\{(\w+)\}")
        diff = [
            k for k in self.fr
            if isinstance(self.fr[k], str) and isinstance(self.en.get(k), str)
            and set(ph.findall(self.fr[k])) != set(ph.findall(self.en[k]))
        ]
        self.assertEqual(diff, [])

    def test_every_key_the_ui_uses_exists(self):
        used: set[str] = set()
        pats = [
            re.compile(r"""\bt\(\s*["']([A-Za-z0-9_]+)["']"""),
            re.compile(r"""data-i18n(?:-[a-z]+)?=["']([A-Za-z0-9_]+)["']"""),
        ]
        for f in _ui_sources():
            text = f.read_text(encoding="utf-8")
            for p in pats:
                used.update(p.findall(text))
        self.assertGreater(len(used), 100)
        self.assertEqual(sorted(used - set(self.fr)), [], "used by the UI but not translated")

    def test_release_texts_exist(self):
        """Texts added for the GPL release: About, license, source link, no warranty, donations."""
        for key in ("aboutVersion", "aboutCraftedBy", "confirmNoWarranty", "supportCrypto", "langSwitchAria", "winClose"):
            self.assertIn(key, self.fr)
            self.assertIn(key, self.en)
        for key in ("aboutCraftedBy", "confirmNoWarranty", "supportCrypto", "langSwitchAria", "winClose"):
            self.assertNotEqual(self.fr[key], self.en[key], key)

    def test_language_selector_is_in_the_page(self):
        html = (UI / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="langSwitch"', html)
        self.assertIn('data-lang="fr"', html)
        self.assertIn('data-lang="en"', html)


class DonationWindow(unittest.TestCase):
    """ui/support-crypto.js: legal text, table and wallet notes in both languages."""

    def test_same_keys(self):
        text = (UI / "support-crypto.js").read_text(encoding="utf-8")
        for name in ("I18N", "NOTE_LABELS"):
            keys = _block_keys(text, name)
            self.assertGreater(len(keys["fr"]), 3, name)
            self.assertEqual(sorted(keys["fr"]), sorted(keys["en"]), name)
        used = set(re.findall(r"""\bt\(\s*["']([A-Za-z0-9_]+)["']""", text))
        self.assertEqual(sorted(used - set(_block_keys(text, "I18N")["fr"])), [])


if __name__ == "__main__":
    unittest.main()
