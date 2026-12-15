/*
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* Mock catalogue aligné Atelier (categories config.json) */
window.PC_COMMAND_CATALOG = {
  categories: [
    { id: "essentials", label: "Essentiels", tint: "red" },
    { id: "system", label: "Système", tint: "amber" },
    { id: "files", label: "Fichiers", tint: "cyan" },
    { id: "network", label: "Réseau", tint: "cyan" },
    { id: "config", label: "Config", tint: "green" },
    { id: "media", label: "Média", tint: "amber" },
    { id: "productivity", label: "Productivité", tint: "green" },
    { id: "other", label: "Autres", tint: "red" },
  ],
  apps: [
    { id: "wincleaner", name: "WinCleaner", category: "essentials", ico: "W", tint: "red", blurb: "Nettoyage & traces Windows", href: "apps/wincleaner.html", essentials: true },
    { id: "winaudit", name: "WinAudit", category: "essentials", ico: "A", tint: "amber", blurb: "Audit heuristique local", href: null, essentials: true },
    { id: "diskmap", name: "DiskMap", category: "essentials", ico: "D", tint: "cyan", blurb: "Espace disque & volumes", href: "apps/diskmap.html", essentials: true },
    { id: "inboxsort", name: "InboxSort", category: "files", ico: "I", tint: "cyan", blurb: "Tri Downloads aperçu/apply", href: "apps/inboxsort.html", essentials: true },
    { id: "processguard", name: "ProcessGuard", category: "system", ico: "P", tint: "red", blurb: "Processus & services", href: null },
    { id: "startupx", name: "StartupX", category: "system", ico: "S", tint: "amber", blurb: "Démarrage & tâches planifiées", href: null },
    { id: "sysinspect", name: "SysInspect", category: "system", ico: "Y", tint: "green", blurb: "Inspection système", href: null },
    { id: "restorepoint", name: "RestorePoint", category: "system", ico: "R", tint: "amber", blurb: "Points de restauration", href: null },
    { id: "hashcheck", name: "HashCheck", category: "files", ico: "H", tint: "cyan", blurb: "Empreintes de fichiers", href: null },
    { id: "renamer", name: "Renamer", category: "files", ico: "N", tint: "green", blurb: "Renommage par lots", href: null },
    { id: "ziptools", name: "ZipTools", category: "files", ico: "Z", tint: "amber", blurb: "Archives compressées", href: null },
    { id: "fileguard", name: "FileGuard", category: "files", ico: "F", tint: "red", blurb: "Surveillance fichiers", href: null },
    { id: "netadmin", name: "NetAdmin", category: "network", ico: "N", tint: "cyan", blurb: "Admin réseau local", href: null },
    { id: "netmap", name: "NetMap", category: "network", ico: "M", tint: "cyan", blurb: "Carte des connexions", href: null },
    { id: "wifikey", name: "WifiKey", category: "network", ico: "K", tint: "amber", blurb: "Clés Wi‑Fi enregistrées", href: null },
    { id: "enveditor", name: "EnvEditor", category: "config", ico: "E", tint: "green", blurb: "Variables d’environnement", href: null },
    { id: "shellkit", name: "ShellKit", category: "config", ico: "S", tint: "amber", blurb: "Outils shell", href: null },
    { id: "uninstx", name: "UninstX", category: "config", ico: "U", tint: "red", blurb: "Désinstallation avancée", href: null },
    { id: "colorpicker", name: "ColorPicker", category: "media", ico: "C", tint: "cyan", blurb: "Pipette couleur", href: null },
    { id: "imgbatch", name: "ImgBatch", category: "media", ico: "B", tint: "amber", blurb: "Traitement d’images", href: null },
    { id: "wallpaperpick", name: "WallpaperPick", category: "media", ico: "W", tint: "green", blurb: "Fonds d’écran", href: null },
    { id: "clipboard", name: "ClipBoard", category: "productivity", ico: "L", tint: "cyan", blurb: "Presse-papiers", href: null },
    { id: "passgen", name: "PassGen", category: "productivity", ico: "G", tint: "red", blurb: "Générateur de mots de passe", href: null },
    { id: "textlab", name: "TextLab", category: "productivity", ico: "T", tint: "green", blurb: "Utilitaires texte", href: null },
    { id: "hotkeylist", name: "HotkeyList", category: "other", ico: "H", tint: "amber", blurb: "Raccourcis clavier", href: null },
    { id: "monitorinfo", name: "MonitorInfo", category: "other", ico: "M", tint: "cyan", blurb: "Infos moniteurs", href: null },
  ],
};
