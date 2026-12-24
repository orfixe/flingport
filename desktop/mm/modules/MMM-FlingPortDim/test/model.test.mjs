import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../dim-model.js");

test("read: only what the card knows, whatever came", () => {
	assert.deepEqual(M.read({ state: "ok", dim: 40, dims: true, busy: "install", tvId: "ab", online: true, facts: {} }), { state: "ok", dim: 40, dims: true, busy: "install", tv: "ab", online: true, again: false, hours: null });
	for (const junk of [null, 5, "x", {}, { state: "rm", dim: "20", dims: 1, busy: true }, { dim: 95 }])
		assert.deepEqual(M.read(junk), { state: "checking", dim: null, dims: false, busy: "", tv: "", online: true, again: false, hours: null });
});

test("the hours the TV keeps, or none", () => {
	const h = { on: true, level: 40, from: 1260, to: 420, skew: 0 };
	assert.deepEqual(M.read({ hours: h }).hours, h);
	assert.deepEqual(M.read({ hours: { ...h, on: "yes", skew: "x" } }).hours, { ...h, on: false });
	for (const junk of [5, {}, { ...h, level: 0 }, { ...h, from: 1440 }, { ...h, to: "7:00" }]) assert.equal(M.read({ hours: junk }).hours, null);
	assert.deepEqual([0, 420, 1439].map(M.time), ["0:00", "7:00", "23:59"]);
	assert.deepEqual([[1435, 15], [7, -15], [0, -15], [1400, 60], [30, -60], [435, 15]].map(([m, d]) => M.nudge(m, d)), [0, 0, 1425, 20, 1410, 450]);
});

test("the levels, or the one step that is missing", () => {
	const at = (state, more = {}) => { const a = M.read({ state, ...more }); return [M.ready(a), M.action(a), M.why(a)]; };
	assert.deepEqual(at("noadb"), [false, "connect", "WHY_ADB"]);
	assert.deepEqual(at("missing"), [false, "install", "NEEDS"]);
	assert.deepEqual(at("silent"), [false, "start", "STOPPED"]);
	assert.deepEqual(at("old"), [false, "install", "NEEDS"]);
	assert.deepEqual(at("old", { dims: true }), [true, "", "WHAT"]);
	assert.deepEqual(at("ok", { dims: true }), [true, "", "WHAT"]);
	assert.deepEqual(at("noadb", { dims: true }), [true, "", "WHAT"]);
	assert.deepEqual(at("ok", { dims: true, online: false }), [true, "", "WHAT"]);
	assert.deepEqual(at("ok", { online: false }), [false, "connect", "WHY_ADB"]);
	assert.deepEqual(at("noadb", { again: true }), [false, "connect", "WHY_ADB_AGAIN"]);      // set up before, away for now
	assert.deepEqual(at("silent", { online: false, again: true }), [false, "connect", "WHY_ADB_AGAIN"]);
	assert.deepEqual(at("noadb", { again: "yes" }), [false, "connect", "WHY_ADB"]);
	assert.deepEqual(at("missing", { again: true }), [false, "install", "NEEDS"]);
	assert.deepEqual(at("checking"), [false, "", "CHECKING"]);
});
