import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../volstep-model.js");

test("canPress only when online and not busy", () => {
	assert.equal(M.canPress({ tv: { name: "A", online: true } }, false), true);
	assert.equal(M.canPress({ tv: { name: null, online: true } }, false), true);
	assert.equal(M.canPress({ tv: { name: "A", online: false } }, false), false);
	assert.equal(M.canPress({}, false), false);
});

test("level never invents", () => {
	assert.equal(M.level({ volume: 12.6 }), 13);
	assert.equal(M.level({ volume: null }), null);
	assert.equal(M.level({}), null);
	assert.equal(M.level({ volume: "loud" }), null);
});

test("away: which line the card shows", () => {
	assert.equal(M.away({ tv: { name: "A", online: true } }), "");
	assert.equal(M.away({ tv: { name: null, online: true } }), "");
	assert.equal(M.away({ tv: { name: "A", online: false } }), "off");
	assert.equal(M.away({ tv: { name: null, online: false } }), "none");
	assert.equal(M.away({ tv: { name: "  ", online: false } }), "none");
	assert.equal(M.away({}), "none");
});
