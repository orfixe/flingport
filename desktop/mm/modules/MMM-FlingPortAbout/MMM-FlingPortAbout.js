/* What is on the TV, from Wikipedia, in FlingPort. MIT, (c) 2026 orfixe and the Fling port contributors.
 *
 * The title goes to Wikipedia only when the button is pressed. config.auto: true looks up every title by itself.
 */
Module.register("MMM-FlingPortAbout", {
  defaults: { auto: false },

  wikis: { en: "https://en.wikipedia.org/w/api.php", ru: "https://ru.wikipedia.org/w/api.php" },
  pictures: ["https://thumb.wikimedia.org/", "https://upload.wikimedia.org/"],

  getStyles() { return [this.file("MMM-FlingPortAbout.css")]; },
  getTranslations() { return { en: "translations/en.json", ru: "translations/ru.json" }; },

  start() {
    this.tv = {};
    this.title = "";         // what the answer below is about
    this.look = "ask";       // ask, looking, found, none, failed
    this.found = [];
    this.at = 0;
    this.open = false;       // the whole text
    if (!window.flingport) return;
    const show = s => {
      this.tv = s || {};
      const t = String(this.tv.title || "").trim();
      if (t !== this.title) {
        this.title = t;
        this.look = "ask";
        this.found = [];
        if (t && this.config.auto === true) this.ask();
      }
      this.paint();
    };
    flingport.on("state", show);
    flingport.state().then(show, () => {});
  },

  /* What to search for, the likeliest first: titles come with "Official Trailer", "1080p", a channel's name… */
  queries(title) {
    let t = title.replace(/\.(mkv|mp4|avi|mov|webm|m4v|ts)$/i, "");
    if (!/\s/.test(t)) t = t.replace(/[._]+/g, " ");
    t = t.replace(/\b(s\d{1,2}\s?e\d{1,3}|\d{3,4}p|[48]k|\d{2,3}\s?fps|uhd|hdr(10)?|web-?dl|web-?rip|blu-?ray|bdrip|x26[45]|h\.?26[45])\b.*$/i, " ");
    t = t.replace(/\[[^\]]*\]/g, " ").replace(/\((?!\d{4}\))[^)]*\)/g, " ").replace(/#\S+/g, " ");
    t = t.replace(/\b(official|full|teaser|trailer|movie|video|clip)\b/gi, " ").replace(/(^|\s)(официальный|трейлер|тизер|фильм целиком|смотреть онлайн)(?=\s|$)/gi, " ");
    const clean = s => s.replace(/\s+/g, " ").replace(/^[\s\-–—|:•,.]+|[\s\-–—|:•,]+$/g, "");
    const parts = t.split(/\s+[-–—|•]\s+|\s*[|•]\s*/).map(clean).filter(s => s.length > 1);
    return [...new Set([clean(t), ...parts, clean(title)])].filter(Boolean).map(s => s.slice(0, 200)).slice(0, 3);
  },

  async search(lang, text) {
    const q = new URLSearchParams({ action: "query", format: "json", formatversion: "2", origin: "*", generator: "search",
      gsrsearch: text, gsrlimit: "4", prop: "extracts|pageimages|description|pageprops", ppprop: "disambiguation", exintro: "1",
      explaintext: "1", exsentences: "5", exlimit: "4", piprop: "thumbnail", pithumbsize: "240", pilimit: "4" });
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 12000);
    try {
      const r = await fetch(this.wikis[lang] + "?" + q, { signal: stop.signal, credentials: "omit" });
      if (!r.ok) throw new Error(String(r.status));
      const pages = ((await r.json()).query || {}).pages || [];
      return pages.filter(p => p.extract && !(p.pageprops && "disambiguation" in p.pageprops)).sort((a, b) => a.index - b.index);
    } finally {
      clearTimeout(timer);
    }
  },

  async ask() {
    const title = this.title;
    if (!title || this.look === "looking") return;
    this.look = "looking";
    this.open = false;
    this.paint();
    let found = [], look = "none";
    try {
      const langs = this.tv.lang === "ru" || /[а-яё]/i.test(title) ? ["ru", "en"] : ["en"];
      for (const text of this.queries(title)) {
        for (const lang of langs) if (!found.length && title === this.title) found = await this.search(lang, text);
      }
      if (found.length) look = "found";
    } catch (e) {
      look = "failed";
    }
    if (title !== this.title) return;       // something else plays by now
    this.found = found;
    this.at = 0;
    this.look = look;
    this.paint();
  },

  getDom() {
    const box = document.createElement("div");
    if (!window.flingport) {
      box.textContent = this.translate("ONLY");
      return box;
    }
    this.box = box;
    this.paint();
    return box;
  },

  make(tag, name, text) {
    const e = document.createElement(tag);
    e.className = "fpabout-" + name;
    if (text) e.textContent = text;
    if (text && name === "name") e.title = text;       // two lines at most: the whole of it in the tooltip
    return e;
  },

  button(text, run) {
    const b = this.make("button", "key fpabout-" + text, this.translate(text));
    b.addEventListener("click", run);
    return b;
  },

  paint() {
    if (!this.box) return;
    const theme = this.tv.theme || {}, m = /^#([0-9a-f]{6})/i.exec(String(theme.accent || "")), n = m ? parseInt(m[1], 16) : 0x4a7dd6;
    const key = JSON.stringify([this.title, this.look, this.at, this.open, n, theme.dark]);
    if (key === this.painted) return;       // the state comes often: a text being read stays where it is
    this.painted = key;
    const a = x => "rgba(" + [n >> 16, n >> 8 & 255, n & 255].join(",") + "," + x + ")";
    this.box.className = "fpabout";
    this.box.style.setProperty("--fpa-accent", a(1));
    this.box.style.setProperty("--fpa-key", a(theme.dark === false ? .16 : .24));
    const p = this.look === "found" && this.found[this.at], out = [];
    if (!this.title) out.push(this.make("div", "dim", this.translate("IDLE")));
    else if (p) {
      const top = this.make("div", "top"), text = this.make("div", "text"), src = String((p.thumbnail || {}).source || "");
      if (this.pictures.some(h => src.startsWith(h))) {
        const img = this.make("img", "img");
        img.alt = "";
        img.addEventListener("error", () => img.remove());
        img.src = src;
        top.append(img);
      }
      const extract = this.make("div", this.open ? "all" : "some", p.extract);
      extract.addEventListener("click", () => { this.open = !this.open; this.paint(); });
      text.append(this.make("div", "name", p.title));
      if (p.description) text.append(this.make("div", "dim", p.description));
      text.append(extract);
      top.append(text);
      const foot = this.make("div", "foot");
      foot.append(this.make("span", "dim", this.translate("SOURCE")));
      if (this.found.length > 1) foot.append(this.button("NEXT", () => { this.at = (this.at + 1) % this.found.length; this.open = false; this.paint(); }));
      out.push(top, foot);
    } else {
      out.push(this.make("div", "name", this.title));
      const foot = this.make("div", "foot"), say = { looking: "LOOKING", none: "NONE", failed: "FAILED" }[this.look];
      if (say) foot.append(this.make("span", "dim", this.translate(say)));
      if (this.look === "ask") foot.append(this.button("ASK", () => this.ask()));
      if (this.look === "failed") foot.append(this.button("AGAIN", () => this.ask()));
      out.push(foot);
    }
    this.box.replaceChildren(...out);
  }
});
