/* Quick keys for the TV in FlingPort. MIT, (c) 2026 orfixe and the Fling port contributors.
 *
 * config.keys: up to 8 keys, each { name, icon, steps }. A name in capitals from translations/ is
 * translated, anything else is shown as it is. Steps run in order:
 *   { key: "HOME" }   { volume: 25 }   { launch: "https://..." }   { wait: 500 }  (ms)
 *   { quiet: 10 }     this volume; the same key then brings the old one back
 *
 * flingport.state().can says what the chosen TV takes: a key that can do nothing there is not shown, and
 * a step that can't is passed over. Without `can` (the Mac) every key is there.
 */
Module.register("MMM-FlingPortKeys", {
  defaults: {
    // Not to be changed: whoever has not set up keys of their own has these. What the card starts with
    // today when it is added is in own.json.
    keys: [
      { name: "MOVIE", icon: "film", steps: [{ launch: "https://www.youtube.com/" }, { volume: 25 }] },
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
    this.before = null;      // the volume to come back to after "quiet"
    this.busy = false;
    this.again = null;       // the key that failed: the line under the keys runs it once more
    this.rows = null;
    if (!window.flingport) return;
    const show = s => { this.tv = s || {}; this.paint(); };
    flingport.on("state", show);
    flingport.state().then(show, () => {});
    flingport.store.get("before").then(v => {
      this.before = typeof v === "number" ? v : null;
      this.paint();
    }, () => {});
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
    this.row = row;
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
    this.paint();
    try {
      for (const step of Array.isArray(k.steps) ? k.steps.slice(0, 20) : []) {
        if (typeof step.wait === "number" || this.works(step)) await this.step(step);
      }
    } catch (e) {
      this.again = k;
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
      if (this.before !== null) {
        await flingport.volume(this.before);
        this.before = null;
      } else {
        const was = typeof this.tv.volume === "number" ? this.tv.volume : 25;
        await flingport.volume(s.quiet);
        this.before = was;
      }
      await flingport.store.set("before", this.before);
    }
  },

  paint() {
    if (!this.rows) return;
    const s = this.tv, theme = s.theme || {}, away = !!s.tv && s.tv.online === false;
    const m = /^#([0-9a-f]{6})/i.exec(String(theme.accent || "")), n = m ? parseInt(m[1], 16) : 0x4a7dd6;
    const c = [n >> 16, n >> 8 & 255, n & 255], a = x => "rgba(" + c.join(",") + "," + x + ")";
    const css = this.box.style;
    css.setProperty("--fpk-accent", a(1));
    css.setProperty("--fpk-key", a(theme.dark === false ? .16 : .24));
    css.setProperty("--fpk-over", a(theme.dark === false ? .28 : .36));
    this.box.className = "fpkeys" + (s.motion === true ? " fpkeys-move" : "");
    let shown = 0;
    for (const { k, b } of this.rows) {
      const steps = Array.isArray(k.steps) ? k.steps : [];
      b.hidden = steps.length > 0 && !steps.some(x => this.works(x));
      if (!b.hidden) shown++;
    }
    this.row.style.setProperty("--fpk-cols", shown === 4 ? 2 : Math.min(3, Math.max(1, shown)));
    for (const { k, b, label } of this.rows) {
      const quiet = (k.steps || []).some(x => typeof x.quiet === "number") && this.before !== null;
      let name = String(k.name || "");
      if (name === "QUIET" && quiet) name = "LOUD";
      if (name === "PAUSE" && !s.playing) name = "PLAY";
      label.textContent = b.title = /^[A-Z]+$/.test(name) ? this.translate(name) : name;
      b.disabled = this.busy || away;
      b.classList.toggle("fpkeys-on", quiet);
    }
    this.say.hidden = !this.again && (!away || s.told === true);      // "Now on TV" says it already
    this.say.disabled = !this.again;
    this.say.textContent = this.translate(this.again ? "AGAIN" : String(s.tv && s.tv.name || "").trim() ? "AWAY" : "NO_TV");
  }
});
