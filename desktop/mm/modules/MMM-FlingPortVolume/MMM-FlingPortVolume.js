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
		d.shown = {};                                 // the number on each key
		d.fill = make("div", "fill");
		d.bar = make("div", "bar", {}, d.fill);
		for (const key of FlingPortVolume.PRESET_KEYS) {
			d.shown[key] = make("b", "");
			const b = make("button", "preset fpv-" + key, { type: "button" }, d.shown[key], make("span", "", { textContent: this.translate(key.toUpperCase()) }));
			b.dataset.key = key;
			b.addEventListener("click", () => this.press(key));
			// no mousedown/hold repeat — click only
			d.row.append(b);
			d.btns[key] = b;
		}
		d.edit = make("button", "edit", { type: "button", textContent: this.translate("EDIT") });
		d.edit.setAttribute("aria-label", this.translate("EDIT"));
		d.edit.addEventListener("click", () => this.edit());
		// the levels are set with sliders on the card (the page has no prompt windows, and typing may belong to the TV)
		d.editor = make("div", "editor");
		d.vals = {};
		d.ranges = {};
		for (const key of FlingPortVolume.PRESET_KEYS) {
			const name = this.translate(key.toUpperCase());
			const line = make("div", "line", { role: "group" });
			line.setAttribute("aria-label", name);
			const range = d.ranges[key] = make("input", "range", { type: "range", min: "0", max: "100", step: "1" });
			range.setAttribute("aria-label", name);
			range.addEventListener("input", () => this.level(key, range.value));
			range.addEventListener("change", () => this.keep());
			d.vals[key] = make("span", "val");
			line.append(make("span", "name", { textContent: name }), d.vals[key], range);
			d.editor.append(line);
		}
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.current, d.bar, d.row, d.edit, d.editor, d.note);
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
			this.raw = await flingport.state() || {};      // the level the TV tells; the pressed one is only a wish
			this.dom.note.textContent = "";
		} catch (e) {
			this.dom.note.textContent = this.translate(e && e.code === "switched" ? "SWITCHED" : "FAILED");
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

	/** The slider moves: the key above follows. It is written down when the slider is let go. */
	level (key, value) {
		const v = FlingPortVolume.clamp(value);
		if (v === null || v === this.levels[key]) return;
		this.levels = { ...this.levels, [key]: v };
		this.draw();
	},

	keep () {
		if (window.flingport && flingport.store) {
			flingport.store.set("levels", this.levels).catch(() => {});
		}
	},

	draw () {
		const d = this.dom;
		if (!window.flingport) {
			d.row.hidden = d.edit.hidden = d.editor.hidden = true;
			d.current.hidden = d.bar.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.row.hidden = d.edit.hidden = false;
		d.editor.hidden = !this.editing;
		d.edit.textContent = this.translate(this.editing ? "EDIT_DONE" : "EDIT");
		d.edit.setAttribute("aria-label", d.edit.textContent);
		d.edit.dataset.escape = this.editing ? "1" : "";
		d.edit.setAttribute("aria-expanded", String(this.editing));
		for (const key of FlingPortVolume.PRESET_KEYS) {
			d.vals[key].textContent = String(this.levels[key]);
			if (d.ranges[key].value !== String(this.levels[key])) d.ranges[key].value = String(this.levels[key]);
		}
		// a TV that is away has no volume "now": the last one heard would be a guess
		const there = FlingPortVolume.tvId(this.raw) !== "";
		const cur = there ? FlingPortVolume.sound(this.raw) : null;
		d.current.hidden = !there;
		d.current.classList.toggle("fpv-dim", cur === null);
		d.current.textContent = cur === null
			? this.translate("CURRENT_UNKNOWN")
			: this.translate("CURRENT", { value: String(cur.level) }) + (cur.of ? " · " + cur.of : "");
		d.bar.hidden = cur === null;
		d.fill.style.width = (cur ? 100 * cur.level / cur.max : 0) + "%";
		const ok = FlingPortVolume.canPress(this.raw, this.busy);
		for (const key of FlingPortVolume.PRESET_KEYS) {
			const b = d.btns[key], level = this.levels[key];
			d.shown[key].textContent = String(level) + (cur && cur.max !== 100 ? "%" : "");      // the TV counts in other steps
			b.setAttribute("aria-label", this.translate("SET_TO", {
				name: this.translate(key.toUpperCase()),
				value: String(level)
			}));
			b.disabled = !ok;
			b.classList.toggle("fpv-on", FlingPortVolume.at(cur, level));
		}
		const gone = [this.translate("AWAY"), this.translate("NO_TV")];
		if (!ok && !this.busy && !(there && !FlingPortVolume.settable(this.raw))) {
			d.note.textContent = this.raw === null ? "" : gone[Number(FlingPortVolume.away(this.raw) === "none")];
		} else if (!this.busy && gone.includes(d.note.textContent)) {
			d.note.textContent = "";                      // the TV is back: the line about it goes
		}
	}
});
