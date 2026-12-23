// SPDX-License-Identifier: MIT
/* global Module, FlingPortAgent */
/*
 * Fling Agent — FlingPort's helper on the TV: how it is and how the TV is, putting it there,
 * starting it, freeing the TV's memory, dimming the picture.
 * FlingPort says what there is (flingport.agent) and does it; the card only names one of its fixed actions.
 */
Module.register("MMM-FlingPortAgent", {
	defaults: {
		units: "C"               // the temperature: "C" or "F"
	},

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
		this.done = "";                  // what the clean-up gave
		this.doing = "";
		this.build();
		if (!window.flingport || !flingport.agent) return;
		flingport.on("agent", (a) => this.take(a));
		this.ask();
	},

	suspend () {
		this.failed = false;
		this.done = "";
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
		d.again = make("button", "again", { type: "button", textContent: "↻", title: this.translate("CHECK") });
		d.again.setAttribute("aria-label", this.translate("CHECK"));
		d.again.addEventListener("click", () => this.run("refresh"));
		d.tiles = make("div", "tiles");
		d.clean = make("button", "key wide rare", { type: "button" });
		d.clean.addEventListener("click", () => this.run("clean"));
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
		d.root = make("div", "card", {}, make("div", "head", {}, d.dot, make("span", "title", { textContent: this.translate("TITLE") }), d.state, d.again),
			d.tiles, d.problems, d.why, d.key, d.dim, d.clean, d.note);          // what the clean-up gave stands right under its key
		this.draw();
	},

	run (action) {
		if (action) this.send(() => flingport.agent.run(action), action);
	},

	dim (level) {
		this.send(() => flingport.agent.dim(level));
	},

	async send (call, doing = "") {
		if (this.sending || this.agent.busy) return;
		this.sending = true;
		this.doing = doing;
		this.failed = false;
		this.done = "";
		this.draw();
		try {
			const r = await call();
			if (doing === "clean") {
				const n = FlingPortAgent.freed(r, this.lang());
				this.done = n ? this.translate("FREED", { n }) : this.translate("NOTHING");
			}
		} catch (e) {
			this.failed = true;
		}
		this.sending = false;
		this.doing = "";
		this.draw();
	},

	lang () {
		return document.documentElement?.lang || undefined;
	},

	tile (t) {
		const make = (name, text = "") => Object.assign(document.createElement("span"), { className: "fpag-" + name, textContent: text });
		const el = make("tile" + (t.warn ? " fpag-hot" : "")), value = make("value", t.value);
		if (t.bars) {
			for (let i = 1; i <= 4; i++) value.append(make("bar" + (i <= t.bars ? " fpag-on" : "")));
			value.setAttribute("role", "img");
			value.setAttribute("aria-label", t.bars + " / 4");
		}
		el.append(make("name", this.translate(t.key)), value);
		if (t.used !== null) {
			const line = make("line"), part = make("part");
			part.style.width = Math.round(t.used * 100) + "%";
			line.append(part);
			el.append(line);
		}
		return el;
	},

	draw () {
		const d = this.dom, M = FlingPortAgent, a = this.agent;
		if (!window.flingport || !flingport.agent) {
			d.again.hidden = d.tiles.hidden = d.clean.hidden = d.problems.hidden = d.why.hidden = d.key.hidden = d.dim.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		const action = M.action(a), off = this.sending || a.busy;
		d.dot.className = "fpag-dot fpag-" + M.mood(a);
		d.state.textContent = a.state === "old" || a.state === "noadb" ? "" : this.translate(a.state.toUpperCase());
		const tiles = M.tiles(a, this.lang(), this.config.units), left = M.left(a, tiles);
		d.again.hidden = !["ok", "old", "silent", "missing"].includes(a.state) || !a.online;
		d.again.disabled = off;
		d.again.classList.toggle("fpag-turning", this.doing === "refresh");
		d.tiles.hidden = !tiles.length;
		d.tiles.replaceChildren(...tiles.map((t) => this.tile(t)));
		d.clean.hidden = Boolean(action) || (a.busy !== "clean" && this.doing !== "clean" && !M.can({ ...a, busy: "" }, "clean"));
		d.clean.disabled = off;
		d.clean.textContent = this.translate(a.busy === "clean" || this.doing === "clean" ? "CLEANING" : "CLEAN");
		d.problems.hidden = !left.length;
		d.problems.replaceChildren(...left.map((p) => Object.assign(document.createElement("span"),
			{ className: "fpag-problem", textContent: this.translate(p.code.toUpperCase()) + (p.detail ? " · " + M.detail(p.detail, this.config.units) : "") })));
		const adb = a.state === "noadb";
		d.why.hidden = !adb && (a.state !== "missing" || !a.online);
		d.why.textContent = this.translate(adb ? "WHY_ADB" : "WHY");
		d.key.hidden = !action;
		d.key.disabled = off;
		if (action) d.key.textContent = this.translate(action === "install" && a.state === "old" ? "UPDATE" : action.toUpperCase());
		d.dim.hidden = a.dim === null;
		d.levels.forEach((b, i) => {
			b.disabled = off || !a.online;
			b.setAttribute("aria-pressed", String(a.dim === M.LEVELS[i]));
		});
		d.note.textContent = a.busy === "install" ? this.translate("INSTALLING") + " " + this.translate("CONFIRM") + "." : this.failed ? this.translate("FAILED") : this.done;
	}
});
