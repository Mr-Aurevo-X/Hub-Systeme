# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""The app is complete in French and English: ui/i18n.js has the same keys in fr and en.

Run: .venv\\Scripts\\python -m unittest discover -s tests   (needs Node.js on PATH)
"""
from __future__ import annotations

import ast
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


# ---- Texts the Python backend sends to the page --------------------------------------------------
#
# The page shows them through trBackend() (ui/i18n.js): every text written in the backend has a
# `be...` key whose fr (or en) text equals it, so the page can show it in the current language.

BACKEND_FILES = sorted([*(ROOT / "backend").rglob("*.py"), ROOT / "host.py"])
# Dictionary keys, and variables, whose value the page displays.
SHOWN_KEYS = {"error", "message", "reason", "note", "hint", "detail", "phase", "gpu_note", "warning", "model"}
PROGRESS_CALLS = {"_set_progress", "_write_progress_fallback"}  # (percent, phase, detail, done, error)
# security.py picks French or English with _tr(fr, en): the page gets whichever the backend chose.
PAIR_CALLS = {"_tr", "tr"}
# Files that only hold technical English errors (str(exc) of a Windows call): left as they are.
TECHNICAL_FILES = {"admin_folders.py"}
# Messages only a modified page could trigger (bad arguments, internal states), or never shown.
TECHNICAL = {
    "Téléchargements", "Telechargements",  # folder names looked up on disk, not shown
    "no window", "maximized", "no hwnd", "unsupported", "GetWindowRect failed", "bad edge: {}",
    "unknown support kind: {}", "unknown asset: {}", "missing asset id", "empty address", "no release",
    "use list_crypto_donations / copy_crypto_address", "support URL rejected", "release URL rejected",
    "checkGithubUpdates disabled", "language must be fr or en", "metrics host must be loopback",
    "metrics offline", "logoff exit {}", "powercfg exit {}", "settings not saved ({})",
    "Metacharacters rejected in name/program/args", "Only existing .exe / .cmd programs allowed",
    "Program path not found", "Get-CimInstance failed", "OK", "Job",
}
# Texts the page translates by another route, or that never reach it.
OTHER_ROUTE = {
    "backend/hub_update.py:about_local_paths": "About paths: pathLabelFor / pathHintFor translate them by their id",
    "backend/grave_actions.py": "Windows box, written in both languages with _say(fr, en); never sent to the page",
    "backend/native_confirm.py:box_text": "Windows box, written in both languages; never sent to the page",
    "host.py": "start-up dialogs written in both languages, and console messages before the page exists",
    "backend/tools/uninstx/service_src.py:UI introuvable": "console message before the page exists",
    "backend/bridge.py:module_catalog": "tile texts: the dashboard uses its own catalogue (moduleCatalog)",
    "backend/tools/powerplan/batteryreport.py:_BATTERY_STATUS": "carries both languages (statusLabelEn/Fr)",
    "backend/tools/diskmap/host_api.py:Choisir un dossier": "title of the native fallback folder picker",
}
# PowerShell: texts that never reach the page (patterns, file headers, names looked up on disk).
PS1_OWN_OUTPUT = {"Report.ps1", "WinClean.ps1"}  # the HTML report and the command line
PS1_NOT_SHOWN = {
    "Captures d'écran",
    "# WinCleaner — exclusions utilisateur (un motif ou chemin par ligne)",
    "# Les chemins contenant un motif sont ignorés au nettoyage / purge",
    "# Réactiver les tâches WinClean",
    "# Les fichiers/dossiers listés ont été retirés (restauration manuelle si backup).",
}
# Phase, detail, label, description or error of a script, the same word in English.
PS1_SAME_IN_ENGLISH = {
    "Stats...", "Traces", "Debloat", "Scan AppX...", "{0} apps", "Features...", "WinSxS", "DISM", "SFC", "Purge",
    "RestoreHealth (long)...", "scannow (long)...", "SoftwareDistribution\\Download", "Delivery Optimization",
    "thumbcache + IconCache", "Prefetch", "C:\\Windows\\Prefetch", "C:\\Windows\\Minidump, LiveKernelReports",
    "DXCache / shader caches", "Jump lists", "AutomaticDestinations / CustomDestinations", "Documents", "LocalAppData",
    "RecentDocs, TypedPaths, WordWheel, RunMRU", "RecentDocs", "TypedPaths", "WordWheelQuery", "RunMRU", "start",
    "WinClean $(Get-Date -Format 'yyyy-MM-dd HH:mm')",
}
# Text of the errorKey the page shows by key (UNAVAILABLE_ERROR): pack key -> text equal to it.
KEYED = {"scUserWorkerUnavailable"}
FRENCH = re.compile(
    r"[àâçéèêëîïôûùü]|(?<![\w-])(le|la|les|des|du|pas|une|aucun|requis|invalide|introuvable|refusee|refusees|"
    r"refuse|refuses|vide|erreur|echec|impossible|fichier|dossier|chemin|deja)(?![\w-])",
    re.IGNORECASE,
)


def _template(node: ast.AST) -> str | None:
    """Text of a literal, f-string or 'a' + x + 'b' (the unknown parts become {})."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(p.value if isinstance(p, ast.Constant) else "{}" for p in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _template(node.left), _template(node.right)
        if left is None and right is None:
            return None
        return (left if left is not None else "{}") + (right if right is not None else "{}")
    return None


def _alternatives(node: ast.AST) -> list[str]:
    if isinstance(node, ast.IfExp):
        return _alternatives(node.body) + _alternatives(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [a for v in node.values for a in _alternatives(v)]
    text = _template(node)
    return [text] if text else []


def backend_messages() -> dict[str, str]:
    """Every hard-coded text the backend may show: {text: 'file:line'}.

    Two nets: the values of the keys the page displays (error, message, phase...), including the
    progress calls; and any other literal that looks French, wherever it is written.
    """
    found: dict[str, str] = {}
    for path in BACKEND_FILES:
        if path.name in TECHNICAL_FILES:
            continue
        rel = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        docs, parts = set(), set()
        for node in ast.walk(tree):
            body = getattr(node, "body", None)
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and body:
                first = body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    docs.add(id(first.value))
            if isinstance(node, (ast.JoinedStr, ast.BinOp)) and _template(node) is not None:
                parts.update(id(n) for n in ast.walk(node) if n is not node)
        scopes: dict[int, str] = {}
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                scopes.update({id(n): fn.name for n in ast.walk(fn)})
            elif isinstance(fn, ast.Assign) and any(getattr(t, "id", "") == "_BATTERY_STATUS" for t in fn.targets):
                scopes.update({id(n): "_BATTERY_STATUS" for n in ast.walk(fn)})

        def add(text: str, node: ast.AST) -> None:
            if "\n" in text or "$" in text or not re.search(r"[A-Za-zÀ-ÿ]{2}", text.replace("{}", "")):
                return  # a script, or no word at all
            if rel in OTHER_ROUTE or f"{rel}:{scopes.get(id(node), '')}" in OTHER_ROUTE:
                return
            if any(k.startswith(rel + ":") and k.split(":", 1)[1] in text for k in OTHER_ROUTE):
                return
            found.setdefault(text, f"{rel}:{node.lineno}")

        for node in ast.walk(tree):
            pairs: list[tuple[str, ast.AST]] = []
            if isinstance(node, ast.Dict):
                pairs = [(k.value, v) for k, v in zip(node.keys, node.values, strict=True)
                         if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            elif isinstance(node, ast.Call):
                pairs = [(kw.arg, kw.value) for kw in node.keywords if kw.arg]
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                if name in PAIR_CALLS:
                    pairs += [("error", a) for a in node.args]
                if name in PROGRESS_CALLS:
                    pairs += [("phase", a) for a in node.args[1:3]] + [("error", a) for a in node.args[4:5]]
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
                        pairs.append((target.slice.value, node.value))  # d["note"] = "..."
                    name = getattr(target, "attr", getattr(target, "id", ""))
                    if re.search(r"error|message|msg|reason", name, re.IGNORECASE):
                        pairs.append(("error", node.value))
            for key, value in pairs:
                if key in SHOWN_KEYS:
                    for text in _alternatives(value):
                        add(text, node)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Constant, ast.JoinedStr, ast.BinOp)) and id(node) not in docs and id(node) not in parts:
                text = _template(node)
                if text and FRENCH.search(text):
                    add(text, node)
    return found


def _matchers(fr: dict[str, str], en: dict[str, str]) -> list[tuple[str, re.Pattern[str]]]:
    out = []
    for key in fr:
        if not (re.match(r"^be[A-Z]", key) or key in KEYED):
            continue
        for text in (fr[key], en[key]):
            body = re.sub(r"\\\{\d\\\}", "(.+?)", re.escape(text))
            out.append((key, re.compile(f"^{body}$", re.DOTALL)))
    return out


@unittest.skipUnless(NODE, "Node.js not found")
class BackendMessages(unittest.TestCase):
    """A text written in the Python backend must have an English version (be... keys in i18n.js)."""

    @classmethod
    def setUpClass(cls):
        d = _dict()
        cls.fr, cls.en = d["fr"], d["en"]

    def test_every_backend_text_is_translated(self):
        matchers = _matchers(self.fr, self.en)
        messages = backend_messages()
        self.assertGreater(len(messages), 100, "the AST scan found almost nothing: the scan is broken")
        missing = []
        for text, where in sorted(messages.items()):
            if text in TECHNICAL:
                continue
            sample = text.replace("{}", "x")
            if not any(rx.match(sample) for _, rx in matchers):
                missing.append(f"{where}: {text!r}")
        self.assertEqual(missing, [], "backend text without an English translation (add a be... key)")

    def test_ramcleaner_titles_and_targets_are_translated(self):
        """RamCleaner cards: titles built in analyzer.py, and the texts of soft-targets.json."""
        ram = ROOT / "backend" / "tools" / "ramcleaner"
        targets = json.loads((ram / "lists" / "soft-targets.json").read_text(encoding="utf-8"))
        texts = [r["reason"] for r in targets] + [r["title"] for r in targets if FRENCH.search(r["title"])]
        self.assertGreater(len(texts), len(targets), "no French title found: the scan is broken")
        titles = re.findall(r'"?title"?\s*[:=]\s*f"([^"]*)"', (ram / "analyzer.py").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(titles), 3, "the scan found almost nothing: the scan is broken")
        texts += [re.sub(r"\{[^{}]*\}", "x", title) for title in titles]
        matchers = _matchers(self.fr, self.en)
        self.assertEqual([x for x in texts if not any(rx.match(x) for _, rx in matchers)], [])
        card = (UI / "modules" / "ramcleaner.js").read_text(encoding="utf-8")
        self.assertIn("trBackend(rec.title", card)

    def test_every_text_of_the_cleaning_scripts_is_translated(self):
        """Same rule for the PowerShell scripts: their labels, reasons and log lines reach the page."""
        matchers = _matchers(self.fr, self.en)
        scripts = sorted((ROOT / "backend" / "tools" / "winclean_runtime").rglob("*.ps1"))
        self.assertGreater(len(scripts), 10)
        literal = re.compile(r"'((?:[^'\n]|'')*)'|\"((?:[^\"`\n]|`.)*)\"")
        accent = re.compile(r"[àâçéèêëîïôûùü]", re.IGNORECASE)
        # What the page certainly shows is checked even without an accent ('Nettoyage', 'Restes...').
        shown = re.compile(r"(?:-Phase|-Detail|\bFail|\bthrow|\bLabel\s*=|\bDescription\s*=)\s*\(?\s*(?:'((?:[^'\n]|'')*)'|\"((?:[^\"`\n]|`.)*)\")")
        seen, missing = 0, []
        for path in scripts:
            for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                certain = {a.replace("''", "'") or b for a, b in shown.findall(line)} - PS1_SAME_IN_ENGLISH
                for single, double in literal.findall(line):
                    text = single.replace("''", "'") if single else double
                    if not (accent.search(text) or (text in certain and re.search(r"[A-Za-z]{3}", text))) or text.startswith("(?i)") or text in PS1_NOT_SHOWN or path.name in PS1_OWN_OUTPUT:
                        continue
                    seen += 1
                    # $(...), $name and {0} are the parts known only when the script runs.
                    sample = re.sub(r"\$\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)|\$[A-Za-z_][\w:]*|\{\d\}", "x", text)
                    if not any(rx.match(sample) for _, rx in matchers):
                        missing.append(f"{path.name}:{number}: {text!r}")
        self.assertGreater(seen, 60, "the scan found almost nothing: the scan is broken")
        self.assertEqual(missing, [], "script text without an English translation (add a beWc... key)")

    def test_translations_are_english_not_a_copy_of_the_french(self):
        same = [k for k in self.fr
                if k.startswith("be") and self.fr[k] == self.en[k]]
        self.assertEqual(same, [], "be... key identical in fr and en")

    def test_be_placeholders_match_between_languages(self):
        ph = re.compile(r"\{\d\}")
        bad = [k for k in self.fr if k.startswith("be")
               and sorted(ph.findall(self.fr[k])) != sorted(ph.findall(self.en[k]))]
        self.assertEqual(bad, [])

    def test_no_french_left_in_english_backend_texts(self):
        """In English mode, no be... text keeps a French accent or word."""
        left = [k for k in self.en if k.startswith("be") and FRENCH.search(self.en[k])]
        self.assertEqual(left, [])


_JS_LAYER = """
import { pathToFileURL } from "node:url";
const dom = { documentElement: {}, title: "", querySelectorAll: () => [], querySelector: () => null };
globalThis.document = dom;
globalThis.window = { pywebview: { api: {
  tool: { run: async () => ({ ok: false, error: "Chemin invalide", errorKey: "" }) },
  slow: () => ({ ok: true, items: [{ note: "Pas de réponse" }], errors: ["Annulé"] }),
  keyed: () => ({ ok: false, error: "texte quelconque", errorKey: "scUserWorkerUnavailable" }),
  windows: () => ({ ok: false, error: "Access is denied" }),
} } };
const i18n = await import(pathToFileURL(process.argv[1]).href);
const util = await import(pathToFileURL(process.argv[2]).href);
const out = {};
for (const lang of ["fr", "en"]) {
  i18n.setLang(lang, { silent: true });
  const api = util.apiNs();
  out[lang] = {
    nested: (await util.apiNs("tool").run()).error,
    list: [await api.slow()],
    keyed: api.keyed().error,
    windows: api.windows().error,
    withVars: i18n.trBackend("Processus protégé : svchost.exe (PID 4)"),
    english: i18n.trBackend("empty path"),
    unknown: i18n.trBackend("Quelque chose d'inconnu"),
    windowsLog: ["Update failed: the server is down", "Update KB500 finished (OK).", "Introuvable: " + "x".repeat(700)]
      .map((s) => i18n.trBackend(s) === s),
    errVar: i18n.t("beNotFound", { 1: "x" }),
  };
}
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "Node.js not found")
class BackendTextsInThePage(unittest.TestCase):
    """The page shows the backend answers in its language (apiNs -> trBackendDeep)."""

    @classmethod
    def setUpClass(cls):
        run = subprocess.run(
            [NODE, "--input-type=module", "-e", _JS_LAYER, str(UI / "i18n.js"), str(UI / "_hub_util.js")],
            capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
        )
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def test_french_mode_keeps_french(self):
        fr = self.out["fr"]
        self.assertEqual(fr["nested"], "Chemin invalide")
        self.assertEqual(fr["withVars"], "Processus protégé : svchost.exe (PID 4)")
        self.assertEqual(fr["english"], "chemin vide")

    def test_english_mode_translates_every_level(self):
        en = self.out["en"]
        self.assertEqual(en["nested"], "Invalid path")
        self.assertEqual(en["list"][0]["items"][0]["note"], "No answer")
        self.assertEqual(en["list"][0]["errors"], ["Cancelled"])
        self.assertEqual(en["withVars"], "Protected process: svchost.exe (PID 4)")
        self.assertEqual(en["english"], "empty path")

    def test_windows_messages_are_not_rewritten(self):
        """A short pattern such as "{1} failed: {2}" must not turn a Windows event into half French."""
        for lang in ("fr", "en"):
            self.assertEqual(self.out[lang]["windowsLog"], [True, True, True])

    def test_errorkey_wins_and_unknown_text_is_untouched(self):
        for lang in ("fr", "en"):
            self.assertEqual(self.out[lang]["keyed"], self.out[lang]["keyed"].strip())
            self.assertEqual(self.out[lang]["windows"], "Access is denied")
            self.assertEqual(self.out[lang]["unknown"], "Quelque chose d'inconnu")
        self.assertNotEqual(self.out["fr"]["keyed"], "texte quelconque")
        self.assertNotEqual(self.out["en"]["keyed"], self.out["fr"]["keyed"])


if __name__ == "__main__":
    unittest.main()
