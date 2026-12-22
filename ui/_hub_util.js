/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X
 */
/**
 * Hub-Systeme shared JS helpers — native in-hub only (no iframe shim).
 */
import { trBackendDeep } from "./i18n.js";

/**
 * Wraps a pywebview API object: each answer goes through trBackendDeep, so the French texts of
 * the Python backend reach the page in the language of the interface (one place for every call).
 */
function translated(target) {
  return new Proxy(target, {
    get(obj, prop, receiver) {
      const value = Reflect.get(obj, prop, receiver);
      if (typeof value === "function") {
        return (...args) => {
          const out = value.apply(obj, args);
          return out && typeof out.then === "function" ? out.then((res) => trBackendDeep(res)) : trBackendDeep(out);
        };
      }
      if (value && typeof value === "object") return translated(value);
      return value;
    },
  });
}

/** The pywebview API (or one namespace of it, e.g. "systemclean.diskmap"), with translated answers. */
export function apiNs(ns) {
  const a = window.pywebview && window.pywebview.api;
  if (!ns) return a ? translated(a) : a;
  const parts = String(ns).split(".");
  let cur = a;
  for (const p of parts) {
    if (!cur) return null;
    cur = cur[p];
  }
  return cur && typeof cur === "object" ? translated(cur) : cur;
}

export function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
