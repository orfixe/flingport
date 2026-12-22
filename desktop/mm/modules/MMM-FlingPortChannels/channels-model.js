// SPDX-License-Identifier: MIT
(function (root) {
"use strict";
function tvId (state) {
  if (!state || !state.tv || typeof state.tv !== "object") return "";
  if (state.tv.online !== true) return "";
  const name = typeof state.tv.name === "string" ? state.tv.name.trim() : "";
  return name;
}
function canPress (state, busy) { return !busy && tvId(state) !== ""; }
const api = { tvId, canPress };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortChannels = api;
})(globalThis);
