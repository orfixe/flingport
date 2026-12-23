"use strict";
/*
 * FlingPort's side of a widget page: the native bridge, window.flingport, theme and motion.
 * Loaded before the MagicMirror² parts (translator.js, module.js, main.js).
 *
 * Native code injects  __flingportCall(method, jsonArgs) -> Promise<json>  before the page's scripts run,
 * and calls  __flingportEvent(name, json).  See README.md for the methods. Nothing here is a security
 * boundary: a module can call the bridge itself, so native code checks every call.
 */
(() => {
const ready = new Promise((resolve, reject) => {           // some web views inject a moment late
	const t0 = Date.now();
	(function look () {
		if (typeof globalThis.__flingportCall === "function") resolve();
		else if (Date.now() - t0 > 5000) reject(new Error("no bridge"));
		else setTimeout(look, 20);
	})();
});
const parse = (json) => (typeof json === "string" && json !== "" ? JSON.parse(json) : json ?? null);
const call = async (method, args = {}) => {
	await ready;
	return parse(await globalThis.__flingportCall(method, JSON.stringify(args)));
};

const listeners = {};
const on = (name, fn) => {
	(listeners[name] ||= new Set()).add(fn);
	return () => listeners[name].delete(fn);
};
globalThis.__flingportEvent = (name, json) => {
	const data = parse(json);
	if (name === "state" || name === "theme") look(data);
	for (const fn of listeners[name] || []) {
		try {
			fn(data);
		} catch (e) {
			console.error(e);
		}
	}
};

// MagicMirror² is white on black; its CSS variables carry the panel's colours instead
const DARK = { text: "#b9b5c0", dimmed: "#8f8a97", bright: "#f4f2f7", background: "#1d1c20" };
const LIGHT = { text: "#4d4956", dimmed: "#6f6a78", bright: "#1c1b1f", background: "#f7f5fa" };
const view = { dark: true, accent: "#4a7dd6", motion: false, needsDark: false };

function look (s) {
	if (s && s.theme) {
		view.dark = s.theme.dark !== false;
		if (/^#[0-9a-f]{6}/i.test(s.theme.accent || "")) view.accent = s.theme.accent.slice(0, 7);
		if (/^#[0-9a-f]{6}$/i.test(s.theme.surface || "")) view.surface = s.theme.surface;
	}
	if (s && typeof s.motion === "boolean") view.motion = s.motion;
	paint();
}

function paint () {
	const dark = view.dark || view.needsDark, c = dark ? DARK : LIGHT, root = document.documentElement;
	const bg = !dark && view.surface ? view.surface : c.background;
	for (const k in c) root.style.setProperty(k === "background" ? "--color-background" : k === "text" ? "--color-text" : `--color-text-${k}`, k === "background" ? bg : c[k]);
	root.style.setProperty("--color-accent", view.accent);
	root.style.colorScheme = dark ? "dark" : "light";
	root.classList.toggle("still", !view.motion);
}

// "rgb(r, g, b)" / "rgba(...)" -> [r, g, b, a]
const rgba = (s) => {
	const n = (String(s).match(/[\d.]+/g) || [0, 0, 0, 0]).map(Number);
	return n.length < 4 ? [...n, 1] : n;
};
const luminance = ([r, g, b]) => (r * 0.299 + g * 0.587 + b * 0.114) / 255;

/*
 * Many modules write their text in a fixed white. On a light card that cannot be read: then this card
 * stays dark. Text on a background of its own is left alone.
 */
function checkContrast (box) {
	if (view.dark || view.needsDark) return;
	const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
	let left = 300;
	for (let n = walk.nextNode(); n && left--; n = walk.nextNode()) {
		const el = n.parentElement;
		if (!n.data.trim() || !el || !el.offsetParent) continue;
		const color = rgba(getComputedStyle(el).color);
		if (color[3] < 0.3 || luminance(color) < 0.72) continue;
		let own = false;
		for (let p = el; p && p !== box; p = p.parentElement) {
			const cs = getComputedStyle(p);
			if (rgba(cs.backgroundColor)[3] > 0.6 || cs.backgroundImage !== "none") own = true;
		}
		if (!own) {
			view.needsDark = true;
			paint();
			return;
		}
	}
}

// A request the page's own policy stopped: native code that cannot see it itself learns the host here
document.addEventListener("securitypolicyviolation", (e) => {
	let host = "";
	try {
		host = new URL(e.blockedURI).hostname;
	} catch { /* "inline", "eval" */ }
	if (host && host !== location.hostname) call("blocked", { host }).catch(() => {});
});

const climate = {
	get: () => call("climate.get"),
	set: (id, change) => call("climate.set", { id, ...change }),
	setup: () => call("climate.setup")
};
// FlingPort's own sleep timer, the one in the panel's menu: minutes 0 cancels it
const sleep = {
	get: () => call("sleep.get"),
	set: (minutes) => call("sleep.set", { minutes })
};
// FlingPort's own "TV tools" card only; for any other module both are refused
const tools = {
	get: () => call("tools.get"),
	run: (action) => call("tools.run", { action })
};
// The same for FlingPort's own "Fling Agent" card
const agent = {
	get: () => call("agent.get"),
	run: (action) => call("agent.run", { action }),
	dim: (level) => call("agent.dim", { level })
};
globalThis.flingport = Object.freeze({
	state: () => call("state"),
	on,
	key: (key) => call("key", { key }),
	volume: (level) => call("volume", { level }),
	launch: (url) => call("launch", { url }),
	store: Object.freeze({
		get: (key) => call("store.get", { key }),
		set: (key, value) => call("store.set", { key, value })
	}),
	climate: Object.freeze(climate),
	sleep: Object.freeze(sleep),
	tools: Object.freeze(tools),
	agent: Object.freeze(agent)
});
// node_helper.js never runs here: a message to it ends in the log, once per kind
const told = new Set();
globalThis.MMSocket = function MMSocket (moduleName) {
	this.moduleName = moduleName;
	this.setNotificationCallback = () => {};
	this.sendNotification = (notification) => {
		if (told.has(notification)) return;
		told.add(notification);
		console.warn(`[flingport] ${moduleName}: "${notification}" is for the module's server part (node_helper.js), which FlingPort does not run`);
	};
};

globalThis.flingportRuntime = Object.freeze({ call, on, look, view, checkContrast });
paint();
})();
