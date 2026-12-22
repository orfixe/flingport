// SPDX-License-Identifier: MIT
/* global Module, FlingPortClock */
/*
 * «Часы» / Clock — local time and date. No TV commands, no network.
 */
Module.register("MMM-FlingPortClock", {
	defaults: {
		seconds: true
	},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("clock-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortClock.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.tick = null;
		this.build();
		this.watch(true);
	},

	suspend () {
		this.watch(false);
	},

	resume () {
		this.watch(true);
		this.draw();
	},

	watch (on) {
		clearInterval(this.tick);
		this.tick = on ? setInterval(() => this.draw(), 1000) : null;
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = "fpc-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.time = make("span", "time");
		d.sec = make("span", "sec");
		d.line = make("div", "line", {}, d.time, d.sec);
		d.date = make("div", "date");
		d.root = make("div", "card", {}, d.line, d.date);
		d.root.setAttribute("aria-live", "polite");
		this.draw();
	},

	draw () {
		const p = FlingPortClock.parts(new Date());
		if (!p) return;
		this.dom.time.textContent = p.time;
		this.dom.sec.hidden = !this.config.seconds;
		this.dom.sec.textContent = this.config.seconds ? p.seconds : "";
		this.dom.date.textContent = p.date;
	}
});
