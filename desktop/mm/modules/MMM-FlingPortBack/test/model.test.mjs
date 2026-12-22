import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../back-model.js");

test("canPress only when online and not busy", () => {
	assert.equal(M.canPress({ tv: { name: "A", online: true } }, false), true);
	assert.equal(M.canPress({ tv: { name: "A", online: true } }, true), false);
	assert.equal(M.canPress({ tv: { name: "A", online: false } }, false), false);
	assert.equal(M.canPress({ tv: { name: "", online: true } }, false), true);
	assert.equal(M.canPress({ tv: { name: null, online: true } }, false), true);
	assert.equal(M.canPress({}, false), false);
});

test("switched TV blocks the send", () => {
	const a = { tv: { name: "One", online: true } };
	const b = { tv: { name: "Two", online: true } };
	assert.equal(M.switched(M.tvId(a), a), false);
	assert.equal(M.switched(M.tvId(a), b), true);
	assert.equal(M.switched(M.tvId({ tv: { name: null, online: true } }), { tv: { name: null, online: true } }), false);
});

test("away: which line the card shows", () => {
	assert.equal(M.away({ tv: { name: "A", online: true } }), "");
	assert.equal(M.away({ tv: { name: null, online: true } }), "");
	assert.equal(M.away({ tv: { name: "A", online: false } }), "off");
	assert.equal(M.away({ tv: { name: null, online: false } }), "none");
	assert.equal(M.away({ tv: { name: "  ", online: false } }), "none");
	assert.equal(M.away({}), "none");
});
