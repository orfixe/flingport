import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../agent-model.js");

test("read: only what the card knows, whatever came", () => {
	assert.deepEqual(M.read({ state: "ok", problems: [{ code: "hot", detail: "91 °C" }, { code: "wifi_sleeps" }, null], dim: 40, tvId: "ab", busy: "install", online: true, facts: { ramFree: 5, temp: "61", wired: true } }),
		{ state: "ok", problems: [{ code: "hot", detail: "91 °C" }], tv: "ab", busy: "install", online: true, again: false, facts: { ramFree: 5, wired: true } });
	for (const junk of [null, 5, "x", {}, { state: "rm", problems: "hot", dim: "20", busy: true }, { dim: 95 }])
		assert.deepEqual(M.read(junk), { state: "checking", problems: [], tv: "", busy: "", online: true, again: false, facts: {} });
	assert.deepEqual([true, "yes", 1].map((again) => M.read({ state: "noadb", again }).again), [true, false, false]);   // ADB set up before, away for now
});

test("one key, by the state", () => {
	const key = (state) => M.action(M.read({ state, online: true }));
	assert.deepEqual(["noadb", "asking", "missing", "old", "silent", "ok", "checking"].map(key), ["connect", "connect", "install", "install", "start", "", ""]);
});

test("the dot", () => {
	assert.equal(M.mood(M.read({ state: "ok", online: true })), "good");
	assert.equal(M.mood(M.read({ state: "ok", problems: [{ code: "hot" }], online: true })), "warn");
	assert.equal(M.mood(M.read({ state: "missing", online: true })), "bad");
	assert.deepEqual(["silent", "old", "noadb", "checking"].map((state) => M.mood(M.read({ state, online: true }))), ["bad", "warn", "idle", "idle"]);
	assert.equal(M.mood(M.read({ state: "silent", online: false })), "idle");
});

test("a TV asleep: what was known stays, and the only key is the way back", () => {
	const a = M.read({ state: "ok", online: false });
	assert.deepEqual([a.state, M.action(a), M.mood(a)], ["ok", "connect", "idle"]);
});

test("tiles: only what the TV told", () => {
	const G = 2 ** 30, a = M.read({ state: "ok", problems: [{ code: "ram_low" }, { code: "hot" }], facts: { ramFree: 0.5 * G, ramTotal: 2 * G, diskFree: 3 * G, diskTotal: 2 * G, temp: 91, rssi: -60 } });
	const got = M.tiles(a, "en");
	assert.deepEqual(got.map((t) => [t.key, t.value, t.used, t.warn]), [["MEMORY", "512 MB", 0.75, true], ["TEMP", "91 °C", null, true], ["WIFI", "", null, false]]);
	assert.equal(got[2].bars, 3);
	assert.deepEqual(M.left({ problems: [{ code: "ram_low" }, { code: "disk_low" }] }, got), [{ code: "disk_low" }]);
	assert.deepEqual(M.tiles(M.read({ state: "ok" }), "en"), []);
	assert.deepEqual(M.tiles(M.read({ facts: { wired: true, rssi: -40 } }), "en").map((t) => t.key), ["CABLE"]);
});

test("cleaning up: when it may be asked for and what it gave", () => {
	const at = (state, more) => M.can(M.read({ state, online: true, ...more }), "clean");
	assert.deepEqual([at("ok"), at("old"), at("silent"), at("missing"), at("ok", { online: false }), at("ok", { busy: "clean" })], [true, true, true, false, false, false]);
	assert.equal(M.freed({ ram: 300 * 2 ** 20, disk: 12 * 2 ** 20 }, "en"), "312 MB");
	for (const none of [null, true, {}, { ram: -5, disk: 2 ** 20 }]) assert.equal(M.freed(none, "en"), null);
});

test("degrees: °C unless °F is asked for; the warning goes by the TV's own", () => {
	const at = (units, temp = 91) => M.tiles(M.read({ state: "ok", problems: [{ code: "hot" }], facts: { temp } }), "en", units).map((t) => [t.value, t.warn])[0];
	assert.deepEqual(["C", "F", undefined, "K"].map((u) => at(u)), [["91 °C", true], ["196 °F", true], ["91 °C", true], ["91 °C", true]]);
	assert.equal(at("F", 149)[0], "300 °F");
	assert.deepEqual([M.detail("91 °C", "F"), M.detail("91 °C", "C"), M.detail("348 MB", "F"), M.detail(null, "F")], ["196 °F", "91 °C", "348 MB", ""]);
});
