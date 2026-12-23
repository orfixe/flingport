// SPDX-License-Identifier: MIT
/*
 * MMM-FlingPortAgent without a page: what the card says and offers for what FlingPort tells of Fling Agent.
 * test/model.test.mjs runs it in Node.
 */
(function (root) {
"use strict";

const STATES = ["checking", "asking", "noadb", "missing", "old", "silent", "ok"];
const PROBLEMS = ["hot", "disk_low", "ram_low", "wifi_weak"];      // the rest FlingPort and the agent see to themselves
const LEVELS = [0, 20, 40, 60, 80];
const ACTION = { noadb: "connect", asking: "connect", missing: "install", old: "install", silent: "start" };

const FACTS = ["ramFree", "ramTotal", "diskFree", "diskTotal", "temp", "rssi"];

/** What flingport.agent gave, whatever it was. */
function read (data) {
	const d = data && typeof data === "object" ? data : {};
	const problems = (Array.isArray(d.problems) ? d.problems : [])
		.filter((p) => p && PROBLEMS.includes(p.code))
		.map((p) => ({ code: p.code, detail: typeof p.detail === "string" ? p.detail.slice(0, 40) : "" }));
	const f = d.facts && typeof d.facts === "object" ? d.facts : {}, facts = {};
	for (const k of FACTS) if (Number.isFinite(f[k])) facts[k] = f[k];
	if (f.wired === true) facts.wired = true;
	return {
		state: STATES.includes(d.state) ? d.state : "checking",
		problems,
		dim: typeof d.dim === "number" && d.dim >= 0 && d.dim <= 80 ? d.dim : null,
		busy: d.busy === "install" || d.busy === "clean" ? d.busy : "",
		facts,
		online: d.online !== false
	};
}

/** What can be asked for beside the one key: look again, free the memory. */
const can = (a, what) => a.online && !a.busy && (what === "clean" ? ["ok", "old", "silent"] : ["ok", "old", "silent", "missing"]).includes(a.state);

/** Bytes for people: 1.4 GB, 348 MB. */
function amount (n, lang) {
	const gb = n >= 2 ** 30, v = n / (gb ? 2 ** 30 : 2 ** 20);
	const digits = gb && v < 10 ? 1 : 0;
	try {
		return new Intl.NumberFormat(lang, { style: "unit", unit: gb ? "gigabyte" : "megabyte", maximumFractionDigits: digits }).format(v);
	} catch { // an engine without units
		return v.toFixed(digits) + (gb ? " GB" : " MB");
	}
}

/** Degrees as asked for; the TV always tells them in °C. */
const degrees = (c, units) => units === "F" ? Math.round(c * 9 / 5 + 32) + " °F" : Math.round(c) + " °C";

/** A problem's detail with its degrees as asked for ("91 °C"). */
const detail = (text, units) => String(text ?? "").replace(/(-?\d+(?:\.\d+)?)\s*°C/, (_, c) => degrees(Number(c), units));

/** The tiles: {key, value, used 0..1 or null, warn}. Only what the TV told; warn: the agent says it is a problem. */
function tiles (a, lang, units) {
	const f = a.facts, bad = (code) => a.problems.some((p) => p.code === code), out = [];
	const room = (key, free, total, code) => {
		if (free >= 0 && total > 0 && free <= total) out.push({ key, value: amount(free, lang), used: 1 - free / total, warn: bad(code) });
	};
	room("MEMORY", f.ramFree, f.ramTotal, "ram_low");
	room("STORAGE", f.diskFree, f.diskTotal, "disk_low");
	if (f.temp > 0 && f.temp < 150) out.push({ key: "TEMP", value: degrees(f.temp, units), used: null, warn: bad("hot") });
	if (f.wired) out.push({ key: "CABLE", value: "✓", used: null, warn: false });
	else if (f.rssi < 0 && f.rssi > -127) out.push({ key: "WIFI", value: "", bars: f.rssi >= -55 ? 4 : f.rssi >= -67 ? 3 : f.rssi >= -75 ? 2 : 1, used: null, warn: bad("wifi_weak") });
	return out;
}

/** The problems no tile shows. */
const left = (a, shown) => {
	const on = { ram_low: "MEMORY", disk_low: "STORAGE", hot: "TEMP", wifi_weak: "WIFI" };
	return a.problems.filter((p) => !shown.some((t) => t.key === on[p.code]));
};

/** How much a clean-up gave: null when it is nothing to speak of. */
function freed (r, lang) {
	const n = ["ram", "disk"].map((k) => (r && Number.isFinite(r[k]) && r[k] > 0 ? r[k] : 0)).reduce((x, y) => x + y, 0);
	return n >= 5 * 2 ** 20 ? amount(n, lang) : null;
}

/** The one key under the state: its action, or "" for none. A TV that is asleep keeps what was known last. */
const action = (a) => a.online || a.state === "checking" ? ACTION[a.state] || "" : "connect";

/** The colour of the dot: good is green (running), bad red (not running or not there), warn orange; idle grey: not known now. */
const mood = (a) => !a.online ? "idle" : a.state === "ok" ? a.problems.length ? "warn" : "good" : a.state === "old" ? "warn" : a.state === "silent" || a.state === "missing" ? "bad" : "idle";

const api = { LEVELS, read, action, mood, can, tiles, left, freed, amount, detail };
if (typeof module === "object" && module.exports) module.exports = api;
else root.FlingPortAgent = api;
})(globalThis);
