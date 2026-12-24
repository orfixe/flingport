// SPDX-License-Identifier: MIT
/* global Module, FlingPortChannels */
/*
 * «Каналы» / Channels — Channel − / Channel +. Sends only on press; no auto-repeat.
 */
Module.register("MMM-FlingPortChannels", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("channels-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortChannels.css")];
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
			if (name) el.className = "fpch-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.down = make("button", "btn fpch-down", { type: "button", textContent: this.translate("DOWN") });
		d.up = make("button", "btn fpch-up", { type: "button", textContent: this.translate("UP") });
		d.down.addEventListener("click", () => this.press("CHANNEL_DOWN"));
		d.up.addEventListener("click", () => this.press("CHANNEL_UP"));
		d.row = make("div", "row", { role: "group" }, d.down, d.up);
		d.row.setAttribute("aria-label", this.translate("CHANNELS"));
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.row, d.note);
		this.draw();
	},

	async press (key) {
		if (!FlingPortChannels.canPress(this.raw, this.busy)) return;
		this.busy = true;
		this.pressTv = FlingPortChannels.tvId(this.raw);
		this.draw();
		try {
			const fresh = await flingport.state();
			this.raw = fresh || {};
			if (FlingPortChannels.switched(this.pressTv, this.raw)) {
				this.dom.note.textContent = this.translate("SWITCHED");
				return;
			}
			await flingport.key(key);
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
			d.note.textContent = this.translate("ONLY");
			return;
		}
		d.row.hidden = false;
		const ok = FlingPortChannels.canPress(this.raw, this.busy);
		d.up.disabled = d.down.disabled = !ok;
		const gone = [this.translate("AWAY"), this.translate("NO_TV")];
		if (!ok && !this.busy) {
			d.note.textContent = this.raw === null ? "" : gone[Number(FlingPortChannels.away(this.raw) === "none")];
		} else if (ok && gone.includes(d.note.textContent)) {
			d.note.textContent = "";                // the TV is back
		}
	}
});
