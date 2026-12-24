// SPDX-License-Identifier: MIT
/* global Module, FlingPortBreak */
/*
 * «Перерыв» / Break — local timer only. No TV commands, no network.
 * Remaining time uses wall-clock endsAt so suspend/hide does not drift.
 */
Module.register("MMM-FlingPortBreak", {
	defaults: {
		minutes: 10
	},

	requiresVersion: "2.1.0",

	getScripts () {
		return [this.file("break-model.js")];
	},

	getStyles () {
		return [this.file("MMM-FlingPortBreak.css")];
	},

	getTranslations () {
		return { en: "translations/en.json", ru: "translations/ru.json" };
	},

	start () {
		this.timer = FlingPortBreak.idle(this.config.minutes);
		this.clock = null;
		this.customOpen = false;
		this.build();
		this.watch(true);
		if (window.flingport && flingport.store) {
			flingport.store.get("break").then((saved) => {
				if (saved && typeof saved === "object" && saved.phase) {
					this.timer = FlingPortBreak.tick(saved, Date.now());
					this.draw();
				}
			}, () => {});
		}
	},

	suspend () {
		this.watch(false);
		this.persist();
	},

	resume () {
		this.timer = FlingPortBreak.tick(this.timer, Date.now());
		this.watch(true);
		this.draw();
	},

	/** The clock goes only while a break runs. */
	watch (on) {
		this.shown = on;
		clearInterval(this.clock);
		this.clock = null;
		if (on && this.timer.phase === "running") this.clock = setInterval(() => this.pulse(), 250);
	},

	pulse () {
		const before = this.timer.phase;
		this.timer = FlingPortBreak.tick(this.timer, Date.now());
		if (this.timer.phase !== before || this.timer.phase === "running") this.draw();
		if (this.timer.phase === "done" && before !== "done") this.persist();
	},

	persist () {
		if (window.flingport && flingport.store) {
			flingport.store.set("break", this.timer).catch(() => {});
		}
	},

	getDom () {
		return this.dom.root;
	},

	build () {
		const make = (tag, name, props = {}, ...kids) => {
			const el = Object.assign(document.createElement(tag), props);
			if (name) el.className = "fpb-" + name;
			el.append(...kids);
			return el;
		};
		const d = this.dom = {};
		d.face = make("div", "face");
		d.face.setAttribute("aria-live", "polite");
		d.presets = make("div", "presets", { role: "group" });
		d.presets.setAttribute("aria-label", this.translate("DURATION"));
		d.presetBtns = {};
		for (const m of FlingPortBreak.PRESETS) {
			const b = make("button", "chip", { type: "button" },
				make("b", "", { textContent: String(m) }), make("span", "", { textContent: this.translate("SHORT", { value: "" }).trim() }));
			b.setAttribute("aria-label", this.translate("MINUTES", { value: String(m) }));
			b.addEventListener("click", () => this.pick(m));
			d.presets.append(b);
			d.presetBtns[m] = b;
		}
		d.custom = make("button", "chip fpb-tune", { type: "button", textContent: this.translate("CUSTOM") });
		d.custom.setAttribute("aria-label", this.translate("CUSTOM"));
		d.custom.addEventListener("click", () => this.custom());
		d.presets.append(d.custom);
		// the custom length: keys on the card (the page has no prompt windows, and typing may belong to the TV)
		d.step = make("div", "step", { role: "group" });
		d.step.setAttribute("aria-label", this.translate("CUSTOM"));
		d.stepVal = make("span", "stepval");
		const stepBtn = (delta) => {
			const text = (delta > 0 ? "+" : "\u2212") + Math.abs(delta);
			const b = make("button", "chip", { type: "button", textContent: text });
			b.setAttribute("aria-label", this.translate("MINUTES", { value: text }));
			b.addEventListener("click", () => this.nudge(delta));
			return b;
		};
		d.stepBtns = [stepBtn(-5), stepBtn(-1), stepBtn(1), stepBtn(5)];
		d.step.append(d.stepBtns[0], d.stepBtns[1], d.stepVal, d.stepBtns[2], d.stepBtns[3]);
		d.actions = make("div", "actions");
		d.start = make("button", "act fpb-go", { type: "button" });
		d.pause = make("button", "act fpb-pause", { type: "button" });
		d.reset = make("button", "act fpb-reset", { type: "button", textContent: this.translate("RESET") });
		d.finish = make("button", "act fpb-finish", { type: "button", textContent: this.translate("FINISH") });
		d.start.addEventListener("click", () => this.go("start"));
		d.pause.addEventListener("click", () => this.go("pause"));
		d.reset.addEventListener("click", () => this.go("reset"));
		d.finish.addEventListener("click", () => this.go("finish"));
		d.actions.append(d.start, d.pause, d.reset, d.finish);
		d.note = make("div", "note");
		d.side = make("div", "side", {}, d.presets);
		d.root = make("div", "card", {}, d.note, make("div", "main", {}, d.face, d.side), d.step, d.actions);
		this.draw();
	},

	pick (minutes, keepOpen) {
		if (!keepOpen) this.customOpen = false;
		this.timer = FlingPortBreak.setMinutes(this.timer, minutes);
		this.persist();
		this.draw();
	},

	custom () {
		if (this.timer.phase === "running" || this.timer.phase === "paused") return;
		this.customOpen = !this.customOpen;
		this.draw();
	},

	nudge (delta) {
		if (this.timer.phase === "running" || this.timer.phase === "paused") return;
		const cur = Math.round(this.timer.durationMs / 60000);
		this.pick(FlingPortBreak.clampMinutes(cur + delta), true);
	},

	go (act) {
		const now = Date.now();
		if (act === "start") {
			this.timer = this.timer.phase === "paused"
				? FlingPortBreak.resume(this.timer, now)
				: FlingPortBreak.start(this.timer, now);
		} else if (act === "pause") this.timer = FlingPortBreak.pause(this.timer, now);
		else if (act === "reset") this.timer = FlingPortBreak.reset(this.timer);
		else if (act === "finish") this.timer = FlingPortBreak.finish(this.timer);
		this.watch(this.shown !== false);
		this.persist();
		this.draw();
	},

	draw () {
		const d = this.dom, t = this.timer, now = Date.now();
		const ms = FlingPortBreak.left(t, now);
		d.face.textContent = FlingPortBreak.format(ms);
		d.face.style.setProperty("--fpb-left", (t.durationMs > 0 ? Math.min(100, 100 * ms / t.durationMs) : 0) + "%");
		const mins = Math.round(t.durationMs / 60000);
		for (const m of FlingPortBreak.PRESETS) {
			d.presetBtns[m].setAttribute("aria-pressed", String(m === mins && FlingPortBreak.PRESETS.includes(mins)));
			d.presetBtns[m].disabled = t.phase === "running" || t.phase === "paused";
		}
		d.custom.disabled = t.phase === "running" || t.phase === "paused";
		d.custom.dataset.escape = this.customOpen && !d.custom.disabled ? "1" : "";
		d.custom.setAttribute("aria-pressed", String(this.customOpen || !FlingPortBreak.PRESETS.includes(mins)));
		const running = t.phase === "running", paused = t.phase === "paused", done = t.phase === "done";
		d.side.hidden = running || paused;
		d.root.classList.toggle("fpb-busy", running || paused);
		d.step.hidden = !this.customOpen || running || paused;
		d.stepVal.textContent = this.translate("MINUTES", { value: String(mins) });
		d.stepBtns[0].disabled = d.stepBtns[1].disabled = mins <= FlingPortBreak.MIN_CUSTOM;
		d.stepBtns[2].disabled = d.stepBtns[3].disabled = mins >= FlingPortBreak.MAX_CUSTOM;
		d.start.hidden = running;
		d.pause.hidden = !running;
		d.start.textContent = this.translate(paused ? "CONTINUE" : done ? "AGAIN" : "START");
		d.pause.textContent = this.translate("PAUSE");
		// only the keys that do something now
		d.reset.hidden = t.phase === "idle" && ms === t.durationMs;
		d.finish.hidden = t.phase === "idle" || done;
		d.note.textContent = done ? this.translate("DONE") : "";
		d.root.classList.toggle("fpb-over", done);
	}
});
