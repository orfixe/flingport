// SPDX-License-Identifier: MIT
/*
 * Volume ± for MMM-FlingPortVolStep: keys, not a set level.
 * A TV added by its address has no name in the API; it is still there.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

function tvId (state) {
	if (!state || !state.tv || typeof state.tv !== "object") return "";
	if (state.tv.online !== true) return "";
	const name = typeof state.tv.name === "string" ? state.tv.name.trim() : "";
	return name || "\u2022";
}

function canPress (state, busy) {
	if (busy) return false;
	return tvId(state) !== "";
}

function switched (beforeId, state) {
	const now = tvId(state);
	if (!beforeId || !now) return true;
	return beforeId !== now;
}

/** Current volume from state, or null when unknown — never invent. */
function level (state) {
	const v = state && state.volume;
	if (typeof v !== "number" || !Number.isFinite(v)) return null;
	return Math.max(0, Math.min(100, Math.round(v)));
}

/** Why no key can go now: "" - the TV is there; "off" - the chosen TV does not answer; "none" - there is no TV
 *  to name: none is chosen, or one known only by its address is silent. */
function away (state) {
	if (tvId(state) !== "") return "";
	const tv = state && state.tv;
	return tv && typeof tv === "object" && typeof tv.name === "string" && tv.name.trim() ? "off" : "none";
}

const api = { tvId, canPress, switched, away, level };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortVolStep = api;
})(globalThis);
