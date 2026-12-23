// SPDX-License-Identifier: MIT
/* global Module, FlingPortAgent */
/*
 * Fling Agent — FlingPort's helper on the TV: how it is, putting it there, starting it, dimming the picture.
 * FlingPort says what there is (flingport.agent) and does it; the card only names one of its fixed actions.
 */
Module.register("MMM-FlingPortAgent", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("agent-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortAgent.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.agent = FlingPortAgent.read(null);
		this.sending = false;
		this.failed = false;
		this.build();
		if (!window.flingport || !flingport.agent) return;
		flingport.on("agent", (a) => this.take(a));
		this.ask();
	},

	suspend () {
		this.failed = false;
		this.draw();
	},

	resume () {
		this.ask();
	},

	ask () {
		flingport.agent.get().then((a) => this.take(a), () => {});
	},

	take (a) {
		const was = this.agent.state;
		this.agent = FlingPortAgent.read(a);
		if (this.agent.state !== was) this.failed = false;
		this.draw();
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = name.split(" ").map((n) => "fpag-" + n).join(" ");
			el.append(...kids);
			return el;
		};
		const d = this.dom = { levels: [] };
		d.dot = make("span", "dot");
		d.state = make("span", "state");
		d.state.setAttribute("role", "status");
		d.problems = make("div", "problems");
		d.why = make("div", "why", { textContent: this.translate("WHY") });
		d.key = make("button", "key wide", { type: "button" });
		d.key.addEventListener("click", () => this.run(FlingPortAgent.action(this.agent)));
		for (const level of FlingPortAgent.LEVELS) {
			const b = make("button", "key", { type: "button", textContent: level ? level + "%" : this.translate("OFF") });
			b.addEventListener("click", () => this.dim(level));
			d.levels.push(b);
		}
		d.dim = make("div", "dim", { role: "group" }, make("div", "label", { textContent: this.translate("DIM") }), make("div", "row", {}, ...d.levels));
		d.dim.setAttribute("aria-label", this.translate("DIM"));
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, make("div", "head", {}, d.dot, make("span", "title", { textContent: "Fling Agent" }), d.state),
			d.problems, d.why, d.key, d.dim, d.note);
		this.draw();
	},

	run (action) {
		if (action) this.send(() => flingport.agent.run(action));
	},

	dim (level) {
		this.send(() => flingport.agent.dim(level));
	},

	async send (call) {
		if (this.sending || this.agent.busy) return;
		this.sending = true;
		this.failed = false;
		this.draw();
		try {
			await call();
		} catch (e) {
			this.failed = true;
		}
		this.sending = false;
		this.draw();
	},

	draw () {
		const d = this.dom, M = FlingPortAgent, a = this.agent;
		if (!window.flingport || !flingport.agent) {
			d.problems.hidden = d.why.hidden = d.key.hidden = d.dim.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		const action = M.action(a), off = this.sending || a.busy;
		d.dot.className = "fpag-dot fpag-" + M.mood(a);
		d.state.textContent = a.state === "old" || a.state === "noadb" ? "" : this.translate(a.state.toUpperCase());
		d.problems.hidden = !a.problems.length;
		d.problems.replaceChildren(...a.problems.map((p) => Object.assign(document.createElement("span"),
			{ className: "fpag-problem", textContent: this.translate(p.code.toUpperCase()) + (p.detail ? " · " + p.detail : "") })));
		d.why.hidden = a.state !== "missing" || !a.online;
		d.key.hidden = !action;
		d.key.disabled = off;
		if (action) d.key.textContent = this.translate(action === "install" && a.state === "old" ? "UPDATE" : action.toUpperCase());
		d.dim.hidden = a.dim === null;
		d.levels.forEach((b, i) => {
			b.disabled = off || !a.online;
			b.setAttribute("aria-pressed", String(a.dim === M.LEVELS[i]));
		});
		d.note.textContent = a.busy ? this.translate("INSTALLING") + " " + this.translate("CONFIRM") + "." : this.failed ? this.translate("FAILED") : "";
	}
});
