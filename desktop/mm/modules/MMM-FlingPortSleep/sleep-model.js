// SPDX-License-Identifier: MIT
/*
 * Sleep timer for MMM-FlingPortSleep. The timer itself is FlingPort's (flingport.sleep): the page only
 * shows it, so it runs on after the page is unloaded and is the one the panel's menu sets.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const PRESETS = [15, 30, 60];          // minutes
const CUSTOM = 45;                     // where "Custom" starts
const MIN_CUSTOM = 1;
const MAX_CUSTOM = 240;

/** Clamp a custom length in whole minutes. */
function clampMinutes (m) {
	const n = Math.round(Number(m));
	if (!Number.isFinite(n)) return CUSTOM;
	return Math.max(MIN_CUSTOM, Math.min(MAX_CUSTOM, n));
}

/** Identity of the selected TV (its name: the API gives no address); "" when it is away. */
function tvId (state) {
	if (!state || !state.tv || typeof state.tv !== "object") return "";
	if (state.tv.online !== true) return "";
	if (typeof state.tv.id === "string" && state.tv.id) return state.tv.id;      // two TVs may have one name
	const name = typeof state.tv.name === "string" ? state.tv.name.trim() : "";
	return name || "\u2022";
}

/** Why no timer can be set now: "" - the TV is there; "off" - the chosen TV does not answer; "none" - there is
 *  no TV to name: none is chosen, or one known only by its address is silent. */
function away (state) {
	if (tvId(state) !== "") return "";
	const tv = state && state.tv;
	return tv && typeof tv === "object" && typeof tv.name === "string" && tv.name.trim() ? "off" : "none";
}

/** What flingport.sleep gave, whatever it was: {until: epoch ms or null, fired}. */
function read (data) {
	const d = data && typeof data === "object" ? data : {};
	const until = typeof d.until === "number" && Number.isFinite(d.until) ? d.until : null;
	return { until, fired: until === null && d.fired === true };
}

/** "running" - the TV will turn off; "fired" - the last timer turned it off; "idle". */
function phase (timer) {
	if (!timer) return "idle";
	return timer.until !== null ? "running" : timer.fired ? "fired" : "idle";
}

/** Milliseconds until the TV turns off; 0 with no timer. */
function left (timer, now) {
	return timer && timer.until !== null ? Math.max(0, timer.until - now) : 0;
}

/** May a timer be set now? */
function canSet (state, timer, busy) {
	return !busy && !!timer && tvId(state) !== "";
}

/** "The timer turned the TV off" is news until the TV plays again. */
function showFired (state, timer) {
	return phase(timer) === "fired" && !(tvId(state) !== "" && state.playing === true);
}

/** m:ss, or h:mm:ss from an hour on; never negative. */
function format (ms) {
	const s = Math.max(0, Math.ceil(ms / 1000));
	const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, r = String(s % 60).padStart(2, "0");
	return h ? h + ":" + String(m).padStart(2, "0") + ":" + r : m + ":" + r;
}

/** What to say after the timer: the TV is off only once it has stopped answering. */
const fired = (state) => state && state.tv && state.tv.online === false ? "FIRED" : "SENT";

const api = { fired, PRESETS, CUSTOM, MIN_CUSTOM, MAX_CUSTOM, clampMinutes, tvId, away, read, phase, left, canSet, showFired, format };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortSleep = api;
})(globalThis);
