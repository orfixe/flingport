// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"use strict";

const api = globalThis.browser ?? globalThis.chrome;
const DEFAULTS = { port: 47613, shareTabs: true, pauseAfterCast: true, keepRecent: true, askYoutube: true };
const YT_ORIGINS = ["https://www.youtube.com/*", "https://m.youtube.com/*", "https://music.youtube.com/*"];
const t = (k, ...s) => api.i18n.getMessage(k, s) || k;
const $ = (id) => document.getElementById(id);

// The first press only asks: this list is FlingPort's own too. True on the second one within 4 s.
function sure(b) {
  if (b.dataset.sure) {
    b.textContent = b.dataset.sure;
    delete b.dataset.sure;
    return true;
  }
  b.dataset.sure = b.textContent;
  b.textContent = t("clearSure");
  setTimeout(() => {
    if (!b.dataset.sure) return;
    b.textContent = b.dataset.sure;
    delete b.dataset.sure;
  }, 4000);
  return false;
}

for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
document.documentElement.lang = t("locale");
document.documentElement.dir = t("locale") === "ar" ? "rtl" : "ltr";

// ------------------------------------------------------------ connection

let connected = false;
async function check() {
  const r = await api.runtime.sendMessage({ type: "status" }).catch(() => null);
  const notify = $("notify");
  connected = !!(r && r.ok);
  $("state").className = `card ${connected ? "ok" : "bad"}`;
  let title, body = "";
  if (connected) {
    title = t("optConnected", r.version || "?", r.os || "", r.device ? r.device.name : t("noTv"));
    notify.checked = r.notify_track !== false;
  } else {                                 // the same three cases as in the popup
    const there = !!r && !r.offline;
    title = t(!there ? "offlineTitle" : r.code === "not_allowed" ? "notAllowedTitle" : "busyTitle");
    body = !there ? t("offlineBody") : r.busy || !r.error ? t("busyBody") : r.error;
  }
  notify.disabled = !connected;
  if ($("stateTitle").textContent !== title) $("stateTitle").textContent = title;
  if ($("stateBody").textContent !== body) $("stateBody").textContent = body;
  $("stateBody").hidden = !body;
}

function portValue() {
  const raw = $("port").value.trim();
  const n = Number(raw);
  return /^\d+$/.test(raw) && n >= 1024 && n <= 65535 ? n : null;
}

let saved = null;          // the port being saved: Enter, leaving the field and the button all mean the same press
async function savePort() {
  const n = portValue();
  if (n != null && n === saved) return;
  saved = n;
  setTimeout(() => { saved = null; }, 300);
  $("port").classList.toggle("invalid", n == null);
  $("portErr").hidden = n != null;
  $("portErr").textContent = n == null ? t("optPortBad") : "";
  if (n == null) return;
  await api.storage.local.set({ port: n });
  check();
}

// ------------------------------------------------------------ shortcuts

async function showKeys() {
  const table = $("keys");
  let cmds = [];
  try { cmds = (await api.commands.getAll()) || []; } catch (e) { cmds = []; }
  table.textContent = "";
  for (const c of cmds) {
    if (!c.description || c.name.startsWith("_")) continue;
    const tr = table.insertRow();
    tr.insertCell().textContent = c.description;
    const td = tr.insertCell();
    td.className = "key";
    if (c.shortcut) {
      const k = document.createElement("kbd");
      k.textContent = c.shortcut;
      td.appendChild(k);
    } else {
      td.textContent = t("optNoShortcut");
    }
  }
}

// Safari has no page to change them on, and chrome:// opened an error there
$("editKeys").hidden = /Safari\//.test(navigator.userAgent) && !/Chrome\//.test(navigator.userAgent);
$("editKeys").addEventListener("click", async () => {
  const ua = navigator.userAgent;
  try {
    if (api.commands.openShortcutSettings) {          // Firefox 137+
      await api.commands.openShortcutSettings();
      return;
    }
    if (!ua.includes("Firefox/")) {
      const page = ua.includes("Edg/") ? "edge://extensions/shortcuts"
        : ua.includes("OPR/") ? "opera://extensions/shortcuts"
        : ua.includes("YaBrowser/") ? "browser://extensions/shortcuts"
        : "chrome://extensions/shortcuts";
      await api.tabs.create({ url: page });
      return;
    }
  } catch (e) { /* fall through to the hint */ }
  $("keysHint").textContent = t(ua.includes("Firefox/") ? "optShortcutsFirefox" : "optShortcutsManual");
  $("keysHint").hidden = false;
});

// ------------------------------------------------------------ start

(async () => {
  const s = { ...DEFAULTS, ...(await api.storage.local.get(DEFAULTS)) };
  for (const k of ["shareTabs", "pauseAfterCast", "keepRecent"]) {
    const el = $(k);
    el.checked = !!s[k];
    el.addEventListener("change", async () => {
      await api.storage.local.set({ [k]: el.checked });
      if (k === "keepRecent" && !el.checked) await api.storage.local.set({ recent: [] });
    });
  }
  // the YouTube card: on = the setting and the browser's youtube.com permission (asked here)
  const yt = $("askYoutube");
  let granted = false;
  try { granted = await api.permissions.contains({ origins: YT_ORIGINS }); } catch (e) { granted = false; }
  yt.checked = granted && !!s.askYoutube;
  yt.addEventListener("change", async () => {
    if (yt.checked) {
      let ok = false;
      try { ok = await api.permissions.request({ origins: YT_ORIGINS }); } catch (e) { ok = false; }
      yt.checked = ok;
      await api.storage.local.set({ askYoutube: ok });
    } else {
      await api.storage.local.set({ askYoutube: false });
      try { await api.permissions.remove({ origins: YT_ORIGINS }); } catch (e) { /* kept: harmless */ }
    }
  });
  $("notify").addEventListener("change", async (e) => {
    const r = await api.runtime.sendMessage({ type: "action", body: { action: "notify_track", on: e.target.checked } })
      .catch(() => null);
    if (!r || !r.ok) check();
  });
  $("clearRecent").addEventListener("click", async (e) => {
    if (!sure(e.target)) return;
    const r = await api.runtime.sendMessage({ type: "clearRecent" }).catch(() => null);
    if (!r || !r.ok) { check(); return; }                 // not cleared: don't say it is
    e.target.disabled = true;
    e.target.textContent = t("cleared");
  });
  $("port").value = s.port;
  $("port").addEventListener("change", savePort);
  $("port").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.repeat) savePort(); });
  api.runtime.onMessage.addListener((m, _from, reply) => {         // background.js: a shortcut, while a number is typed?
    if (!m || m.type !== "typing?") return;
    reply(document.hasFocus() && document.activeElement === $("port"));
  });
  $("check").addEventListener("click", savePort);
  try { $("extId").textContent = new URL(api.runtime.getURL("")).host; } catch (e) { /* ignore */ }
  showKeys();
  check();
  // back from the browser's shortcuts page, or FlingPort has just been started: no need to reload this one
  window.addEventListener("focus", () => { showKeys(); check(); });
  setInterval(() => { if (!connected && !document.hidden) check(); }, 3000);
})();
