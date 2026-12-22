// SPDX-License-Identifier: MIT
(function (root) {
"use strict";
function tvId (state) {
  if (!state || !state.tv || typeof state.tv !== "object") return "";
  if (state.tv.online !== true) return "";
  const name = typeof state.tv.name === "string" ? state.tv.name.trim() : "";
  return name;
}
function canPress (state, busy) {
  return !busy && tvId(state) !== "";
}
function isMuted (state) {
  if (!state) return null;
  if (typeof state.muted === "boolean") return state.muted;
  return null;
}
const api = { tvId, canPress, isMuted };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortMute = api;
})(globalThis);
