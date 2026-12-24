// SPDX-License-Identifier: MIT
/* global Module, FlingPortPlay */
/*
 * «Пауза / Играть» / Play / Pause — one remote key. Sends only on press; no auto-repeat.
 */
Module.register("MMM-FlingPortPlay", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("play-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortPlay.css")];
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
			if (name) el.className = "fpp-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.btn = make("button", "btn", { type: "button" });
		d.btn.addEventListener("click", () => this.press());
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.btn, d.note);
		this.draw();
	},

	async press () {
		if (!FlingPortPlay.canPress(this.raw, this.busy)) return;
		this.busy = true;
		this.pressTv = FlingPortPlay.tvId(this.raw);
		this.draw();
		try {
			const fresh = await flingport.state();
			this.raw = fresh || {};
			if (FlingPortPlay.switched(this.pressTv, this.raw)) {
				this.dom.note.textContent = this.translate("SWITCHED");
				return;
			}
			await flingport.key("PLAY_PAUSE");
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
			d.btn.hidden = true;
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.btn.hidden = false;
		const on = FlingPortPlay.playing(this.raw);
		d.btn.textContent = this.translate(on ? "PAUSE" : "PLAY");
		d.btn.classList.toggle("fpp-on", on);
		const ok = FlingPortPlay.canPress(this.raw, this.busy);
		d.btn.disabled = !ok;
		const gone = [this.translate("AWAY"), this.translate("NO_TV")];
		if (!ok && !this.busy) {
			d.note.textContent = this.raw === null ? "" : gone[Number(FlingPortPlay.away(this.raw) === "none")];
		} else if (ok && gone.includes(d.note.textContent)) {
			d.note.textContent = "";                // the TV is back
		}
	}
});
