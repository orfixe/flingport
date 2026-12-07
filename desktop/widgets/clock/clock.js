"use strict";
// The time, the date and the TV in use. Needs only flingport.state() ("state").
const $ = id => document.getElementById(id);
let lang = "en", motion = false;

function rgb(hex) {                       // "#rrggbb" -> "r,g,b"; anything else -> a neutral blue
  const m = /^#([0-9a-f]{6})/i.exec(String(hex || ""));
  const n = m ? parseInt(m[1], 16) : 0x4a7dd6;
  return [n >> 16, n >> 8 & 255, n & 255].join(",");
}

function tick() {
  const now = new Date();
  const parts = new Intl.DateTimeFormat(lang, { hour: "numeric", minute: "2-digit" }).formatToParts(now);
  const part = t => (parts.find(p => p.type === t) || {}).value || "";
  $("h").textContent = part("hour");
  $("m").textContent = part("minute");
  $("ap").textContent = part("dayPeriod");
  $("day").textContent = now.toLocaleDateString(lang, { weekday: "long" });
  $("date").textContent = now.toLocaleDateString(lang, { day: "numeric", month: "long" });
  // with motion the line runs through the minute; without it there is no line, nothing moves
  const s = now.getSeconds(), bar = $("sec");
  bar.hidden = !motion;
  bar.className = s === 0 ? "zero" : "";
  bar.style.transform = "scaleX(" + (motion ? s / 59 : 0) + ")";
  clearTimeout(tick.timer);
  tick.timer = setTimeout(tick, motion ? 1000 - now.getMilliseconds()
                                       : 60000 - s * 1000 - now.getMilliseconds());
}

function show(s) {
  const theme = s.theme || {}, tv = s.tv || {}, css = document.documentElement.style;
  lang = s.lang === "ru" ? "ru" : "en";
  motion = s.motion === true;
  document.documentElement.lang = lang;
  css.colorScheme = theme.dark ? "dark" : "light";
  css.setProperty("--base", theme.dark ? "#1d1c20" : "#f7f5fa");
  css.setProperty("--fg", theme.dark ? "#f1eff4" : "#1c1b1f");
  css.setProperty("--accent", "rgb(" + rgb(theme.accent) + ")");
  css.setProperty("--tint", "rgba(" + rgb(theme.accent) + (theme.dark ? ",.16)" : ",.12)"));
  document.body.className = motion ? "move" : "";
  $("tv").textContent = tv.name && tv.online ? (s.playing && s.title ? "▶ " + s.title : tv.name) : "";
  tick();
}

tick();
setTimeout(() => document.body.classList.remove("wait"), 800);      // no answer: the time all the same
flingport.on("state", show);
flingport.state().then(show, () => document.body.classList.remove("wait"));
document.addEventListener("visibilitychange", () => document.hidden || tick());
