/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X
 */
/**
 * Hub Accueil System — Filament Void Glow (dash-prop · gauge-card).
 * Legacy cyber Accueil (Throughput / density-map) removed.
 * Accueil perso CPU/RAM/GPU — pas de kicker « · Void Glow ».
 */
import { locale, t, trBackend } from "./i18n.js";
import { apiNs } from "./_hub_util.js";

const SHOW_VIEW = () => window.HubSysteme?.showView || window.HubShell?.showView;

function moduleCatalog() {
  return [
    { id: "systemclean", label: "SystemClean", desc: t("modSystemCleanDesc"), ico: "⌫" },
    { id: "diskmap", label: "DiskMap", desc: t("modDiskMapDesc"), ico: "▤" },
    { id: "ramcleaner", label: "RamCleaner", desc: t("modRamCleanerDesc"), ico: "▣" },
    { id: "processhub", label: "ProcessHub", desc: t("modProcessHubDesc"), ico: "⚡" },
    { id: "uninstx", label: "UninstX", desc: t("modUninstXDesc"), ico: "⊟" },
    { id: "sysinspect", label: "SysInspect", desc: t("modSysInspectDesc"), ico: "◎" },
    { id: "admin", label: t("navAdmin"), desc: t("modAdminDesc"), ico: "⚙" },
  ];
}
const ICO = {
  systemclean: "⌫",
  diskmap: "▤",
  ramcleaner: "▣",
  processhub: "⚡",
  uninstx: "⊟",
  sysinspect: "◎",
  admin: "⚙",
};

const HISTORY = 60;
const ARC_LEN = 141.37;

let metricsUrl = "";
let tickTimer = null;
let bbTimer = null;
let bbLast = null;
const BB_POLL_MS = 15000;
const BB_TEMPS = ["cpu", "gpu", "disque", "acpi"];
let clockTimer = null;
const hist = { cpu: [], ram: [], gpu: [], netUp: [], netDown: [] };
let peakDn = 0;
let peakUp = 0;
let lastNet = null;
let lastTs = null;

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function api() {
  return apiNs();
}

function el(id) {
  return document.getElementById(id);
}

function gaugeCard(kind, lab) {
  return `
  <article class="gauge-card" id="g-${kind}" style="--gc:var(--ok,#3dd68c)">
    <div class="arc-wrap">
      <svg viewBox="0 0 120 70" aria-hidden="true">
        <path class="trk" d="M15 58 A45 45 0 0 1 105 58"/>
        <path class="arc" id="${kind}Arc" d="M15 58 A45 45 0 0 1 105 58"
          stroke-dasharray="${ARC_LEN}" stroke-dashoffset="${ARC_LEN}"/>
      </svg>
      <span class="val" id="${kind}Val">—</span>
    </div>
    <div class="g-meta">
      <p class="lab">${lab}</p>
      <p class="name" id="${kind}Name">—</p>
      <p class="sub" id="${kind}Sub">—</p>
      <p class="temp" id="${kind}Temp" hidden><span class="t-dot"></span><span class="t-txt"></span></p>
      <svg class="spark-mini" id="${kind}Spark" viewBox="0 0 120 32" aria-hidden="true">
        <path class="area" d=""/>
        <polyline class="ln" points=""/>
      </svg>
    </div>
  </article>`;
}

function metricsMarkup() {
  return `
  <div class="hub-dash-root">
    <header class="hub-page-header hub-dash-head">
      <div>
        <h1>${esc(t("dashTitle"))}</h1>
        <p>${esc(t("dashBlurb"))}</p>
      </div>
      <div class="hub-dash-live">
        <time id="clock">—</time>
        <span class="live-pill off" id="livePill"><i></i> ${esc(t("dashOff"))}</span>
      </div>
    </header>

    <div class="dash-prop">
      <section class="gauges-block" aria-label="${esc(t("dashGaugesAria"))}">
        <div class="gauges">
          ${gaugeCard("cpu", "CPU")}
          ${gaugeCard("ram", "RAM")}
          ${gaugeCard("gpu", "GPU")}
        </div>
      </section>
      <section class="mid-row" aria-label="${esc(t("dashMidAria"))}">
        <article class="kpi kpi-up">
          <small>${esc(t("dashUptime"))}</small>
          <b id="uptime">—</b>
          <em id="hostname">${esc(t("dashHost"))}</em>
          <span class="since" id="since">—</span>
        </article>
        <article class="kpi">
          <small>${esc(t("dashProcs"))}</small>
          <b id="procCount">—</b>
          <em>${esc(t("dashProcsEm"))}</em>
        </article>
        <article class="kpi kpi-bb" id="bbCard" hidden>
          <small><span class="bb-dot" aria-hidden="true"></span>BlackBox</small>
          <b id="bbState">—</b>
          <em id="bbIncident"></em>
          <span class="bb-temps" id="bbTemps" hidden></span>
          <button type="button" class="hub-btn bb-open" id="bbOpen">${esc(t("bbOpen"))}</button>
        </article>
      </section>
      <section class="bottom-row" aria-label="${esc(t("dashBottomAria"))}">
        <article class="kpi kpi-net">
          <small><span class="live-dot"></span>${esc(t("dashTrafficLive"))}</small>
          <div class="net-live">
            <div class="rate dn">↓ <b id="netDn">0</b><span>KB/s</span></div>
            <div class="rate up">↑ <b id="netUp">0</b><span>KB/s</span></div>
          </div>
          <p class="net-peak" id="netPeak">${esc(t("dashPeak", { dn: "—", up: "—" }))}</p>
          <svg class="net-spark" id="netSpark" viewBox="0 0 120 36" aria-hidden="true">
            <path class="area-dn" d=""/>
            <polyline class="ln-dn" points=""/>
            <path class="area-up" d=""/>
            <polyline class="ln-up" points=""/>
          </svg>
        </article>
        <article class="kpi kpi-disk">
          <div class="disk-head">
            <small>${esc(t("dashDisks"))}</small>
            <b class="count" id="diskCount">—</b>
          </div>
          <div class="disk-stack" id="diskStack">
            <div class="disk-empty">${esc(t("dashDisksLoading"))}</div>
          </div>
        </article>
      </section>
    </div>

    <section class="hub-dash-modules" aria-label="${esc(t("dashQuickAria"))}">
      <h2 class="hub-section-title sec">${esc(t("dashModules"))}</h2>
      <div class="mods" id="tileGrid"></div>
      <p class="hub-status" id="dashStatus"></p>
    </section>
  </div>`;
}

function fmtUptime(s) {
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return t("uptimeDays", { d, h });
  return t("uptimeHours", { h, m });
}

function push(key, val) {
  hist[key].push(val == null || Number.isNaN(val) ? 0 : Number(val));
  while (hist[key].length > HISTORY) hist[key].shift();
}

function levelTone(pct) {
  if (pct < 45) return { cls: "ok", color: "#3dd68c" };
  if (pct < 75) return { cls: "warn", color: "#e0a84a" };
  if (pct < 90) return { cls: "hot", color: "#e07020" };
  return { cls: "crit", color: "#e03545" };
}

function setGauge(kind, pct, name, sub, tempC) {
  const tone = levelTone(pct);
  const card = el(`g-${kind}`);
  if (card) {
    card.className = `gauge-card ${tone.cls}`;
    card.style.setProperty("--gc", tone.color);
  }
  const arc = el(`${kind}Arc`);
  if (arc) {
    const offset = ARC_LEN * (1 - Math.min(100, Math.max(0, pct)) / 100);
    arc.style.stroke = tone.color;
    arc.setAttribute("stroke-dashoffset", String(offset));
  }
  if (el(`${kind}Val`)) el(`${kind}Val`).textContent = `${Math.round(pct)}%`;
  if (el(`${kind}Name`)) el(`${kind}Name`).textContent = name || "—";
  if (el(`${kind}Sub`)) el(`${kind}Sub`).textContent = sub || "—";
  const temp = el(`${kind}Temp`);
  if (temp) {
    if (tempC != null && Number.isFinite(tempC)) {
      temp.hidden = false;
      temp.style.setProperty("--tc", tone.color);
      const t = temp.querySelector(".t-txt");
      if (t) t.textContent = `${Math.round(tempC)}°C`;
    } else {
      temp.hidden = true;
    }
  }
  drawSpark(kind, hist[kind], tone.color);
}

function drawSpark(kind, data, color) {
  const svg = el(`${kind}Spark`);
  if (!svg || !data || data.length < 2) return;
  const w = 120;
  const h = 32;
  const pts = data.map((v, i) => {
    const x = (i / (data.length - 1)) * w;
    const y = h - (Math.min(100, v) / 100) * (h - 4) - 2;
    return [x, y];
  });
  const ln = pts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const area =
    `M0,${h} ` +
    pts.map((p) => `L${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ") +
    ` L${w},${h} Z`;
  const path = svg.querySelector(".area");
  const poly = svg.querySelector(".ln");
  if (path) {
    path.setAttribute("d", area);
    path.style.fill = color;
  }
  if (poly) {
    poly.setAttribute("points", ln);
    poly.style.stroke = color;
  }
}

function drawNetSpark() {
  const svg = el("netSpark");
  if (!svg) return;
  const dn = hist.netDown;
  const up = hist.netUp;
  if (dn.length < 2) return;
  const w = 120;
  const h = 36;
  const max = Math.max(1, ...dn, ...up, peakDn, peakUp);
  function series(arr) {
    return arr.map((v, i) => {
      const x = (i / (arr.length - 1)) * w;
      const y = h - (Math.min(max, v) / max) * (h - 4) - 2;
      return [x, y];
    });
  }
  const pd = series(dn);
  const pu = series(up);
  const area = (pts) =>
    `M0,${h} ` + pts.map((p) => `L${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ") + ` L${w},${h} Z`;
  const ln = (pts) => pts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  svg.querySelector(".area-dn")?.setAttribute("d", area(pd));
  svg.querySelector(".ln-dn")?.setAttribute("points", ln(pd));
  svg.querySelector(".area-up")?.setAttribute("d", area(pu));
  svg.querySelector(".ln-up")?.setAttribute("points", ln(pu));
}

function renderDisks(disks) {
  const stack = el("diskStack");
  const count = el("diskCount");
  if (!stack) return;
  const rows = Array.isArray(disks) ? disks : [];
  if (count) count.textContent = t("dashDiskCount", { n: rows.length });
  if (!rows.length) {
    stack.innerHTML = `<div class="disk-empty">${esc(t("dashDisksEmpty"))}</div>`;
    return;
  }
  stack.innerHTML = rows
    .slice(0, 8)
    .map((d) => {
      const pct = Math.round(d.percent ?? d.used_percent ?? 0);
      let cls = "ok";
      if (pct >= 90) cls = "crit";
      else if (pct >= 75) cls = "warn";
      if (d.bus === "USB" || d.kind === "removable") cls += " usb";
      const letter = esc((d.device || d.mount || d.letter || "?").replace(/\\+$/, ""));
      const title = esc(d.label || d.name || letter);
      return `<div class="drow ${esc(cls)}"><span class="ltr">${letter}</span><div class="dbar" title="${title}"><i style="width:${esc(pct)}%"></i></div><span class="pct">${esc(pct)}%</span></div>`;
    })
    .join("");
}

function apply(data) {
  const cpu = data.cpu || {};
  const ram = data.ram || {};
  const gpu = data.gpu || {};
  const load = data.load || {};
  const cpuPct = Number(cpu.percent ?? load.score ?? 0);
  const ramPct = Number(ram.percent ?? 0);
  const gpuAvail = !!gpu.available;
  const gpuPct = gpuAvail ? Number(gpu.load_percent ?? 0) : 0;

  push("cpu", cpuPct);
  push("ram", ramPct);
  push("gpu", gpuPct);

  const cores = `${cpu.cores_physical || "?"}c / ${cpu.cores_logical || "?"}t`;
  const loadLabel = (load.label || "").toUpperCase() || "—";
  setGauge("cpu", cpuPct, cpu.model || "CPU", `${cores} · ${loadLabel}`, cpu.temp_c ?? cpu.temperature);
  setGauge(
    "ram",
    ramPct,
    `${ram.used_gb ?? "—"} / ${ram.total_gb ?? "—"} ${t("unitGB")}`,
    "working set",
    null
  );
  setGauge(
    "gpu",
    gpuPct,
    gpu.name || "GPU",
    gpuAvail
      ? `VRAM ${gpu.memory_used_mb ?? "—"}/${gpu.memory_total_mb ?? "—"} MB`
      : trBackend(data.degraded?.gpu_note) || "N/A",
    gpu.temp_c ?? gpu.temperature
  );

  if (el("procCount")) el("procCount").textContent = (data.procs ?? 0).toLocaleString(locale());
  if (el("uptime")) el("uptime").textContent = fmtUptime(data.uptime_sec ?? 0);
  if (el("hostname")) el("hostname").textContent = data.hostname || t("dashHost");
  if (el("since")) {
    const boot = data.boot_time || data.boot_iso || "";
    el("since").textContent = boot ? `boot ${boot}` : (data.os || "—");
  }

  let downKb = 0;
  let upKb = 0;
  const net = data.network || {};
  const ts = data.ts || Date.now() / 1000;
  if (lastNet && lastTs) {
    const dt = Math.max(ts - lastTs, 1e-3);
    downKb = Math.max(0, (net.bytes_recv - lastNet.bytes_recv) / dt / 1024);
    upKb = Math.max(0, (net.bytes_sent - lastNet.bytes_sent) / dt / 1024);
  }
  lastNet = net;
  lastTs = ts;
  peakDn = Math.max(peakDn, downKb);
  peakUp = Math.max(peakUp, upKb);
  push("netDown", downKb);
  push("netUp", upKb);
  if (el("netDn")) el("netDn").textContent = downKb.toFixed(0);
  if (el("netUp")) el("netUp").textContent = upKb.toFixed(0);
  if (el("netPeak")) el("netPeak").textContent = t("dashPeak", {
    dn: peakDn.toFixed(0),
    up: peakUp.toFixed(0),
  });
  drawNetSpark();
  renderDisks(data.disk || []);

  if (el("livePill")) {
    el("livePill").classList.remove("off");
    el("livePill").innerHTML = `<i></i> ${esc(t("dashLive"))}`;
  }
}

function offline() {
  if (el("livePill")) {
    el("livePill").classList.add("off");
    el("livePill").innerHTML = `<i></i> ${esc(t("dashOff"))}`;
  }
}

async function resolveMetricsUrl() {
  const a = api();
  try {
    if (a?.dashboard?.get_metrics_url) {
      const res = await a.dashboard.get_metrics_url();
      if (res?.ok && res.url) return String(res.url);
    }
  } catch (_) {}
  try {
    if (window.PC_COMMAND_METRICS_URL) return String(window.PC_COMMAND_METRICS_URL);
  } catch (_) {}
  return "";
}

async function tick() {
  if (!metricsUrl) {
    offline();
    return;
  }
  try {
    const res = await fetch(metricsUrl, { cache: "no-store" });
    if (!res.ok) throw new Error("bad");
    apply(await res.json());
  } catch {
    offline();
  }
}

function clock() {
  const c = el("clock");
  if (c) c.textContent = new Date().toLocaleTimeString(locale(), { hour12: false });
}

async function mountTiles() {
  const a = api();
  const fallback = moduleCatalog();
  let modules = [];
  try {
    if (a?.dashboard?.list_modules) {
      const res = await a.dashboard.list_modules();
      modules = (res && res.modules) || [];
    }
  } catch (_) {}
  if (!modules.length) modules = fallback;
  else {
    modules = modules.map((m) => {
      const catalog = fallback.find((f) => f.id === m.id);
      return {
        ...m,
        ico: ICO[m.id] || m.ico || "▪",
        // Prefer i18n catalog when present (backend list_modules is FR-only).
        desc: catalog?.desc || m.desc || "",
        label: catalog?.label || m.label || m.id,
      };
    });
  }
  const tiles = el("tileGrid");
  if (!tiles) return;
  tiles.innerHTML = modules
    .map(
      (m) => `
      <button type="button" class="tile" data-open="${esc(m.id)}">
        <span class="tile-k">${esc(m.ico || "▪")}</span>
        <strong>${esc(m.label)}</strong>
        <span class="tile-b">${esc(m.desc || "")}</span>
        <span class="go">${esc(t("dashOpen"))}</span>
        <span class="fil"></span>
      </button>`
    )
    .join("");
  tiles.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-open]");
    if (!btn) return;
    const id = btn.getAttribute("data-open");
    const open = SHOW_VIEW();
    if (id && typeof open === "function") open(id);
  });
}

function bbAgo(ms) {
  const min = Math.max(1, Math.round(ms / 60000));
  if (min < 60) return t("bbAgoMin", { n: min });
  const h = Math.round(min / 60);
  if (h < 48) return t("bbAgoHour", { n: h });
  return t("bbAgoDay", { n: Math.round(h / 24) });
}

function renderBlackBox() {
  const card = el("bbCard");
  const d = bbLast;
  if (!card || !d) return;
  card.hidden = false;
  card.closest(".mid-row")?.classList.add("has-bb");
  card.dataset.state = d.recorder;
  const now = Date.now();
  let state;
  if (d.recorder === "recording") state = t("bbRecording");
  else if (d.recorder === "silent") state = t("bbSilent", { ago: bbAgo(now - (d.lastSample || now)) });
  else if (d.recorder === "stopped") state = t("bbStopped");
  else state = d.installed ? t("bbAbsent") : t("bbNotInstalled");
  el("bbState").textContent = state;
  const inc = d.lastIncident;
  el("bbIncident").textContent =
    d.recorder === "absent" ? "" : inc ? t("bbLastIncident", { kind: t(`bbKind_${inc.kind}`), ago: bbAgo(now - inc.t), n: d.reports }) : t("bbNoIncident");
  const parts = [];
  for (const kind of BB_TEMPS) {
    const values = (d.temps || []).filter((x) => x.kind === kind).map((x) => x.c);
    if (values.length) parts.push(`${t(`bbTemp_${kind}`)} ${Math.round(Math.max(...values))}°C`);
  }
  const temps = el("bbTemps");
  temps.hidden = d.recorder !== "recording" || parts.length === 0;
  temps.textContent = parts.join(" · ");
  const btn = el("bbOpen");
  btn.disabled = !d.installed;
  btn.title = d.installed ? "" : t("bbNotFound");
}

async function tickBlackBox() {
  const a = api();
  if (document.hidden || !a || !a.dashboard || !a.dashboard.get_blackbox) return;
  try {
    const res = await a.dashboard.get_blackbox();
    if (res && res.ok) {
      bbLast = res;
      renderBlackBox();
    }
  } catch {
    /* bridge busy — next tick */
  }
}

async function openBlackBox() {
  const a = api();
  if (!a || !a.dashboard || !a.dashboard.open_blackbox) return;
  const res = await a.dashboard.open_blackbox();
  const status = el("dashStatus");
  if (status && (!res || !res.ok)) status.textContent = (res && res.error) || t("bbNotFound");
}

export function unmount() {
  if (bbTimer) {
    clearInterval(bbTimer);
    bbTimer = null;
  }
  bbLast = null;
  if (tickTimer) {
    clearInterval(tickTimer);
    tickTimer = null;
  }
  if (clockTimer) {
    clearInterval(clockTimer);
    clockTimer = null;
  }
  metricsUrl = "";
  lastNet = null;
  lastTs = null;
  peakDn = 0;
  peakUp = 0;
  for (const k of Object.keys(hist)) hist[k] = [];
}

export async function mount(root) {
  unmount();
  root.innerHTML = metricsMarkup();
  const status = el("dashStatus");
  if (status) status.textContent = t("dashStatus");
  await mountTiles();
  el("bbOpen")?.addEventListener("click", openBlackBox);
  void tickBlackBox();
  bbTimer = setInterval(tickBlackBox, BB_POLL_MS);
  clock();
  clockTimer = setInterval(clock, 1000);
  metricsUrl = await resolveMetricsUrl();
  await tick();
  tickTimer = setInterval(tick, 1000);
}
