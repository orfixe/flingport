"use strict";
/*
 * A stand-in for FlingPort's native side, for a browser. serve.py puts it into the runtime page.
 * URL parameters: module, config (JSON), dark=0|1, lang=ru|en, motion=0|1, height, title, perms (comma list).
 * The TV: tv=none (not chosen) | off (chosen, not answering), app, playing=0|1, volume=0..100|none.
 * The thermostat: climate=JSON, fields of its source to change, e.g. {"mode":"off","current":null}.
 * The sleep timer: sleep=MINUTES (running, 0.1 is six seconds) | fired (it has turned the TV off) | none (a host without sleep.*).
 * What the TV takes: can=JSON as state().can. told=1: another card says that the TV is away.
 * The "TV tools" card: tools=screenshot,reboot,... ; toolfail=1: every tool fails.
 * The "Fling Agent" card: agent=ok|missing|old|silent|noadb|asking|checking, problems=hot,disk_low,...
 * Not part of the app: the platforms inject their own __flingportCall.
 */
(() => {
	const q = new URLSearchParams(location.search), flag = (k, d) => (q.has(k) ? q.get(k) === "1" : d);
	const perms = (q.get("perms") ?? "state,keys,volume,launch,climate,climate.set,sleep,tools,agent").split(",");
	const theme = { dark: flag("dark", true), accent: "#4a7dd6" }, lang = q.get("lang") || "en", motion = flag("motion", true);
	const away = q.get("tv"), level = q.get("volume");
	const tv = { tv: { name: away === "none" ? null : "Living room TV", online: !away }, app: away ? null : q.get("app") ?? "YouTube",
		title: away ? null : (q.get("title") ?? "Demo video") || null, playing: !away && flag("playing", true),
		volume: level === "none" || away === "none" ? null : Number(level ?? 25), lang, theme, motion };
	if (q.has("can")) tv.can = JSON.parse(q.get("can"));
	if (flag("told", false)) tv.told = true;
	const climate = { configured: true, sources: [{ id: "demo", name: "Hall", current: 21.5, target: 22, low: null, high: null, min: 7, max: 30,
		step: 0.5, unit: "C", humidity: 40, mode: "heat", modes: ["off", "heat"], canSet: true, readAt: Date.now(), error: null, kind: "thermostat", ...JSON.parse(q.get("climate") || "{}") }] };
	const key = (k) => `mock:${q.get("module")}:${k}`;
	const need = (p) => {
		if (!perms.includes(p)) throw new Error(`permission: ${p}`);
	};
	const event = (name, data) => globalThis.__flingportEvent(name, JSON.stringify(data));
	// a working sleep timer: it "turns the TV off" when its time comes
	const nap = { until: null, fired: q.get("sleep") === "fired", timer: 0 };
	const napNow = () => ({ until: nap.until, fired: nap.fired });
	const napSet = (minutes) => {
		clearTimeout(nap.timer);
		nap.fired = false;
		nap.until = minutes > 0 ? Date.now() + minutes * 60000 : null;
		if (nap.until) {
			nap.timer = setTimeout(() => {
				nap.until = null;
				nap.fired = true;
				tv.tv.online = tv.playing = false;
				event("state", tv);
				event("sleep", napNow());
			}, minutes * 60000);
		}
	};
	if (Number(q.get("sleep")) > 0) napSet(Number(q.get("sleep")));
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
		"climate.setup": () => null,
		"tools.get": () => (need("tools"), { actions: (q.get("tools") ?? "screenshot,input,settings,optimize,reboot").split(",").filter(Boolean), online: !away }),
		"tools.run": () => {
			need("tools");
			if (flag("toolfail", false)) throw new Error("failed");
		},
		"agent.get": () => (need("agent"), { state: q.get("agent") ?? "ok", code: 9, problems: q.get("problems") ? q.get("problems").split(",").map((code) => ({ code, detail: "" })) : [], dim: q.has("agent") && q.get("agent") !== "ok" ? null : 0, busy: q.get("busy") ?? "",
			facts: ["ok", "old"].includes(q.get("agent") ?? "ok") && !flag("nofacts", false) ? { ramFree: 612e6, ramTotal: 2.05e9, diskFree: Number(q.get("disk") ?? 3.4e9), diskTotal: 8e9, temp: Number(q.get("temp") ?? 58), ...(flag("wired", false) ? { wired: true } : { rssi: -61 }) } : {}, online: !away }),
		"agent.run": ({ action }) => (need("agent"), action === "clean" ? { ram: 312e6, disk: 148e6 } : true),
		"agent.dim": () => need("agent"),
		"agent.hours": () => need("agent"),
		"sleep.get": () => (need("sleep"), napNow()),
		"sleep.set": ({ minutes }) => {
			need("sleep");
			if (minutes > 0 && away === "none") throw new Error("unavailable");
			napSet(minutes);
			setTimeout(() => event("sleep", napNow()), 0);
			return napNow();
		}
	};
	if (q.get("sleep") === "none") delete methods["sleep.get"], delete methods["sleep.set"];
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
