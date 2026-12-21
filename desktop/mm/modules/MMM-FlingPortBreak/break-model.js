// SPDX-License-Identifier: MIT
/*
 * Local break timer for MMM-FlingPortBreak: no TV commands.
 * Time is kept as wall-clock endsAt / remainingMs so hiding the card does not drift.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const PRESETS = [5, 10, 15];           // minutes
const MIN_CUSTOM = 1;
const MAX_CUSTOM = 180;

/** Clamp a custom duration in whole minutes. */
function clampMinutes (m) {
	const n = Math.round(Number(m));
	if (!Number.isFinite(n)) return PRESETS[0];
	return Math.max(MIN_CUSTOM, Math.min(MAX_CUSTOM, n));
}

/**
 * Idle / running / paused / done.
 *   durationMs  — chosen length
 *   endsAt      — Date.now() when the break ends (running only)
 *   remainingMs — left when paused
 */
function idle (minutes) {
	const ms = clampMinutes(minutes) * 60 * 1000;
	return { phase: "idle", durationMs: ms, endsAt: null, remainingMs: ms };
}

function start (state, now) {
	const left = state.phase === "paused" ? state.remainingMs : state.durationMs;
	return { ...state, phase: "running", endsAt: now + Math.max(0, left), remainingMs: null };
}

function pause (state, now) {
	if (state.phase !== "running") return state;
	return { ...state, phase: "paused", remainingMs: left(state, now), endsAt: null };
}

function resume (state, now) {
	if (state.phase !== "paused") return state;
	return start(state, now);
}

function reset (state) {
	return idle(state.durationMs / 60000);
}

function finish (state) {
	return { ...state, phase: "done", endsAt: null, remainingMs: 0 };
}

function setMinutes (state, minutes) {
	const next = idle(minutes);
	if (state.phase === "running" || state.phase === "paused") return state; // don't change mid-break
	return next;
}

/** Milliseconds still left at `now` (0 when done). */
function left (state, now) {
	if (state.phase === "done") return 0;
	if (state.phase === "paused") return Math.max(0, state.remainingMs || 0);
	if (state.phase === "running") return Math.max(0, (state.endsAt || 0) - now);
	return Math.max(0, state.durationMs || 0);
}

/** Advance: running → done when time is up. */
function tick (state, now) {
	if (state.phase === "running" && left(state, now) <= 0) return finish(state);
	return state;
}

/** mm:ss for the face; never negative. */
function format (ms) {
	const s = Math.max(0, Math.ceil(ms / 1000));
	const m = Math.floor(s / 60), r = s % 60;
	return m + ":" + String(r).padStart(2, "0");
}

const api = { PRESETS, MIN_CUSTOM, MAX_CUSTOM, clampMinutes, idle, start, pause, resume, reset, finish, setMinutes, left, tick, format };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortBreak = api;
})(globalThis);
