import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const M = require("../now-model.js");

test("no state → no data", () => {
	assert.equal(M.view(null).kind, "no_data");
	assert.equal(M.view(undefined).kind, "no_data");
});

test("missing tv → no TV", () => {
	assert.equal(M.view({}).kind, "no_tv");
	assert.equal(M.view({ tv: null }).kind, "no_tv");
	// the API's answer when no TV is chosen: no name, not online
	assert.equal(M.view({ tv: { name: null, online: false }, volume: 30 }).kind, "no_tv");
	assert.equal(M.view({ tv: { name: " ", online: false } }).kind, "no_tv");
});

test("offline TV: no invented app/title/volume", () => {
	const v = M.view({ tv: { name: "Kitchen", online: false }, app: "YouTube", title: "x", playing: true, volume: 40 });
	assert.equal(v.kind, "away");
	assert.equal(v.name, "Kitchen");
	assert.equal(v.app, undefined);
	assert.equal(v.volume, undefined);
});

test("online: only real fields", () => {
	const v = M.view({
		tv: { name: "Living", online: true },
		app: "YouTube",
		title: "Film",
		playing: true,
		volume: 41.6
	});
	assert.equal(v.kind, "ok");
	assert.equal(v.app, "YouTube");
	assert.equal(v.title, "Film");
	assert.equal(v.playing, true);
	assert.equal(v.volume, undefined);          // the panel's own row
});

test("online with gaps: empty, not invented", () => {
	const v = M.view({ tv: { name: "", online: true }, app: null, title: "  ", playing: "maybe", volume: "loud" });
	assert.equal(v.kind, "ok");
	assert.equal(v.app, "");
	assert.equal(v.title, "");
	assert.equal(v.playing, null);
	assert.equal(v.volume, undefined);          // the panel's own row
	assert.equal(M.has(v.app), false);
	assert.equal(M.has(v.title), false);
});

test("paused is explicit false", () => {
	const v = M.view({ tv: { name: "A", online: true }, title: "Film", playing: false, volume: 0 });
	assert.equal(v.playing, false);
	assert.equal(v.volume, undefined);          // the panel's own row
	// the API's "playing" is always true or false: with nothing on, "paused" would be made up
	assert.equal(M.view({ tv: { name: "A", online: true }, playing: false }).playing, null);
});
