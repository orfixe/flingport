// SPDX-License-Identifier: MIT
/*
 * Local stopwatch for MMM-FlingPortStopwatch.
 * Elapsed time uses wall-clock startedAt so suspend/hide does not drift.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

function idle () {
	return { phase: "idle", startedAt: 0, elapsed: 0 };
}

function start (t, now) {
	if (t.phase === "run") return t;
	return { phase: "run", startedAt: now - (t.elapsed || 0), elapsed: t.elapsed || 0 };
}

function pause (t, now) {
	if (t.phase !== "run") return t;
	return { phase: "paused", startedAt: 0, elapsed: now - t.startedAt };
}

function reset () {
	return idle();
}

function tick (t, now) {
	if (t.phase !== "run") return t;
	return { ...t, elapsed: Math.max(0, now - t.startedAt) };
}

function format (ms) {
	const s = Math.floor(Math.max(0, ms) / 1000);
	const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
	const p = (n) => String(n).padStart(2, "0");
	return h > 0 ? h + ":" + p(m) + ":" + p(sec) : p(m) + ":" + p(sec);
}

const api = { idle, start, pause, reset, tick, format };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortStopwatch = api;
})(globalThis);
