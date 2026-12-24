// SPDX-License-Identifier: MIT
/* global Module, FlingPortHome */
/*
 * «Главный экран» / TV Home — one remote key. Sends only on press; no auto-repeat.
 */
Module.register("MMM-FlingPortHome", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("home-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortHome.css")];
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
			if (name) el.className = "fph-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.btn = make("button", "btn", { type: "button", textContent: this.translate("HOME") });
		d.btn.addEventListener("click", () => this.press());
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.btn, d.note);
		this.draw();
	},

	async press () {
		if (!FlingPortHome.canPress(this.raw, this.busy)) return;
		this.busy = true;
		this.pressTv = FlingPortHome.tvId(this.raw);
		this.draw();
		try {
			const fresh = await flingport.state();
			this.raw = fresh || {};
			if (FlingPortHome.switched(this.pressTv, this.raw)) {
				this.dom.note.textContent = this.translate("SWITCHED");
				return;
			}
			await flingport.key("HOME");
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
			d.btn.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.btn.hidden = false;
		const ok = FlingPortHome.canPress(this.raw, this.busy);
		d.btn.disabled = !ok;
		const gone = [this.translate("AWAY"), this.translate("NO_TV")];
		if (!ok && !this.busy) {
			d.note.textContent = this.raw === null ? "" : gone[Number(FlingPortHome.away(this.raw) === "none")];
		} else if (ok && gone.includes(d.note.textContent)) {
			d.note.textContent = "";                // the TV is back
		}
	}
});
