// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"use strict";

const api = globalThis.browser ?? globalThis.chrome;
const $ = (id) => document.getElementById(id);
const t = (key, ...subs) => api.i18n.getMessage(key, subs) || key;

let st = null;            // last /v1/status
let probe = null;         // this tab's player (resume point)
let probed = false;       // the first answer about the tab has come (until then: no "not a web page")
let volDragging = false;
let busyCast = false;

let recent = [];

function send(type, body) {
  return api.runtime.sendMessage({ type, body });
}

// ------------------------------------------------------------ i18n

for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
for (const el of document.querySelectorAll("[data-i18n-title]")) {
  const s = t(el.dataset.i18nTitle);
  el.title = s;
  el.setAttribute("aria-label", s);
}
for (const el of document.querySelectorAll("[data-i18n-aria]")) el.setAttribute("aria-label", t(el.dataset.i18nAria));
for (const el of document.querySelectorAll("[data-i18n-placeholder]")) el.placeholder = t(el.dataset.i18nPlaceholder);
const uiLang = (api.i18n.getUILanguage() || "").toLowerCase();
document.documentElement.lang = uiLang.startsWith("ru") ? "ru" : "en";
const guide = document.getElementById("guide");
if (guide && uiLang.startsWith("ru")) {
  guide.href = "https://github.com/orfixe/flingport/blob/main/docs/install-windows.ru.md";
}

// ------------------------------------------------------------ helpers

function clock(s) {
  if (s == null || !isFinite(s) || s < 0) return "0:00";
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const mm = h ? String(m).padStart(2, "0") : String(m);
  return (h ? `${h}:` : "") + `${mm}:${String(sec).padStart(2, "0")}`;
}

function hostOf(u) {
  try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return ""; }
}

async function act(body) {
  const r = await send("action", body);
  if (r && r.ok) render(r);
  else holdError(r && r.error);
  return r;
}

// What a press answered stays readable: the status, asked every second, has no error of its own
let heldUntil = 0;
function holdError(msg) {
  heldUntil = msg ? Date.now() + 6000 : 0;
  showError(msg);
}

function showError(msg) {
  const e = $("error");
  e.textContent = msg && msg !== "offline" ? msg : "";
  e.hidden = !e.textContent;
}

// ------------------------------------------------------------ render

function render(s) {
  if (!s || s.offline || !s.ok) {
    $("offline").hidden = false;
    $("main").hidden = true;
    return;
  }
  st = s;
  $("offline").hidden = true;
  $("main").hidden = false;
  // the app's "Animations" setting (older apps don't say: the system's own, see popup.css)
  if (s.motion !== undefined) document.documentElement.dataset.motion = s.motion ? "on" : "off";

  // now playing
  const m = s.media || {};
  const live = ["PLAYING", "PAUSED", "BUFFERING"].includes(m.state);
  $("now").hidden = !live;
  if (live) {
    if (m.image && $("art").getAttribute("src") !== m.image) $("art").src = m.image;
    if (!m.image) $("art").removeAttribute("src");
    $("art").parentElement.hidden = !m.image;          // no picture: no empty grey box either
    $("nowTitle").textContent = m.title || t("playing");
    $("nowSub").textContent = m.subtitle || m.app || "";
    const pct = m.elapsed && m.duration ? Math.min(100, (m.elapsed / m.duration) * 100) : 0;
    $("bar").style.width = `${pct}%`;
    $("progress").setAttribute("aria-valuenow", String(Math.round(pct)));
    $("progress").setAttribute("aria-valuetext", clock(m.elapsed));
    $("el").textContent = clock(m.elapsed);
    $("rem").textContent = m.duration && m.elapsed != null && m.duration > m.elapsed ? `−${clock(m.duration - m.elapsed)}` : "";
    const playing = m.state === "PLAYING" || m.state === "BUFFERING";
    $("icoPause").hidden = !playing;
    $("icoPlay").hidden = playing;
    $("prev").hidden = $("next").hidden = !s.yt_live;     // YouTube through the TV link
    $("progress").classList.toggle("seekable", !!(m.duration && m.elapsed != null));
  }

  // this tab
  renderTab();

  // volume: the Cast slider, next to what plays (the TV's own remote is in FlingPort's panel, not here)
  $("volRow").hidden = !live || (s.cast_volume != null && !s.cast_volume);
  if (!volDragging) {
    $("volume").disabled = s.volume == null;                    // not said yet: "…", not a made-up 50
    $("volume").value = s.volume ?? 0;
    $("volVal").textContent = s.volume ?? "…";
  }

  if (s.error || Date.now() > heldUntil) showError(s.error);

  // footer
  $("dot").classList.toggle("on", !!s.device);
  const sel = $("device");
  const want = JSON.stringify([s.devices, s.device && s.device.ip, s.scanning]);
  if (sel.dataset.sig !== want) {
    sel.dataset.sig = want;
    sel.textContent = "";
    if (!s.devices.length) {
      sel.add(new Option(s.scanning ? t("searching") : t("noDevice"), ""));
    }
    for (const d of s.devices) sel.add(new Option(d.name, d.ip, false, s.device && d.ip === s.device.ip));
    sel.add(new Option(t("rescan"), "__rescan"));
  }
}

function renderTab() {
  const tab = probe && probe.tab;
  $("tabTitle").textContent = tab ? (tab.title || tab.url) : probed ? t("notWebPage") : "";
  $("tabHost").textContent = tab ? hostOf(tab.url) : "";
  // the page's only player is another site's (a YouTube video in an article): that video goes
  const emb = $("tabEmbed");
  emb.textContent = tab && probe.embedded ? t("embeddedVideo", hostOf(probe.embedded)) : "";
  emb.hidden = !emb.textContent;
  const btn = $("castTab");
  btn.disabled = !tab || busyCast || !(st && st.device);
  const resume = probe && probe.resume;
  const linkAt = probe && !resume && !(probe.media && probe.media.time > 0) ? probe.linkStart : null;
  $("castLabel").textContent = busyCast ? t("casting")
    : resume ? t("resumeAt", clock(resume))
    : linkAt ? t("castFrom", clock(linkAt))
    : (st && st.panel === "casting") ? t("castTabInstead") : t("castTab");
  const start = $("castStart");
  start.hidden = !tab || !(resume || linkAt);
  start.disabled = btn.disabled;
  for (const b of $("recentList").children) b.disabled = busyCast || !(st && st.device);
  const why = $("castWhy");
  why.textContent = !probed ? ""
    : !tab ? t("openVideoPage")
    : (st && !st.device) ? (st.scanning ? t("searching") : (st.devices || []).length ? t("pickTv") : t("noTvHint"))
    : (st && !st.catt) ? t("needCatt") : "";
  why.hidden = !why.textContent;
}

// ------------------------------------------------------------ wiring

document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || b.disabled) return;
  if (b.dataset.act === "seek") act({ action: "seek", seconds: Number(b.dataset.sec) });
  else if (b.dataset.act) {
    // Firefox drops the message if the popup closes before the background answers.
    act({ action: b.dataset.act }).finally(() => {
      if (b.dataset.act === "open_panel") window.close();
    });
  }
});

async function castWith(type, body) {
  busyCast = true;
  renderTab();
  const r = await send(type, body);
  busyCast = false;
  if (r && r.ok) render(r);
  else holdError(r && r.error);
  renderTab();
  loadRecent();
}

$("castTab").addEventListener("click", () => castWith("castTab", { mode: "auto" }));
$("castStart").addEventListener("click", () => castWith("castTab", { mode: "start" }));

// click on the progress bar = jump there (the app only knows relative seeks)
function seekTo(ratio) {
  const m = st && st.media;
  if (!m || !m.duration || m.elapsed == null) return;
  const target = Math.max(0, Math.min(1, ratio)) * m.duration;
  const delta = Math.round(target - m.elapsed);
  if (Math.abs(delta) >= 2) act({ action: "seek", seconds: Math.max(-3600, Math.min(3600, delta)) });
}

$("progress").addEventListener("click", (e) => {
  const box = e.currentTarget.getBoundingClientRect();
  seekTo((e.clientX - box.left) / box.width);
});
$("progress").addEventListener("keydown", (e) => {
  const m = st && st.media;
  if (!m || !m.duration || m.elapsed == null) return;
  if (e.key === "ArrowLeft") { e.preventDefault(); act({ action: "seek", seconds: -30 }); }
  else if (e.key === "ArrowRight") { e.preventDefault(); act({ action: "seek", seconds: 30 }); }
  else if (e.key === "Home") { e.preventDefault(); seekTo(0); }
  else if (e.key === "End") { e.preventDefault(); seekTo(1); }
});

// ------------------------------------------------------------ recent casts

function renderRecent() {
  const box = $("recentBox"), list = $("recentList");
  box.hidden = !recent.length;
  list.textContent = "";
  for (const item of recent) {
    const b = document.createElement("button");
    b.className = "row recent";
    b.title = item.url;
    const title = document.createElement("span");
    title.className = "rtitle";
    title.textContent = item.title || item.url;
    const host = document.createElement("span");
    host.className = "muted small rhost";
    host.textContent = hostOf(item.url);
    b.append(title, host);
    b.disabled = busyCast || !(st && st.device);
    b.addEventListener("click", () => castWith("castUrl", { url: item.url, title: item.title }));
    list.appendChild(b);
  }
}

async function loadRecent() {
  const r = await send("recent").catch(() => null);
  recent = r && r.keep && Array.isArray(r.recent) ? r.recent : [];
  renderRecent();
}

$("clearRecent").addEventListener("click", async (e) => {
  e.preventDefault();          // don't toggle the <details>
  e.stopPropagation();
  await send("clearRecent");
  recent = [];
  renderRecent();
});

$("volume").addEventListener("input", (e) => {
  volDragging = true;
  $("volVal").textContent = e.target.value;
});
$("volume").addEventListener("change", async (e) => {
  await act({ action: "volume", level: Number(e.target.value) });
  volDragging = false;
});

$("device").addEventListener("change", (e) => {
  const v = e.target.value;
  if (v === "__rescan") act({ action: "rescan" });
  else if (v) act({ action: "select_device", ip: v });
  e.target.dataset.sig = "";
});

$("opts").addEventListener("click", () => api.runtime.openOptionsPage());
$("retry").addEventListener("click", tick);

// keyboard: Space = play/pause, ←/→ = ±30 s (not while typing)
document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, select") || e.target.closest("#progress")) return;
  const casting = st && st.panel === "casting";
  if (e.target.closest("details > summary") && (e.code === "Space" || e.key === "Enter")) return;
  if (e.code === "Space" && casting) { e.preventDefault(); act({ action: "play_pause" }); }
  else if (e.key === "ArrowLeft" && casting) act({ action: "seek", seconds: -30 });
  else if (e.key === "ArrowRight" && casting) act({ action: "seek", seconds: 30 });
  else if ((e.key === "n" || e.key === "N") && st && st.yt_live) act({ action: "next" });
  else if ((e.key === "p" || e.key === "P") && st && st.yt_live) act({ action: "prev" });
});

// shortcut label from the browser's own settings
api.commands?.getAll?.().then((cmds) => {
  const c = (cmds || []).find((x) => x.name === "cast-tab");
  $("castKey").textContent = c && c.shortcut ? c.shortcut : "";
}).catch(() => {});

// ------------------------------------------------------------ polling

async function tick() {
  try { render(await send("status")); } catch (e) { render(null); }
}

// the one-line offer: "Offer to cast YouTube videos — Turn on" (asks the browser for youtube.com)
const YT_ORIGINS = ["https://www.youtube.com/*", "https://m.youtube.com/*", "https://music.youtube.com/*"];
(async () => {
  const s = await send("ytAllowed").catch(() => null);
  $("ytOffer").hidden = !s || s.allowed || s.ytOfferDismissed;
})();
$("ytOfferOn").addEventListener("click", async () => {
  let ok = false;
  try { ok = await api.permissions.request({ origins: YT_ORIGINS }); } catch (e) { ok = false; }
  if (ok) await api.storage.local.set({ askYoutube: true });
  $("ytOffer").hidden = ok;
});
$("ytOfferNo").addEventListener("click", async () => {
  await api.storage.local.set({ ytOfferDismissed: true });
  $("ytOffer").hidden = true;
});

(async () => {
  send("reportTab");
  // the app's answer first: reading the page's player may take a couple of seconds on heavy pages
  const probing = send("probe").catch(() => null).then((p) => { probe = p; probed = true; renderTab(); });
  await tick();
  await probing;
  loadRecent();
  setInterval(tick, 1000);
  setInterval(async () => { probe = await send("probe").catch(() => probe); renderTab(); }, 4000);
})();
