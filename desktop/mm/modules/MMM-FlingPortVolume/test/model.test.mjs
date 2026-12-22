import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const M = require("../volume-model.js");

test("levels merge and clamp", () => {
	assert.deepEqual(M.levels({}), M.DEFAULTS);
	assert.deepEqual(M.levels({ quiet: -3, normal: 40, loud: 200 }), { quiet: 0, normal: 40, loud: 100 });
	assert.deepEqual(M.levels({ quiet: "x" }), { ...M.DEFAULTS });
});

test("canPress only when online and not busy", () => {
	assert.equal(M.canPress({ tv: { name: "A", online: true } }, false), true);
	assert.equal(M.canPress({ tv: { name: "A", online: true } }, true), false);
	assert.equal(M.canPress({ tv: { name: "A", online: false } }, false), false);
	assert.equal(M.canPress({ tv: { name: "", online: true } }, false), true);      // added by its address: no name
	assert.equal(M.canPress({ tv: { name: null, online: true } }, false), true);
	assert.equal(M.switched(M.tvId({ tv: { name: null, online: true } }), { tv: { name: null, online: true } }), false);
	assert.equal(M.canPress({}, false), false);
});

test("switched TV blocks the send", () => {
	const a = { tv: { name: "One", online: true } };
	const b = { tv: { name: "Two", online: true } };
	assert.equal(M.switched(M.tvId(a), a), false);
	assert.equal(M.switched(M.tvId(a), b), true);
	assert.equal(M.switched(M.tvId(a), { tv: { name: "One", online: false } }), true);
});

test("current never invents", () => {
	assert.equal(M.current({ volume: 41.6 }), 42);
	assert.equal(M.current({ volume: null }), null);
	assert.equal(M.current({}), null);
	assert.equal(M.current({ volume: "loud" }), null);
});

test("away: which line the card shows", () => {
	assert.equal(M.away({ tv: { name: "A", online: true } }), "");
	assert.equal(M.away({ tv: { name: null, online: true } }), "");
	assert.equal(M.away({ tv: { name: "A", online: false } }), "off");
	assert.equal(M.away({ tv: { name: null, online: false } }), "none");
	assert.equal(M.away({}), "none");
});
