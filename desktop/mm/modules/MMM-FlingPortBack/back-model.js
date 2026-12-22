// SPDX-License-Identifier: MIT
/*
 * Back key for MMM-FlingPortBack: whether the card may send a key now.
 * A TV added by its address has no name in the API; it is still there.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

/** Identity of the selected TV (its name: the API gives no address); "" when it is away. */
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

/** True when the press began on another TV than the one answering now. */
function switched (beforeId, state) {
	const now = tvId(state);
	if (!beforeId || !now) return true;
	return beforeId !== now;
}

const api = { tvId, canPress, switched };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortBack = api;
})(globalThis);
