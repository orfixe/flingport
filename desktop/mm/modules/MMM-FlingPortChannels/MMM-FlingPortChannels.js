// SPDX-License-Identifier: MIT
/* global Module, FlingPortChannels */
Module.register("MMM-FlingPortChannels", {
  defaults: {},
  requiresVersion: "2.1.0",
  getScripts () { return [this.file("channels-model.js")]; },
  getStyles () { return [this.file("MMM-FlingPortChannels.css")]; },
  getTranslations () { return { en: "translations/en.json", ru: "translations/ru.json" }; },
  start () {
    this.raw = null; this.busy = false; this.build();
    if (!window.flingport) { this.draw(); return; }
    const take = (s) => { this.raw = s || {}; this.draw(); };
    flingport.on("state", take);
    flingport.state().then(take, () => { this.raw = {}; this.draw(); });
  },
  getDom () { return this.dom.root; },
  build () {
    const make = (tag, name, props = {}, ...kids) => {
      const el = Object.assign(document.createElement(tag), props);
      if (name) el.className = "fpch-" + name;
      el.append(...kids);
      return el;
    };
    const d = this.dom = {};
    d.up = make("button", "btn", { type: "button", textContent: this.translate("UP") });
    d.down = make("button", "btn", { type: "button", textContent: this.translate("DOWN") });
    d.up.addEventListener("click", () => this.press("CH_UP"));
    d.down.addEventListener("click", () => this.press("CH_DOWN"));
    d.row = make("div", "row", { role: "group" }, d.down, d.up);
    d.note = make("div", "note", { role: "status" });
    d.root = make("div", "card", {}, d.row, d.note);
    this.draw();
  },
  async press (key) {
    if (!FlingPortChannels.canPress(this.raw, this.busy)) return;
    this.busy = true; this.draw();
    try {
      await flingport.key(key);
      this.dom.note.textContent = "";
    } catch (e) {
      this.dom.note.textContent = this.translate("FAILED");
    } finally {
      this.busy = false; this.draw();
    }
  },
  draw () {
    const d = this.dom;
    if (!window.flingport) {
      d.row.hidden = true;
      d.note.textContent = this.translate("ONLY");
      return;
    }
    d.row.hidden = false;
    const ok = FlingPortChannels.canPress(this.raw, this.busy);
    d.up.disabled = d.down.disabled = !ok;
    if (!ok && !this.busy) d.note.textContent = this.translate(FlingPortChannels.tvId(this.raw) ? "BUSY" : "AWAY");
    else if (!this.busy && d.note.textContent === this.translate("BUSY")) d.note.textContent = "";
  }
});
