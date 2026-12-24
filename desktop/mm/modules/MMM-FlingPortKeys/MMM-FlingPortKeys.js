/* Quick keys for the TV in FlingPort. MIT, (c) 2026 orfixe and the Fling port contributors.
 *
 * config.keys: up to 8 keys, each { name, icon, steps }. A name in capitals from translations/ is
 * translated, anything else is shown as it is. Steps run in order:
 *   { key: "HOME" }   { volume: 25 }   { launch: "https://..." }   { wait: 500 }  (ms)
 *   { quiet: 10 }     this volume; the same key then brings the old one back
 *
 * flingport.state().can says what the chosen TV takes: a key that can do nothing there is not shown, and
 * a step that can't is passed over. Without `can` (the Mac) every key is there. `twice`: places of the
 * keys the panel beside shows itself.
 */
Module.register("MMM-FlingPortKeys", {
  defaults: {
    // Not to be changed: whoever has not set up keys of their own has these. What the card starts with
    // today when it is added is in own.json. No volume in either: the panel has its row.
    keys: [
      { name: "MOVIE", icon: "film", steps: [{ launch: "https://www.youtube.com/" }] },
      { name: "PAUSE", icon: "play", steps: [{ key: "PLAY_PAUSE" }] },
      { name: "HOME", icon: "home", steps: [{ key: "HOME" }] }
    ]
  },

  icons: {
    film: "M6 5h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3zM10 9l5 3-5 3z",
    moon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z",
    play: "M5 6l8 6-8 6zM17 6v12M21 6v12",
    home: "M4 11l8-7 8 7v9h-5v-6H9v6H4z",
    dot: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"
  },

  getStyles() { return [this.file("MMM-FlingPortKeys.css")]; },
  getTranslations() { return { en: "translations/en.json", ru: "translations/ru.json" }; },

  start() {
    this.tv = {};            // the last flingport.state()
    this.kept = {};          // TV → { level, quiet, seen, of, at }: what "quiet" took it from, also after a restart
    this.before = null;      // the level the chosen TV comes back to
    this.busy = false;
    this.again = null;       // the key that failed: the line under the keys runs it once more
    this.rows = null;
    if (!window.flingport) return;
    this.wrong = "";         // "SWITCHED": another TV was chosen while the steps ran
    const show = s => {
      const was = this.id();
      this.tv = s || {};
      if (this.id() !== was && was && this.tv.tv) {      // the old TV's volume and its unfinished key are no use here
        this.again = null;
      }
      this.paint();
    };
    flingport.on("state", show);
    flingport.state().then(show, () => {}).then(() => flingport.store.get("before")).then(v => {
      const all = v && typeof v.tvs === "object" && v.tvs || {};
      for (const [tv, e] of Object.entries(all))
        if (!this.kept[tv] && e && [e.level, e.quiet, e.at].every(Number.isFinite)) this.kept[tv] = e;
      this.paint();
    }, () => {});
  },

  // the TV the page was told of: a sign of it, or its name where FlingPort gives no sign (the Mac)
  id() {
    const tv = this.tv.tv;
    return tv ? String(tv.id || tv.name || "") : "";
  },

  // the same TV after a restart of FlingPort too: id() is another one then
  lasting() {
    const tv = this.tv.tv;
    return tv && tv.key ? String(tv.key) : this.id();
  },

  keep(tv, entry) {
    if (entry) this.kept[tv] = entry;
    else delete this.kept[tv];
    const last = Object.entries(this.kept).sort((a, b) => b[1].at - a[1].at).slice(0, 12);
    return flingport.store.set("before", last.length ? { tvs: Object.fromEntries(last) } : null).catch(() => {});
  },

  // What "quiet" took the chosen TV from, or null. Once the TV tells a level that "quiet" didn't give it, somebody
  // else has set it: there is nothing to go back to any more. fling_widgetplain.lowered decides the same way.
  lowered() {
    const tv = this.lasting(), e = this.kept[tv], v = this.tv.volume, sound = this.tv.sound || {};
    if (!e || typeof v !== "number") return e || null;
    const near = Math.abs(v - e.quiet) <= 100 / (sound.max || 20) + .01, age = Date.now() - e.at, fresh = age >= 0 && age < 10000;
    const same = typeof e.seen === "number" ? Math.abs(v - e.seen) < .01 || fresh && near
      : near || fresh && v >= e.quiet && v <= e.level + .01;                 // on its way down
    if (!same || (e.of || null) !== (sound.of || null)) {
      this.keep(tv, null);
      return null;
    }
    if (near && e.seen !== v) this.keep(tv, { ...e, seen: v });
    return e;
  },

  getDom() {
    const box = document.createElement("div");
    if (!window.flingport) {
      box.textContent = this.translate("ONLY");
      return box;
    }
    const row = document.createElement("div");
    row.className = "fpkeys-row";
    const keys = Array.isArray(this.config.keys) ? this.config.keys.slice(0, 8) : [];
    this.rows = keys.map(k => {
      const b = document.createElement("button"), label = document.createElement("span");
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      svg.setAttribute("viewBox", "0 0 24 24");
      path.setAttribute("d", this.icons[k.icon] || this.icons.dot);
      svg.appendChild(path);
      b.append(svg, label);
      b.addEventListener("click", () => this.run(k));
      row.appendChild(b);
      return { k, b, label };
    });
    this.say = document.createElement("button");
    this.say.className = "fpkeys-say";
    this.say.addEventListener("click", () => this.again && this.run(this.again));
    box.append(row, this.say);
    this.box = box;
    this.paint();
    return box;
  },

  // can this step do anything on the chosen TV? (fling_widgettv.key_works decides the same way)
  works(s) {
    const can = this.tv.can;
    if (!can || !s) return !!s;
    if (s.key) return can.keys.includes(String(s.key).toUpperCase().replace(/^KEYCODE_/, ""));
    if (s.launch) return can.launch === true || can.launch === "page" && !/^https:\/\/[^/]+\/?$/.test(s.launch);
    if (typeof s.volume === "number" || typeof s.quiet === "number") return can.volume;
    return false;
  },

  async run(k) {
    if (this.busy) return;
    this.busy = true;
    this.again = null;
    this.wrong = "";
    this.paint();
    const tv = this.id();
    try {
      for (const step of Array.isArray(k.steps) ? k.steps.slice(0, 20) : []) {
        if (this.id() !== tv) throw Object.assign(new Error("switched"), { code: "switched" });
        if (typeof step.wait === "number" || this.works(step)) await this.step(step);
      }
    } catch (e) {
      if (e && e.code === "switched") this.wrong = "SWITCHED";      // the rest was meant for the other TV
      else this.again = k;
    }
    this.busy = false;
    this.paint();
  },

  async step(s) {
    if (s.key) await flingport.key(String(s.key));
    else if (s.launch) await flingport.launch(String(s.launch));
    else if (typeof s.volume === "number") await flingport.volume(s.volume);
    else if (typeof s.wait === "number") await new Promise(r => setTimeout(r, Math.min(s.wait, 10000)));
    else if (typeof s.quiet === "number") {
      const tv = this.lasting(), back = this.lowered(), was = this.tv.volume, of = (this.tv.sound || {}).of || null;
      if (back) {
        await flingport.volume(back.level);
        await this.keep(tv, null);
      } else if (typeof was !== "number") {
        await flingport.volume(s.quiet);      // a TV that doesn't tell its level has none to go back to
      } else if (was > s.quiet) {             // quieter than that already: it isn't made louder
        await flingport.volume(s.quiet);
        await this.keep(tv, { level: was, quiet: s.quiet, seen: null, of, at: Date.now() });
      }
    }
  },

  paint() {
    if (!this.rows) return;
    const back = this.lowered();
    this.before = back ? back.level : null;
    const s = this.tv, theme = s.theme || {}, away = !!s.tv && s.tv.online === false;
    const m = /^#([0-9a-f]{6})/i.exec(String(theme.accent || "")), n = m ? parseInt(m[1], 16) : 0x4a7dd6;
    const c = [n >> 16, n >> 8 & 255, n & 255], a = x => "rgba(" + c.join(",") + "," + x + ")";
    const css = this.box.style;
    css.setProperty("--fpk-accent", a(1));
    css.setProperty("--fpk-key", a(theme.dark === false ? .16 : .24));
    css.setProperty("--fpk-over", a(theme.dark === false ? .28 : .36));
    this.box.className = "fpkeys" + (s.motion === true ? " fpkeys-move" : "");
    const twice = Array.isArray(s.twice) ? s.twice : [];
    for (const [i, { k, b }] of this.rows.entries()) {
      const steps = Array.isArray(k.steps) ? k.steps : [];
      b.hidden = twice.includes(i) || steps.length > 0 && !steps.some(x => this.works(x));
    }
    for (const { k, b, label } of this.rows) {
      const quiet = (k.steps || []).some(x => typeof x.quiet === "number") && this.before !== null;
      let name = String(k.name || "");
      if (name === "QUIET" && quiet) name = "LOUD";
      if (name === "PAUSE" && !s.playing) name = "PLAY";
      label.textContent = b.title = /^[A-Z]+$/.test(name) ? this.translate(name) : name;
      b.disabled = this.busy || away;
      b.classList.toggle("fpkeys-on", quiet);
    }
    this.say.hidden = !this.again && !this.wrong && (!away || s.told === true);      // "Now on TV" says it already
    this.say.disabled = !this.again;
    this.say.textContent = this.translate(this.again ? "AGAIN" : this.wrong ? this.wrong : String(s.tv && s.tv.name || "").trim() ? "AWAY" : "NO_TV");
  }
});
