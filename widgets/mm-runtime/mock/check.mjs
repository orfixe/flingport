/*
 * Opens modules in headless Chrome or Edge with the mock bridge: a screenshot (dark and light) and a JSON line for each.
 *   node check.mjs http://127.0.0.1:8765 OUT_FOLDER cases.json
 * cases.json: [{"module": "clock", "config": {}, "lang": "en", "wait": 2500, "motion": 1, "name": "clock"}]
 * The browser runs with a temporary profile. CHROME=path picks another browser. No npm packages.
 */
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [base, out, list] = process.argv.slice(2);
const chrome = [process.env.CHROME, "C:/Program Files/Google/Chrome/Application/chrome.exe",
	"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => p && existsSync(p));
const profile = mkdtempSync(join(tmpdir(), "mm-check-"));
mkdirSync(out, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run",
	"--disable-extensions", "--disable-background-networking", "--disable-sync", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const wsUrl = await new Promise((resolve, reject) => {
	let text = "";
	browser.stderr.on("data", (d) => {
		text += d;
		const m = /DevTools listening on (ws:\S+)/.exec(text);
		if (m) resolve(m[1]);
	});
	browser.on("exit", () => reject(new Error(text)));
});

function connect (url) {
	const ws = new WebSocket(url), waiting = new Map(), handlers = [];
	let id = 0;
	ws.onmessage = (e) => {
		const m = JSON.parse(e.data);
		if (m.id) {
			const w = waiting.get(m.id);
			waiting.delete(m.id);
			if (m.error) w.reject(new Error(m.error.message));
			else w.resolve(m.result);
		} else handlers.forEach((h) => h(m));
	};
	return new Promise((resolve) => {
		ws.onopen = () => resolve({
			send: (method, params = {}, sessionId) => new Promise((ok, no) => {
				waiting.set(++id, { resolve: ok, reject: no });
				ws.send(JSON.stringify({ id, method, params, sessionId }));
			}),
			on: (h) => handlers.push(h),
			off: (h) => handlers.splice(handlers.indexOf(h), 1)
		});
	});
}

const cdp = await connect(wsUrl);
const results = [];
for (const c of JSON.parse(readFileSync(list, "utf8"))) {
	const r = { module: c.name || c.module, errors: [], warnings: [], hosts: [], missing: [] };
	for (const dark of [1, 0]) {
		const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
		const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
		const send = (m, p) => cdp.send(m, p, sessionId);
		const seen = (m) => {
			if (m.sessionId !== sessionId) return;
			const add = (list, s) => dark && !list.includes(s) && list.length < 12 && list.push(s);
			if (m.method === "Runtime.exceptionThrown") add(r.errors, (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 200));
			if (m.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(m.params.type)) {
				add(m.params.type === "error" ? r.errors : r.warnings, m.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 200));
			}
			if (m.method === "Network.responseReceived") {
				const u = new URL(m.params.response.url);
				if (u.origin !== base && u.protocol === "https:") add(r.hosts, `${u.hostname} ${m.params.response.status}`);
				else if (u.origin === base && m.params.response.status === 404 && u.pathname !== "/favicon.ico") add(r.missing, u.pathname);
			}
		};
		cdp.on(seen);
		await send("Runtime.enable");
		await send("Network.enable");
		await send("Page.enable");
		await send("Emulation.setDeviceMetricsOverride", { width: 320, height: 300, deviceScaleFactor: 2, mobile: false });
		const q = new URLSearchParams({ module: c.module, config: JSON.stringify(c.config || {}), lang: c.lang || "en", motion: String(c.motion ?? 1), dark: String(dark) });
		if (c.title !== undefined) q.set("title", c.title);
		await send("Page.navigate", { url: `${base}/index.html?${q}` });
		await sleep(c.wait || 2500);
		const read = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.value;
		const info = await read(`({ height: window.__mockHeight ?? null, text: (document.querySelector(".container")?.innerText || "").slice(0, 200),
			failed: document.getElementById("flingport-error")?.hidden === false ? document.getElementById("flingport-error").textContent : "",
			zoom: document.querySelector(".region")?.style.zoom || "", wide: document.documentElement.scrollWidth,
			pictures: document.querySelectorAll(".container img, .container svg, .container canvas, .container i").length })`);
		const height = Math.min(400, Math.max(40, info?.height || 40));
		await send("Emulation.setDeviceMetricsOverride", { width: 320, height, deviceScaleFactor: 2, mobile: false });
		await sleep(250);
		const shot = await send("Page.captureScreenshot", { format: "png" });
		writeFileSync(join(out, `${r.module}-${dark ? "dark" : "light"}.png`), Buffer.from(shot.data, "base64"));
		if (dark) Object.assign(r, info);
		cdp.off(seen);
		await cdp.send("Target.closeTarget", { targetId });
	}
	results.push(r);
	console.log(JSON.stringify(r));
}
writeFileSync(join(out, "results.json"), JSON.stringify(results, null, 1));
await cdp.send("Browser.close").catch(() => {});
await sleep(500);
try {
	rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
} catch { /* the browser still holds a file */ }
process.exit(0);
