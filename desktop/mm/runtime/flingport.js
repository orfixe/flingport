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
	dim: (level) => call("agent.dim", { level }),
	hours: (change) => call("agent.hours", { ...change })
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

// ---- the keyboard ----------------------------------------------------------------------------
/*
 * FlingPort walks the page's controls with Tab (__flingportTab), because its panel keeps the keyboard: the
 * control it stands on has the class "flingport-focus". When the page has the keyboard itself (a click, a
 * text field), Tab is the browser's until the last control, and then FlingPort is told to go on ("leave"):
 * no card is a trap. A held Enter presses once. What is typed is never passed on, only that it is ("typing").
 */
const FOCUSABLE = "a[href],button,input,select,textarea,summary,[tabindex],[contenteditable]";
const NOT_TYPED = /^(?:button|checkbox|color|file|image|radio|range|reset|submit)$/i;
const stops = () => [...document.querySelectorAll(FOCUSABLE)].filter((el) => !el.disabled && el.tabIndex >= 0 &&
	el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden" && !el.closest("[inert]"));
const kindOf = (el) => {
	if (!el || !el.tagName) return "";
	if (el.isContentEditable || el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && !NOT_TYPED.test(el.type))) return "text";
	return el.tagName === "SELECT" || (el.tagName === "INPUT" && el.type === "range") ? "range" : "button";
};
let marked = null, place = 0, leaves = false, typing = false;
const here = () => {                                  // where Tab goes on from: the browser's own place, without ours
	const el = marked && marked.isConnected ? marked : document.activeElement;
	return el && el !== document.body ? el : null;
};
const mark = (el) => {
	if (marked) marked.classList.remove("flingport-focus");
	marked = el;
	if (el) el.classList.add("flingport-focus");
};

/** One step. enter: from outside, to the first control (back: the last); off: FlingPort has left. */
globalThis.__flingportTab = (back, enter, off) => {
	const was = here(), all = off ? [] : stops();
	mark(null);
	let i = all.indexOf(was);
	if (enter) i = back ? all.length : -1;
	else if (i < 0) i = back ? place : place - 1;        // it was redrawn or went away: on from its place
	i += back ? -1 : 1;
	if (off || i < 0 || i >= all.length) {
		if (was && was.blur) was.blur();
		return "";
	}
	place = i;
	mark(all[i]);
	all[i].focus();
	return kindOf(all[i]);
};

/** The module has moved the focus itself ("Restart the TV?" → "Cancel"): the mark goes along. */
const follow = () => {
	const el = document.activeElement;
	if (marked && el !== marked && stops().includes(el)) mark(el);
};

/** Enter (or Space) on the control Tab stands on; an arrow moves a slider or a list. */
globalThis.__flingportPress = (key) => {
	const el = here();
	if (!el || el.disabled) return false;
	if (key === "Enter") {
		el.click();
		follow();
		return true;
	}
	if (kindOf(el) !== "range") return false;
	const up = key === "ArrowRight" || key === "ArrowUp";
	if (el.tagName === "SELECT") {
		const n = key === "Home" ? 0 : key === "End" ? el.options.length - 1 : el.selectedIndex + (key === "ArrowDown" || key === "ArrowRight" ? 1 : -1);
		if (n < 0 || n >= el.options.length) return true;
		el.selectedIndex = n;
	} else if (key === "Home") el.value = el.min;
	else if (key === "End") el.value = el.max;
	else if (up) el.stepUp();
	else el.stepDown();
	el.dispatchEvent(new Event("input", { bubbles: true }));
	el.dispatchEvent(new Event("change", { bubbles: true }));
	return true;
};

/** Esc: true when the page had something open. The key that closes it says so: data-escape="1". */
globalThis.__flingportEscape = () => {
	const el = stops().find((x) => x.dataset.escape === "1");
	if (!el) return false;
	if (marked) mark(el);
	el.focus();
	el.click();
	follow();
	return true;
};

addEventListener("keydown", (e) => {
	if (e.repeat && (e.key === "Enter" || e.key === " ") && kindOf(e.target) !== "text") {
		e.preventDefault();
		e.stopImmediatePropagation();
	}
}, true);
addEventListener("keydown", (e) => {
	if (!leaves || e.defaultPrevented || e.key !== "Tab" || e.ctrlKey || e.altKey || e.metaKey) return;
	const all = stops(), i = all.indexOf(document.activeElement);
	if (all.length && (e.shiftKey ? i !== 0 : i !== all.length - 1)) return;
	e.preventDefault();
	call("leave", { back: e.shiftKey }).catch(() => {});
});
addEventListener("contextmenu", (e) => {               // one menu for every card: FlingPort's
	if (!leaves) return;
	e.preventDefault();
	call("menu").catch(() => {});
}, true);
addEventListener("pointerdown", () => mark(null), true);
addEventListener("focusin", (e) => {                   // the browser's own Tab, out of a text field
	if (marked && e.target !== marked && document.hasFocus()) mark(e.target);
}, true);
const typed = () => {
	const now = document.hasFocus() && kindOf(document.activeElement) === "text";
	if (now === typing || !leaves) return;
	typing = now;
	call("typing", { on: now, kind: kindOf(here()) }).catch(() => {});
};
for (const name of ["focusin", "focusout", "focus", "blur"]) addEventListener(name, () => setTimeout(typed, 0), true);
/** boot() said that FlingPort takes "leave" and "typing"; one that doesn't (the Mac) leaves the keys to the browser. */
const keyboard = (on) => {
	leaves = on === true;
	typed();
};

globalThis.flingportRuntime = Object.freeze({ keyboard, call, on, look, view, checkContrast });
paint();
})();
