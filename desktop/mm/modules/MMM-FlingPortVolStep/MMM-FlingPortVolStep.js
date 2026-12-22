// SPDX-License-Identifier: MIT
/* global Module, FlingPortVolStep */
/*
 * «Громкость ±» / Volume ± — quieter / louder keys. Sends only on press; no auto-repeat.
 */
Module.register("MMM-FlingPortVolStep", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("volstep-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortVolStep.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.raw = null;
		this.busy = false;
		this.pressTv = "";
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
			if (name) el.className = "fpvs-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.cur = make("div", "cur");
		d.cur.setAttribute("aria-live", "polite");
		d.down = make("button", "btn", { type: "button", textContent: "\u2212" });
		d.up = make("button", "btn", { type: "button", textContent: "+" });
		d.down.setAttribute("aria-label", this.translate("DOWN"));
		d.up.setAttribute("aria-label", this.translate("UP"));
		d.down.addEventListener("click", () => this.press("VOLUME_DOWN"));
		d.up.addEventListener("click", () => this.press("VOLUME_UP"));
		d.row = make("div", "row", { role: "group" }, d.down, d.up);
		d.row.setAttribute("aria-label", this.translate("VOLUME"));
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.cur, d.row, d.note);
		this.draw();
	},

	async press (key) {
		if (!FlingPortVolStep.canPress(this.raw, this.busy)) return;
		this.busy = true;
		this.pressTv = FlingPortVolStep.tvId(this.raw);
		this.draw();
		try {
			const fresh = await flingport.state();
			this.raw = fresh || {};
			if (FlingPortVolStep.switched(this.pressTv, this.raw)) {
				this.dom.note.textContent = this.translate("SWITCHED");
				return;
			}
			await flingport.key(key);
			const again = await flingport.state();
			this.raw = again || {};
			this.dom.note.textContent = "";
		} catch (e) {
			this.dom.note.textContent = this.translate("FAILED");
		} finally {
			this.busy = false;
			this.pressTv = "";
			this.draw();
		}
	},

	draw () {
		const d = this.dom;
		if (!window.flingport) {
			d.row.hidden = true;
			d.cur.textContent = "";
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.row.hidden = false;
		const v = FlingPortVolStep.level(this.raw);
		d.cur.textContent = v === null
			? this.translate("UNKNOWN")
			: this.translate("NOW", { value: String(v) });
		const ok = FlingPortVolStep.canPress(this.raw, this.busy);
		d.up.disabled = d.down.disabled = !ok;
		if (!ok && !this.busy) {
			d.note.textContent = this.raw === null ? "" : this.translate("AWAY");
		} else if (ok && d.note.textContent === this.translate("AWAY")) {
			d.note.textContent = "";                // the TV is back
		}
	}
});
