// SPDX-License-Identifier: MIT
/*
 * Local clock for MMM-FlingPortClock: hours, minutes, seconds and a numeric date.
 * No TV commands, no network.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

function pad (n) {
	return String(n).padStart(2, "0");
}

function parts (d) {
	if (!(d instanceof Date) || Number.isNaN(d.getTime())) return null;
	return {
		time: pad(d.getHours()) + ":" + pad(d.getMinutes()),
		seconds: pad(d.getSeconds()),
		date: pad(d.getDate()) + "." + pad(d.getMonth() + 1) + "." + d.getFullYear()
	};
}

const api = { pad, parts };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortClock = api;
})(globalThis);
