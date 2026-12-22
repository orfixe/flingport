import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../stopwatch-model.js");

test("run pause format", () => {
	let t = M.start(M.idle(), 1000);
	t = M.tick(t, 1000 + 65000);
	assert.equal(M.format(t.elapsed), "01:05");
	t = M.pause(t, 1000 + 65000);
	assert.equal(t.phase, "paused");
	assert.equal(M.format(t.elapsed), "01:05");
});

test("reset returns to idle", () => {
	const t = M.reset();
	assert.equal(t.phase, "idle");
	assert.equal(t.elapsed, 0);
	assert.equal(M.format(0), "00:00");
});
