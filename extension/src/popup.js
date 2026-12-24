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
let shared = false;       // the recent list is FlingPort's, not this browser's
// What this popup needs of the background and of FlingPort (BROWSER_API in background.js)
const BROWSER_API = 1;
let stale = false;        // the background is older than this popup: it runs from before an update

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
// The language of the texts themselves: the browser's own may be one the extension doesn't speak
document.documentElement.lang = t("locale");
document.documentElement.dir = t("locale") === "ar" ? "rtl" : "ltr";
const guide = document.getElementById("guide");
if (guide) {
  guide.href = "https://github.com/orfixe/flingport/blob/main/docs/install"
    + (navigator.userAgent.includes("Windows") ? "-windows" : "") + (t("locale") === "ru" ? ".ru" : "") + ".md";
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

// Every press names the TV this window shows: another one may have been chosen in FlingPort since the last status
const shownTv = () => (st && st.device ? st.device.ip : "");

let pressed = 0;
let acting = 0;           // presses not answered yet: a status asked before them would show what was before
async function act(body, tv = shownTv()) {
  acting++; pressed++;
  let r = null;
  try { r = await send("action", { ...body, tv }); } catch (e) { /* the background is gone: said below */ } finally { acting--; }
  if (r && (r.ok || r.offline || r.busy)) render(r);
  else holdError((r && r.error) || t("busyTitle"));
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
  const text = msg && msg !== "offline" ? msg : "";
  if (e.textContent === text) return;               // asked every second: a screen reader says it once
  e.textContent = text;
  e.hidden = !text;
  if (text) e.scrollIntoView({ block: "nearest" });
}

// ------------------------------------------------------------ render

function render(s) {
  if (!s || s.offline || !s.ok) {
    const there = !!s && !s.offline;             // it runs, but hangs or answers with an error
    $("offTitle").textContent = t(!there ? "offlineTitle" : s.code === "not_allowed" ? "notAllowedTitle" : "busyTitle");
    $("offBody").textContent = !there ? t("offlineBody") : s.busy || !s.error ? t("busyBody") : s.error;
    $("guide").hidden = there;
    $("offline").hidden = false;
    $("main").hidden = true;
    keepFocus();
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
    $("nowTitle").textContent = $("nowTitle").title = m.title || t("playing");
    $("nowSub").textContent = $("nowSub").title = m.subtitle || m.app || "";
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
    const timed = !!(m.duration && m.elapsed != null);
    $("progress").classList.toggle("seekable", timed);
    $("progress").hidden = !timed;                        // a live stream has no place to jump to
    $("times").hidden = m.elapsed == null;
    for (const b of document.querySelectorAll('[data-act="seek"]')) b.hidden = !timed;
  }

  // this tab, the page's videos, the queue
  renderTab();
  renderVideos();
  renderQueue();
  renderRecent();
  renderVersions();

  // volume: the Cast slider, next to what plays (the TV's own remote is in FlingPort's panel, not here)
  $("volRow").hidden = !live || (s.cast_volume != null && !s.cast_volume);
  if (!volDragging) {
    $("volume").disabled = s.volume == null;                    // not said yet: "…", not a made-up 50
    $("volume").value = s.volume ?? 0;
    $("volVal").textContent = s.volume ?? "…";
    volFill();
  }

  if (s.error || Date.now() > heldUntil) showError(s.error);

  // footer
  $("dot").classList.toggle("on", !!s.device && s.device.online !== false);
  const sel = $("device");
  const want = JSON.stringify([s.devices, s.device && s.device.ip, s.scanning]);
  if (sel.dataset.sig !== want) {
    sel.dataset.sig = want;
    sel.textContent = "";
    if (!s.devices.length) {
      sel.add(new Option(s.scanning ? t("searching") : t("noDevice"), ""));
    }
    // a TV chosen and gone from the list, or none chosen: said, or the first one would look chosen
    if (s.devices.length && !s.devices.some((d) => s.device && d.ip === s.device.ip)) {
      sel.add(new Option(s.device ? s.device.name : t("noTv"), "", true, true));
    }
    for (const d of s.devices) {
      const own = !!s.device && d.ip === s.device.ip;          // the chosen one: its dot and the line below say it
      sel.add(new Option(d.online === false && !own ? `${d.name} · ${t("tvSilentShort")}` : d.name, d.ip, false, own));
    }
    sel.add(new Option(t("rescan"), "__rescan"));
    sel.title = s.device ? s.device.name : "";
  }
  keepFocus();
}

// A key that goes away (cleared, dismissed, nothing plays any more) takes the keyboard's place with it, and
// Tab would start from the top: the place goes to the main key instead.
let focused = null;
document.addEventListener("focusin", (e) => { focused = e.target; });
document.addEventListener("focusout", (e) => { if (e.relatedTarget) focused = null; });
function keepFocus() {
  if (!focused || (document.activeElement !== document.body && document.activeElement.offsetHeight)) return;
  if (focused.isConnected && focused.offsetHeight) return;        // there, only switched off for a moment
  const next = [$("castTab"), $("device"), $("retry")].find((e) => e.offsetHeight && !e.disabled);
  if (next) next.focus();
}

function renderTab() {
  const tab = probe && probe.tab;
  $("tabTitle").textContent = tab ? (tab.title || tab.url) : probed ? t("notWebPage") : "";
  $("tabTitle").title = tab ? $("tabTitle").textContent : "";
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
  fitKey();
  const start = $("castStart");
  start.hidden = !tab || !(resume || linkAt);
  start.disabled = btn.disabled;
  $("queueTab").hidden = !tab || !queueHere() || !st.device;
  $("queueTab").disabled = btn.disabled;
  const why = $("castWhy");
  why.textContent = st && st.device && st.device.online === false ? tvSilent(st.device)
    : !probed ? ""
    : !tab ? t("openVideoPage")
    : (st && !st.device) ? (st.scanning ? t("searching") : (st.devices || []).length ? t("pickTv") : t("noTvHint"))
    : (st && !st.catt) ? t("needCatt") : "";
  why.hidden = !why.textContent;
  // looking for a TV isn't a fault; and a missing one can be looked for again right here
  const looking = !!st && !!st.scanning;
  why.classList.toggle("muted", looking && !!tab && !st.device);
  $("lookAgain").hidden = looking || !probed || !tab || !st
    || !(st.device ? st.device.online === false : !(st.devices || []).length);
}
$("lookAgain").addEventListener("click", () => act({ action: "rescan" }));

// The shortcut is written on the key only where the words leave it room; the tooltip always has it
let shortcut = "";
function fitKey() {
  const label = $("castLabel"), kbd = $("castKey");
  const sig = `${label.textContent}|${shortcut}`;
  $("castTab").title = shortcut;
  if (!label.offsetHeight || kbd.dataset.sig === sig) return;      // not shown yet, or nothing new
  kbd.dataset.sig = sig;
  kbd.textContent = shortcut;
  kbd.hidden = !shortcut;
  const line = parseFloat(getComputedStyle(label).lineHeight) || 18;
  if (label.offsetHeight > line * 1.5 || kbd.offsetHeight > line * 1.5) kbd.hidden = true;
}

const WHY = ["no_network", "other_network", "vpn", "vpn_or_off", "off"];      // fling_nettv.why_silent
function tvSilent(d) {
  return t("tvSilent", d.name) + (WHY.includes(d.why) ? ` ${t(`why_${d.why}`)}` : "");
}

const can = (what) => !!st && Array.isArray(st.features) && st.features.includes(what);
const queueHere = () => !stale && can("queue") && !!st.queue;      // null: this TV has none

// One quiet line, and only when something is missing because of it. The Mac app has no queue yet at
// any version: "update" would be no help there.
function renderVersions() {
  const extOld = stale || (st && st.browser_api > BROWSER_API);
  const appOld = !extOld && !!st && st.os !== "macOS" && !can("queue");
  $("versions").hidden = !extOld && !appOld;
  $("versionsText").textContent = extOld ? t("needNewExt") : appOld ? t("needNewApp") : "";
  $("restartExt").hidden = !extOld;
}
$("restartExt").addEventListener("click", () => api.runtime.reload());

// ------------------------------------------------------------ lists: videos, queue, recent

const ICONS = {
  add: "M12 5v14M5 12h14", up: "m6 14 6-6 6 6", down: "m6 10 6 6 6-6", remove: "M6 6l12 12M18 6 6 18",
};
function mini(name, title, on) {
  const NS = "http://www.w3.org/2000/svg";
  const b = document.createElement("button");
  b.className = "mini";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.dataset.key = name;
  const svg = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  p.setAttribute("d", ICONS[name]);
  svg.append(p);
  b.append(svg);
  b.addEventListener("click", on);
  return b;
}

// A row: the name and a line under it, pressed as one button (on: null — not a button), then small ones.
function item(title, sub, tip, on, ...buttons) {
  const row = document.createElement("div");
  row.className = "item";
  const what = document.createElement(on ? "button" : "div");
  what.className = "what";
  what.title = tip;
  if (on) { what.dataset.key = "what"; what.addEventListener("click", on); }
  for (const [cls, text] of [["name", title], ["sub", sub]]) {
    if (!text) continue;
    const s = document.createElement("span");
    s.className = cls;
    s.dir = "auto";
    s.textContent = text;
    what.append(s);
  }
  row.append(what, ...buttons);
  return row;
}

// The status comes every second: a list is built again only when something in it has changed, and the
// keyboard stays on the button it was on (moving an item up takes several presses).
function fill(list, sig, rows) {
  const s = JSON.stringify(sig);
  if (list.dataset.sig === s) return;
  const at = document.activeElement && list.contains(document.activeElement) ? document.activeElement : null;
  const id = at && at.closest(".item").dataset.id, key = at && at.dataset.key;
  list.dataset.sig = s;
  list.replaceChildren(...rows());
  if (id) {
    const row = [...list.children].find((r) => r.dataset.id === id);
    const all = row ? [...row.querySelectorAll("button:not(:disabled)")] : [];
    (all.find((b) => b.dataset.key === key) || all[0])?.focus();
  }
}

function renderVideos() {
  const all = (probe && Array.isArray(probe.videos) && probe.videos) || [];
  const off = busyCast || !(st && st.device), q = queueHere();
  $("videosBox").hidden = all.length < 2;
  $("videosCount").textContent = String(all.length);
  fill($("videosList"), [off, q, all.map((v) => [v.url, v.title, v.duration])], () => all.map((v, i) => {
    const name = v.title || t("videoNo", String(i + 1));
    const go = (queue) => (v.page ? castWith("castTab", { mode: "auto", queue })
      : castWith("castUrl", { url: v.url, title: v.title, start: v.start, queue }));
    const row = item(name, [v.host, v.duration ? clock(v.duration) : ""].filter(Boolean).join(" · "), v.url,
                     () => go(false), ...(q ? [mini("add", t("queueAdd"), () => go(true))] : []));
    row.dataset.id = v.url;
    for (const b of row.querySelectorAll("button")) b.disabled = off;
    return row;
  }));
}

function renderQueue() {
  const q = queueHere() ? st.queue : null;
  const items = (q && q.items) || [];
  const waits = !!q && q.phase === "stopped";
  // one item that plays is not a queue; one that waits for a press is
  $("queueBox").hidden = !(items.length > 1 || (items.length && (waits || items[0].waiting)));
  if ($("queueBox").hidden) { $("queueList").replaceChildren(); $("queueList").dataset.sig = ""; return; }
  $("queuePlay").hidden = !waits;
  const more = q.count - q.index - items.length;
  $("queueMore").hidden = more <= 0;
  $("queueMore").textContent = more > 0 ? t("queueMore", String(more)) : "";
  const first = items.findIndex((x) => !x.now), last = items.findLastIndex((x) => !x.now && !x.waiting);
  fill($("queueList"), [items, more], () => items.map((x, i) => {
    const host = x.host || t("fileOnPc");
    const row = item(x.title, x.now ? `${t("queueNow")} · ${host}` : host, x.title,
                     x.now || x.waiting ? null : () => act({ action: "queue_play", id: x.id }));
    row.dataset.id = String(x.id);
    row.classList.toggle("now", !!x.now);
    if (x.now) return row;
    row.firstChild.setAttribute("aria-label", `${t("queueItemPlay")}: ${x.title}`);
    const up = mini("up", t("queueUp"), () => act({ action: "queue_move", id: x.id, by: -1 }));
    const down = mini("down", t("queueDown"), () => act({ action: "queue_move", id: x.id, by: 1 }));
    up.disabled = i === first || !!x.waiting;
    down.disabled = (i >= last && more <= 0) || !!x.waiting;
    row.append(up, down, mini("remove", t("queueRemove"), () => act({ action: "queue_remove", id: x.id })));
    return row;
  }));
}
$("queuePlay").addEventListener("click", () => act({ action: "queue_play" }));
$("queueClear").addEventListener("click", () => act({ action: "queue_clear" }));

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
  const at = document.activeElement, row = at && at.closest(".item"), list = row && row.parentElement;
  busyCast = true;
  redraw();
  const r = await send(type, { ...body, tv: shownTv() }).catch(() => null);
  busyCast = false;
  if (r && r.ok) render(r);
  else holdError(r && r.error);
  redraw();
  // the keys were switched off meanwhile, and the browser took the keyboard's place away with them
  if (at && document.activeElement === document.body) {
    const again = row ? [...list.children].find((x) => x.dataset.id === row.dataset.id) : null;
    (row ? again && again.querySelector(`[data-key="${at.dataset.key}"]`) : at)?.focus();
  }
  loadRecent();
}

function redraw() {
  renderTab();
  renderVideos();
  renderRecent();
  keepFocus();
}

$("castTab").addEventListener("click", () => castWith("castTab", { mode: "auto" }));
$("castStart").addEventListener("click", () => castWith("castTab", { mode: "start" }));
$("queueTab").addEventListener("click", () => castWith("castTab", { mode: "auto", queue: true }));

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
// A held arrow: the next jump once the last one is answered, and none for a TV chosen meanwhile
let heldTv = "";
function step(e, seconds) {
  e.preventDefault();
  if (!e.repeat) heldTv = shownTv();
  else if (acting || heldTv !== shownTv()) return;
  act({ action: "seek", seconds });
}
$("progress").addEventListener("keydown", (e) => {
  const m = st && st.media;
  if (!m || !m.duration || m.elapsed == null || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === "ArrowLeft") step(e, -30);
  else if (e.key === "ArrowRight") step(e, 30);
  else if (e.repeat) return;
  else if (e.key === "Home") { e.preventDefault(); seekTo(0); }
  else if (e.key === "End") { e.preventDefault(); seekTo(1); }
});

// ------------------------------------------------------------ recent casts

function renderRecent() {
  const off = busyCast || !(st && st.device), q = queueHere();
  $("recentBox").hidden = !recent.length;
  fill($("recentList"), [off, q, recent.map((x) => [x.id, x.url, x.title])], () => recent.map((x) => {
    const again = () => (shared ? castWith("recast", { id: x.id }) : castWith("castUrl", { url: x.url, title: x.title }));
    const row = item(x.title || x.url, x.url ? hostOf(x.url) : t("fileOnPc"), x.url || x.title, again,
                     ...(q && x.url ? [mini("add", t("queueAdd"),
                                            () => castWith("castUrl", { url: x.url, title: x.title, queue: true }))] : []));
    row.dataset.id = x.id || x.url;
    for (const b of row.querySelectorAll("button")) b.disabled = off;
    return row;
  }));
}

async function loadRecent() {
  const r = await send("recent").catch(() => null);
  recent = r && r.keep && Array.isArray(r.recent) ? r.recent : [];
  shared = !!(r && r.shared);
  renderRecent();
}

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

$("clearRecent").addEventListener("click", async (e) => {
  e.preventDefault();          // don't toggle the <details>
  e.stopPropagation();
  if (!sure(e.currentTarget)) return;
  const r = await send("clearRecent").catch(() => null);
  if (!r || !r.ok) { holdError(r && r.error); return; }
  recent = [];
  renderRecent();
  keepFocus();
});

const volFill = () => $("volume").style.setProperty("--v", `${$("volume").value}%`);
let volTv = "";           // the TV the slider was taken hold of for
$("volume").addEventListener("input", (e) => {
  if (!volDragging) volTv = shownTv();
  volDragging = true;
  volFill();
  $("volVal").textContent = e.target.value;
});
$("volume").addEventListener("change", async (e) => {
  const tv = volDragging ? volTv : shownTv();
  volDragging = false;
  await act({ action: "volume", level: Number(e.target.value) }, tv);
});

// Arrows and letters on the closed list chose a TV at every press (Windows, Linux), and "Look again" on the way.
// They open the list now; Enter chooses, Escape leaves it as it was.
$("device").addEventListener("keydown", (e) => {
  if (!e.target.showPicker || e.ctrlKey || e.altKey || e.metaKey) return;
  if (["Tab", "Shift", "Escape"].includes(e.key)) return;
  e.preventDefault();
  if (!e.repeat) try { e.target.showPicker(); } catch (err) { /* open already */ }
});
$("device").addEventListener("change", (e) => {
  const v = e.target.value;
  if (v === "__rescan") act({ action: "rescan" });
  else if (v) act({ action: "select_device", ip: v });
  e.target.dataset.sig = "";
});

$("opts").addEventListener("click", () => api.runtime.openOptionsPage());
$("retry").addEventListener("click", tick);

// keyboard: Space = play/pause, ←/→ = ±30 s (not while typing). Someone who walks the window with Tab
// presses the button they are on with Space; after a mouse click the focus on a button means nothing.
let walking = false;
let spaceUsed = false;     // this Space was play/pause: in Firefox its release would press the focused button too
document.addEventListener("pointerdown", () => { walking = false; }, true);
document.addEventListener("keyup", (e) => {
  if (e.code === "Space" && spaceUsed) { spaceUsed = false; e.preventDefault(); }
});
document.addEventListener("keydown", (e) => {
  if (e.repeat && (e.key === "Enter" || e.code === "Space") && e.target.closest("button, summary, a")) { e.preventDefault(); return; }   // one press, one command
  if (e.key === "Tab") walking = true;
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.target.matches("input, select") || e.target.closest("#progress")) return;
  if (walking && e.code === "Space" && e.target.closest("button, a")) return;
  const casting = st && st.panel === "casting";
  if (e.target.closest("details > summary") && (e.code === "Space" || e.key === "Enter")) return;
  const timed = casting && st.media && st.media.duration && st.media.elapsed != null;
  if (e.code === "Space" && casting) { e.preventDefault(); spaceUsed = true; if (!e.repeat) act({ action: "play_pause" }); }
  else if (e.key === "ArrowLeft" && timed) step(e, -30);
  else if (e.key === "ArrowRight" && timed) step(e, 30);
  else if (e.repeat) return;
  else if (e.code === "KeyN" && st && st.yt_live) act({ action: "next" });
  else if (e.code === "KeyP" && st && st.yt_live) act({ action: "prev" });
});

// shortcut label from the browser's own settings
api.commands?.getAll?.().then((cmds) => {
  const c = (cmds || []).find((x) => x.name === "cast-tab");
  shortcut = (c && c.shortcut) || "";
  fitKey();
}).catch(() => {});

// ------------------------------------------------------------ polling

let asked = 0, shown = 0;
async function tick() {
  const n = ++asked, before = pressed;
  const s = await send("status").catch(() => null);
  if (acting || before !== pressed || n < shown) return;       // asked before a press, or overtaken by a newer answer
  shown = n;
  render(s);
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
  keepFocus();
});
$("ytOfferNo").addEventListener("click", async () => {
  await api.storage.local.set({ ytOfferDismissed: true });
  $("ytOffer").hidden = true;
  keepFocus();
});

(async () => {
  send("reportTab");
  const hi = await send("hello").catch(() => null);
  stale = !hi || !(hi.api >= BROWSER_API);
  // the app's answer first: reading the page's player may take a couple of seconds on heavy pages
  const probing = send("probe").catch(() => null).then((p) => { probe = p; probed = true; redraw(); });
  await tick();
  await probing;
  loadRecent();
  setInterval(tick, 1000);
  setInterval(async () => { probe = await send("probe").catch(() => probe); redraw(); }, 4000);
})();
