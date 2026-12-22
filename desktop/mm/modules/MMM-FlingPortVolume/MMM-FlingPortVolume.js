// SPDX-License-Identifier: MIT
/* global Module, FlingPortVolume */
/*
 * «Громкость» / Volume — Quiet / Normal / Loud presets with editable levels.
 * Sends only on press when the TV is available; no auto-repeat; aborts if the TV changed.
 */
Module.register("MMM-FlingPortVolume", {
	defaults: {
		quiet: 10,
		normal: 25,
		loud: 50
	},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("volume-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortVolume.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.raw = null;
		this.busy = false;
		this.pressTv = "";
		this.editing = false;
		this.levels = FlingPortVolume.levels(this.config);
		this.build();
		if (!window.flingport) {
			this.draw();
			return;
		}
		flingport.store.get("levels").then((saved) => {
			if (saved && typeof saved === "object") {
				this.levels = FlingPortVolume.levels({ ...this.levels, ...saved });
				this.draw();
			}
		}, () => {});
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
			if (name) el.className = "fpv-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.current = make("div", "current");
		d.current.setAttribute("aria-live", "polite");
		d.row = make("div", "row", { role: "group" });
		d.row.setAttribute("aria-label", this.translate("PRESETS"));
		d.btns = {};
		for (const key of FlingPortVolume.PRESET_KEYS) {
			const b = make("button", "preset", { type: "button" });
			b.dataset.key = key;
			b.addEventListener("click", () => this.press(key));
			// no mousedown/hold repeat — click only
			d.row.append(b);
			d.btns[key] = b;
		}
		d.edit = make("button", "edit", { type: "button", textContent: this.translate("EDIT") });
		d.edit.setAttribute("aria-label", this.translate("EDIT"));
		d.edit.addEventListener("click", () => this.edit());
		// the levels are set with keys on the card (the page has no prompt windows, and typing may belong to the TV)
		d.editor = make("div", "editor");
		d.vals = {};
		for (const key of FlingPortVolume.PRESET_KEYS) {
			const name = this.translate(key.toUpperCase());
			const line = make("div", "line", { role: "group" });
			line.setAttribute("aria-label", name);
			const step = (delta) => {
				const text = (delta > 0 ? "+" : "\u2212") + Math.abs(delta);
				const b = make("button", "step", { type: "button", textContent: text });
				b.setAttribute("aria-label", name + " " + text);
				b.addEventListener("click", () => this.nudge(key, delta));
				return b;
			};
			d.vals[key] = make("span", "val");
			line.append(make("span", "name", { textContent: name }), step(-5), step(-1), d.vals[key], step(1), step(5));
			d.editor.append(line);
		}
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.current, d.row, d.edit, d.editor, d.note);
		this.draw();
	},

	async press (key) {
		if (!FlingPortVolume.canPress(this.raw, this.busy)) return;
		const level = this.levels[key];
		this.busy = true;
		this.pressTv = FlingPortVolume.tvId(this.raw);
		this.draw();
		try {
			const fresh = await flingport.state();
			this.raw = fresh || {};
			if (FlingPortVolume.switched(this.pressTv, this.raw)) {
				this.dom.note.textContent = this.translate("SWITCHED");
				return;
			}
			await flingport.volume(level);
			this.raw = { ...this.raw, volume: level };
			this.dom.note.textContent = "";
		} catch (e) {
			this.dom.note.textContent = this.translate("FAILED");
		} finally {
			this.busy = false;
			this.pressTv = "";
			this.draw();
		}
	},

	edit () {
		this.editing = !this.editing;
		this.draw();
	},

	nudge (key, delta) {
		const v = FlingPortVolume.clamp(this.levels[key] + delta);
		if (v === null || v === this.levels[key]) return;
		this.levels = { ...this.levels, [key]: v };
		if (window.flingport && flingport.store) {
			flingport.store.set("levels", this.levels).catch(() => {});
		}
		this.draw();
	},

	draw () {
		const d = this.dom;
		if (!window.flingport) {
			d.row.hidden = d.edit.hidden = d.editor.hidden = true;
			d.current.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.row.hidden = d.edit.hidden = false;
		d.editor.hidden = !this.editing;
		d.edit.textContent = this.translate(this.editing ? "EDIT_DONE" : "EDIT");
		d.edit.setAttribute("aria-label", d.edit.textContent);
		d.edit.setAttribute("aria-expanded", String(this.editing));
		for (const key of FlingPortVolume.PRESET_KEYS) d.vals[key].textContent = String(this.levels[key]);
		// a TV that is away has no volume "now": the last one heard would be a guess
		const there = FlingPortVolume.tvId(this.raw) !== "";
		const cur = there ? FlingPortVolume.current(this.raw) : null;
		d.current.hidden = !there;
		d.current.classList.toggle("fpv-dim", cur === null);
		d.current.textContent = cur === null
			? this.translate("CURRENT_UNKNOWN")
			: this.translate("CURRENT", { value: String(cur) });
		const ok = FlingPortVolume.canPress(this.raw, this.busy);
		for (const key of FlingPortVolume.PRESET_KEYS) {
			const b = d.btns[key], level = this.levels[key];
			b.textContent = this.translate(key.toUpperCase()) + " · " + level;
			b.setAttribute("aria-label", this.translate("SET_TO", {
				name: this.translate(key.toUpperCase()),
				value: String(level)
			}));
			b.disabled = !ok;
			b.classList.toggle("fpv-on", cur !== null && cur === level);
		}
		const gone = [this.translate("AWAY"), this.translate("NO_TV")];
		if (!ok && !this.busy) {
			d.note.textContent = this.raw === null ? "" : gone[Number(FlingPortVolume.away(this.raw) === "none")];
		} else if (!this.busy && gone.includes(d.note.textContent)) {
			d.note.textContent = "";                      // the TV is back: the line about it goes
		}
	}
});
