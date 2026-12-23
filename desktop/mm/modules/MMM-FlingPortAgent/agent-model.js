// SPDX-License-Identifier: MIT
/*
 * MMM-FlingPortAgent without a page: what the card says and offers for what FlingPort tells of Fling Agent.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const STATES = ["checking", "asking", "noadb", "missing", "old", "silent", "ok"];
const PROBLEMS = ["hot", "disk_low", "ram_low", "wifi_weak"];      // the rest FlingPort and the agent see to themselves
const LEVELS = [0, 20, 40, 60, 80];
const ACTION = { noadb: "connect", asking: "connect", missing: "install", old: "install", silent: "start" };

/** What flingport.agent gave, whatever it was. */
function read (data) {
	const d = data && typeof data === "object" ? data : {};
	const problems = (Array.isArray(d.problems) ? d.problems : [])
		.filter((p) => p && PROBLEMS.includes(p.code))
		.map((p) => ({ code: p.code, detail: typeof p.detail === "string" ? p.detail.slice(0, 40) : "" }));
	return {
		state: STATES.includes(d.state) ? d.state : "checking",
		problems,
		dim: typeof d.dim === "number" && d.dim >= 0 && d.dim <= 80 ? d.dim : null,
		busy: d.busy === "install",
		online: d.online !== false
	};
}

/** The one key under the state: its action, or "" for none. A TV that is asleep keeps what was known last. */
const action = (a) => a.online || a.state === "checking" ? ACTION[a.state] || "" : "connect";

/** good, warn or idle: the colour of the dot. */
const mood = (a) => !a.online ? "idle" : a.state === "ok" ? a.problems.length ? "warn" : "good" : a.state === "old" || a.state === "silent" ? "warn" : "idle";

const api = { LEVELS, read, action, mood };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortAgent = api;
})(globalThis);
