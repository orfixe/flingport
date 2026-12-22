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
		d.app = make("div", "app");
		d.title = make("div", "title");
		d.row = make("div", "row");
		d.play = make("span", "play");
		d.vol = make("span", "vol");
		d.row.append(d.play, d.vol);
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.tv, d.app, d.title, d.row, d.note);
		d.root.setAttribute("aria-live", "polite");
		this.draw();
	},

	line (el, label, value, emptyKey) {
		const has = FlingPortNow.has(value);
		el.hidden = false;
		if (!has) {
			el.textContent = this.translate(label) + ": " + this.translate(emptyKey);
			return;
		}
		el.textContent = this.translate(label) + ": " + value;
	},

	draw () {
		const d = this.dom;
		if (!window.flingport) {
			d.tv.hidden = d.app.hidden = d.title.hidden = d.row.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		const v = FlingPortNow.view(this.raw);
		d.note.textContent = "";
		if (v.kind === "no_data" || v.kind === "no_tv") {
			d.tv.hidden = d.app.hidden = d.title.hidden = d.row.hidden = true;
			d.note.textContent = this.translate(v.kind === "no_tv" ? "NO_TV" : "NO_DATA");
			return;
		}
		if (v.kind === "away") {
			d.app.hidden = d.title.hidden = d.row.hidden = true;
			d.tv.hidden = false;
			d.tv.textContent = FlingPortNow.has(v.name) ? v.name : this.translate("TV");
			d.note.textContent = this.translate("AWAY");
			return;
		}
		d.tv.hidden = d.app.hidden = d.title.hidden = d.row.hidden = false;
		d.tv.textContent = FlingPortNow.has(v.name) ? v.name : this.translate("TV");
		this.line(d.app, "APP", v.app, "NO_DATA");
		this.line(d.title, "TITLE", v.title, "NO_DATA");
		if (v.playing === true) d.play.textContent = this.translate("PLAYING");
		else if (v.playing === false) d.play.textContent = this.translate("PAUSED");
		else d.play.textContent = this.translate("PLAY_UNKNOWN");
		d.vol.textContent = v.volume === null
			? this.translate("VOL_UNKNOWN")
			: this.translate("VOLUME", { value: String(v.volume) });
	}
});
