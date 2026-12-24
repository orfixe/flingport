// SPDX-License-Identifier: MIT
/* global Module, FlingPortDim */
/*
 * «Затемнение» / Dimming — a dark layer over the TV's picture, drawn by Fling Agent on the TV.
 * The level shown is the one the TV told, never the one that was pressed; the helper itself has a card of its own.
 */
Module.register("MMM-FlingPortDim", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("dim-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortDim.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.agent = FlingPortDim.read(null);
		this.sending = null;             // the press that is on its way
		this.note = "";
		this.draft = null;               // the hours while they are being set
		this.build();
		if (!window.flingport || !flingport.agent) return;
		flingport.on("agent", (a) => this.take(a));
		this.ask();
	},

	suspend () {
		this.note = "";
		this.draw();
	},

	resume () {
		this.ask();
	},

	ask () {
		flingport.agent.get().then((a) => {
			this.take(a);
			if (this.agent.hours && flingport.agent.hours) flingport.agent.hours({}).catch(() => {});      // news comes as "agent"
		}, () => {});
	},

	take (a) {
		const was = this.agent;
		this.agent = FlingPortDim.read(a);
		if (this.agent.tv !== was.tv) {                  // the other TV's answer isn't about this one
			this.sending = null;
			this.note = "";
			this.draft = null;
		} else if (this.agent.state !== was.state) this.note = "";
		this.draw();
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = name.split(" ").map((n) => "fpdm-" + n).join(" ");
			el.append(...kids);
			return el;
		};
		const d = this.dom = { levels: [] };
		for (const level of FlingPortDim.LEVELS) {
			const b = make("button", "key", { type: "button", textContent: level ? level + "%" : this.translate("OFF") });
			b.addEventListener("click", () => this.send(() => flingport.agent.dim(level)));
			d.levels.push(b);
		}
		d.row = make("div", "row", { role: "group" }, ...d.levels);
		d.row.setAttribute("aria-label", this.translate("DIM"));
		d.why = make("div", "why");
		d.key = make("button", "key wide", { type: "button" });
		d.key.addEventListener("click", () => {
			const action = this.step();
			if (action) this.send(() => flingport.agent.run(action));
		});
		d.line = make("button", "key line", { type: "button" });
		d.line.addEventListener("click", () => {
			this.draft = this.draft ? null : { from: this.agent.hours.from, to: this.agent.hours.to, level: this.agent.hours.level };
			this.draw();
		});
		d.toggle = make("button", "switch", { type: "button" });
		d.toggle.setAttribute("role", "switch");
		d.toggle.setAttribute("aria-label", this.translate("HOURS"));
		d.toggle.addEventListener("click", () => this.setHours({ on: !this.agent.hours.on }));
		d.skew = make("div", "why");
		d.times = {};
		d.steps = [];
		const rows = [["from", "HOURS_FROM"], ["to", "HOURS_TO"]].flatMap(([end, word]) => {
			const step = (by) => {
				const name = (by > 0 ? "+" : "\u2212") + FlingPortDim.time(Math.abs(by));
				const b = make("button", "key", { type: "button", textContent: name });
				b.setAttribute("aria-label", this.translate(word) + " " + name);
				b.addEventListener("click", () => {
					this.draft[end] = FlingPortDim.nudge(this.draft[end], by);
					this.draw();
				});
				d.steps.push(b);
				return b;
			};
			const [a, b, c, e] = FlingPortDim.STEPS.map(step);
			d.times[end] = make("div", "time");
			return [make("div", "label", { textContent: this.translate(word) }), make("div", "row", {}, a, b, d.times[end], c, e)];
		});
		d.dark = FlingPortDim.LEVELS.slice(1).map((level) => {
			const b = make("button", "key", { type: "button", textContent: level + "%" });
			b.addEventListener("click", () => {
				this.draft.level = level;
				this.draw();
			});
			return b;
		});
		const dark = make("div", "row four", {}, ...d.dark);
		dark.setAttribute("role", "group");
		dark.setAttribute("aria-label", this.translate("HOURS_LEVEL"));
		d.save = make("button", "key wide", { type: "button", textContent: this.translate("SAVE") });
		d.save.addEventListener("click", () => this.setHours({ ...this.draft }));
		d.more = make("div", "more", {}, ...rows, make("div", "label", { textContent: this.translate("HOURS_LEVEL") }), dark, d.save);
		d.hours = make("div", "more", {}, make("div", "hours", {}, d.line, d.toggle), d.skew, d.more);
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.now = make("div", "now");
		d.root = make("div", "card", {}, d.now, d.row, d.hours, d.note, d.why, d.key);
		this.draw();
	},

	/** The one key under the levels: what is missing, or the way to the TV when a press didn't find it. */
	step () {
		return this.note === "NO_WAY" ? "connect" : FlingPortDim.action(this.agent);
	},

	/** The switch and the words follow the TV's answer, never the press. */
	setHours (change) {
		this.send(async () => {
			const tv = this.agent.tv;
			await flingport.agent.hours(change);
			if ("from" in change && tv === this.agent.tv) this.draft = null;
		});
	},

	async send (call) {
		if (this.sending || this.agent.busy) return;
		const mine = this.sending = {};
		this.note = "";
		this.draw();
		let note = "";
		try {
			await call();
		} catch (e) {
			note = { overlay: "OVERLAY", noway: "NO_WAY", switched: "SWITCHED", bad_hours: "BAD_HOURS" }[e && e.code] || "FAILED";
		}
		if (this.sending !== mine) return;
		this.sending = null;
		this.note = note;
		this.draw();
	},

	draw () {
		const d = this.dom, M = FlingPortDim, a = this.agent;
		if (!window.flingport || !flingport.agent) {
			d.now.hidden = d.row.hidden = d.hours.hidden = d.why.hidden = d.key.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		const action = this.step(), ready = M.ready(a), off = Boolean(this.sending || a.busy);
		d.row.hidden = !ready;
		d.now.hidden = !ready || a.dim === null;
		d.now.textContent = a.dim ? this.translate("ON_NOW", { value: String(a.dim) }) : this.translate("OFF_NOW");
		d.levels.forEach((b, i) => {
			b.disabled = off;
			b.setAttribute("aria-pressed", String(a.dim === M.LEVELS[i]));
		});
		this.drawHours(ready && flingport.agent.hours ? a.hours : null, off);
		d.why.textContent = this.translate(M.why(a));
		d.key.hidden = !action;
		d.key.disabled = off;
		if (action) d.key.textContent = this.translate(action === "install" && a.state === "old" ? "UPDATE" : action.toUpperCase());
		d.note.textContent = a.busy === "install" ? this.translate("INSTALLING") + " " + this.translate("CONFIRM") + "."
			: this.note ? this.translate(this.note) : ready && a.dim === null && !off ? this.translate("NO_LEVEL") : "";
	},

	drawHours (h, off) {
		const d = this.dom, M = FlingPortDim;
		d.hours.hidden = !h;
		if (!h) this.draft = null;
		const set = this.draft;
		d.more.hidden = !set;
		if (!h) return;
		d.line.textContent = `${this.translate("HOURS")}: \u2068${M.time(h.from)}\u2013${M.time(h.to)}\u2069, ${h.level}%`;
		d.line.setAttribute("aria-expanded", String(Boolean(set)));
		if (set) d.line.dataset.escape = "1";            // Esc closes it
		else delete d.line.dataset.escape;
		d.toggle.setAttribute("aria-checked", String(h.on));
		d.skew.textContent = this.translate("SKEW", { value: String(Math.abs(h.skew)) });
		d.skew.hidden = !h.skew || !(h.on || set);
		for (const b of [d.toggle, d.save, ...d.steps, ...d.dark]) b.disabled = off;
		if (!set) return;
		d.times.from.textContent = M.time(set.from);
		d.times.to.textContent = M.time(set.to);
		d.dark.forEach((b, i) => b.setAttribute("aria-pressed", String(M.LEVELS[i + 1] === set.level)));
	}
});
