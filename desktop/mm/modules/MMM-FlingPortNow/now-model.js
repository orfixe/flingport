// SPDX-License-Identifier: MIT
/*
 * MMM-FlingPortNow without a page: what to show from flingport.state().
 * Never invents app, title, pause or volume — missing fields stay empty.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

/** Snapshot for the card. `state` is public_state() or null (bridge missing / not yet). */
function view (state) {
	if (!state || typeof state !== "object") return { kind: "no_data" };
	const tv = state.tv;
	if (!tv || typeof tv !== "object") return { kind: "no_tv" };
	if (tv.online !== true) {
		// no name: no TV is chosen, or one known only by its address is silent - there is no TV to name
		return str(tv.name) ? { kind: "away", name: str(tv.name) } : { kind: "no_tv" };
	}
	return {
		kind: "ok",
		name: str(tv.name),
		app: str(state.app),
		title: str(state.title),
		playing: state.playing === true ? true : (state.playing === false && str(state.title) !== "") ? false : null,
		volume: num(state.volume)
	};
}

function str (v) {
	if (typeof v !== "string") return "";
	const t = v.trim();
	return t;
}

function num (v) {
	return typeNum(v) ? Math.max(0, Math.min(100, Math.round(v))) : null;
}

function typeNum (v) {
	return (typeof v === "number" || typeof v === "bigint") && Number.isFinite(Number(v));
}

/** True when a line has a real value to show (not "no data"). */
function has (v) {
	return v !== null && v !== undefined && v !== "";
}

const api = { view, has, str, num };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortNow = api;
})(globalThis);
