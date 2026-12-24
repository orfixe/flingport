import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../tools-model.js");

test("read: only known actions, in the card's order, whatever came", () => {
	assert.deepEqual(M.read({ actions: ["reboot", "rm -rf", "screenshot"], online: true, name: " Den ", tvId: "ab" }), { actions: ["screenshot", "reboot"], online: true, name: "Den", tv: "ab" });
	for (const junk of [null, 5, "x", {}, { actions: "reboot", online: 1 }]) assert.deepEqual(M.read(junk), { actions: [], online: false, name: "", tv: "" });
});

test("tiles fill their rows", () => {
	for (let n = 1; n <= M.ORDER.length; n++) {
		const spans = M.tiles(M.read({ actions: M.ORDER.slice(0, n), online: true })).map((t) => t.span);
		assert.equal(spans.length, n);
		let at = 0;
		for (const s of spans) {
			assert.ok(at + s <= 6);
			at = (at + s) % 6;
		}
		assert.equal(at, 0, String(n));
	}
});

test("canPress: the TV must be there, only not for the way to the connection", () => {
	const t = M.read({ actions: ["settings", "connect"], online: false });
	assert.equal(M.canPress(t, "settings", ""), false);
	assert.equal(M.canPress(t, "connect", ""), true);
	assert.equal(M.canPress(t, "connect", "settings"), false);
	assert.equal(M.canPress({ ...t, online: true }, "settings", ""), true);
	assert.equal(M.canPress({ ...t, online: true }, "reboot", ""), false);
});
