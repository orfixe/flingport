"use strict";
/*
 * A stand-in for Flingport's native side, for a browser. serve.py puts it into the runtime page.
 * URL parameters: module, config (JSON), dark=0|1, lang=ru|en, motion=0|1, height, title, perms (comma list).
 * Not part of the app: the platforms inject their own __flingportCall.
 */
(() => {
	const q = new URLSearchParams(location.search), flag = (k, d) => (q.has(k) ? q.get(k) === "1" : d);
	const perms = (q.get("perms") ?? "state,keys,volume,launch,climate,climate.set").split(",");
	const theme = { dark: flag("dark", true), accent: "#4a7dd6" }, lang = q.get("lang") || "en", motion = flag("motion", true);
	const tv = { tv: { name: "Living room TV", online: true }, app: "YouTube", title: q.get("title") ?? "Demo video", playing: true, volume: 25, lang, theme, motion };
	const climate = { configured: true, sources: [{ id: "demo", name: "Hall", current: 21.5, target: 22, low: null, high: null, min: 7, max: 30,
		step: 0.5, unit: "C", humidity: 40, mode: "heat", modes: ["off", "heat"], canSet: true, readAt: Date.now(), error: null }] };
	const key = (k) => `mock:${q.get("module")}:${k}`;
	const need = (p) => {
		if (!perms.includes(p)) throw new Error(`permission: ${p}`);
	};
	const event = (name, data) => globalThis.__flingportEvent(name, JSON.stringify(data));
	const methods = {
		boot: () => ({ module: q.get("module"), config: JSON.parse(q.get("config") || "{}"), lang, theme, motion, height: Number(q.get("height") || 0) }),
		resize: ({ height }) => {
			parent.postMessage({ resize: height }, "*");
			globalThis.__mockHeight = height;
		},
		blocked: ({ host }) => console.warn(`[mock] wants to connect to ${host}`),
		state: () => (need("state"), tv),
		key: () => need("keys"),
		volume: ({ level }) => {
			need("volume");
			tv.volume = level;
			event("state", tv);
		},
		launch: () => need("launch"),
		"store.get": ({ key: k }) => JSON.parse(localStorage.getItem(key(k))),
		"store.set": ({ key: k, value }) => localStorage.setItem(key(k), JSON.stringify(value)),
		"climate.get": () => (need("climate"), climate),
		"climate.set": ({ id, ...change }) => {
			need("climate.set");
			Object.assign(climate.sources[0], change);
			setTimeout(() => event("climate", climate), 0);
			return climate.sources[0];
		},
		"climate.setup": () => null
	};
	globalThis.__mockCalls = [];
	globalThis.__flingportCall = async (method, json) => {
		const args = JSON.parse(json);
		globalThis.__mockCalls.push([method, args]);
		if (!Object.hasOwn(methods, method)) throw new Error(`no such method: ${method}`);
		return JSON.stringify(methods[method](args) ?? null);
	};
	// From the browser's console: mock.theme(false), mock.motion(false), mock.visible(false)
	globalThis.mock = {
		theme: (dark) => event("theme", { theme: { ...theme, dark }, motion, lang }),
		motion: (on) => event("theme", { theme, motion: on, lang }),
		visible: (visible) => event("visible", { visible })
	};
})();
