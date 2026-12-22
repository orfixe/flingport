import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../sleep-model.js");

const on = { tv: { name: "A", online: true }, playing: false };
const off = { tv: { name: "A", online: false }, playing: false };

test("presets and clamp", () => {
	assert.deepEqual(M.PRESETS, [15, 30, 60]);
	assert.equal(M.clampMinutes(0), 1);
	assert.equal(M.clampMinutes(999), 240);
	assert.equal(M.clampMinutes(44.6), 45);
	assert.equal(M.clampMinutes("x"), M.CUSTOM);
});

test("read: whatever the host gave becomes {until, fired}", () => {
	assert.deepEqual(M.read({ until: 5000, fired: false }), { until: 5000, fired: false });
	assert.deepEqual(M.read({ until: null, fired: true }), { until: null, fired: true });
	assert.deepEqual(M.read({ until: 5000, fired: true }), { until: 5000, fired: false });   // running wins
	assert.deepEqual(M.read({ until: "soon" }), { until: null, fired: false });
	assert.deepEqual(M.read(null), { until: null, fired: false });
});

test("phase and time left", () => {
	assert.equal(M.phase(null), "idle");
	assert.equal(M.phase(M.read({ until: null })), "idle");
	assert.equal(M.phase(M.read({ until: 60_000 })), "running");
	assert.equal(M.phase(M.read({ until: null, fired: true })), "fired");
	assert.equal(M.left(M.read({ until: 60_000 }), 10_000), 50_000);
	assert.equal(M.left(M.read({ until: 60_000 }), 90_000), 0);
	assert.equal(M.left(M.read({ until: null }), 0), 0);
	assert.equal(M.left(null, 0), 0);
});

test("a timer can be set only for a TV that answers, once FlingPort's timer is known", () => {
	const idle = M.read({ until: null });
	assert.equal(M.canSet(on, idle, false), true);
	assert.equal(M.canSet(on, idle, true), false);
	assert.equal(M.canSet(on, null, false), false);
	assert.equal(M.canSet(off, idle, false), false);
	assert.equal(M.canSet({ tv: { name: null, online: true } }, idle, false), true);
	assert.equal(M.canSet({}, idle, false), false);
});

test("away: which line the card shows", () => {
	assert.equal(M.away(on), "");
	assert.equal(M.away(off), "off");
	assert.equal(M.away({ tv: { name: null, online: false } }), "none");
	assert.equal(M.away({}), "none");
});

test("'turned off by the timer' is said until the TV plays again", () => {
	const fired = M.read({ until: null, fired: true });
	assert.equal(M.showFired(off, fired), true);
	assert.equal(M.showFired(on, fired), true);              // on standby and still answering
	assert.equal(M.showFired({ ...on, playing: true }, fired), false);
	assert.equal(M.showFired(off, M.read({ until: null })), false);
	assert.equal(M.showFired(off, M.read({ until: 9 })), false);
});

test("format", () => {
	assert.equal(M.format(0), "0:00");
	assert.equal(M.format(24 * 60_000 + 10_000), "24:10");
	assert.equal(M.format(59 * 60_000 + 59_500), "1:00:00");
	assert.equal(M.format(60 * 60_000), "1:00:00");
	assert.equal(M.format(90 * 60_000 + 5_000), "1:30:05");
	assert.equal(M.format(-5), "0:00");
});
