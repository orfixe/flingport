// SPDX-License-Identifier: MIT
/* global Module, FlingPortStopwatch */
/*
 * «Секундомер» / Stopwatch — local timer only. No TV commands, no network.
 */
Module.register("MMM-FlingPortStopwatch", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("stopwatch-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortStopwatch.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.t = FlingPortStopwatch.idle();
		this.clock = null;
		this.build();
		this.watch(true);
	},

	suspend () {
		this.watch(false);
	},

	resume () {
		this.t = FlingPortStopwatch.tick(this.t, Date.now());
		this.watch(true);
		this.draw();
	},

	watch (on) {
		clearInterval(this.clock);
		this.clock = null;
		if (on) {
			this.clock = setInterval(() => {
				this.t = FlingPortStopwatch.tick(this.t, Date.now());
				this.draw();
			}, 250);
		}
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = "fps-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.time = make("div", "time");
		d.time.setAttribute("aria-live", "polite");
		d.start = make("button", "btn", { type: "button" });
		d.reset = make("button", "btn", { type: "button", textContent: this.translate("RESET") });
		d.start.addEventListener("click", () => this.toggle());
		d.reset.addEventListener("click", () => {
			this.t = FlingPortStopwatch.reset();
			this.draw();
		});
		d.row = make("div", "row", {}, d.start, d.reset);
		d.root = make("div", "card", {}, d.time, d.row);
		this.draw();
	},

	toggle () {
		const now = Date.now();
		this.t = this.t.phase === "run"
			? FlingPortStopwatch.pause(this.t, now)
			: FlingPortStopwatch.start(this.t, now);
		this.draw();
	},

	draw () {
		this.dom.time.textContent = FlingPortStopwatch.format(this.t.elapsed);
		this.dom.start.textContent = this.t.phase === "run"
			? this.translate("PAUSE")
			: this.translate("START");
		this.dom.reset.disabled = this.t.phase === "idle" && this.t.elapsed === 0;
	}
});
