// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
// FlingPort browser extension — background.
// Talks only to the FlingPort desktop app on this computer (http://127.0.0.1:47613, or the next
// free port up to 47622 when another program has 47613 — FlingPort moves there by itself).
// Chrome/Edge run this as a service worker, Firefox and Safari as an event page.
"use strict";

const api = globalThis.browser ?? globalThis.chrome;
const DEFAULTS = { port: 47613, shareTabs: true, pauseAfterCast: true, keepRecent: true, recent: [],
                   askYoutube: true, ytOfferDismissed: false };
const RECENT_MAX = 8;
const VOL_STEP = 5;

// ------------------------------------------------------------ settings

async function settings() {
  const s = await api.storage.local.get(DEFAULTS);
  return { ...DEFAULTS, ...s };
}

function validPort(p) {
  const n = Number(p);
  return Number.isInteger(n) && n >= 1024 && n <= 65535 ? n : DEFAULTS.port;
}

function browserName() {
  const ua = navigator.userAgent;
  if (ua.includes("Edg/")) return "Edge";
  if (ua.includes("YaBrowser/")) return "Yandex";
  if (ua.includes("OPR/")) return "Opera";
  if (ua.includes("Vivaldi")) return "Vivaldi";
  if (ua.includes("Firefox/")) return "Firefox";
  if (ua.includes("Safari/") && !ua.includes("Chrome/")) return "Safari";
  return "Chrome";
}

// ------------------------------------------------------------ the desktop app
// Before anything is sent, the program on the port must say it is FlingPort (/v1/ping →
// "app": "fling"): another program that happens to listen there gets only that GET, never
// a tab's address. FlingPort takes 47613, or the next free port up to 47622 if another program
// has it; a port set by hand in the options is the only one asked.

const PORT_RANGE = 10;
let bridge = null;                       // { port, at } of the FlingPort found last

// Only this computer, only a port in range: the address is never taken from a page or a message.
function bridgeUrl(port, path) {
  const n = validPort(port);
  const p = typeof path === "string" && path.startsWith("/v1/") ? path : "/v1/ping";
  return `http://127.0.0.1:${n}${p}`;
}

function fromThisExtension(sender) {
  return !!sender && sender.id === api.runtime.id;
}

// A content script on a web page (the YouTube card), not one of our own pages: the options
// page opens in a tab, so it has a sender.tab too.
function fromWebPage(sender) {
  if (!sender || !sender.tab) return false;
  const url = String(sender.url || "");
  return !url.startsWith(api.runtime.getURL(""));
}

async function isFling(port, ms = 700) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), ms);
  try {
    const r = await fetch(bridgeUrl(port, "/v1/ping"), { cache: "no-store", signal: ctl.signal });
    if (!r.ok) return false;
    const d = await r.json();
    return d && d.app === "fling";
  } catch (e) {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function flingPort() {
  const set = validPort((await settings()).port);
  if (set !== DEFAULTS.port) return (await isFling(set)) ? set : null;          // set by hand
  if (bridge && Date.now() - bridge.at < 60000) return bridge.port;
  if (bridge && await isFling(bridge.port)) { bridge.at = Date.now(); return bridge.port; }
  const ports = Array.from({ length: PORT_RANGE }, (_, i) => DEFAULTS.port + i);
  const hits = await Promise.all(ports.map((p) => isFling(p).then((ok) => (ok ? p : null))));
  const port = hits.find((p) => p) || null;
  bridge = port ? { port, at: Date.now() } : null;
  return port;
}

async function fling(path, body, timeoutMs = 3000) {
  const port = await flingPort();
  if (!port) return { ok: false, offline: true, error: "offline" };
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const init = body === undefined
      ? { method: "GET", signal: ctl.signal, cache: "no-store" }
      : {
          method: "POST", signal: ctl.signal, cache: "no-store",
          headers: { "Content-Type": "application/json", "X-Fling": "1" },
          body: JSON.stringify(body),
        };
    const href = bridgeUrl(port, path);
    if (!href.startsWith("http://127.0.0.1:")) return { ok: false, offline: true, error: "offline" };
    const r = await fetch(href, init);
    const data = await r.json().catch(() => ({}));
    if (!r.ok) return { ok: false, error: data.error || `HTTP ${r.status}` };
    return data;
  } catch (e) {
    bridge = null;                       // gone or moved: look again next time
    return { ok: false, offline: true, error: "offline" };
  } finally {
    clearTimeout(timer);
  }
}

const isWeb = (u) => typeof u === "string" && /^https?:\/\//i.test(u);

// ------------------------------------------------------------ timestamps in links
// youtube.com/watch?v=…&t=1m30s, youtu.be/…?t=90, twitch.tv/videos/…?t=1h2m3s,
// vimeo.com/…#t=90s, video.mp4#t=90 (media fragment).

function parseClock(v) {
  if (v == null) return null;
  v = String(v).trim().toLowerCase();
  if (!v) return null;
  let m = /^(\d+(?:\.\d+)?)s?$/.exec(v);
  if (m) return Math.floor(parseFloat(m[1]));
  m = /^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$/.exec(v);
  if (m && (m[1] || m[2] || m[3])) return (+m[1] || 0) * 3600 + (+m[2] || 0) * 60 + (+m[3] || 0);
  m = /^(?:(\d+):)?(\d{1,2}):(\d{2})$/.exec(v);
  if (m) return (+m[1] || 0) * 3600 + (+m[2]) * 60 + (+m[3]);
  return null;
}

function urlStart(raw) {
  let u;
  try { u = new URL(raw); } catch (e) { return null; }
  const hash = new URLSearchParams(u.hash.replace(/^#/, ""));
  const host = u.hostname.toLowerCase().replace(/^(www|m|music)\./, "");
  let v = null;
  if (host === "youtube.com" || host === "youtu.be") v = u.searchParams.get("t") || u.searchParams.get("start") || hash.get("t");
  else if (host.endsWith("twitch.tv")) v = u.searchParams.get("t");
  else v = hash.get("t") || (host.endsWith("vimeo.com") ? u.searchParams.get("t") : null);
  if (v && v.includes(",")) v = v.split(",")[0];        // media fragment t=start,end
  const s = parseClock(v);
  return s && s > 3 ? s : null;
}

// ------------------------------------------------------------ addresses to send

// Tracking and one-time tokens don't belong in what the TV opens or in the recent list
// (vimeo.com adds ?turnstile=<token> after its bot check; utm_*, fbclid… come with shared links).
const JUNK_PARAMS = /^(utm_[a-z]+|fbclid|gclid|yclid|ysclid|mc_[a-z]+|igshid|turnstile)$/i;

function cleanUrl(raw) {
  let u;
  try { u = new URL(raw); } catch (e) { return raw; }
  let changed = false;
  for (const k of [...u.searchParams.keys()]) {
    if (JUNK_PARAMS.test(k)) { u.searchParams.delete(k); changed = true; }
  }
  return changed ? u.toString() : raw;
}

// An embedded player's frame address → the video's own page, which the app (yt-dlp, the TV's
// YouTube app) knows how to play. null: not a player we know.
function embedPage(raw) {
  let u;
  try { u = new URL(raw); } catch (e) { return null; }
  if (u.protocol !== "https:") return null;
  const host = u.hostname.toLowerCase().replace(/^www\./, "");
  const seg = u.pathname.split("/").filter(Boolean);
  const q = (k) => u.searchParams.get(k) || "";
  const id = (v) => (/^[\w-]{1,64}$/.test(v) ? v : null);
  if ((host === "youtube.com" || host === "youtube-nocookie.com") && seg[0] === "embed" && id(seg[1])) {
    const t = parseClock(q("start"));
    return `https://www.youtube.com/watch?v=${seg[1]}${t ? `&t=${t}` : ""}`;
  }
  if (host === "player.vimeo.com" && seg[0] === "video" && /^\d+$/.test(seg[1] || "")) {
    const h = q("h");                    // unlisted videos need their hash
    return `https://vimeo.com/${seg[1]}${/^[0-9a-f]{6,20}$/i.test(h) ? `/${h}` : ""}`;
  }
  if ((host === "vk.com" || host === "vkvideo.ru") && seg[0] === "video_ext.php") {
    const oid = q("oid"), vid = q("id");
    return /^-?\d+$/.test(oid) && /^\d+$/.test(vid) ? `https://vkvideo.ru/video${oid}_${vid}` : null;
  }
  if (host === "rutube.ru" && seg[0] === "play" && seg[1] === "embed" && /^[0-9a-f]{20,40}$/i.test(seg[2] || "")) {
    return `https://rutube.ru/video/${seg[2]}/`;
  }
  if (host === "player.twitch.tv") {
    const v = q("video").replace(/^v/, "");
    if (/^\d+$/.test(v)) return `https://www.twitch.tv/videos/${v}`;
    return /^\w{2,30}$/.test(q("channel")) ? `https://www.twitch.tv/${q("channel")}` : null;
  }
  if (host === "dailymotion.com" && seg[0] === "embed" && seg[1] === "video" && id(seg[2])) {
    return `https://www.dailymotion.com/video/${seg[2]}`;
  }
  if (host === "geo.dailymotion.com" && seg[0] === "player" && id(q("video"))) {
    return `https://www.dailymotion.com/video/${q("video")}`;
  }
  if (host === "dzen.ru" && seg[0] === "embed" && id(seg[1])) return `https://dzen.ru/embed/${seg[1]}`;
  return null;
}

// What "Cast this tab" sends: the page, or — on a page whose only player is another site's
// embedded one — that video's own page.
function castTarget(tab, media) {
  const page = media && media.embed ? embedPage(media.embed) : null;
  return page ? { url: page, embedded: true } : { url: cleanUrl(tab.url), embedded: false };
}

// ------------------------------------------------------------ active tab → app (so the panel's
// "Cast this tab" and the system-wide shortcut know what you're looking at)

let lastReported = "";

async function focusedTab() {
  // lastFocusedWindow, not currentWindow: the popup is the current window and has no tabs.
  try {
    const [tab] = await api.tabs.query({ active: true, lastFocusedWindow: true });
    return tab || null;
  } catch (e) {
    return null;
  }
}

async function reportActiveTab(force = false) {
  const { shareTabs } = await settings();
  if (!shareTabs) return;
  const tab = await focusedTab();
  if (!tab || !isWeb(tab.url) || tab.incognito) return;
  const key = `${tab.url}\n${tab.title}`;
  if (!force && key === lastReported) return;
  let media = null;
  try { media = await probeTab(tab.id); } catch (e) { media = null; }   // the tab is reported either way
  const yt = media ? await youtubeChoices(tab) : {};
  const r = await fling("/v1/tab", {
    url: castTarget(tab, media).url, title: tab.title || "", browser: browserName(),
    media: media ? {
      time: media.time, duration: media.duration, paused: media.paused, ended: media.ended, src: media.src || "",
      ...(yt.audio_track ? { audio_track: yt.audio_track } : {}),
      ...(yt.captions ? { captions: yt.captions } : {}),
    } : null,
  });
  if (r.ok) lastReported = key;
}

// A loading page fires onUpdated many times (url, title, favicon, status…): report once it settles.
let reportTimer = null;
function reportSoon() {
  clearTimeout(reportTimer);
  reportTimer = setTimeout(() => reportActiveTab(), 600);
}

api.tabs.onActivated.addListener(reportSoon);
api.tabs.onUpdated.addListener((id, info, tab) => {
  if (tab.active && (info.url || info.title || info.status === "complete")) reportSoon();
  if (tab.active && (info.url || info.status === "complete")) offerYoutubeSoon(id);
});
api.tabs.onRemoved.addListener((id) => askedYt.delete(id));

// ------------------------------------------------------------ YouTube: "Cast to <TV>?" on the page
// Only with the optional youtube.com permission (the popup's "Offer to cast YouTube videos" asks for
// it). Once per video per tab, never in private windows, only when FlingPort answers and has a TV. The
// card names the TV and, with several, lets you pick one; it lives in a closed shadow root, so the
// page's styles and scripts don't reach it, and it goes away by itself after 20 s.

const YT_ORIGINS = ["https://www.youtube.com/*", "https://m.youtube.com/*", "https://music.youtube.com/*"];
const askedYt = new Map();               // tabId → the video id already offered there
const ytTimers = new Map();

function ytVideo(raw) {
  try {
    const u = new URL(raw);
    if (u.hostname.replace(/^(www|m|music)\./, "") !== "youtube.com") return null;
    if (u.pathname === "/watch") return u.searchParams.get("v");
    const m = /^\/(shorts|live)\/([\w-]{6,})/.exec(u.pathname);
    return m ? m[2] : null;
  } catch (e) {
    return null;
  }
}

async function ytAllowed() {
  try { return !!(api.permissions && await api.permissions.contains({ origins: YT_ORIGINS })); }
  catch (e) { return false; }
}

function offerYoutubeSoon(tabId) {
  clearTimeout(ytTimers.get(tabId));
  ytTimers.set(tabId, setTimeout(() => offerYoutube(tabId), 1500));   // YouTube settles its page first
}

async function offerYoutube(tabId) {
  let tab;
  try { tab = await api.tabs.get(tabId); } catch (e) { return; }
  const vid = tab && tab.active && !tab.incognito ? ytVideo(tab.url) : null;
  if (!vid || askedYt.get(tabId) === vid) return;
  const s = await settings();
  if (!s.askYoutube || !(await ytAllowed())) return;
  askedYt.set(tabId, vid);
  const st = await fling("/v1/status");
  if (!st || !st.ok || !st.device) return;
  const now = st.status && String(st.status.url || st.status.content_id || "");
  if (st.panel === "casting" && now.includes(vid)) return;          // this video already plays on the TV
  const msg = (k, ...a) => api.i18n.getMessage(k, a);
  const devices = (Array.isArray(st.devices) ? st.devices : []).slice(0, 12)
    .map((d) => ({ name: String(d.name || d.ip).slice(0, 60), ip: String(d.ip || "") }));
  try {
    await api.scripting.executeScript({
      target: { tabId },
      func: ytCard,
      args: [{
        to: msg("ytTo"), cast: msg("ytCast"), later: msg("ytLater"), never: msg("ytNever"),
        device: { name: String(st.device.name || st.device.ip).slice(0, 60), ip: String(st.device.ip || "") },
        devices,
      }],
    });
  } catch (e) { /* the tab went away or isn't YouTube any more */ }
}

// Runs in the YouTube page (an isolated world): builds the card, answers through runtime messages.
function ytCard(t) {
  const api = globalThis.browser ?? globalThis.chrome;
  const old = document.getElementById("fling-yt-offer");
  if (old) old.remove();
  const host = document.createElement("div");
  host.id = "fling-yt-offer";
  host.style.cssText = "position:fixed;top:72px;right:24px;z-index:2147483647";
  const root = host.attachShadow({ mode: "closed" });
  const style = document.createElement("style");
  style.textContent = `
    .c{font:14px/1.4 "Segoe UI",Roboto,Arial,sans-serif;color:#e8eaed;background:#1f2229;border:1px solid #3a3f4a;
       border-radius:14px;padding:14px 14px 10px;width:300px;box-shadow:0 10px 30px rgba(0,0,0,.45)}
    .h{display:flex;align-items:center;gap:8px;font-weight:600;font-size:15px}
    .h svg{flex:none}
    .x{margin-left:auto;background:none;border:0;color:#9aa0a8;font-size:18px;cursor:pointer;padding:0 2px}
    .d{margin:8px 0 10px;display:flex;align-items:center;gap:8px;color:#9aa0a8;font-size:13px}
    .d b{color:#e8eaed;font-weight:600}
    select{flex:1;background:#2a2e37;color:#e8eaed;border:1px solid #3a3f4a;border-radius:8px;padding:5px 6px;font:inherit}
    .b{display:flex;gap:8px}
    button.p{flex:1;background:#3d7bfd;color:#fff;border:0;border-radius:9px;padding:8px 10px;font:600 14px/1 inherit;cursor:pointer}
    button.s{background:#2a2e37;color:#e8eaed;border:0;border-radius:9px;padding:8px 12px;font:inherit;cursor:pointer}
    .n{display:block;margin-top:8px;background:none;border:0;color:#8a9099;font-size:12px;cursor:pointer;padding:0}`;
  const c = document.createElement("div");
  c.className = "c";
  const head = document.createElement("div");
  head.className = "h";
  // built node by node: no HTML strings parsed into the page
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  for (const [k, v] of Object.entries({ width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "#3d7bfd",
    "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round" })) svg.setAttribute(k, String(v));
  const rect = document.createElementNS(NS, "rect");
  for (const [k, v] of Object.entries({ x: 3, y: 5, width: 18, height: 12, rx: 2 })) rect.setAttribute(k, String(v));
  const stand = document.createElementNS(NS, "path");
  stand.setAttribute("d", "M8 21h8");
  svg.append(rect, stand);
  head.append(svg);
  const title = document.createElement("span");
  title.textContent = t.cast + "?";
  const x = document.createElement("button");
  x.className = "x"; x.textContent = "×"; x.title = t.later;
  head.append(title, x);
  const dev = document.createElement("div");
  dev.className = "d";
  let pick = null;
  if (t.devices.length > 1) {
    const lab = document.createElement("span");
    lab.textContent = t.to;
    pick = document.createElement("select");
    for (const d of t.devices) {
      const o = document.createElement("option");
      o.value = d.ip; o.textContent = d.name; o.selected = d.ip === t.device.ip;
      pick.append(o);
    }
    dev.append(lab, pick);
  } else {
    const lab = document.createElement("span");
    lab.textContent = t.to + " ";
    const b = document.createElement("b");
    b.textContent = t.device.name;
    lab.append(b);
    dev.append(lab);
  }
  const row = document.createElement("div");
  row.className = "b";
  const go = document.createElement("button");
  go.className = "p"; go.textContent = t.cast;
  const later = document.createElement("button");
  later.className = "s"; later.textContent = t.later;
  row.append(go, later);
  const never = document.createElement("button");
  never.className = "n"; never.textContent = t.never;
  c.append(head, dev, row, never);
  root.append(style, c);
  document.documentElement.append(host);
  const close = () => host.remove();
  const timer = setTimeout(close, 20000);
  const hold = () => clearTimeout(timer);                 // the person is choosing: stay
  c.addEventListener("mouseenter", hold);
  if (pick) pick.addEventListener("focus", hold);
  x.addEventListener("click", close);
  later.addEventListener("click", close);
  never.addEventListener("click", () => { api.runtime.sendMessage({ type: "ytNever" }); close(); });
  go.addEventListener("click", () => {
    api.runtime.sendMessage({ type: "ytCast", body: { ip: pick ? pick.value : t.device.ip } });
    close();
  });
}

async function castFromOffer(tab, ip) {
  if (!tab) return { ok: false };
  if (ip) {
    const st = await fling("/v1/status");
    if (st && st.ok && st.device && st.device.ip !== ip) {
      let now = await fling("/v1/action", { action: "select_device", ip }, 5000);
      for (let i = 0; i < 10 && now && now.ok && (!now.device || now.device.ip !== ip); i++) {   // it switches the TV first
        await new Promise((r) => setTimeout(r, 400));
        now = await fling("/v1/status");
      }
      if (!now || !now.ok || !now.device || now.device.ip !== ip) {      // never to the TV that wasn't picked
        await failBadge(now);
        return { ok: false, error: now && now.error };
      }
    }
  }
  return castTab(tab, "now");
}
api.windows.onFocusChanged.addListener((w) => {
  if (w !== api.windows.WINDOW_ID_NONE) reportActiveTab(true);
});

// heartbeat: the app treats a report older than 3 minutes as "browser closed".
// Only while this browser is actually in front — otherwise Chrome and Firefox steal the tab from each other.
if (api.alarms) {
  api.alarms.create("fling-heartbeat", { periodInMinutes: 1 });
  api.alarms.onAlarm.addListener(async (a) => {
    if (a.name !== "fling-heartbeat") return;
    try {
      const w = await api.windows.getLastFocused();
      if (!w || !w.focused) return;
    } catch (e) {
      return;
    }
    reportActiveTab(true);
  });
}

// ------------------------------------------------------------ the page's player (resume position, stream URL)

// Runs inside the page (every frame we may access). Must be self-contained.
// Players found here: a plain <video>/<audio> (Twitch VODs, Vimeo, Rutube, YouTube), one inside an
// open shadow root (VK Video keeps its player there), and — when the frame has no player of its own —
// the biggest embedded player from a known video site (a YouTube/Vimeo/VK/Rutube/Twitch/Dailymotion
// iframe in a blog or news page: its frame is another site's, so its clock can't be read, but its
// address is what the TV should play instead of the article's).
function probeMedia(clicked) {
  const direct = /\.(mp4|m4v|webm|mkv|mp3|m4a|aac|ogg|oga|wav|flac|m3u8|mpd)(\?|#|$)/i;
  const all = [];
  const walk = (root, depth) => {
    for (const m of root.querySelectorAll("video, audio")) all.push(m);
    if (depth > 4 || all.length > 50) return;
    for (const el of root.querySelectorAll("*")) if (el.shadowRoot) walk(el.shadowRoot, depth + 1);
  };
  walk(document, 0);
  // Twitch plays its ads in the video's own element and marks them in the player's overlay
  const host = location.hostname.replace(/^(www|m)\./, "");
  const twitchAd = host.endsWith("twitch.tv") &&
    !!document.querySelector('[data-a-target="video-ad-label"], [data-a-target="video-ad-countdown"]');
  let best = null;
  for (const m of all) {
    const video = m.tagName === "VIDEO";
    const area = video ? m.clientWidth * m.clientHeight : 1;
    if (video && area < 1600 && m.paused && !(m.currentTime > 0)) continue;   // thumbnails, hover previews
    // YouTube marks the player while an ad plays: the ad's clock isn't the video's
    const ad = twitchAd || !!m.closest(".ad-showing, .ad-interrupting");
    const dur = Number.isFinite(m.duration) && !ad ? m.duration : 0;
    const time = ad ? 0 : m.currentTime || 0;
    // the one that was clicked; else what plays with sound; a small muted clip (an ad, a preview) comes
    // after a film paused halfway
    const quiet = m.muted && area < 200000;
    const score = (clicked && (m.currentSrc || m.src) === clicked ? 1e12 : 0)
      + (m.paused ? 0 : quiet ? 5e7 : 1e9) + (time > 0 && !quiet ? 1e8 : 0) + area;
    if (!best || score > best.score) {
      const src = m.currentSrc || m.src || "";
      best = {
        score, time, duration: dur, paused: m.paused, ended: m.ended, video,
        src: /^https?:/i.test(src) ? src : "",          // blob:/MediaSource streams can't be cast
      };
    }
  }
  if (best && !best.src) {
    // the page announces its own file (og:video) — handy for sites yt-dlp doesn't know
    const meta = document.querySelector('meta[property="og:video:secure_url"], meta[property="og:video:url"], meta[property="og:video"]');
    const u = meta && meta.content;
    if (u && /^https?:/i.test(u) && direct.test(u)) best.src = u;
  }
  if (!best && window === window.top) {
    const known = /^https:\/\/(www\.)?(youtube\.com\/embed\/|youtube-nocookie\.com\/embed\/|player\.vimeo\.com\/video\/|vk\.com\/video_ext\.php|vkvideo\.ru\/video_ext\.php|rutube\.ru\/play\/embed\/|player\.twitch\.tv\/|(geo\.)?dailymotion\.com\/(embed|player)|dzen\.ru\/embed\/)/i;
    let area = 0;
    for (const f of document.querySelectorAll("iframe")) {
      const src = f.src || "";
      const a = f.clientWidth * f.clientHeight;
      if (a >= 40000 && a > area && known.test(src)) { area = a; best = { score: 0, time: 0, duration: 0, paused: true,
        ended: false, video: true, src: "", embed: src.slice(0, 2000) }; }
    }
  }
  // inside another site's player (its frame answers when the extension has access to that site):
  // the video is this frame's, not the article's around it
  if (best && !best.embed && window !== window.top) best.embed = location.href.slice(0, 2000);
  if (best) {
    try {
      const md = navigator.mediaSession && navigator.mediaSession.metadata;
      if (md && md.title) best.title = String(md.title).slice(0, 200);
    } catch (e) { /* ignore */ }
  }
  return best;
}

function pauseMedia() {
  for (const m of document.querySelectorAll("video, audio")) {
    try { m.pause(); } catch (e) { /* ignore */ }
  }
}

// executeScript waits for every frame, and some never answer (ad and embed iframes on some
// YouTube videos, frames still loading): without a limit the popup's "Cast" stayed disabled and
// the app never heard of the tab. So: all frames for a moment, then the top frame alone.
function withTimeout(p, ms) {
  return Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error("timeout")), ms))]);
}

async function inject(tabId, func, args = []) {
  try {
    return await withTimeout(api.scripting.executeScript({ target: { tabId, allFrames: true }, func, args }), 1500);
  } catch (e) {
    try {   // some frames refused (cross-origin player) or never answered: the top frame alone still helps
      return await withTimeout(api.scripting.executeScript({ target: { tabId }, func, args }), 1000);
    } catch (e2) {
      return [];
    }
  }
}

// clicked: {src, frameId} of the player under a right-click; its frame's answer is the one taken.
async function probeTab(tabId, clicked = null) {
  let results = await inject(tabId, probeMedia, [(clicked && clicked.src) || ""]);
  const own = clicked && (results || []).filter((r) => r && r.result && r.frameId === clicked.frameId);
  if (own && own.length) results = own;
  let best = null;
  for (const r of results || []) {
    const m = r && r.result;
    if (m && (!best || m.score > best.score)) best = m;
  }
  return best;
}

// YouTube: how the page plays the video, so the TV plays it the same way —
// * the audio track (a dub), whenever the video has more than one. The TV starts with its own pick
//   unless told: YouTube marks as default the track for the viewer's language (a Russian dub for a
//   Russian browser), and a TV set to English picks the original;
// * the captions language, only while captions are on (the base track's language: an auto-translation
//   the TV may not offer, so "en >> ru" goes as "en").
// The player's object belongs to the page, so this runs in the page's own world (MAIN), not in
// the extension's isolated one; it only reads.
// Must be self-contained.
function probeYoutubeChoices() {
  const out = {};
  try {
    const p = document.getElementById("movie_player");
    const data = p && typeof p.getVideoData === "function" ? p.getVideoData() : null;
    const video = data && data.video_id;
    if (typeof video !== "string" || !video) return null;
    try {
      const track = typeof p.getAudioTrack === "function" ? p.getAudioTrack() : null;
      const lang = track && typeof track.getLanguageInfo === "function" ? track.getLanguageInfo() : null;
      const id = lang ? (typeof lang.getId === "function" ? lang.getId() : lang.id) : null;
      const all = typeof p.getAvailableAudioTracks === "function" ? p.getAvailableAudioTracks() : null;
      if (all && all.length > 1 && typeof id === "string" && id && id !== "und") {
        out.audio_track = { id: id.slice(0, 40), video: video.slice(0, 20) };
      }
    } catch (e) { /* no audio tracks API */ }
    try {
      const on = typeof p.isSubtitlesOn === "function" ? p.isSubtitlesOn() : true;
      const cc = on && typeof p.getOption === "function" ? p.getOption("captions", "track") : null;
      const code = cc && cc.languageCode;
      if (typeof code === "string" && /^[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8}){0,3}$/.test(code) && code.length <= 24) {
        out.captions = { lang: code, video: video.slice(0, 20) };
      }
    } catch (e) { /* captions module not loaded: they are off */ }
  } catch (e) {
    return null;
  }
  return out.audio_track || out.captions ? out : null;
}

async function youtubeChoices(tab) {
  if (!ytVideo(tab.url)) return {};
  try {
    const r = await withTimeout(api.scripting.executeScript({
      target: { tabId: tab.id }, func: probeYoutubeChoices, world: "MAIN",
    }), 1000);
    return (r && r[0] && r[0].result) || {};
  } catch (e) {
    return {};                           // no access to the page, or a browser without the MAIN world
  }
}

function resumePoint(m) {
  if (!m || m.ended || !m.duration) return null;
  if (m.time < 5 || m.duration - m.time < 10) return null;
  return Math.floor(m.time);
}

// "from this moment": the exact position, also near the start and the end (the app ignores ≤ 3 s)
function exactPoint(m) {
  if (!m || m.ended || !(m.time > 3)) return null;
  if (m.duration && m.duration - m.time < 2) return null;
  return Math.floor(m.time);
}

// Where the TV starts. 0 is said aloud: null means "the app decides" (?t= in the link, else
// where it was left off), and "from the beginning" must not become that.
function startPoint(mode, media, url) {
  if (mode === "start") return 0;
  if (mode === "now") return exactPoint(media) ?? urlStart(url);
  return resumePoint(media) ?? (media && media.time > 0 ? null : urlStart(url));
}

// ------------------------------------------------------------ badge

const DEFAULT_TITLE = "FlingPort";
let badgeTimer = null, titleTimer = null;

async function flash(text, color, why) {
  try {
    clearTimeout(badgeTimer);
    await api.action.setBadgeBackgroundColor({ color });
    await api.action.setBadgeText({ text });
    if (text !== "…") badgeTimer = setTimeout(() => api.action.setBadgeText({ text: "" }), 2500);
    // the reason stays in the button's tooltip for a while (no notifications permission needed)
    clearTimeout(titleTimer);
    await api.action.setTitle({ title: why ? `FlingPort: ${why}` : DEFAULT_TITLE });
    if (why) titleTimer = setTimeout(() => api.action.setTitle({ title: DEFAULT_TITLE }), 15000);
  } catch (e) { /* Safari may not support badges on all versions */ }
}

const failBadge = (r) => flash("!", "#ff453a",
  r && r.error && r.error !== "offline" ? r.error : api.i18n.getMessage("offlineTitle"));

// ------------------------------------------------------------ recent casts (kept in this browser only)

async function remember(url, title, incognito) {
  const s = await settings();
  if (!s.keepRecent || incognito) return;
  const list = (Array.isArray(s.recent) ? s.recent : []).filter((x) => x && x.url !== url);
  list.unshift({ url, title: (title || "").slice(0, 200), at: Date.now() });
  await api.storage.local.set({ recent: list.slice(0, RECENT_MAX) });
}

// ------------------------------------------------------------ casting

let castBusy = false;

// Sends the cast and waits until the app has finished it: the app answers as soon as it
// accepts the request, so without waiting a failure would look like success.
async function sendCast(body) {
  if (castBusy) return { ok: false, error: api.i18n.getMessage("casting") };
  castBusy = true;
  try {
    await flash("…", "#8e8e93");
    const r = await fling("/v1/action", { action: "cast", ...body }, 5000);
    let last = r;
    if (r && r.ok && !r.error) {
      let lost = 0;
      for (let i = 0; i < 120; i++) {                      // the app gives a slow TV up to two minutes
        await new Promise((res) => setTimeout(res, 1000));
        const st = await fling("/v1/status");
        if (!st || st.offline) {
          if (++lost < 5) continue;
          last = st || { ok: false, offline: true };       // the app is gone: that isn't "sent"
          break;
        }
        lost = 0;
        last = st;
        if (st.error || !st.casting) break;
      }
    }
    if (last && last.ok && !last.error) await flash("▶", "#30d158");
    else await failBadge(last);
    return last;
  } finally {
    castBusy = false;
  }
}

// mode: "auto"  — where the page's player is (if well into the video), else the link's timestamp;
//       "start" — from the beginning;
//       "now"   — exactly where the page's player is.
// clicked: the player under a right-click; its own file goes to the TV when it is one.
async function castTab(tab, mode = "auto", clicked = null) {
  if (!tab || !isWeb(tab.url)) {
    const why = api.i18n.getMessage("notWebPage");
    await flash("!", "#ff9f0a", why);
    return { ok: false, error: why };
  }
  const media = await probeTab(tab.id, clicked);
  const target = clicked && clicked.file ? { url: clicked.src, embedded: false } : castTarget(tab, media);
  const start = startPoint(mode, media, target.embedded ? target.url : tab.url);
  const yt = await youtubeChoices(tab);
  const r = await sendCast({
    url: target.url,
    // an embedded video's title is its own, not the article's: the app finds it
    title: (media && media.title) || (target.embedded ? "" : tab.title || ""),
    start,
    media_src: media && media.src ? media.src : "",
    audio_track: yt.audio_track || null, captions: yt.captions || null,
  });
  if (r && r.ok && !r.error) {
    remember(target.url, target.embedded ? "" : tab.title, tab.incognito);
    const { pauseAfterCast } = await settings();
    if (pauseAfterCast && media && !media.paused) inject(tab.id, pauseMedia);
  }
  return r;
}

async function castUrl(url, title, incognito) {
  if (!isWeb(url)) {
    const why = api.i18n.getMessage("notWebPage");
    await flash("!", "#ff9f0a", why);
    return { ok: false, error: why };
  }
  url = cleanUrl(url);
  const r = await sendCast({ url, title: title || "", start: urlStart(url) });
  if (r && r.ok && !r.error) remember(url, title, incognito);
  return r;
}

// ------------------------------------------------------------ quick remote actions (shortcuts, menus)

async function quick(body) {
  const r = await fling("/v1/action", body);
  if (!r || !r.ok || r.error) await failBadge(r);
  return r;
}

async function volumeStep(dir) {
  const st = await fling("/v1/status");
  if (!st || !st.ok) return failBadge(st);
  // the TV's remote works: its own volume (works in every app); otherwise the Cast volume
  if (st.remote && (st.remote.ready ?? st.remote.paired) && st.remote.on !== false) {
    return quick({ action: "key", key: dir > 0 ? "vol_up" : "vol_down" });
  }
  // FlingPort steps from the level the TV has now; one that can't is given a level, never a guessed one
  if (Array.isArray(st.features) && st.features.includes("volume_step")) return quick({ action: "volume_step", delta: dir * 2 });
  if (typeof st.volume !== "number") return undefined;
  const level = Math.max(0, Math.min(100, st.volume + dir * VOL_STEP));
  return quick({ action: "volume", level });
}

async function typeOnTv(text) {
  text = String(text || "").trim().slice(0, 500);
  if (!text) return undefined;
  const st = await fling("/v1/status");
  if (!st || !st.ok) return failBadge(st);
  if (!st.remote || !(st.remote.ready ?? st.remote.paired)) return flash("!", "#ff9f0a", api.i18n.getMessage("pairHint"));
  const r = await quick({ action: "text", text });
  if (r && r.ok && !r.error) await flash("✓", "#30d158");
  return r;
}

// keyboard shortcuts (only "cast-tab" has a default key; the rest are assigned in the browser)
api.commands.onCommand.addListener(async (cmd, tabArg) => {
  switch (cmd) {
    case "cast-tab": return castTab(tabArg || await focusedTab());
    case "cast-tab-now": return castTab(tabArg || await focusedTab(), "now");
    case "play-pause": return quick({ action: "play_pause" });
    case "seek-back": return quick({ action: "seek", seconds: -30 });
    case "seek-forward": return quick({ action: "seek", seconds: 30 });
    case "volume-up": return volumeStep(1);
    case "volume-down": return volumeStep(-1);
    default: return undefined;
  }
});

// ------------------------------------------------------------ right-click menu

const menus = api.contextMenus || api.menus;

async function buildMenus() {
  if (!menus) return;
  const m = (key) => api.i18n.getMessage(key);
  try { await menus.removeAll(); } catch (e) { /* nothing to remove */ }
  const items = [
    { id: "fling-page", title: m("menuCastPage"), contexts: ["page"] },
    { id: "fling-page-now", title: m("menuCastFromHere"), contexts: ["page"] },
    { id: "fling-link", title: m("menuCastLink"), contexts: ["link"] },
    { id: "fling-video", title: m("menuCastMedia"), contexts: ["video"] },
    { id: "fling-audio", title: m("menuCastAudio"), contexts: ["audio"] },
    { id: "fling-media-now", title: m("menuCastFromHere"), contexts: ["video", "audio"] },
    { id: "fling-text", title: m("menuTypeOnTv"), contexts: ["selection"] },
  ];
  for (const it of items) {
    try { menus.create(it, () => void api.runtime.lastError); } catch (e) { /* already there */ }
  }
}

menus?.onClicked.addListener((info, tab) => {
  const incognito = !!(tab && tab.incognito);
  switch (info.menuItemId) {
    case "fling-page": return castTab(tab);
    case "fling-page-now": return castTab(tab, "now");
    case "fling-media-now": return castTab(tab, "now", { src: info.srcUrl || "", frameId: info.frameId || 0 });
    case "fling-link": return castUrl(info.linkUrl, info.linkText || "", incognito);
    case "fling-video":
    case "fling-audio":
      // a plain file: cast it; a blob:/MSE player: cast the page, resume position included
      return castTab(tab, "auto", { src: info.srcUrl || "", frameId: info.frameId || 0, file: isWeb(info.srcUrl) });
    case "fling-text": return typeOnTv(info.selectionText);
    default: return undefined;
  }
});

api.runtime.onInstalled.addListener(() => { buildMenus(); reportActiveTab(true); });
api.runtime.onStartup?.addListener(() => { buildMenus(); reportActiveTab(true); });

// ------------------------------------------------------------ popup / options ↔ background

api.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!fromThisExtension(sender)) return false;   // our own pages and our own content scripts only
  (async () => {
    const body = (msg && msg.body) || {};
    const fromPage = fromWebPage(sender);
    if (fromPage && msg && msg.type !== "ytCast" && msg.type !== "ytNever") {
      return { ok: false, error: "unknown message" };
    }
    if (!fromPage && msg && (msg.type === "ytCast" || msg.type === "ytNever")) {
      return { ok: false, error: "unknown message" };
    }
    switch (msg && msg.type) {
      case "status": return fling("/v1/status");
      case "action": return fling("/v1/action", msg.body, 5000);
      case "castTab": return castTab(await focusedTab(), body.mode || "auto");
      case "castUrl": {
        const tab = await focusedTab();
        return castUrl(body.url, body.title, !!(tab && tab.incognito));
      }
      case "probe": {
        const tab = await focusedTab();
        if (!tab || !isWeb(tab.url)) return { tab: null };
        const media = await probeTab(tab.id);
        const target = castTarget(tab, media);
        return {
          tab: { url: tab.url, title: tab.title, incognito: !!tab.incognito },
          embedded: target.embedded ? target.url : null,
          media, resume: resumePoint(media), now: exactPoint(media), linkStart: urlStart(tab.url),
        };
      }
      case "recent": {
        const s = await settings();
        return { ok: true, keep: s.keepRecent, recent: Array.isArray(s.recent) ? s.recent : [] };
      }
      case "clearRecent": await api.storage.local.set({ recent: [] }); return { ok: true };
      case "reportTab": await reportActiveTab(true); return { ok: true };
      // the YouTube card (it has a sender.tab; the popup and options pages don't)
      case "ytCast": return sender && sender.tab ? castFromOffer(sender.tab, String(body.ip || "")) : { ok: false };
      case "ytNever": await api.storage.local.set({ askYoutube: false }); return { ok: true };
      case "ytAllowed": return { ok: true, allowed: await ytAllowed(), ...(await settings()) };
      default: return { ok: false, error: "unknown message" };
    }
  })().then(reply, (e) => reply({ ok: false, error: String(e) }));
  return true;   // async reply
});
