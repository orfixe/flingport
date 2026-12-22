import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../channels-model.js");
test("canPress", () => {
  assert.equal(M.canPress({ tv: { name: "A", online: true } }, false), true);
  assert.equal(M.canPress({}, false), false);
});
