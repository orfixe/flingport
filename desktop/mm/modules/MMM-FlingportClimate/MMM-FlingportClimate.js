// SPDX-License-Identifier: BSL-1.0
/* global Module, FlingportClimate, config */
/*
 * Room temperature, humidity and the thermostat's target on a Flingport card.
 * A MagicMirror² module by its form; the data comes from window.flingport.climate, which only Flingport has.
 * The module makes no network requests and never sees an address or a token.
 */
Module.register("MMM-FlingportClimate", {
	defaults: {
		units: "source",          // "source": as the thermostat; "C" or "F"
		showHumidity: true,
		showMode: true
	},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("climate-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingportClimate.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.api = (window.flingport && window.flingport.climate) || null;
		this.state = null;                            // the last climate.get(); null: none yet
		this.failure = "";                            // climate.get() itself failed
		this.trouble = "";                            // the last change failed: its code
		this.chosen = null;                           // the id of the thermostat on the card
		this.build();
		if (!this.api) return;
		this.changes = new FlingportClimate.Changes((id, change) => this.api.set(id, change), (id, source, error) => this.settled(id, source, error));
		window.flingport.on("climate", (data) => this.take(data));
		window.flingport.store.get("source").then((id) => {
			if (this.chosen === null && typeof id === "string") this.chosen = id;
			this.draw();
		}, () => {});
		this.load();
		this.watch(true);
	},

	suspend () {
		this.watch(false);
	},

	resume () {
		this.watch(true);
		if (this.api) this.load();
	},

	// The "as of" line appears without a new reading, when the old one gets old
	watch (on) {
		clearInterval(this.clock);
		if (on) this.clock = setInterval(() => this.draw(), 30000);
	},

	getDom () {
		return this.dom.root;
	},

	// ---- data -----------------------------------------------------------------------------

	async load () {
		try {
			this.take(await this.api.get());
		} catch (e) {
			this.failure = FlingportClimate.codeOf(e) || (/permission|denied/i.test(String((e && e.message) || e)) ? "access" : "unreachable");
			this.draw();
		}
	},

	take (data) {
		if (!data || !Array.isArray(data.sources)) return;
		this.state = data;
		this.failure = "";
		this.draw();
	},

	settled (id, source, error) {
		this.trouble = error ? FlingportClimate.codeOf(error) || "refused" : "";
		if (source && this.state) this.state = { ...this.state, sources: this.state.sources.map((s) => (s.id === id ? source : s)) };
		this.draw();
		const s = this.source();
		if (!error && s && s.id === id) this.dom.live.textContent = this.spoken(s);
	},

	source () {
		const all = (this.state && this.state.sources) || [];
		const s = all.find((x) => x.id === this.chosen) || all[0];
		return s ? this.changes.over(s) : null;
	},

	change (change) {
		const s = this.source();
		if (!s || !s.canSet || !change) return;
		this.trouble = "";
		this.changes.push(s.id, change);
		this.draw();
	},

	// ---- words ----------------------------------------------------------------------------

	lang () {
		return (typeof config === "object" && config.language) || "en";
	},

	unit (s) {
		return ["C", "F"].includes(this.config.units) ? this.config.units : s.unit;
	},

	number (v) {
		return new Intl.NumberFormat(this.lang(), { maximumFractionDigits: 1 }).format(v);
	},

	degrees (s, v) {
		return `${this.number(FlingportClimate.convert(v, s.unit, this.unit(s)))}°`;
	},

	modeName (mode) {
		const key = `MODE_${String(mode).toUpperCase()}`, name = this.translate(key);
		return name === key ? String(mode) : name;
	},

	spoken (s) {
		if (s.low !== null && s.high !== null) return this.translate("SAY_RANGE", { low: this.degrees(s, s.low), high: this.degrees(s, s.high) });
		if (s.target !== null) return this.translate("SAY_TARGET", { value: this.degrees(s, s.target) });
		return s.mode === null ? "" : this.modeName(s.mode);
	},

	// ---- page -----------------------------------------------------------------------------

	/** The elements are made once and filled in place: the focus stays where the user left it. */
	build () {
		const make = (tag, name, props = {}, ...children) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = `fpc-${name}`;
			el.append(...children);
			return el;
		};
		const d = this.dom = {};
		d.name = make("span", "name");
		d.pick = make("select", "select");
		d.pick.setAttribute("aria-label", this.translate("THERMOSTAT"));
		d.pick.addEventListener("change", () => {
			this.chosen = d.pick.value;
			this.trouble = "";
			window.flingport.store.set("source", this.chosen).catch(() => {});
			this.draw();
		});
		d.modeText = make("span", "quiet");
		d.mode = make("select", "select");
		d.mode.setAttribute("aria-label", this.translate("MODE"));
		d.mode.addEventListener("change", () => this.change({ mode: d.mode.value }));
		d.top = make("div", "top", {}, d.name, d.pick, d.modeText, d.mode);

		d.current = make("span", "current");
		d.unit = make("span", "unit");
		d.humidity = make("span", "quiet");
		d.now = make("div", "now", {}, make("div", "", {}, d.current, d.unit), d.humidity);
		d.steppers = make("div", "steppers");
		d.main = make("div", "main", {}, d.now, d.steppers);
		d.rows = {};
		for (const key of ["target", "low", "high"]) {
			const row = { box: make("div", "row"), label: make("span", "quiet", { textContent: this.translate(key.toUpperCase()) }), value: make("span", "value") };
			for (const [name, dir, sign] of [["less", -1, "−"], ["more", 1, "+"]]) {
				const b = row[name] = make("button", "step", { type: "button", textContent: sign });
				b.addEventListener("click", () => this.press(key, dir));
			}
			row.box.setAttribute("role", "group");
			row.box.setAttribute("aria-label", this.translate(key.toUpperCase()));
			row.box.addEventListener("keydown", (e) => {
				const dir = { ArrowUp: 1, ArrowDown: -1 }[e.key];
				if (!dir) return;
				e.preventDefault();
				this.press(key, dir);
			});
			row.box.append(row.label, row.less, row.value, row.more);
			d.rows[key] = row;
			d.steppers.append(row.box);
		}

		d.text = make("span", "text");
		d.act = make("button", "act", { type: "button" });
		d.act.addEventListener("click", () => this.act());
		d.note = make("div", "note", {}, d.text, d.act);
		d.live = make("div", "live");
		d.live.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.top, d.main, d.note, d.live);
		this.draw();
	},

	press (key, dir) {
		const s = this.source();
		if (s && s[key] !== null) this.change(FlingportClimate.stepChange(s, key, dir));
	},

	async act () {
		if (this.dom.act.dataset.fix !== "settings") {
			this.trouble = "";
			return this.load();
		}
		try {
			await this.api.setup();
		} catch {
			this.failure = "access";
			this.draw();
		}
	},

	/** A line under the values: what is wrong, and the button that helps. */
	say (text, fix = "") {
		const d = this.dom;
		if (d.text.textContent !== text) d.text.textContent = text;
		d.note.hidden = !text;
		d.act.hidden = !fix;
		d.act.dataset.fix = fix;
		d.act.textContent = fix ? this.translate(fix === "settings" ? "SET_UP" : "RETRY") : "";
	},

	draw () {
		const d = this.dom, s = this.api && this.state && this.state.configured ? this.source() : null;
		d.top.hidden = d.main.hidden = !s;
		d.root.classList.toggle("fpc-alone", !s);
		if (!this.api) return this.say(this.translate("NEEDS_FLINGPORT"));
		if (this.failure) {
			d.top.hidden = d.main.hidden = true;
			if (this.failure === "access") return this.say(this.translate("NO_ACCESS"), "retry");
			return this.say(this.translate(`ERROR_${this.failure.toUpperCase()}`), FlingportClimate.fixOf(this.failure));
		}
		if (!this.state) return this.say(this.translate("LOADING"));
		if (!s) return this.say(this.translate("NOT_SET_UP"), "settings");

		const stale = FlingportClimate.isStale(s, Date.now()), empty = s.readAt === null;
		this.drawTop(s);
		d.main.hidden = empty;
		d.main.classList.toggle("fpc-old", stale);
		d.current.textContent = s.current === null ? "—" : this.degrees(s, s.current);
		d.unit.textContent = s.current === null ? "" : this.unit(s);
		d.humidity.hidden = !this.config.showHumidity || s.humidity === null;
		d.humidity.textContent = s.humidity === null ? "" : this.translate("HUMIDITY", { value: this.number(Math.round(s.humidity)) });
		for (const key in d.rows) this.drawRow(s, key);

		if (s.error) {
			const when = stale ? ` ${this.asOf(s)}` : "";
			const known = FlingportClimate.CODES.includes(s.error);
			return this.say(this.translate(known ? `ERROR_${s.error.toUpperCase()}` : "ERROR_UNREACHABLE") + when, FlingportClimate.fixOf(s.error));
		}
		if (this.trouble) {                            // − and + are the retry here
			return this.say(this.translate(`ERROR_${this.trouble.toUpperCase()}`), FlingportClimate.fixOf(this.trouble) === "settings" ? "settings" : "");
		}
		if (empty) return this.say(this.translate("LOADING"));
		if (stale) return this.say(this.asOf(s), "retry");
		this.say(!s.canSet && (s.target !== null || s.low !== null) ? this.translate("VIEW_ONLY") : "");
	},

	asOf (s) {
		const t = new Date(s.readAt), today = t.toDateString() === new Date().toDateString();
		const time = t.toLocaleString(this.lang(), { ...(today ? {} : { day: "numeric", month: "short" }), hour: "numeric", minute: "2-digit" });
		return this.translate("AS_OF", { time });
	},

	options (select, list, value) {
		const key = JSON.stringify(list);
		if (select.dataset.list !== key) {
			select.dataset.list = key;
			select.replaceChildren(...list.map(([v, text]) => new Option(text, v)));
		}
		select.value = value;
	},

	drawTop (s) {
		const d = this.dom, many = this.state.sources.length > 1;
		d.name.hidden = many;
		d.pick.hidden = !many;
		d.name.textContent = s.name;
		if (many) this.options(d.pick, this.state.sources.map((x) => [x.id, x.name || this.translate("SENSOR")]), s.id);
		const mode = this.config.showMode && s.mode !== null && s.readAt !== null, choose = mode && s.canSet && s.modes.length > 1;
		d.modeText.hidden = !mode || choose;
		d.mode.hidden = !choose;
		d.modeText.textContent = mode ? this.modeName(s.mode) : "";
		if (choose) this.options(d.mode, s.modes.map((m) => [m, this.modeName(m)]), s.mode);
		d.top.hidden = !many && !s.name && !mode;
	},

	drawRow (s, key) {
		const row = this.dom.rows[key], v = s[key];
		row.box.hidden = v === null;
		if (v === null) return;
		row.value.textContent = this.degrees(s, v);
		for (const [b, dir, text] of [[row.less, -1, "LOWER"], [row.more, 1, "RAISE"]]) {
			b.hidden = !s.canSet;
			// not `disabled`: at the end of the scale the button would lose the focus
			b.setAttribute("aria-disabled", String(!s.canSet || FlingportClimate.stepChange(s, key, dir) === null));
			b.setAttribute("aria-label", this.translate(text, { what: this.translate(key.toUpperCase()), value: this.degrees(s, v) }));
		}
	}
});
