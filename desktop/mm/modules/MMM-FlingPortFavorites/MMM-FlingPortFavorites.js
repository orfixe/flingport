/* Favourites for the TV in FlingPort. MIT, (c) 2026 orfixe and the Fling port contributors.
 *
 * config.items: up to 12 tiles, each { name, url, color }. A link to a YouTube video shows the video's picture,
 * any other a tile in `color` ("#rrggbb", may be left out). Links are https.
 */
Module.register("MMM-FlingPortFavorites", {
  defaults: { items: [] },

  getStyles() { return [this.file("MMM-FlingPortFavorites.css")]; },
  getTranslations() { return { en: "translations/en.json", ru: "translations/ru.json" }; },

  start() {
    this.tv = {};
    this.busy = false;
    this.note = null;        // [text, name] under the tiles
    this.tiles = [];
    if (!window.flingport) return;
    const show = s => { this.tv = s || {}; this.paint(); };
    flingport.on("state", show);
    flingport.state().then(show, () => {});
  },

  video(url) {
    const m = /^https:\/\/(?:(?:www\.|m\.)?youtube\.com\/(?:watch\?(?:[^#]*&)?v=|live\/|shorts\/)|youtu\.be\/)([\w-]{11})(?![\w-])/.exec(url);
    return m ? m[1] : null;
  },

  // one place on the web is one tile (fling_miniforms.link_key): "www." and the last "/" make no other
  key(url) {
    try {
      const u = new URL(url);
      return u.hostname.replace(/^www\./, "") + (u.port ? ":" + u.port : "") + u.pathname.replace(/\/$/, "") + u.search + u.hash;
    } catch (e) {
      return url;
    }
  },

  getDom() {
    const box = document.createElement("div");
    if (!window.flingport) {
      box.textContent = this.translate("ONLY");
      return box;
    }
    const grid = document.createElement("div");
    grid.className = "fpfav-grid";
    const seen = new Set();
    const items = (Array.isArray(this.config.items) ? this.config.items : [])
      .filter(i => i && /^https:\/\//i.test(String(i.url || "")))
      .filter(i => { const k = this.key(String(i.url)); return !seen.has(k) && seen.add(k); }).slice(0, 12);
    this.tiles = items.map(i => {
      const b = document.createElement("button"), label = document.createElement("span"), url = String(i.url), id = this.video(url);
      const name = String(i.name || new URL(url).hostname.replace(/^www\./, ""));
      label.textContent = b.title = name;
      if (/^#[0-9a-f]{6}$/i.test(String(i.color || ""))) {
        b.style.background = i.color;
        b.classList.add("fpfav-own");
        const c = parseInt(i.color.slice(1), 16);        // a pale tile: its name in dark letters
        if ((c >> 16) * .299 + (c >> 8 & 255) * .587 + (c & 255) * .114 > 170) b.classList.add("fpfav-pale");
      }
      if (id) {
        const img = document.createElement("img");
        img.alt = "";
        img.addEventListener("load", () => { b.classList.add("fpfav-own"); b.classList.remove("fpfav-pale"); });
        img.addEventListener("error", () => img.remove());
        img.src = "https://i.ytimg.com/vi/" + id + "/mqdefault.jpg";
        b.append(img);
      }
      b.append(label);
      b.addEventListener("click", () => this.run(url, name));
      grid.append(b);
      return b;
    });
    this.say = document.createElement("div");
    this.say.className = "fpfav-say";
    box.append(grid, this.say);
    this.box = box;
    this.paint();
    return box;
  },

  async run(url, name) {
    if (this.busy) return;
    clearTimeout(this.timer);
    this.busy = true;
    this.note = ["OPENING", name];
    this.paint();
    try {
      await flingport.launch(url);
      this.timer = setTimeout(() => { this.note = null; this.paint(); }, 4000);
    } catch (e) {
      this.note = ["FAILED", name];
    }
    this.busy = false;
    this.paint();
  },

  paint() {
    if (!this.box) return;
    const s = this.tv, theme = s.theme || {}, away = !!s.tv && s.tv.online === false;
    const m = /^#([0-9a-f]{6})/i.exec(String(theme.accent || "")), n = m ? parseInt(m[1], 16) : 0x4a7dd6;
    const a = x => "rgba(" + [n >> 16, n >> 8 & 255, n & 255].join(",") + "," + x + ")";
    this.box.className = "fpfav" + (s.motion === true ? " fpfav-move" : "");
    this.box.style.setProperty("--fpf-accent", a(1));
    this.box.style.setProperty("--fpf-tile", a(theme.dark === false ? .16 : .24));
    for (const b of this.tiles) b.disabled = this.busy || away;
    const text = !this.tiles.length ? this.translate("EMPTY") : this.note ? this.translate(this.note[0]) + " " + this.note[1]
      : away ? this.translate(String(s.tv.name || "").trim() ? "AWAY" : "NO_TV") : "";
    this.say.textContent = text;
    this.say.hidden = !text;
  }
});
