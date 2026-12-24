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
		d.fill = make("div", "fill");
		d.bar = make("div", "bar", {}, d.fill);
		d.now = make("div", "now", {}, d.cur, d.bar);
		d.down = make("button", "btn fpvs-down", { type: "button", textContent: this.translate("DOWN") });
		d.up = make("button", "btn fpvs-up", { type: "button", textContent: this.translate("UP") });
		d.down.addEventListener("click", () => this.press("VOLUME_DOWN"));
		d.up.addEventListener("click", () => this.press("VOLUME_UP"));
		d.row = make("div", "row", { role: "group" }, d.down, d.up);
		d.row.setAttribute("aria-label", this.translate("VOLUME"));
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.now, d.row, d.note);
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
			this.dom.note.textContent = this.translate(e && e.code === "switched" ? "SWITCHED" : "FAILED");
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
			d.cur.hidden = d.now.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.row.hidden = false;
		// a TV that is away has no volume "now": the last one heard would be a guess
		const v = FlingPortVolStep.sound(this.raw);
		d.cur.hidden = d.now.hidden = FlingPortVolStep.tvId(this.raw) === "";
		d.bar.hidden = v === null;
		d.fill.style.width = (v ? 100 * v.level / v.max : 0) + "%";
		d.cur.classList.toggle("fpvs-dim", v === null);
		d.cur.textContent = v === null
			? this.translate("UNKNOWN")
			: this.translate("NOW", { value: String(v.level) }) + (v.of ? " · " + v.of : "");
		const ok = FlingPortVolStep.canPress(this.raw, this.busy);
		d.up.disabled = d.down.disabled = !ok;
		const gone = [this.translate("AWAY"), this.translate("NO_TV")];
		if (!ok && !this.busy) {
			d.note.textContent = this.raw === null ? "" : gone[Number(FlingPortVolStep.away(this.raw) === "none")];
		} else if (ok && gone.includes(d.note.textContent)) {
			d.note.textContent = "";                // the TV is back
		}
	}
});
