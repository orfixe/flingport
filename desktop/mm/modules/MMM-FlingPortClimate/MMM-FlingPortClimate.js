// SPDX-License-Identifier: BSL-1.0
/* global Module, FlingPortClimate, config */
/*
 * Room temperature, humidity and the thermostat's target on a FlingPort card.
 * A MagicMirror² module by its form; the data comes from window.flingport.climate, which only FlingPort has.
 * The module makes no network requests and never sees an address or a token.
 */
Module.register("MMM-FlingPortClimate", {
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
		return [this.file("MMM-FlingPortClimate.css")];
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
		this.changes = new FlingPortClimate.Changes((id, change) => this.api.set(id, change), (id, source, error) => this.settled(id, source, error));
		window.flingport.on("climate", (data) => this.take(data));
		window.flingport.store.get("source").then((id) => {
			if (this.chosen === null && typeof id === "string") this.chosen = id;
			this.draw();
		}, () => {});
		this.load();
		this.watch(true);
	},

	suspend () {
		if (this.changes) this.changes.flush();
		this.watch(false);
	},

	resume () {
		this.watch(true);
		this.draw();                                  // an old reading must not pass for a fresh one until the answer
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
			this.failure = FlingPortClimate.codeOf(e) || (/permission|denied/i.test(String((e && e.message) || e)) ? "access" : "unreachable");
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
		this.trouble = error ? FlingPortClimate.codeOf(error) || "refused" : "";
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
		return `${(typeof config === "object" && config.language) || "en"}-u-nu-latn`;    // one kind of digits on all cards
	},

	unit (s) {
		return ["C", "F"].includes(this.config.units) ? this.config.units : s.unit;
	},

	number (v) {
		return new Intl.NumberFormat(this.lang(), { maximumFractionDigits: 1 }).format(v);
	},

	degrees (s, v) {
		return `${this.number(FlingPortClimate.convert(v, s.unit, this.unit(s)))}°`;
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
		d.top = make("div", "top", {}, d.name, d.pick, d.modeText);

		d.current = make("span", "current");
		d.unit = make("span", "unit");
		d.reads = make("span", "", {}, d.current, d.unit);
		d.reads.dir = "ltr";                          // "21.4°C" in a line that runs from the right, too
		d.humidity = make("span", "humidity");
		d.reading = make("div", "reading", {}, d.reads);
		d.now = make("div", "now", {}, d.reading, d.humidity);
		d.steppers = make("div", "steppers");
		// Where the target stands between the thermostat's lowest and highest, and the room beside it
		d.span = make("div", "span");
		d.room = make("div", "room");
		d.scale = make("div", "scale", {}, d.span, d.room);
		d.scale.setAttribute("aria-hidden", "true");
		d.modes = make("div", "modes");
		d.modes.setAttribute("role", "group");
		d.modes.setAttribute("aria-label", this.translate("MODE"));
		d.main = make("div", "main", {}, d.now, d.steppers, d.scale, d.modes);
		d.rows = {};
		for (const key of ["target", "low", "high"]) {
			const row = { box: make("div", "row"), label: make("span", "quiet", { textContent: this.translate(key.toUpperCase()) }), value: make("span", "value") };
			for (const [name, dir, sign] of [["less", -1, "−"], ["more", 1, "+"]]) {
				const b = row[name] = make("button", "tile fpc-step", { type: "button" }, make("span", "", { textContent: sign }));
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
			row.box.append(row.less, make("div", "goal", {}, row.label, row.value), row.more);
			d.rows[key] = row;
			d.steppers.append(row.box);
		}

		d.text = make("span", "text");
		d.text.setAttribute("role", "status");
		d.act = make("button", "tile fpc-act", { type: "button" });
		d.act.addEventListener("click", () => this.act());
		d.note = make("div", "note", {}, d.text, d.act);
		d.live = make("div", "live");
		d.live.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.top, d.main, d.note, d.live);
		this.draw();
	},

	press (key, dir) {
		const s = this.source();
		if (s && s[key] !== null) this.change(FlingPortClimate.stepChange(s, key, dir));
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

	/** What had the focus may be gone with the error that hid it: the button that helps takes over. */
	draw () {
		const d = this.dom, at = document.activeElement, held = d.root.contains(at) && at !== d.act;
		this.fill();
		if (held && !d.act.hidden && at.closest("[hidden]")) d.act.focus();
	},

	fill () {
		const d = this.dom, s = this.api && this.state && this.state.configured ? this.source() : null;
		d.top.hidden = d.main.hidden = !s;
		d.root.classList.toggle("fpc-alone", !s);
		if (!this.api) return this.say(this.translate("NEEDS_FLINGPORT"));
		if (this.failure) {
			d.top.hidden = d.main.hidden = true;
			if (this.failure === "access") return this.say(this.translate("NO_ACCESS"), "retry");
			return this.say(this.translate(`ERROR_${this.failure.toUpperCase()}`), FlingPortClimate.fixOf(this.failure));
		}
		if (!this.state) return this.say(this.translate("LOADING"));
		if (!s) return this.say(this.translate("NOT_SET_UP"), "settings");

		const stale = FlingPortClimate.isStale(s, Date.now()), empty = s.readAt === null;
		this.drawTop(s);
		const lead = FlingPortClimate.leading(s);
		d.main.classList.toggle("fpc-old", stale);
		d.main.classList.toggle("fpc-lead", lead === "goal");
		d.main.classList.toggle("fpc-off", s.mode === "off");       // the target waits, nothing is heated or cooled to it
		d.reading.hidden = s.current === null;
		d.current.textContent = s.current === null ? "" : this.degrees(s, s.current);
		d.unit.textContent = s.current === null ? "" : this.unit(s);
		d.humidity.hidden = !this.config.showHumidity || s.humidity === null;
		d.humidity.textContent = s.humidity === null ? "" : this.translate("HUMIDITY", { value: this.number(Math.round(s.humidity)) });
		d.now.hidden = d.reading.hidden && d.humidity.hidden;
		d.main.hidden = empty || (lead === "" && d.now.hidden);
		for (const key in d.rows) this.drawRow(s, key);
		this.drawScale(s);
		this.drawModes(s);

		if (s.error) {
			const when = stale ? ` ${this.asOf(s)}` : "";
			return this.say(this.translate(FlingPortClimate.errorKey(s)) + when, FlingPortClimate.fixOf(s.error));
		}
		if (this.trouble) {                            // − and + are the retry here
			const when = stale ? ` ${this.asOf(s)}` : "";
			return this.say(this.translate(`ERROR_${this.trouble.toUpperCase()}`) + when, FlingPortClimate.fixOf(this.trouble) === "settings" ? "settings" : "");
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
		d.name.textContent = d.name.title = d.pick.title = s.name;
		d.pick.dir = /^[^A-Za-z\u00c0-\u058f\u0900-\uffff]*[\u0590-\u08ff]/.test(s.name) ? "rtl" : "ltr";      // a long name is cut at its end
		if (many) this.options(d.pick, this.state.sources.map((x) => [x.id, x.name || this.translate("SENSOR")]), s.id);
		const said = this.hasMode(s) && !this.canChoose(s);
		d.modeText.hidden = !said;
		d.modeText.textContent = said ? this.modeName(s.mode) : "";
		d.top.hidden = !many && !s.name && !said;
	},

	hasMode (s) {
		return Boolean(this.config.showMode) && s.mode !== null && s.readAt !== null;
	},

	canChoose (s) {
		return this.hasMode(s) && s.canSet && s.modes.length > 1;
	},

	/** The modes as tiles; made again only when the thermostat has other ones, so the focus stays. */
	drawModes (s) {
		const d = this.dom, choose = this.canChoose(s);
		d.modes.hidden = !choose;
		if (!choose) return;
		const key = JSON.stringify([s.id, s.modes]);
		if (d.modes.dataset.list !== key) {
			d.modes.dataset.list = key;
			d.modes.replaceChildren(...s.modes.map((m) => {
				const word = document.createElement("span"), b = document.createElement("button");
				word.textContent = this.modeName(m);
				b.type = "button";
				b.className = `fpc-tile fpc-mode fpc-is-${/^[a-z_]+$/.test(m) ? m : "other"}`;
				b.dataset.mode = m;
				b.append(word);
				b.addEventListener("click", () => {
					const now = this.source();
					if (now && now.mode !== m) this.change({ mode: m });
				});
				return b;
			}));
		}
		for (const b of d.modes.children) b.setAttribute("aria-pressed", String(b.dataset.mode === s.mode));
	},

	drawScale (s) {
		const d = this.dom, { min, max } = s, from = s.low === null ? min : s.low, to = s.high === null ? s.target : s.high;
		d.scale.hidden = min === null || max === null || max <= min || to === null;
		if (d.scale.hidden) return;
		const at = (v) => Math.min(100, Math.max(0, (v - min) / (max - min) * 100));
		d.span.style.insetInlineStart = `${at(from)}%`;
		d.span.style.width = `${at(to) - at(from)}%`;
		d.room.hidden = s.current === null;
		if (s.current !== null) d.room.style.insetInlineStart = `${at(s.current)}%`;
	},

	drawRow (s, key) {
		const row = this.dom.rows[key], v = s[key];
		row.box.hidden = v === null;
		if (v === null) return;
		row.value.textContent = this.degrees(s, v);
		for (const [b, dir, text] of [[row.less, -1, "LOWER"], [row.more, 1, "RAISE"]]) {
			b.hidden = !s.canSet;
			// not `disabled`: at the end of the scale the button would lose the focus
			b.setAttribute("aria-disabled", String(!s.canSet || FlingPortClimate.stepChange(s, key, dir) === null));
			b.setAttribute("aria-label", this.translate(text, { what: this.translate(key.toUpperCase()), value: this.degrees(s, v) }));
		}
	}
});
