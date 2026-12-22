import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../mute-model.js");
test("canPress", () => {
  assert.equal(M.canPress({ tv: { name: "A", online: true } }, false), true);
  assert.equal(M.canPress({ tv: { name: "A", online: true } }, true), false);
  assert.equal(M.canPress({}, false), false);
});
test("isMuted", () => {
  assert.equal(M.isMuted({ muted: true }), true);
  assert.equal(M.isMuted({ muted: false }), false);
  assert.equal(M.isMuted({}), null);
});
