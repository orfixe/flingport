// SPDX-License-Identifier: MIT
/*
 * MMM-FlingPortTools without a page: which keys the card has for what FlingPort offers on this TV.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const ORDER = ["screenshot", "input", "settings", "optimize", "reboot"];      // "connect" stands below them

/** What flingport.tools gave, whatever it was: {actions, online}. */
function read (data) {
	const d = data && typeof data === "object" ? data : {};
	const got = Array.isArray(d.actions) ? d.actions : [];
	return { actions: [...ORDER, "connect"].filter((a) => got.includes(a)), online: d.online === true,
		name: typeof d.name === "string" ? d.name.trim().slice(0, 60) : "", tv: typeof d.tvId === "string" ? d.tvId : "" };
}

/** The tiles, and how many parts of a row of six each takes: two or four stand two by two, five as three and two. */
function tiles (tools) {
	const list = ORDER.filter((a) => tools.actions.includes(a)), n = list.length;
	return list.map((action, i) => ({ action, span: n === 1 ? 6 : n === 3 || (n === 5 && i < 3) ? 2 : 3 }));
}

/** May `action` be pressed now? "connect" opens a window of FlingPort: the TV needn't answer. */
function canPress (tools, action, busy) {
	return !busy && tools.actions.includes(action) && (action === "connect" || tools.online);
}

const api = { ORDER, read, tiles, canPress };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortTools = api;
})(globalThis);
