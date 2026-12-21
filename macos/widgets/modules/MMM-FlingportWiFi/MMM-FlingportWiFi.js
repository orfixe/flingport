// SPDX-License-Identifier: BSL-1.0
/* global Module */
/*
 * Wi-Fi for guests: a QR code that joins a network this Mac has saved. Pick the network, press the
 * button, macOS asks for the Mac's password, and the code appears. The kind of network (WPA, WEP,
 * open) and the escaping of the code are worked out by Flingport, not typed by hand.
 * Flingport for Mac only ("wifi.*" on the bridge, for this bundled module alone). No network requests;
 * the password stays in this page's memory until "Hide" or until Flingport quits, never in its store.
 */
Module.register("MMM-FlingportWiFi", {
	defaults: {
		qrSize: 180,               // px
		showPassword: false        // the password's text under the code at once (else behind a button)
	},

	getStyles () { return [this.file("MMM-FlingportWiFi.css")]; },

	getTranslations () { return { en: "translations/en.json", ru: "translations/ru.json" }; },

	start () {
		this.networks = null;          // null: not read yet
		this.chosen = null;
		this.hidden = Object.create(null);              // ssid → true, kept in the store (names only)
		this.card = null;              // the last wifi.card answer
		this.busy = false;
		this.error = "";
		this.reveal = false;
		if (typeof globalThis.__flingportCall !== "function") return;
		Promise.all([this.store("get", { key: "chosen" }), this.store("get", { key: "hidden" })]).then(([c, h]) => {
			if (typeof c === "string") this.chosen = c;
			if (h && typeof h === "object") this.hidden = Object.assign(Object.create(null), h);   // a network named "constructor" is not hidden
		}).catch(() => {}).finally(() => this.load());
	},

	async call (method, args = {}) {
		const json = await globalThis.__flingportCall(method, JSON.stringify(args));
		return typeof json === "string" && json !== "" ? JSON.parse(json) : json;
	},

	store (what, args) { return this.call("store." + what, args); },

	async load () {
		try {
			const r = await this.call("wifi.networks");
			this.networks = Array.isArray(r && r.networks) ? r.networks : [];
			if (!this.networks.includes(this.chosen)) this.chosen = this.networks[0] || null;
			this.error = "";
		} catch (e) {
			this.networks = [];
			this.error = String(e && e.message || e);
		}
		this.updateDom();
	},

	async show () {
		if (!this.chosen || this.busy) return;
		this.busy = true; this.error = ""; this.updateDom();
		try {
			this.card = await this.call("wifi.card", { ssid: this.chosen, hidden: !!this.hidden[this.chosen] });
			this.reveal = !!this.config.showPassword;
		} catch (e) {
			this.card = null;
			this.error = String(e && e.message || e);
		}
		this.busy = false;
		this.updateDom();
	},

	forget () { this.card = null; this.reveal = false; this.error = ""; this.updateDom(); },

	el (tag, cls, text) {
		const e = document.createElement(tag);
		if (cls) e.className = cls;
		if (text !== undefined) e.textContent = text;
		return e;
	},

	said (code) {
		const t = this.translate(code);
		return t && t !== code ? t : this.translate("failed");
	},

	getDom () {
		const box = this.el("div", "fw");
		if (typeof globalThis.__flingportCall !== "function") { box.appendChild(this.el("div", "dimmed small", this.translate("NOT_HERE"))); return box; }
		if (this.networks === null) { box.appendChild(this.el("div", "dimmed small", this.translate("LOADING"))); return box; }
		if (this.card) return this.cardDom(box);
		if (!this.networks.length) {
			box.appendChild(this.el("div", "dimmed small", this.error ? this.said(this.error) : this.translate("NO_NETWORKS")));
			return box;
		}

		const pick = this.el("select", "fw-select");
		pick.setAttribute("aria-label", this.translate("NETWORK"));
		for (const n of this.networks) {
			const o = this.el("option", "", n);
			o.value = n;
			if (n === this.chosen) o.selected = true;
			pick.appendChild(o);
		}
		pick.addEventListener("change", () => {
			this.chosen = pick.value; this.error = "";
			this.store("set", { key: "chosen", value: this.chosen }).catch(() => {});
			this.updateDom();
		});
		box.appendChild(pick);

		const hid = this.el("label", "fw-check small");
		const cb = this.el("input");
		cb.type = "checkbox";
		cb.checked = !!this.hidden[this.chosen];
		cb.addEventListener("change", () => {
			if (cb.checked) this.hidden[this.chosen] = true; else delete this.hidden[this.chosen];
			this.store("set", { key: "hidden", value: this.hidden }).catch(() => {});
		});
		hid.appendChild(cb);
		hid.appendChild(document.createTextNode(" " + this.translate("HIDDEN")));
		box.appendChild(hid);

		const go = this.el("button", "fw-main", this.translate("SHOW"));
		go.disabled = this.busy;
		go.addEventListener("click", () => this.show());
		box.appendChild(go);
		box.appendChild(this.el("div", "dimmed xsmall fw-note", this.translate("ASKS")));
		if (this.error) box.appendChild(this.el("div", "fw-error xsmall", this.said(this.error)));
		return box;
	},

	cardDom (box) {
		const c = this.card;
		if (c.qr) {
			const img = this.el("img", "fw-qr");
			img.src = c.qr;
			img.alt = this.translate("SCAN");
			img.style.width = img.style.height = Math.max(120, Math.min(320, Number(this.config.qrSize) || 180)) + "px";
			box.appendChild(img);
		}
		box.appendChild(this.el("div", "bright fw-name", c.ssid));
		box.appendChild(this.el("div", "dimmed xsmall", this.translate(c.security) + (c.hidden ? " · " + this.translate("HIDDEN") : "")));
		if (c.security === "nopass") {
			box.appendChild(this.el("div", "dimmed xsmall fw-note", this.translate("OPEN_NOTE")));
		} else if (c.password) {
			const row = this.el("div", "fw-pass small");
			row.appendChild(this.el("span", "dimmed", this.translate("PASSWORD") + ": "));
			row.appendChild(this.el("span", this.reveal ? "bright fw-secret" : "fw-dots", this.reveal ? c.password : "••••••••"));
			box.appendChild(row);
		}
		const keys = this.el("div", "fw-keys");
		if (c.password) {
			const eye = this.el("button", "", this.translate(this.reveal ? "HIDE_PASSWORD" : "SHOW_PASSWORD"));
			eye.addEventListener("click", () => { this.reveal = !this.reveal; this.updateDom(); });
			keys.appendChild(eye);
		}
		const hide = this.el("button", "", this.translate("HIDE"));
		hide.addEventListener("click", () => this.forget());
		keys.appendChild(hide);
		box.appendChild(keys);
		box.appendChild(this.el("div", "dimmed xsmall fw-note", this.translate("SCAN")));
		return box;
	}
});
