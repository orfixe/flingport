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
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.current, d.row, d.edit, d.note);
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
		const next = { ...this.levels };
		for (const key of FlingPortVolume.PRESET_KEYS) {
			const label = this.translate(key.toUpperCase());
			const raw = window.prompt(this.translate("EDIT_ASK", { name: label }), String(this.levels[key]));
			if (raw === null) return;
			const v = FlingPortVolume.clamp(raw);
			if (v === null) return;
			next[key] = v;
		}
		this.levels = next;
		if (window.flingport && flingport.store) {
			flingport.store.set("levels", this.levels).catch(() => {});
		}
		this.draw();
	},

	draw () {
		const d = this.dom;
		if (!window.flingport) {
			d.row.hidden = d.edit.hidden = true;
			d.current.textContent = "";
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.row.hidden = d.edit.hidden = false;
		const cur = FlingPortVolume.current(this.raw);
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
		if (!ok && !this.busy) {
			const id = FlingPortVolume.tvId(this.raw);
			d.note.textContent = this.translate(id ? "BUSY" : "AWAY");
		} else if (!this.busy && d.note.textContent === this.translate("BUSY")) {
			d.note.textContent = "";
		}
	}
});
