// SPDX-License-Identifier: MIT
/*
 * Volume presets for MMM-FlingPortVolume: Quiet / Normal / Loud with editable levels.
 * Sends only on an explicit press when the TV is available; no auto-repeat.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const PRESET_KEYS = ["quiet", "normal", "loud"];
const DEFAULTS = { quiet: 10, normal: 25, loud: 50 };

function clamp (v) {
	const n = Math.round(Number(v));
	if (!Number.isFinite(n)) return null;
	return Math.max(0, Math.min(100, n));
}

/** Merge config levels with defaults; each key is 0…100. */
function levels (config) {
	const src = config && typeof config === "object" ? config : {};
	const out = {};
	for (const k of PRESET_KEYS) {
		const c = clamp(src[k]);
		out[k] = c === null ? DEFAULTS[k] : c;
	}
	return out;
}

/** Identity of the selected TV for switch checks (its name: the API gives no address); "" when it is away. */
function tvId (state) {
	if (!state || !state.tv || typeof state.tv !== "object") return "";
	if (state.tv.online !== true) return "";
	const name = typeof state.tv.name === "string" ? state.tv.name.trim() : "";
	return name || "\u2022";                      // added by its address: the API gives no name, the TV is there
}

/** May send a volume level now (online TV, not busy, level known). */
function canPress (state, busy) {
	if (busy) return false;
	return tvId(state) !== "";
}

/** True when the press began on another TV than the one answering now. */
function switched (beforeId, state) {
	const now = tvId(state);
	if (!beforeId || !now) return true;
	return beforeId !== now;
}

/** Current volume from state, or null when unknown — never invent. */
function current (state) {
	const v = state && state.volume;
	return (typeof v === "number" && Number.isFinite(v)) ? clamp(v) : null;
}

/** Why no level can go now: "" - the TV is there; "off" - the chosen TV does not answer; "none" - there is no TV
 *  to name: none is chosen, or one known only by its address is silent. */
function away (state) {
	if (tvId(state) !== "") return "";
	const tv = state && state.tv;
	return tv && typeof tv === "object" && typeof tv.name === "string" && tv.name.trim() ? "off" : "none";
}

const api = { PRESET_KEYS, DEFAULTS, clamp, levels, tvId, canPress, switched, away, current };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortVolume = api;
})(globalThis);
