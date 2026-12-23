// SPDX-License-Identifier: BSL-1.0
/*
 * The part of MMM-FlingPortClimate without a page in it: numbers, what an error asks for, and
 * the changes on their way to the thermostat. test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const STALE_MS = 3 * 60 * 1000;          // FlingPort reads every minute: three missed readings

// What the user can do about an error; anything unknown is worth another try
const FIX_IN_SETTINGS = ["address", "insecure", "tls", "redirect", "not_ha", "auth", "blocked", "locked", "missing", "shortcut", "output"];
const FIX_BY_RETRY = ["unreachable", "starting", "busy", "unavailable", "refused", "invalid"];
const CODES = [...FIX_IN_SETTINGS, ...FIX_BY_RETRY];
const fixOf = (code) => (FIX_IN_SETTINGS.includes(code) ? "settings" : "retry");

/** The code in a rejected promise: native code rejects with one of CODES, perhaps inside a longer text. */
function codeOf (error) {
	const words = String((error && error.message) || error).split(/[^a-z_]+/);
	return CODES.find((c) => words.includes(c)) || "";
}

/** The text of a source's error: a sensor is not called a thermostat. Without `kind` (an older
 *  FlingPort, the Mac) every source is a thermostat. */
function errorKey (source) {
	const code = CODES.includes(source.error) ? source.error : "unreachable";
	const own = source.kind === "sensor" && ["unreachable", "missing", "unavailable"].includes(code);
	return `ERROR_${own ? "SENSOR_" : ""}${code.toUpperCase()}`;
}

/** What the card has to show: "now" (the room's temperature, the large number), "goal" (no reading,
 *  so the target is the large one) or "" (neither: only the humidity, or nothing). */
const leading = (source) => (source.current !== null ? "now" : source.target !== null || source.low !== null ? "goal" : "");

const round = (v) => Math.round(v * 100) / 100;

/** The next value up (dir 1) or down (dir -1) on the step's grid: 22.2 goes to 22.5, not 22.7. */
function nudge (v, dir, step, min, max) {
	const n = v / step, e = 1e-6;
	const next = (dir > 0 ? Math.floor(n + e) + 1 : Math.ceil(n - e) - 1) * step;
	return round(Math.min(max, Math.max(min, next)));
}

/** `key` ("target", "low" or "high") of `source` one step further, as a change for climate.set(), or
 *  null at the end of the scale. Low and high stay a step apart. */
function stepChange (source, key, dir) {
	let { min, max } = source;
	const { step } = source, v = source[key];
	if (key === "low") max = Math.min(max, source.high - step);
	if (key === "high") min = Math.max(min, source.low + step);
	if (v === null || (dir > 0 ? v >= max : v <= min)) return null;
	const next = nudge(v, dir, step, min, max);
	if (key === "target") return { target: next };
	return { low: source.low, high: source.high, [key]: next };
}

const convert = (v, from, to) => (v === null || from === to ? v : to === "F" ? v * 9 / 5 + 32 : (v - 32) * 5 / 9);

const isStale = (source, now) => source.readAt !== null && (Boolean(source.error) || now - source.readAt > STALE_MS);

/**
 * Changes on their way. A tap shows at once and is sent when the tapping stops; while one is being
 * sent the next waits, and only the last value goes out.
 *   send(id, change) -> Promise of the new source
 *   done(id, source, error): the last change of `id` has been answered (one of the two is null)
 */
class Changes {
	constructor (send, done, delay = 600) {
		Object.assign(this, { send, done, delay });
		this.pending = new Map();                 // "id|kind" -> {id, change, timer, busy, dirty}
	}

	/** `change` replaces the waiting one of its kind. A new mode also drops a target still waiting: it
	 *  was meant for the old mode, and would reach the thermostat after the new one is on. */
	push (id, change) {
		const temp = this.pending.get(`${id}|temp`);
		if ("mode" in change && temp) {
			clearTimeout(temp.timer);
			temp.timer = null;
			temp.dirty = false;
			if (!temp.busy) this.pending.delete(`${id}|temp`);
		}
		const key = `${id}|${"mode" in change ? "mode" : "temp"}`;
		const p = this.pending.get(key) || { id, busy: false };
		p.change = change;
		p.dirty = true;
		this.pending.set(key, p);
		clearTimeout(p.timer);
		p.timer = setTimeout(() => this.#go(key, p), "mode" in change ? 0 : this.delay);
	}

	/** Send what waits now: the card is about to be hidden. */
	flush () {
		for (const [key, p] of this.pending) {
			if (!p.timer) continue;
			clearTimeout(p.timer);
			this.#go(key, p);
		}
	}

	async #go (key, p) {
		p.timer = null;
		if (p.busy) return;                       // the end of that one sends this one
		p.busy = true;
		p.dirty = false;
		let source = null, error = null;
		try {
			source = await this.send(p.id, p.change);
		} catch (e) {
			error = e || new Error("refused");
		}
		p.busy = false;
		if (p.dirty) {
			if (p.timer === null) this.#go(key, p);
			return;
		}
		this.pending.delete(key);
		this.done(p.id, source, error);
	}

	/** `source` as the user has set it, whatever the thermostat says yet. */
	over (source) {
		let s = source;
		for (const p of this.pending.values()) {
			if (p.id !== source.id) continue;
			// a target set before the mode changed says nothing about the new mode's range
			if (Object.keys(p.change).every((k) => source[k] !== null)) s = { ...s, ...p.change };
		}
		return s;
	}
}

const api = { STALE_MS, CODES, fixOf, codeOf, errorKey, leading, nudge, stepChange, convert, isStale, Changes };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortClimate = api;
})(globalThis);
