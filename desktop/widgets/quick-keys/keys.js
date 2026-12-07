"use strict";
// Four keys that each do a small scene: a few flingport calls in a row.
const TEXT = {
  en: { movie: "Movie", quiet: "Quiet", loud: "As before", pause: "Pause", play: "Play", home: "Home",
        fail: "That didn't reach the TV. Try again", off: "The TV is off or away" },
  ru: { movie: "Кино", quiet: "Тише", loud: "Как было", pause: "Пауза", play: "Играть", home: "Домой",
        fail: "Не дошло до ТВ. Повторить", off: "ТВ выключен или не в сети" }
};
const QUIET = 10, MOVIE = 25;
const key = run => document.querySelector("[data-run=" + run + "]");
const say = document.getElementById("say");
let now = {}, before = null, busy = false, again = null;

const SCENES = {
  async movie() {
    await flingport.launch("https://www.youtube.com/");
    await flingport.volume(MOVIE);
  },
  async quiet() {                                    // quieter; the same key brings the old volume back
    if (before !== null) {
      await flingport.volume(before);
      before = null;
    } else {
      const was = typeof now.volume === "number" ? now.volume : MOVIE;
      await flingport.volume(QUIET);
      before = was;
    }
    await flingport.store.set("before", before);
  },
  pause: () => flingport.key("PLAY_PAUSE"),
  home: () => flingport.key("HOME")
};

async function run(name) {
  if (busy) return;
  busy = true;
  again = null;
  paint();
  try {
    await SCENES[name]();
  } catch (e) {
    again = name;                                    // the line under the keys runs it once more
  }
  busy = false;
  paint();
}

function paint() {
  const t = TEXT[now.lang === "ru" ? "ru" : "en"], on = !now.tv || now.tv.online !== false;
  const names = { movie: t.movie, quiet: before === null ? t.quiet : t.loud,
                  pause: now.playing ? t.pause : t.play, home: t.home };
  for (const n in names) {
    key(n).querySelector("span").textContent = names[n];
    key(n).title = names[n];
    key(n).disabled = busy || !on;
  }
  key("quiet").classList.toggle("on", before !== null);
  say.hidden = on && !again;
  say.disabled = !again;
  say.textContent = again ? t.fail : t.off;
}

function show(s) {
  now = s;
  const theme = s.theme || {}, css = document.documentElement.style;
  const m = /^#([0-9a-f]{6})/i.exec(String(theme.accent || ""));
  const n = m ? parseInt(m[1], 16) : 0x4a7dd6;
  const c = [n >> 16, n >> 8 & 255, n & 255], a = x => "rgba(" + c.join(",") + "," + x + ")";
  document.documentElement.lang = s.lang === "ru" ? "ru" : "en";
  css.colorScheme = theme.dark ? "dark" : "light";
  css.setProperty("--base", theme.dark ? "#1d1c20" : "#f7f5fa");
  css.setProperty("--fg", theme.dark ? "#f1eff4" : "#1c1b1f");
  css.setProperty("--accent", a(1));
  css.setProperty("--on", c[0] * .299 + c[1] * .587 + c[2] * .114 > 150 ? "#000" : "#fff");
  css.setProperty("--tint", a(theme.dark ? .1 : .07));
  css.setProperty("--key", a(theme.dark ? .22 : .16));
  css.setProperty("--over", a(theme.dark ? .34 : .28));
  document.body.className = s.motion === true ? "move" : "";
  paint();
}

for (const b of document.querySelectorAll("[data-run]")) b.addEventListener("click", () => run(b.dataset.run));
say.addEventListener("click", () => again && run(again));
paint();
setTimeout(() => document.body.classList.remove("wait"), 800);
flingport.store.get("before").then(v => { before = typeof v === "number" ? v : null; paint(); }, () => {});
flingport.on("state", show);
flingport.state().then(show, () => document.body.classList.remove("wait"));
