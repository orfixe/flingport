// SPDX-License-Identifier: MIT
/*
 * MMM-FlingPortDim without a page: what the card offers for what FlingPort tells of Fling Agent.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const LEVELS = [0, 20, 40, 60, 80];
const STEPS = [-60, -15, 15, 60];
const STATES = ["checking", "asking", "noadb", "missing", "old", "silent", "ok"];
const ACTION = { noadb: "connect", asking: "connect", missing: "install", old: "install", silent: "start" };
const WHY = { noadb: "WHY_ADB", asking: "ASKING", missing: "NEEDS", old: "NEEDS", silent: "STOPPED", checking: "CHECKING" };

const whole = (v, least, most) => Number.isInteger(v) && v >= least && v <= most;

/** Dimming by the hour as the TV keeps it, times in minutes of its day; null: the helper there has no such thing. */
function hours (h) {
	if (!h || typeof h !== "object" || !whole(h.level, 1, 100) || !whole(h.from, 0, 1439) || !whole(h.to, 0, 1439)) return null;
	return { on: h.on === true, level: h.level, from: h.from, to: h.to, skew: Number.isInteger(h.skew) ? h.skew : 0 };
}

const time = (m) => Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0");

/** A time moved by an hour, or to the next quarter. */
const nudge = (m, d) => ((Math.abs(d) === 60 ? m + d : d > 0 ? (Math.floor(m / 15) + 1) * 15 : Math.floor((m - 1) / 15) * 15) + 1440) % 1440;

/** What flingport.agent gave, whatever it was. dim: the level the TV told, null when it told none. */
function read (data) {
	const d = data && typeof data === "object" ? data : {};
	return {
		state: STATES.includes(d.state) ? d.state : "checking",
		dim: LEVELS.includes(d.dim) ? d.dim : null,
		dims: d.dims === true,
		busy: d.busy === "install" || d.busy === "clean" ? d.busy : "",
		tv: typeof d.tvId === "string" ? d.tvId : "",
		online: d.online !== false,
		again: d.again === true,
		hours: hours(d.hours)
	};
}

/**
 * Can the levels be pressed? An older agent that can dim already needs no update for it. With the connection
 * gone FlingPort says "dims" while it may connect again by itself: the press does that.
 */
const ready = (a) => a.dims;

/** The one key under the levels: what is missing before the picture can be dimmed; "" when nothing is. */
const action = (a) => ready(a) ? "" : a.online || a.state === "checking" ? ACTION[a.state] || "" : "connect";

/**
 * The line that explains: what dimming is, or what it waits for. `again`: ADB was set up for this TV before and
 * is only away for now, so the line is not the one about setting it up.
 */
const why = (a) => {
	const key = ready(a) ? "WHAT" : a.online ? WHY[a.state] || "NEEDS" : "WHY_ADB";
	return key === "WHY_ADB" && a.again ? "WHY_ADB_AGAIN" : key;
};

const api = { LEVELS, STEPS, read, time, nudge, ready, action, why };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortDim = api;
})(globalThis);
