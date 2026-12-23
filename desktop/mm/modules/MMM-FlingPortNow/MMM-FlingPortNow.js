// SPDX-License-Identifier: MIT
/* global Module, FlingPortNow */
/*
 * «Сейчас на ТВ» / Now on TV — real status from flingport.state() only.
 * No network; never invents app, title, pause or volume.
 */
Module.register("MMM-FlingPortNow", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("now-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortNow.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.raw = null;
		this.build();
		if (!window.flingport) {
			this.draw();
			return;
		}
		const take = (s) => {
			this.raw = s || {};
			this.draw();
		};
		flingport.on("state", take);
		flingport.state().then(take, () => {
			this.raw = {};
			this.draw();
		});
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = "fpn-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.tv = make("div", "tv");
		d.title = make("div", "title");
		d.app = make("span", "app");
		d.play = make("span", "play");
		d.fill = make("div", "fill");
		d.num = make("span", "num");
		d.vol = make("div", "vol", {}, make("div", "bar", {}, d.fill), d.num);
		d.vol.setAttribute("role", "img");
		d.row = make("div", "row", {}, d.app, d.play);
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.pic = make("div", "pic");
		d.pic.setAttribute("aria-hidden", "true");
		d.top = make("div", "top", {}, d.pic, make("div", "text", {}, d.tv, d.title, d.row, d.note));
		d.root = make("div", "card", {}, d.top, d.vol);
		d.root.setAttribute("aria-live", "polite");
		this.draw();
	},

	draw () {
		const d = this.dom;
		const look = (name, on) => d.root.classList.toggle("fpn-" + name, on);
		for (const name of ["on", "paused", "away"]) look(name, false);
		d.vol.hidden = true;
		d.pic.hidden = false;
		if (!window.flingport) {
			d.tv.hidden = d.title.hidden = d.row.hidden = d.pic.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		const v = FlingPortNow.view(this.raw), has = FlingPortNow.has;
		d.note.textContent = "";
		if (v.kind === "no_data" || v.kind === "no_tv") {
			d.tv.hidden = d.title.hidden = d.row.hidden = true;
			d.pic.hidden = v.kind === "no_data";
			look("away", true);
			d.note.textContent = v.kind === "no_tv" ? this.translate("NO_TV") : "";      // no answer yet: nothing to say
			return;
		}
		if (v.kind === "away") {
			d.title.hidden = d.row.hidden = true;
			look("away", true);
			d.tv.hidden = false;
			d.tv.textContent = d.tv.title = v.name || "";
			d.note.textContent = this.translate("AWAY");
			return;
		}
		d.tv.hidden = !has(v.name);
		d.tv.textContent = d.tv.title = v.name || "";
		// the big line: what plays; with no title, the app that is open; with neither, that nothing plays
		const main = has(v.title) ? v.title : v.app;
		d.title.hidden = false;
		d.title.classList.toggle("fpn-none", !has(main));
		d.title.textContent = d.title.title = has(main) ? main : this.translate("NOTHING");
		d.app.hidden = !has(v.title) || !has(v.app);
		d.app.textContent = d.app.title = v.app || "";
		// a line the TV says nothing about is left out: "unknown" is no news
		d.play.hidden = v.playing === null;
		d.play.textContent = v.playing === null ? "" : this.translate(v.playing ? "PLAYING" : "PAUSED");
		d.vol.hidden = v.volume === null;
		d.num.textContent = v.volume === null ? "" : String(v.volume);
		d.fill.style.width = (v.volume || 0) + "%";
		d.vol.setAttribute("aria-label", v.volume === null ? "" : this.translate("VOLUME", { value: String(v.volume) }));
		d.row.hidden = d.app.hidden && d.play.hidden;
		look("on", v.playing === true);
		look("paused", v.playing === false);
	}
});
