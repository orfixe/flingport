import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../clock-model.js");

test("parts formats a known date", () => {
	const p = M.parts(new Date(2026, 0, 2, 9, 5, 7));
	assert.equal(p.time, "09:05");
	assert.equal(p.seconds, "07");
	assert.equal(p.date, "02.01.2026");
});

test("parts rejects invalid", () => {
	assert.equal(M.parts(new Date(NaN)), null);
	assert.equal(M.parts(null), null);
});
