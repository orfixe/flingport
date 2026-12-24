// SPDX-License-Identifier: MIT
/* global Module, FlingPortSleep */
/*
 * «Таймер сна» / Sleep timer — the TV turns off in N minutes. The timer is FlingPort's own
 * (flingport.sleep), the one in the panel's menu: set there, it shows here, and it runs on
 * when this page is unloaded. The page keeps no time of its own.
 */
Module.register("MMM-FlingPortSleep", {
	defaults: {},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("sleep-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortSleep.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.raw = null;                 // the TV
		this.timer = null;               // FlingPort's timer, once it has answered
		this.host = "";                  // why there is no timer to show: "" | "denied" | "none"
		this.busy = false;
		this.failed = "";
		this.customOpen = false;
		this.minutes = FlingPortSleep.CUSTOM;
		this.asked = 0;
		this.clock = null;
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
		flingport.on("sleep", (t) => this.take(t));
		this.ask();
		this.watch(true);
		if (flingport.store) {
			flingport.store.get("minutes").then((m) => {
				if (typeof m === "number") this.minutes = FlingPortSleep.clampMinutes(m);
				this.draw();
			}, () => {});
		}
	},

	suspend () {
		this.watch(false);
	},

	resume () {
		this.watch(true);
		this.ask();                      // the menu may have changed the timer meanwhile
	},

	/** The clock goes only while there is a time to count. */
	watch (on) {
		this.shown = on;
		this.tick();
	},

	tick () {
		clearInterval(this.clock);
		this.clock = null;
		if (this.shown && FlingPortSleep.phase(this.timer) === "running") this.clock = setInterval(() => this.pulse(), 500);
	},

	pulse () {
		if (FlingPortSleep.phase(this.timer) !== "running") return;
		const now = Date.now();
		this.dom.face.textContent = FlingPortSleep.format(FlingPortSleep.left(this.timer, now));
		// the time is up and FlingPort has not said so yet: ask, now and then
		if (now >= this.timer.until && now - this.asked > 3000) this.ask();
	},

	ask () {
		this.asked = Date.now();
		if (!flingport.sleep) {
			this.host = "none";
			this.draw();
			return;
		}
		flingport.sleep.get().then((t) => this.take(t), (e) => {
			this.host = /permission|denied/i.test(String((e && (e.code || e.message)) || e)) ? "denied" : "none";
			this.draw();
		});
	},

	take (t) {
		this.host = "";
		this.timer = FlingPortSleep.read(t);
		this.tick();
		this.draw();
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = "fpsl-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		// running: what will happen, the time left, the way out
		d.face = make("div", "face");
		d.face.setAttribute("role", "timer");
		d.cancel = make("button", "act fpsl-cancel", { type: "button", textContent: this.translate("CANCEL") });
		d.cancel.addEventListener("click", () => this.set(0));
		d.run = make("div", "run", {}, make("div", "time", {}, make("div", "label", { textContent: this.translate("RUNNING") }), d.face), d.cancel);
		// idle: one press starts a timer
		d.presets = make("div", "presets", { role: "group" });
		d.presets.setAttribute("aria-label", this.translate("LABEL"));
		d.presetBtns = {};
		for (const m of FlingPortSleep.PRESETS) {
			const b = make("button", "chip", { type: "button" },
				make("b", "", { textContent: String(m) }), make("span", "", { textContent: this.translate("SHORT", { value: "" }).trim() }));
			b.setAttribute("aria-label", this.translate("MINUTES", { value: String(m) }));
			b.addEventListener("click", () => this.set(m));
			d.presets.append(b);
			d.presetBtns[m] = b;
		}
		d.custom = make("button", "chip fpsl-tune", { type: "button", textContent: this.translate("CUSTOM") });
		d.custom.addEventListener("click", () => this.custom());
		d.presets.append(d.custom);
		// the custom length: keys on the card (the page has no prompt windows, and typing may belong to the TV)
		d.stepVal = make("span", "stepval");
		const stepBtn = (delta) => {
			const text = (delta > 0 ? "+" : "\u2212") + Math.abs(delta);
			const b = make("button", "chip", { type: "button", textContent: text });
			b.setAttribute("aria-label", this.translate("MINUTES", { value: text }));
			b.addEventListener("click", () => this.nudge(delta));
			return b;
		};
		d.stepBtns = [stepBtn(-5), stepBtn(-1), stepBtn(1), stepBtn(5)];
		d.go = make("button", "act fpsl-go", { type: "button", textContent: this.translate("GO") });
		d.go.addEventListener("click", () => this.set(this.minutes));
		d.step = make("div", "editor", {},
			make("div", "step", { role: "group" }, d.stepBtns[0], d.stepBtns[1], d.stepVal, d.stepBtns[2], d.stepBtns[3]),
			d.go);
		d.idle = make("div", "idle", {}, make("div", "label", { textContent: this.translate("LABEL") }), d.presets, d.step);
		d.note = make("div", "note");
		d.note.setAttribute("role", "status");
		d.root = make("div", "card", {}, d.run, d.idle, d.note);
		this.draw();
	},

	custom () {
		this.customOpen = !this.customOpen;
		this.draw();
	},

	nudge (delta) {
		this.minutes = FlingPortSleep.clampMinutes(this.minutes + delta);
		if (flingport.store) flingport.store.set("minutes", this.minutes).catch(() => {});
		this.draw();
	},

	/** Start a timer of `minutes`; 0 cancels the running one. */
	async set (minutes) {
		if (this.busy || this.host) return;
		if (minutes > 0 && !FlingPortSleep.canSet(this.raw, this.timer, false)) return;
		this.busy = true;
		this.failed = "";
		this.draw();
		try {
			this.timer = FlingPortSleep.read(await flingport.sleep.set(minutes));
			this.customOpen = false;
		} catch (e) {
			this.failed = minutes > 0 ? "FAILED_SET" : "FAILED_CANCEL";
		} finally {
			this.busy = false;
			this.tick();
			this.draw();
		}
	},

	draw () {
		const d = this.dom, M = FlingPortSleep;
		if (!window.flingport || this.host) {            // nothing to press: one line says why
			d.run.hidden = d.idle.hidden = true;
			d.note.textContent = this.translate(!window.flingport ? "ONLY" : this.host === "denied" ? "DENIED" : "NONE");
			d.root.classList.toggle("fpsl-over", false);
			return;
		}
		const running = M.phase(this.timer) === "running";
		d.run.hidden = !running;
		d.idle.hidden = running;
		d.face.textContent = M.format(M.left(this.timer, Date.now()));
		d.cancel.disabled = this.busy;
		const can = M.canSet(this.raw, this.timer, this.busy);
		for (const m of M.PRESETS) d.presetBtns[m].disabled = !can;
		d.custom.disabled = !can;
		d.custom.dataset.escape = this.customOpen && can ? "1" : "";
		d.custom.setAttribute("aria-pressed", String(this.customOpen && can));
		d.step.hidden = !this.customOpen || !can;
		d.stepVal.textContent = this.translate("MINUTES", { value: String(this.minutes) });
		d.stepBtns[0].disabled = d.stepBtns[1].disabled = this.minutes <= M.MIN_CUSTOM;
		d.stepBtns[2].disabled = d.stepBtns[3].disabled = this.minutes >= M.MAX_CUSTOM;
		const fired = !running && !this.failed && M.showFired(this.raw, this.timer);
		const gone = this.raw && this.raw.told === true ? "" : M.away(this.raw);      // "Now on TV" says it already
		d.note.textContent = this.failed ? this.translate(this.failed)
			: fired ? this.translate(M.fired(this.raw))
				: !running && this.raw !== null && gone ? this.translate(gone === "none" ? "NO_TV" : "AWAY") : "";
		d.root.classList.toggle("fpsl-over", fired);
	}
});
