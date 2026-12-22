// SPDX-License-Identifier: MIT
/* global Module, FlingPortMute */
Module.register("MMM-FlingPortMute", {
  defaults: {},
  requiresVersion: "2.1.0",
  getScripts () { return [this.file("mute-model.js")]; },
  getStyles () { return [this.file("MMM-FlingPortMute.css")]; },
  getTranslations () { return { en: "translations/en.json", ru: "translations/ru.json" }; },
  start () {
    this.raw = null;
    this.busy = false;
    this.build();
    if (!window.flingport) { this.draw(); return; }
    const take = (s) => { this.raw = s || {}; this.draw(); };
    flingport.on("state", take);
    flingport.state().then(take, () => { this.raw = {}; this.draw(); });
  },
  getDom () { return this.dom.root; },
  build () {
    const make = (tag, name, props = {}, ...kids) => {
      const el = Object.assign(document.createElement(tag), props);
      if (name) el.className = "fpm-" + name;
      el.append(...kids);
      return el;
    };
    const d = this.dom = {};
    d.btn = make("button", "btn", { type: "button" });
    d.btn.addEventListener("click", () => this.press());
    d.note = make("div", "note", { role: "status" });
    d.root = make("div", "card", {}, d.btn, d.note);
    this.draw();
  },
  async press () {
    if (!FlingPortMute.canPress(this.raw, this.busy)) return;
    this.busy = true; this.draw();
    try {
      await flingport.key("MUTE");
      const fresh = await flingport.state();
      this.raw = fresh || {};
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
      d.btn.hidden = true;
      d.note.textContent = this.translate("ONLY");
      return;
    }
    d.btn.hidden = false;
    const muted = FlingPortMute.isMuted(this.raw);
    d.btn.textContent = muted === true ? this.translate("UNMUTE")
      : muted === false ? this.translate("MUTE")
      : this.translate("TOGGLE");
    d.btn.classList.toggle("fpm-on", muted === true);
    const ok = FlingPortMute.canPress(this.raw, this.busy);
    d.btn.disabled = !ok;
    if (!ok && !this.busy) d.note.textContent = this.translate(FlingPortMute.tvId(this.raw) ? "BUSY" : "AWAY");
    else if (!this.busy && d.note.textContent === this.translate("BUSY")) d.note.textContent = "";
  }
});
