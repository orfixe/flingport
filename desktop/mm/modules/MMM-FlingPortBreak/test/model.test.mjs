import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const M = require("../break-model.js");

test("presets and clamp", () => {
	assert.deepEqual(M.PRESETS, [5, 10, 15]);
	assert.equal(M.clampMinutes(0), 1);
	assert.equal(M.clampMinutes(999), 180);
	assert.equal(M.clampMinutes(7.4), 7);
});

test("start / pause / resume keeps wall time across a gap", () => {
	let s = M.idle(5);
	const t0 = 1_000_000;
	s = M.start(s, t0);
	assert.equal(s.phase, "running");
	assert.equal(M.left(s, t0 + 30_000), 5 * 60_000 - 30_000);
	// hidden for 2 minutes without ticks
	s = M.pause(s, t0 + 30_000);
	assert.equal(s.phase, "paused");
	assert.equal(s.remainingMs, 5 * 60_000 - 30_000);
	const later = t0 + 30_000 + 120_000;
	s = M.resume(s, later);
	assert.equal(M.left(s, later), 5 * 60_000 - 30_000);
	assert.equal(M.left(s, later + 10_000), 5 * 60_000 - 40_000);
});

test("tick finishes when endsAt passes", () => {
	let s = M.start(M.idle(1), 0);
	s = M.tick(s, 60_000);
	assert.equal(s.phase, "done");
	assert.equal(M.left(s, 90_000), 0);
});

test("reset and finish", () => {
	let s = M.start(M.idle(10), 0);
	s = M.reset(s);
	assert.equal(s.phase, "idle");
	assert.equal(s.durationMs, 10 * 60_000);
	s = M.start(s, 0);
	s = M.finish(s);
	assert.equal(s.phase, "done");
});

test("setMinutes blocked while running", () => {
	const s = M.start(M.idle(5), 0);
	assert.equal(M.setMinutes(s, 15).phase, "running");
	assert.equal(M.setMinutes(M.idle(5), 15).durationMs, 15 * 60_000);
});

test("format", () => {
	assert.equal(M.format(0), "0:00");
	assert.equal(M.format(61_000), "1:01");
	assert.equal(M.format(-5), "0:00");
});
