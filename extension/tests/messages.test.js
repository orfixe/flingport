// SPDX-License-Identifier: MIT
// Messages into the background, the local bridge address, and who may speak:
//   node --test extension/tests/messages.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function load() {
  let onMessage = null;
  const fetches = [];
  const store = { port: 47613, shareTabs: true, pauseAfterCast: true, keepRecent: true, recent: [],
                  askYoutube: true, ytOfferDismissed: false };
  const api = {
    runtime: {
      id: "extid",
      lastError: null,
      onMessage: { addListener(fn) { onMessage = fn; } },
      onInstalled: { addListener() {} },
      onStartup: { addListener() {} },
      getURL: (p) => "chrome-extension://extid/" + p,
    },
    storage: { local: {
      get: async (d) => ({ ...d, ...store }),
      set: async (s) => { Object.assign(store, s); },
    } },
    tabs: {
      query: async () => [{ id: 1, url: "https://vimeo.com/1", title: "Clip", active: true }],
      onActivated: { addListener() {} },
      onUpdated: { addListener() {} },
      onRemoved: { addListener() {} },
      get: async () => null,
    },
    windows: { onFocusChanged: { addListener() {} }, getLastFocused: async () => ({ focused: true }), WINDOW_ID_NONE: -1 },
    action: { setBadgeBackgroundColor: async () => {}, setBadgeText: async () => {}, setTitle: async () => {} },
    commands: { onCommand: { addListener() {} } },
    contextMenus: { removeAll: async () => {}, create() {}, onClicked: { addListener() {} } },
    alarms: { create() {}, onAlarm: { addListener() {} } },
    i18n: { getMessage: (k) => k },
    permissions: { contains: async () => false },
    scripting: { executeScript: async () => [] },
  };
  const ctx = {
    chrome: api, navigator: { userAgent: "Chrome/130" }, URL, URLSearchParams,
    AbortController, setTimeout, clearTimeout, console,
    fetch: async (url) => {
      fetches.push(String(url));
      const u = String(url);
      if (u.includes("/v1/ping")) return { ok: true, json: async () => ({ app: "fling" }) };
      if (u.includes("/v1/status")) return { ok: true, json: async () => ({ ok: true, device: { name: "Living room", ip: "192.0.2.20" }, devices: [] }) };
      return { ok: true, json: async () => ({ ok: true }) };
    },
  };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  const code = fs.readFileSync(path.join(__dirname, "..", "src", "background.js"), "utf8");
  vm.runInContext(code + "\n;globalThis.__t = { bridgeUrl, fromThisExtension, isFling, fling };", ctx);
  return { api, ctx, fetches, send(msg, sender) {
    return new Promise((resolve) => {
      const async = onMessage(msg, sender, resolve);
      if (async !== true) resolve({ refused: true, async });
    });
  } };
}

const own = { id: "extid", url: "chrome-extension://extid/popup.html" };

test("the bridge address is always this computer", () => {
  const { ctx } = load();
  assert.equal(ctx.__t.bridgeUrl(47613, "/v1/status"), "http://127.0.0.1:47613/v1/status");
  assert.equal(ctx.__t.bridgeUrl(47613, "https://evil.example/"), "http://127.0.0.1:47613/v1/ping");
  assert.equal(ctx.__t.bridgeUrl("nope", "/v1/ping"), "http://127.0.0.1:47613/v1/ping");
  assert.match(ctx.__t.bridgeUrl(80, "/v1/action"), /^http:\/\/127\.0\.0\.1:47613\//);
});

test("only this extension may send a message", () => {
  const { ctx } = load();
  assert.equal(ctx.__t.fromThisExtension(own), true);
  assert.equal(ctx.__t.fromThisExtension({ id: "other", url: "chrome-extension://other/popup.html" }), false);
  assert.equal(ctx.__t.fromThisExtension({ id: "extid", url: "https://www.youtube.com/watch?v=x", tab: { id: 1 } }), true); // our content script
  assert.equal(ctx.__t.fromThisExtension({ url: "https://evil.example/" }), false);
  assert.equal(ctx.__t.fromThisExtension(null), false);
});

test("a foreign sender is refused; the popup may ask for status", async () => {
  const env = load();
  const refused = await env.send({ type: "status" }, { id: "other", url: "chrome-extension://other/x.html" });
  assert.equal(refused.refused, true);
  const ok = await env.send({ type: "status" }, own);
  assert.equal(ok.ok, true);
  assert.ok(env.fetches.every((u) => u.startsWith("http://127.0.0.1:")));
  assert.ok(env.fetches.some((u) => u.includes("/v1/ping")));
  assert.ok(env.fetches.some((u) => u.includes("/v1/status")));
});

test("a page may only send the YouTube card's messages", async () => {
  const env = load();
  const page = { id: "extid", url: "https://www.youtube.com/watch?v=x", tab: { id: 1 } };
  const bad = await env.send({ type: "status" }, page);
  assert.equal(bad.ok, false);
  const card = await env.send({ type: "ytNever" }, page);
  assert.equal(card.ok, true);
  const fromPopup = await env.send({ type: "ytCast", body: { ip: "192.0.2.20" } }, own);
  assert.equal(fromPopup.ok, false);
});

test("the options page is open in a tab and is still one of ours", async () => {
  const env = load();
  const options = { id: "extid", url: "chrome-extension://extid/options.html", tab: { id: 7 } };
  const ok = await env.send({ type: "status" }, options);
  assert.equal(ok.ok, true);
  const cleared = await env.send({ type: "clearRecent" }, options);
  assert.equal(cleared.ok, true);
  const card = await env.send({ type: "ytCast", body: { ip: "192.0.2.20" } }, options);
  assert.equal(card.ok, false);
});

test("an unknown message is refused", async () => {
  const env = load();
  const r = await env.send({ type: "nope" }, own);
  assert.equal(r.ok, false);
  assert.equal(r.error, "unknown message");
});

test("isFling talks only to 127.0.0.1 and only accepts app fling", async () => {
  const env = load();
  assert.equal(await env.ctx.__t.isFling(47613), true);
  assert.deepEqual(env.fetches, ["http://127.0.0.1:47613/v1/ping"]);
});
