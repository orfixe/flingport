// SPDX-License-Identifier: MIT
/*
 * Mute key for MMM-FlingPortMute.
 * The public TV state has no mute flag: the card is a toggle, never an invented status.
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

const api = { tvId, canPress, switched };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortMute = api;
})(globalThis);
