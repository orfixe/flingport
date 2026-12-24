"use strict";
/*
 * One MagicMirror² module on a FlingPort card: loader, MM object and the globals modules expect.
 * Adapted from MagicMirror² 2.38.0 (js/loader.js, js/main.js, js/vendor.js, js/logger.js,
 * defaultmodules/utils.js, commit f138f5b), MIT License, Copyright © Michael Teeuw and the
 * MagicMirror² contributors: see licenses/MagicMirror.txt.
 * Differences: one module per page, no server, no socket, no custom.css, no animate.css (fades instead).
 */
(() => {
const { keyboard, call, on, look, view, checkContrast } = globalThis.flingportRuntime;
const VERSION = "2.38.0";
const POSITION = "top_center";
// words/<language>.json: English line → the same in that language. A line it lacks is shown in English.
const LANGUAGES = "ar az be cs de el en es fr hi hu hy id it ja ka kk ko ky nl pl pt ro ru sv th tr uk uz vi zh".split(" ");
const OWN = /^MMM-FlingPort/i;                       // FlingPort's own mini apps; other modules bring their own words
const TEXT = {
	missing: "{name} did not load. Tap to try again",
	crash: "{name} stopped: {error}. Tap to start it again",
	bridge: "The mini app could not reach FlingPort. Tap to try again"
};
const known = (code) => {
	const c = String(code || "").toLowerCase().split(/[-_]/)[0];
	return LANGUAGES.includes(c) ? c : "en";
};
let lang = "en", words = {};
let modules = [];
const container = document.querySelector(".container"), region = container.parentElement;
const errorBox = document.getElementById("flingport-error");
errorBox.addEventListener("click", () => location.reload());

const say = (line) => (Object.hasOwn(words, line) ? words[line] : line);

async function speak (code) {
	lang = known(code);
	document.documentElement.lang = lang;
	document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
	words = {};
	if (lang === "en") return;
	try {
		const got = await fetch(`runtime/words/${lang}.json`);
		if (got.ok) words = await got.json();
	} catch (e) {
		console.error(e);                                // the page works in English then
	}
}

function fail (kind, name, error) {
	const parts = { name, error: error && error.message || error };
	errorBox.textContent = say(TEXT[kind]).replace(/\{(\w+)\}/g, (all, part) => parts[part] ?? all);
	errorBox.hidden = false;
	measure();
}

// ---- globals ---------------------------------------------------------------------------------
globalThis.mmVersion = VERSION;
globalThis.mmTestMode = "false";
globalThis.modulePositions = ["top_bar", "top_left", "top_center", "top_right", "upper_third", "middle_center", "lower_third",
	"bottom_left", "bottom_center", "bottom_right", "bottom_bar", "fullscreen_above", "fullscreen_below"];
globalThis.defaultModules = ["alert", "calendar", "clock", "compliments", "helloworld", "newsfeed", "updatenotification", "weather"];
globalThis.vendor = {
	"moment.js": "vendor/moment/moment-with-locales.min.js",
	"moment-timezone.js": "vendor/moment/moment-timezone-with-data-10-year-range.min.js",
	"weather-icons.css": "vendor/weathericons/css/weather-icons.min.css",
	"weather-icons-wind.css": "vendor/weathericons/css/weather-icons-wind.min.css",
	"font-awesome.css": "runtime/font-awesome.css",
	"font-awesome5.css": "runtime/font-awesome.css",
	"font-awesome5.v4shims.css": "runtime/font-awesome.css",
	"nunjucks.js": "vendor/nunjucks.min.js",
	"suncalc.js": "vendor/suncalc.js",
	"croner.js": "vendor/croner.umd.js"
};
// MagicMirror²'s own words (dates, winds, errors), in the languages it has of FlingPort's
globalThis.translations = Object.fromEntries("en ar az cs de el es fr hi hu id it ja ko nl pl pt ro ru sv th tr uk zh".split(" ")
	.map((code) => [code, `runtime/translations/${code}.json`]));
globalThis.Log = { setLogLevel () {} };
for (const m of ["debug", "log", "info", "warn", "error", "group", "groupCollapsed", "groupEnd", "time", "timeEnd", "timeStamp"]) {
	Log[m] = console[m].bind(console);
}
globalThis.formatTime = (config, time) => {
	let date = moment(time);
	if (config.timezone) date = date.tz(config.timezone);
	if (config.timeFormat === 24) return date.format("HH:mm");
	return date.format(config.showPeriod ? (config.showPeriodUpper ? "h:mm A" : "h:mm a") : "h:mm");
};

// ---- loader ----------------------------------------------------------------------------------
const loadedFiles = [];
const addTag = (tag, props, parent) => new Promise((resolve) => {
	const el = Object.assign(document.createElement(tag), props);
	el.onload = () => resolve(true);
	el.onerror = () => {
		Log.error(`Error on loading ${el.src || el.href}`);
		if (tag === "script") el.remove();               // a style sheet whose @import was blocked still has its own rules
		resolve(false);
	};
	parent.appendChild(el);
});
const loadFile = (file) => {
	const extension = file.replace(/[?#].*$/, "").split(".").pop().toLowerCase();
	if (extension === "css") return addTag("link", { rel: "stylesheet", type: "text/css", href: file }, document.head);
	if (extension === "mjs") return addTag("script", { type: "module", src: file }, document.body);
	if (extension === "js") return addTag("script", { type: "text/javascript", src: file }, document.body);
	return Promise.resolve(false);
};
globalThis.mmLoader = {
	loadFileForModule (file, module) {
		if (loadedFiles.includes(file.toLowerCase())) return Promise.resolve();
		loadedFiles.push(file.toLowerCase());
		if (file.includes("/")) return loadFile(file);
		return loadFile(Object.hasOwn(vendor, file) ? vendor[file] : module.file(file));
	}
};

// ---- MM --------------------------------------------------------------------------------------
const notify = (notification, payload, sender, sendTo) => {
	for (const module of modules) {
		if (module === sender || (sendTo && module !== sendTo)) continue;
		try {
			module.notificationReceived(notification, payload, sender);
		} catch (e) {
			Log.error(e);
		}
	}
};
const boxOf = (module) => document.getElementById(module.identifier);
const speedOf = (o) => {
	const speed = o && typeof o === "object" ? o.options && o.options.speed : o;
	return view.motion && Number(speed) > 0 ? Number(speed) : 0;
};

function fade (module, speed, opacity, done) {
	const box = boxOf(module);
	clearTimeout(module.showHideTimer);
	if (!box) return done();
	box.style.transition = speed ? `opacity ${speed / 1000}s` : "none";
	box.style.opacity = opacity;
	module.showHideTimer = setTimeout(done, speed);
}

function setContent (module, header, content) {
	const box = boxOf(module);
	if (!box) return;
	const head = box.querySelector(".module-header"), body = box.querySelector(".module-content");
	errorBox.hidden = true;
	body.replaceChildren(content);
	head.innerHTML = header;
	head.style.display = header ? "block" : "none";
	setTimeout(() => {
		checkContrast(container);
		measure();
	}, 0);
}

async function updateDom (module, options) {
	const header = module.getHeader();
	const content = await module.getDom();
	if (!(content instanceof Node)) throw new Error("getDom() returned no element");
	const speed = speedOf(options);
	if (module.hidden || !speed) return setContent(module, header, content);
	const box = boxOf(module), next = document.createElement("div");
	next.appendChild(content);
	if (box && next.innerHTML === box.querySelector(".module-content").innerHTML &&
		String(header) === box.querySelector(".module-header").innerHTML) return;
	await new Promise((resolve) => fade(module, speed / 2, 0, resolve));
	setContent(module, header, content);
	if (!module.hidden) await new Promise((resolve) => fade(module, speed / 2, 1, resolve));
}

function withSelectors (list) {
	const byClass = (names, include) => {
		const want = (Array.isArray(names) ? names : String(names).split(" ")).map((n) => n.toLowerCase());
		return withSelectors(list.filter((m) => m.data.classes.toLowerCase().split(" ").some((c) => want.includes(c)) === include));
	};
	const methods = {
		withClass: (names) => byClass(names, true),
		exceptWithClass: (names) => byClass(names, false),
		exceptModule: (module) => withSelectors(list.filter((m) => m.identifier !== module.identifier)),
		enumerate: (fn) => list.forEach((m) => fn(m))
	};
	for (const k in methods) Object.defineProperty(list, k, { value: methods[k], enumerable: false, configurable: true });
	return list;
}

globalThis.MM = {
	getAvailableModulePositions: modulePositions,
	getModules: () => withSelectors(modules),
	sendNotification (notification, payload, sender) {
		if (typeof notification !== "string") return Log.error("sendNotification: Notification should be a string.");
		if (!(sender instanceof Module)) return Log.error("sendNotification: Sender should be a module.");
		notify(notification, payload, sender);
	},
	async updateDom (module, options) {
		if (!(module instanceof Module)) return Log.error("updateDom: Sender should be a module.");
		if (!boxOf(module)) return;                      // before the first DOM: createDom() draws it
		try {
			await updateDom(module, options);
			notify("MODULE_DOM_UPDATED", null, null, module);
		} catch (e) {
			Log.error(e);
		}
	},
	hideModule (module, speed, callback, options = {}) {
		module.hidden = true;
		if (options && options.lockString && !module.lockStrings.includes(options.lockString)) module.lockStrings.push(options.lockString);
		fade(module, speedOf(speed), 0, () => {
			const box = boxOf(module);
			if (box) {
				box.classList.add("hidden");
				box.style.position = "fixed";
			}
			measure();
			if (typeof callback === "function") callback();
		});
	},
	showModule (module, speed, callback, options = {}) {
		options = options || {};
		if (options.lockString) module.lockStrings = module.lockStrings.filter((s) => s !== options.lockString);
		if (module.lockStrings.length && options.force !== true) {
			if (typeof options.onError === "function") options.onError(new Error("LOCK_STRING_ACTIVE"));
			return;
		}
		module.lockStrings = [];
		module.hidden = false;
		const box = boxOf(module);
		if (box) {
			box.style.position = "static";
			box.classList.remove("hidden");
			void box.offsetHeight;
		}
		measure();
		fade(module, speedOf(speed), 1, () => typeof callback === "function" && callback());
	}
};

// ---- size ------------------------------------------------------------------------------------
let fixedHeight = 0, lastHeight = -1, measuring = false;

// Mirror modules are often wider than the panel: shrink them to its width, down to half size
function measure () {
	if (measuring) return;
	measuring = true;
	region.style.zoom = "";
	const room = region.clientWidth, wide = container.scrollWidth;
	if (wide > room + 1) region.style.zoom = Math.max(0.5, room / wide);
	const pad = parseFloat(getComputedStyle(document.body).paddingTop) + parseFloat(getComputedStyle(document.body).paddingBottom);
	const inner = region.getBoundingClientRect().height + (errorBox.hidden ? 0 : errorBox.getBoundingClientRect().height);
	const height = Math.ceil(inner + pad);
	measuring = false;
	if (fixedHeight || height === lastHeight) return;
	const was = lastHeight;
	lastHeight = height;
	// a height the app never heard of is not remembered: the next look sends it again
	call("resize", { height }).catch(() => { if (lastHeight === height) lastHeight = was; });
}

// The panel was closed and is shown again. The app takes no calls from a hidden card (and the Mac
// suspends its page), so a height that changed as the panel closed never reached it: the card
// stayed as high as before and cut its content (the Wi-Fi card's QR code). Say the height again.
function measureAgain () {
	if (document.hidden) return;
	lastHeight = -1;
	measure();
}

// ---- start -----------------------------------------------------------------------------------
async function createDom (module) {
	const box = document.createElement("div");
	box.id = module.identifier;
	box.className = `module ${module.name} ${module.data.classes}`;
	const head = Object.assign(document.createElement("header"), { className: "module-header" });
	const body = Object.assign(document.createElement("div"), { className: "module-content" });
	head.style.display = "none";
	box.append(head, body);
	container.appendChild(box);
	try {
		await updateDom(module, 0);
	} catch (e) {                                        // a later updateDom(), with data, may still draw it
		Log.error(e);
		fail("crash", module.name, e);
	}
	notify("MODULE_DOM_CREATED", null, null, module);
	notify("DOM_OBJECTS_CREATED");
}

/** FlingPort's own mini apps have English and Russian of their own; the other languages are laid over the English. */
function translateOwn (name) {
	if (!OWN.test(name) || lang === "en") return;
	const own = Translator.translations[name] || {}, all = {};
	for (const [key, line] of Object.entries(Translator.translationsFallback[name] || {})) {
		if (typeof line === "string" && Object.hasOwn(words, line)) all[key] = words[line];
	}
	Translator.translations[name] = { ...all, ...own };
}

/** MMM-WiFiPassword comes unchanged from its author, with its labels in English only. */
function translateWifi (module) {
	if (!/^MMM-WiFiPassword$/i.test(module.name)) return;
	for (const b of container.querySelectorAll("p.network > b, p.password > b")) {
		const line = b.textContent.replace(/:$/, "");
		if (say(line) !== line) b.textContent = `${say(line)}:`;
	}
}

/** "de" → "de-DE", for modules that hand it to Intl or moment */
function localeOf (code) {
	try {
		const full = new Intl.Locale(code).maximize();
		return code === "en" ? "en-US" : `${full.language}-${full.region}`;
	} catch {
		return "en-US";
	}
}

async function start () {
	let boot;
	const early = speak(navigator.language);             // until the app says which: an error may come first
	try {
		boot = await call("boot");
	} catch (e) {
		Log.error(e);
		await early;
		return fail("bridge");
	}
	await early;
	if (known(boot.lang) !== lang) await speak(boot.lang);
	look(boot);
	keyboard(boot.tabs);
	fixedHeight = Number(boot.height) || 0;
	const name = boot.module;
	const hour12 = lang !== "ru" && new Intl.DateTimeFormat(undefined, { hour: "numeric" }).resolvedOptions().hour12;
	const entry = { module: name, position: POSITION, config: boot.config || {} };
	globalThis.config = {
		address: "localhost", port: 8080, basePath: "/", language: lang, locale: localeOf(lang),
		logLevel: ["INFO", "LOG", "WARN", "ERROR"], timeFormat: hour12 ? 12 : 24, units: "metric", zoom: 1,
		foreignModulesDir: "modules", modules: [entry]
	};
	const data = {
		index: 0, identifier: `module_0_${name}`, name, path: `modules/${name}/`, file: `${name}.js`, position: POSITION,
		hiddenOnStartup: false, header: "", configDeepMerge: false, config: entry.config, classes: name, order: 0
	};
	new ResizeObserver(measure).observe(container);
	// Modules also change their own elements without updateDom()
	let later = 0;
	new MutationObserver(() => {
		later ||= setTimeout(() => {
			later = 0;
			checkContrast(container);
			measure();
		}, 250);
	}).observe(container, { childList: true, characterData: true, subtree: true });
	addEventListener("resize", measure);
	document.addEventListener("visibilitychange", measureAgain);
	addEventListener("pageshow", measureAgain);
	try {
		await Translator.loadCoreTranslations(lang);
		await loadFile(data.path + data.file);
		const module = Module.create(name);
		if (!module) {
			Log.error(`${name}: the module's file did not load, or it asks for a newer MagicMirror² than ${VERSION}`);
			return fail("missing", name);
		}
		module.setData(data);
		await module.loadScripts();
		flingportMendQrCode();
		await module.loadStyles();
		await module.loadTranslations();
		translateOwn(name);
		// As in MagicMirror², an error in start() is logged and the module is still drawn
		try {
			await module.start();
		} catch (e) {
			Log.error(e);
		}
		modules = [module];
		notify("ALL_MODULES_STARTED");
		await createDom(module);
		translateWifi(module);
		watchVisibility(module);
	} catch (e) {
		Log.error(e);
		fail("crash", name, e);
	}
}

// The panel closed or opened again: "visible" from native code, or the page's own visibility
function watchVisibility (module) {
	let shown = true;
	const set = (now) => {
		if (now === shown || module.hidden) return;
		shown = now;
		try {
			if (now) module.resume();
			else module.suspend();
		} catch (e) {
			Log.error(e);
		}
	};
	on("visible", (v) => {
		const shown = Boolean(v && typeof v === "object" ? v.visible : v);
		set(shown);
		if (shown) measureAgain();   // the app takes no calls from a hidden card: say the height again
	});
	document.addEventListener("visibilitychange", () => set(!document.hidden));
}

start();
})();
