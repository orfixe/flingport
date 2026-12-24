// SPDX-License-Identifier: MIT
/*
 * Play / Pause for MMM-FlingPortPlay.
 * A TV added by its address has no name in the API; it is still there.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

function tvId (state) {
	if (!state || !state.tv || typeof state.tv !== "object") return "";
	if (state.tv.online !== true) return "";
	if (typeof state.tv.id === "string" && state.tv.id) return state.tv.id;      // two TVs may have one name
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

/** True only when the TV says something is playing. */
function playing (state) {
	return !!(state && state.playing === true);
}

/** Why no key can go now: "" - the TV is there; "off" - the chosen TV does not answer; "none" - there is no TV
 *  to name: none is chosen, or one known only by its address is silent. */
function away (state) {
	if (tvId(state) !== "") return "";
	const tv = state && state.tv;
	return tv && typeof tv === "object" && typeof tv.name === "string" && tv.name.trim() ? "off" : "none";
}

const api = { tvId, canPress, switched, away, playing };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortPlay = api;
})(globalThis);
