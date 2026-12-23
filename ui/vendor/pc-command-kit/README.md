# UI proprietaire — PC Command design kit

Source of truth for the Mr-Aurevo-X / L'Atelier Windows visual system.

**Not** an npm/NuGet package: apps vendor a **file copy** only (PyInstaller-friendly). Never symlink or junction `pc-command-kit` into apps.

Updating the apps: Fleet, recipe `ui-kit` (`..\Fleet`: `fleet run ui-kit`, then `--go`). It only rewrites the kit files an app already has (plus `VERSION`), never re-creates a file the app removed, and keeps the files listed in the app's `ui/vendor/pc-command-kit/.kit-keep`. `..\..\scripts\Sync-All-UiKit.ps1` only reports versions. Health: `..\scripts\Assert-UiKitStructure.ps1` + `Assert-UiKitCoverage.ps1`.

| | |
|--|--|
| **VERSION** | see root `VERSION` |
| **Theme apply** | `components/settings-panel.js` → `applyTheme(theme, targetDoc)` |

## Layout

| Path | Role |
|------|------|
| `tokens/` | CSS variables (`base.css`, `kit.css`), `theme-schema.json` |
| `tokens/presets/*.json` | **Canonical** palette SoT per preset |
| `tokens/presets/manifest.json` | Preset catalog + color key contract |
| `components/` | Shell, settings panel (`applyTheme`), craft, dashboard, tool-chrome, **hub-about** |
| `docs/ABOUT-CONTRACT.md` | Règle À propos / légal / chemins locaux par produit |
| `fonts/` | Outfit + JetBrains Mono (local woff2), SIL Open Font License in `fonts/OFL.txt` |
| `brand/` | PC Command icon (ico/png) |
| `scripts/sync-ui-kit.ps1` | Full copy kit → `ui/vendor/pc-command-kit/`, for a **new** app only (existing apps: Fleet) |
| `scripts/Sync-PresetsIntoSettingsPanel.ps1` | Rebuild embedded `PRESETS` from JSON SoT |

## Theme / presets

User overrides: `%APPDATA%\Mr-Aurevo-X\atelier-theme.json`  
Schema: `tokens/theme-schema.json`

**Contract:** JSON under `tokens/presets/` is SoT. After editing a preset, run:

```powershell
.\scripts\Sync-PresetsIntoSettingsPanel.ps1
```

Then commit, bump `VERSION`, and fan out with Fleet (`fleet run ui-kit`, then `--go`).

### Presets

- `void-glow` (default) — title bar minimale + contrôles **min / max / close** (`.win-controls.text`), glow only
- `pc-command` — cyber command center, accent `#e03545`
- `soft-glass` — softer panels, lower glow
- `neon-precision` — stronger cyan/amber telemetry accents
- `graphite-minimal` — flat graphite chrome, muted cyan, low glow
- `amber-ops` — warm ops desk, amber telemetry + brand red

`applyTheme` merges preset defaults with overrides, sets `html[data-preset]` / `body.theme-*`, and writes CSS variables `--bg`, `--panel`, …

## Barre de titre

The kit only draws the custom title bar. Removing the Windows caption is the app's job, and syncing the kit never touches app code. Taking over the UI = sync **plus** these three pieces, otherwise the OS title bar stays.

**pywebview (hubs, standalones Python)**

| Piece | Where | How |
|------|------|-----|
| frameless | app host (`host.py`) | open the window with `create_tool_window(...)` from `HostHelpers/window_chrome.py` (vendored copy), never a bare `webview.create_window` |
| api | app `js_api` class | `class Api(WindowChromeMixin)` — provides `window_minimize`, `window_toggle_maximize`, `window_close`, `window_start_drag`, resize |
| bar | app HTML | load `vendor/pc-command-kit/components/tool-chrome.css` and `tool-chrome.js` (or write the bar in the page: `.win-controls` + `pywebview-drag-region`, hub-chrome style) |

The labels of its window buttons follow `<html lang>` (`fr` or `en`), also when the app changes it.
`tool-chrome.js` skips itself in embed mode (`?embed=1` / `pcd-embed`): inside a hub, no bar is expected.

**Tauri (React)** — `tool-chrome.js` is pywebview-only. Use `variants/void-glow-airy/`:

| Piece | Where |
|------|------|
| frameless | `src-tauri/tauri.conf.json`: `"decorations": false, "transparent": true, "shadow": true` |
| api | `src-tauri/capabilities/default.json`: `core:window:allow-minimize`, `allow-toggle-maximize`, `allow-close`, `allow-start-dragging`, `allow-internal-toggle-maximize`, `allow-is-maximized` |
| bar | render `TitleBar` + `VoidFrame` from `variants/void-glow-airy/title-bar.tsx` |

**Check:** `..\..\scripts\Assert-UiKitCoverage.ps1` scans hubs, every `03_Standalones` app, Lab and Salon, and reports `chrome: missing frameless, api, bar` per app; `-StrictChrome` fails on any gap. Tauri apps without a vendored kit show as `OWN` (own copy of a variant), not `MISSING`.

## Dev vs release

- **Dev:** apps may resolve sibling `..\..\UI proprietaire\` (or env `PC_COMMAND_KIT`).
- **Release:** always a real directory copy under `ui/vendor/pc-command-kit` (no reparse points).

## À propos / légal / chemins

Contract for hubs: [`docs/ABOUT-CONTRACT.md`](docs/ABOUT-CONTRACT.md).

```js
PcCommandAbout.wire({
  title: "À propos — Hub System",
  blurb: "…",
  repoUrl: "https://github.com/Mr-Aurevo-X/Hub-Systeme",
  openBtn: "#btnAbout",
  dialog: "#aboutDialog",
});
```

Legal markdown SoT remains **LegalHelpers** (`Sync-All-LegalHelpers.ps1`). Paths SoT: **HostHelpers** `about_local_paths` (never monorepo).

## Notes

- See `docs/REFRACTOR-PLAN.md` (Vague 3) and `docs/CORE-CONTRACT.md`.
- Void Glow is the default preset (`tokens/presets/void-glow.json`).

## License

Copyright (C) 2026 Mr-Aurevo-X. The kit is free software under the **GNU General Public License v3.0 or later** (`GPL-3.0-or-later`): see `LICENSE` and `NOTICE`. The bundled fonts (Outfit, JetBrains Mono) keep their own licence, the SIL Open Font License 1.1 (`fonts/OFL.txt`).
