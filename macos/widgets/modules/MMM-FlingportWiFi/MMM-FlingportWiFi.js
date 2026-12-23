// SPDX-License-Identifier: BSL-1.0
/* global Module */
/*
 * Wi-Fi for guests: a QR code that joins a network this Mac has saved. Pick the network, press the
 * button, macOS asks for the Mac's password, and the code appears. The kind of network (WPA, WEP,
 * open) and the escaping of the code are worked out by FlingPort, not typed by hand.
 * FlingPort for Mac only ("wifi.*" on the bridge, for this bundled module alone). No network requests.
 * A password read once is kept by FlingPort in the Mac's Keychain, so macOS asks only the first time
 * ("Forget the password" removes it); this page's own store holds names only.
 */
Module.register("MMM-FlingportWiFi", {
	defaults: {
		qrSize: 180,               // px
		showPassword: false        // the password's text under the code at once (else behind a button)
	},

	getStyles () { return [this.file("MMM-FlingportWiFi.css")]; },

	/// All of FlingPort's languages; the first is what a missing line falls back to.
	getTranslations () {
		const all = "en ru ar az be cs de el es fr hi hu hy id it ja ka kk ko ky nl pl pt ro sv th tr uk uz vi zh".split(" ");
		return Object.fromEntries(all.map((l) => [l, `translations/${l}.json`]));
	},

	start () {
		this.networks = null;          // null: not read yet
		this.chosen = null;
		this.hidden = Object.create(null);              // ssid → true, kept in the store (names only)
		this.card = null;              // the last wifi.card answer
		this.kept = [];                // networks whose password FlingPort keeps: no question from macOS
		this.shown = false;            // the code was on screen last time: it comes back by itself
		this.busy = false;
		this.error = "";
		this.reveal = false;
		if (typeof globalThis.__flingportCall !== "function") return;
		Promise.all([this.store("get", { key: "chosen" }), this.store("get", { key: "hidden" }), this.store("get", { key: "shown" })]).then(([c, h, s]) => {
			if (typeof c === "string") this.chosen = c;
			this.shown = s === true;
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
			this.kept = Array.isArray(r && r.kept) ? r.kept : [];
			if (!this.networks.includes(this.chosen)) this.chosen = this.networks[0] || null;
			this.error = "";
			// shown before and nothing to ask: the code is simply there again
			if (this.shown && !this.card && this.chosen && this.kept.includes(this.chosen)) { this.show(); return; }
		} catch (e) {
			this.networks = [];
			this.error = String(e && e.message || e);
		}
		this.updateDom();
	},

	async show (fresh = false) {
		if (!this.chosen || this.busy) return;
		this.busy = true; this.error = ""; this.updateDom();
		try {
			this.card = await this.call("wifi.card", { ssid: this.chosen, hidden: !!this.hidden[this.chosen], fresh });
			this.reveal = !!this.config.showPassword;
			if (this.card.kept && !this.kept.includes(this.chosen)) this.kept.push(this.chosen);
			this.setShown(true);
		} catch (e) {
			this.card = null;
			this.error = String(e && e.message || e);
		}
		this.busy = false;
		this.updateDom();
	},

	setShown (on) { this.shown = on; this.store("set", { key: "shown", value: on }).catch(() => {}); },

	/// "Hide" and "Another network": back to the list; the code doesn't come back by itself.
	forget () { this.card = null; this.reveal = false; this.error = ""; this.setShown(false); this.updateDom(); },

	/// "Forget the password": FlingPort drops what it kept; macOS asks again next time.
	async drop (ssid) {
		try { await this.call("wifi.forget", { ssid }); } catch (e) { /* nothing was kept */ }
		this.kept = this.kept.filter((n) => n !== ssid);
		this.updateDom();
	},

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
		if (this.kept.includes(this.chosen)) {
			const row = this.el("div", "fw-kept xsmall");
			row.appendChild(this.el("span", "dimmed", this.translate("KEPT")));
			const drop = this.el("button", "fw-link", this.translate("FORGET"));
			const ssid = this.chosen;
			drop.addEventListener("click", () => this.drop(ssid));
			row.appendChild(drop);
			box.appendChild(row);
		} else {
			box.appendChild(this.el("div", "dimmed xsmall fw-note", this.translate("ASKS")));
		}
		if (this.error) box.appendChild(this.el("div", "fw-error xsmall", this.said(this.error)));
		return box;
	},

	cardDom (box) {
		const c = this.card;
		// The whole card fits without scrolling (a card is 400 px high at most): the code first, what
		// to do with it under it, the two rare actions as links on one line.
		box.classList.add("fw-card");
		if (c.qr) {
			const img = this.el("img", "fw-qr");
			img.src = c.qr;
			img.alt = this.translate("SCAN");
			// square by CSS; narrower than asked for when the card is
			img.style.width = Math.max(120, Math.min(320, Number(this.config.qrSize) || 180)) + "px";
			box.appendChild(img);
			box.appendChild(this.el("div", "dimmed xsmall fw-note", this.translate("SCAN")));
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
		const more = this.el("div", "fw-more");
		// another network: more than one is saved on most Macs
		if (this.networks && this.networks.length > 1) {
			const other = this.el("button", "fw-link", this.translate("OTHER"));
			other.addEventListener("click", () => this.forget());
			more.appendChild(other);
		}
		if (c.kept && c.security !== "nopass") {
			const again = this.el("button", "fw-link", this.translate("AGAIN"));
			again.title = this.translate("AGAIN_HELP");
			again.addEventListener("click", () => this.show(true));
			more.appendChild(again);
		}
		if (more.childNodes.length) box.appendChild(more);
		return box;
	}
});
