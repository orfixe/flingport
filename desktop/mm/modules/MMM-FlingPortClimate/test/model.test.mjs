import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../climate-model.js");
const text = (lang) => JSON.parse(readFileSync(new URL(`../translations/${lang}.json`, import.meta.url), "utf8"));
const hall = { id: "a", kind: "thermostat", current: 21.5, target: 22.2, low: null, high: null, min: 7, max: 30, step: 0.5, mode: "heat", readAt: 1000, error: null };
const tick = (ms) => new Promise((r) => setTimeout(r, ms));

test("a step lands on the grid and stops at the ends", () => {
	assert.deepEqual(M.stepChange(hall, "target", 1), { target: 22.5 });
	assert.deepEqual(M.stepChange(hall, "target", -1), { target: 22 });
	assert.deepEqual(M.stepChange({ ...hall, step: 1 }, "target", 1), { target: 23 });
	assert.deepEqual(M.stepChange({ ...hall, target: 29.8 }, "target", 1), { target: 30 });
	assert.equal(M.stepChange({ ...hall, target: 30 }, "target", 1), null);
	assert.equal(M.stepChange({ ...hall, target: 7 }, "target", -1), null);
	assert.equal(M.stepChange({ ...hall, target: null }, "target", 1), null);
});

test("low and high stay a step apart", () => {
	const range = { ...hall, target: null, low: 20, high: 20.5 };
	assert.equal(M.stepChange(range, "low", 1), null);
	assert.equal(M.stepChange(range, "high", -1), null);
	assert.deepEqual(M.stepChange(range, "low", -1), { low: 19.5, high: 20.5 });
	assert.deepEqual(M.stepChange(range, "high", 1), { low: 20, high: 21 });
});

test("units", () => {
	assert.equal(M.convert(20, "C", "F"), 68);
	assert.equal(M.convert(68, "F", "C"), 20);
	assert.equal(M.convert(null, "C", "F"), null);
	assert.equal(M.convert(20, "C", "C"), 20);
});

test("what the card leads with", () => {
	assert.equal(M.leading(hall), "now");
	assert.equal(M.leading({ ...hall, current: 0 }), "now");                    // zero degrees is a reading
	assert.equal(M.leading({ ...hall, current: null }), "goal");
	assert.equal(M.leading({ ...hall, current: null, target: null, low: 19, high: 24 }), "goal");
	assert.equal(M.leading({ ...hall, current: null, target: null }), "");
});

test("a silent sensor is not called a thermostat", () => {
	const key = (kind, error) => M.errorKey({ ...hall, kind, error });
	assert.equal(key("sensor", "unavailable"), "ERROR_SENSOR_UNAVAILABLE");
	assert.equal(key("sensor", "missing"), "ERROR_SENSOR_MISSING");
	assert.equal(key("sensor", "unreachable"), "ERROR_SENSOR_UNREACHABLE");
	assert.equal(key("sensor", "auth"), "ERROR_AUTH");
	assert.equal(key("thermostat", "unavailable"), "ERROR_UNAVAILABLE");
	assert.equal(key(undefined, "unavailable"), "ERROR_UNAVAILABLE");           // the Mac, an older FlingPort
	assert.equal(key("thermostat", "a_new_code"), "ERROR_UNREACHABLE");
	assert.equal(key("sensor", "a_new_code"), "ERROR_SENSOR_UNREACHABLE");
});

test("every error has its words in both languages, and a way out", () => {
	const en = text("en"), ru = text("ru");
	assert.deepEqual(Object.keys(en).sort(), Object.keys(ru).sort());
	for (const kind of ["thermostat", "sensor"]) {
		for (const error of M.CODES) assert.ok(M.errorKey({ kind, error }) in en, error);
	}
	assert.equal(M.fixOf("auth"), "settings");
	assert.equal(M.fixOf("starting"), "retry");
	assert.equal(M.fixOf("something new"), "retry");
	assert.equal(M.codeOf(new Error("climate.set failed: refused")), "refused");
	assert.equal(M.codeOf(new Error("boom")), "");
});

test("an old reading is said to be old", () => {
	assert.equal(M.isStale(hall, 2000), false);
	assert.equal(M.isStale(hall, 1000 + M.STALE_MS + 1), true);
	assert.equal(M.isStale({ ...hall, error: "unavailable" }, 2000), true);
	assert.equal(M.isStale({ ...hall, readAt: null, error: "unavailable" }, 2000), false);
});

test("several taps are one change, the last one", async () => {
	const sent = [], done = [];
	const c = new M.Changes(async (id, change) => (sent.push(change), { ...hall, ...change }), (id, s, e) => done.push([s && s.target, e]), 15);
	for (const target of [22.5, 23, 23.5]) c.push("a", { target });
	assert.equal(c.over(hall).target, 23.5);                                    // shown at once
	await tick(60);
	assert.deepEqual(sent, [{ target: 23.5 }]);
	assert.deepEqual(done, [[23.5, null]]);
	assert.equal(c.over(hall).target, 22.2);
});

test("a tap while the last one is on its way is sent after it", async () => {
	const sent = [], done = [];
	let free;
	const c = new M.Changes((id, change) => (sent.push(change.target), new Promise((r) => { free = () => r({ ...hall, ...change }); })), () => done.push(1), 5);
	c.push("a", { target: 23 });
	await tick(25);
	c.push("a", { target: 24 });
	await tick(25);
	assert.deepEqual(sent, [23]);
	free();
	await tick(25);
	assert.deepEqual(sent, [23, 24]);
	assert.equal(done.length, 0);
	free();
	await tick(10);
	assert.equal(done.length, 1);
});

test("a refused change says so", async () => {
	const done = [];
	const c = new M.Changes(async () => { throw new Error("refused"); }, (id, s, e) => done.push([s, M.codeOf(e)]), 1);
	c.push("a", { mode: "off" });
	await tick(20);
	assert.deepEqual(done, [[null, "refused"]]);
});

test("a new mode drops the target that still waits for the old one", async () => {
	const sent = [];
	const c = new M.Changes(async (id, change) => (sent.push(change), { ...hall, ...change }), () => {}, 15);
	c.push("a", { target: 23 });
	c.push("b", { target: 21 });
	c.push("a", { mode: "cool" });
	await tick(60);
	assert.deepEqual(sent, [{ mode: "cool" }, { target: 21 }]);
	assert.equal(c.over(hall).target, hall.target);
});

test("hiding the card sends what still waits, once", async () => {
	const sent = [];
	const c = new M.Changes(async (id, change) => (sent.push(change), { ...hall, ...change }), () => {}, 15);
	c.push("a", { target: 23 });
	c.flush();
	assert.deepEqual(sent, [{ target: 23 }]);
	await tick(40);
	assert.equal(sent.length, 1);
});
