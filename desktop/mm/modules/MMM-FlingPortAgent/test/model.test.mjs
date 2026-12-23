import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../agent-model.js");

test("read: only what the card knows, whatever came", () => {
	assert.deepEqual(M.read({ state: "ok", problems: [{ code: "hot", detail: "91 °C" }, { code: "wifi_sleeps" }, null], dim: 40, busy: "install", online: true }),
		{ state: "ok", problems: [{ code: "hot", detail: "91 °C" }], dim: 40, busy: true, online: true });
	for (const junk of [null, 5, "x", {}, { state: "rm", problems: "hot", dim: "20", busy: true }, { dim: 95 }])
		assert.deepEqual(M.read(junk), { state: "checking", problems: [], dim: null, busy: false, online: true });
});

test("one key, by the state", () => {
	const key = (state) => M.action(M.read({ state, online: true }));
	assert.deepEqual(["noadb", "asking", "missing", "old", "silent", "ok", "checking"].map(key), ["connect", "connect", "install", "install", "start", "", ""]);
});

test("the dot", () => {
	assert.equal(M.mood(M.read({ state: "ok", online: true })), "good");
	assert.equal(M.mood(M.read({ state: "ok", problems: [{ code: "hot" }], online: true })), "warn");
	assert.equal(M.mood(M.read({ state: "missing", online: true })), "idle");
});

test("a TV asleep: what was known stays, and the only key is the way back", () => {
	const a = M.read({ state: "ok", dim: 20, online: false });
	assert.deepEqual([a.state, a.dim, M.action(a), M.mood(a)], ["ok", 20, "connect", "idle"]);
});
