// SPDX-License-Identifier: MIT
/* global Module, FlingPortTools */
/*
 * «Инструменты ТВ» / TV tools — what FlingPort can do with this very TV beside pressing its keys.
 * FlingPort says what there is (flingport.tools) and does it; the card only names one of its fixed
 * actions. A restart is asked about here, on the card.
 */
Module.register("MMM-FlingPortTools", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("tools-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortTools.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.tools = FlingPortTools.read(null);
		this.busy = "";                  // the action on its way
		this.asking = false;             // "Reboot the TV?" stands in place of the keys
		this.note = "";
		this.build();
		if (!window.flingport || !flingport.tools) return;
		flingport.on("tools", (t) => this.take(t));
		this.ask();
	},

	suspend () {
		this.asking = false;                 // a question from yesterday is not answered by a stray press
		this.note = "";
		this.draw();
	},

	resume () {
		this.ask();
	},

	ask () {
		flingport.tools.get().then((t) => this.take(t), () => {});
	},

	take (t) {
		const was = this.tools;
		this.tools = FlingPortTools.read(t);
		if (was.tv !== this.tools.tv) {                                     // the question and the note were about the other TV
			this.asking = false;
			this.note = "";
			this.busy = "";
		}
		if (!this.tools.online || !this.tools.actions.includes("reboot")) this.asking = false;
		if (was.online && !this.tools.online && this.note !== "REBOOTING") this.note = "";
		if (!was.online && this.tools.online) this.note = "";
		this.draw();
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = "fptl-" + name;
			el.append(...kids);
			return el;
		};
		const key = (action, fn, more = "") => {
			const b = make("button", "key fptl-" + action + more, { type: "button" }, make("span", "", { textContent: this.translate(action.toUpperCase()) }));
			b.addEventListener("click", fn);
			return b;
		};
		const d = this.dom = { keys: {} };
		for (const a of FlingPortTools.ORDER) d.keys[a] = key(a, () => a === "reboot" ? this.sure(true) : this.run(a));
		d.grid = make("div", "grid", {}, ...Object.values(d.keys));
		d.connect = key("connect", () => this.run("connect"), " fptl-wide");
		d.more = make("div", "more", {}, make("div", "why", { textContent: this.translate("WHY_CONNECT") }), d.connect);
		d.yes = key("reboot", () => this.run("reboot"));
		d.no = key("cancel", () => this.sure(false));
		d.no.dataset.escape = "1";
		d.sure = make("div", "sure", { role: "group" },
			d.which = make("div", "title", { textContent: this.translate("SURE") }), make("div", "why", { textContent: this.translate("SURE_MORE") }),
			make("div", "grid", {}, d.no, d.yes));
		d.sure.setAttribute("aria-label", this.translate("SURE"));
		for (const b of [d.no, d.yes]) b.style.gridColumn = "span 3";
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.grid, d.more, d.sure, d.note);
		this.draw();
	},

	sure (on) {
		if (on && !FlingPortTools.canPress(this.tools, "reboot", this.busy)) return;
		this.asking = on;
		this.note = "";
		this.draw();
		(on ? this.dom.no : this.dom.keys.reboot).focus({ preventScroll: true });
	},

	async run (action) {
		if (!FlingPortTools.canPress(this.tools, action, this.busy)) return;
		const mine = this.busy = { action };                     // this very press
		this.asking = false;
		this.note = "";
		this.draw();
		try {
			await flingport.tools.run(action);
			if (action === "reboot" && this.busy === mine) this.note = "REBOOTING";
		} catch (e) {
			if (this.busy === mine) this.note = e && e.code === "switched" ? "SWITCHED" : "FAILED";                    // the panel beside says why
		}
		if (this.busy === mine) this.busy = "";
		this.draw();
	},

	draw () {
		const d = this.dom, M = FlingPortTools;
		if (!window.flingport || !flingport.tools) {
			d.grid.hidden = d.more.hidden = d.sure.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		const tiles = M.tiles(this.tools);
		for (const a of M.ORDER) {
			const t = tiles.find((x) => x.action === a), b = d.keys[a];
			b.hidden = !t;
			if (t) b.style.gridColumn = "span " + t.span;
			b.disabled = !M.canPress(this.tools, a, this.busy);
			b.classList.toggle("fptl-busy", Boolean(this.busy) && this.busy.action === a);
		}
		d.grid.classList.toggle("fptl-odd", tiles.length % 2 === 1);
		d.grid.hidden = this.asking || !tiles.length;
		d.more.hidden = this.asking || !this.tools.actions.includes("connect");
		d.connect.disabled = !M.canPress(this.tools, "connect", this.busy);
		d.sure.hidden = !this.asking;
		d.which.textContent = this.translate("SURE") + (this.tools.name ? " " + this.tools.name : "");
		d.note.textContent = this.note ? this.translate(this.note) : "";
	}
});
