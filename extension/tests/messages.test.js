// SPDX-License-Identifier: MIT
// Messages into the background, the local bridge address, and who may speak:
//   node --test extension/tests/messages.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function load({ status = {}, tab = {}, conf = {}, post = null, fetchFn = null } = {}) {
  let onMessage = null;
  const fetches = [];
  const posts = [], menu = [], badges = [];
  let onMenu = null, onKeys = null;
  const store = { port: 47613, shareTabs: true, pauseAfterCast: true, keepRecent: true, recent: [],
                  askYoutube: true, ytOfferDismissed: false, ...conf };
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
      query: async () => [{ id: 1, url: "https://vimeo.com/1", title: "Clip", active: true, ...tab }],
      onActivated: { addListener() {} },
      onUpdated: { addListener() {} },
      onRemoved: { addListener() {} },
      get: async () => null,
    },
    windows: { onFocusChanged: { addListener() {} }, getLastFocused: async () => ({ focused: true }), WINDOW_ID_NONE: -1 },
    action: { setBadgeBackgroundColor: async () => {}, setBadgeText: async (b) => { badges.push(b.text); }, setTitle: async () => {} },
    commands: { onCommand: { addListener(fn) { onKeys = fn; } } },
    contextMenus: { removeAll: async () => {}, create(it) { menu.push(it.id); }, onClicked: { addListener(fn) { onMenu = fn; } } },
    alarms: { create() {}, onAlarm: { addListener() {} } },
    i18n: { getMessage: (k) => k },
    permissions: { contains: async () => false },
    scripting: { executeScript: async () => [] },
  };
  const ctx = {
    chrome: api, navigator: { userAgent: "Chrome/130" }, URL, URLSearchParams,
    AbortController, setTimeout: (f, ms) => setTimeout(f, ms).unref(), clearTimeout, console,      // no waiting for the badge to go
    fetch: async (url, init) => {
      fetches.push(String(url));
      if (init && init.body) posts.push(JSON.parse(init.body));
      if (fetchFn) return fetchFn(String(url), init);
      const u = String(url);
      if (u.includes("/v1/ping")) return { ok: true, json: async () => ({ app: "fling" }) };
      if (u.includes("/v1/status")) return { ok: true, json: async () => ({ ok: true, device: { name: "Living room", ip: "192.0.2.20" }, devices: [], ...status }) };
      if (u.includes("/v1/recent")) return { ok: true, json: async () => ({ ok: true, recent: [{ id: "r1", title: "Film", kind: "file" }] }) };
      if (post) return { ok: post.http === undefined, status: post.http || 200, json: async () => post };
      return { ok: true, json: async () => ({ ok: true }) };
    },
  };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  const code = fs.readFileSync(path.join(__dirname, "..", "src", "background.js"), "utf8");
  vm.runInContext(code + "\n;globalThis.__t = { bridgeUrl, fromThisExtension, isFling, fling, videoChoices, probeVideos };", ctx);
  return { api, ctx, fetches, posts, badges, store, menu, click: (info, t) => onMenu(info, t), press: (cmd, t) => onKeys(cmd, t), send(msg, sender) {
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

// ------------------------------------------------------------ the queue, recent casts, states

const NEW = { features: ["queue", "recent"], browser_api: 1, queue: { items: [] } };

test("adding to the queue does not wait for the video to start", async () => {
  const env = load({ status: NEW, post: { ok: true, started: false } });
  const r = await env.send({ type: "castTab", body: { mode: "auto", queue: true } }, own);
  assert.equal(r.started, false);
  const sent = env.posts.at(-1);
  assert.deepEqual([sent.action, sent.url, sent.title, sent.private], ["queue_add", "https://vimeo.com/1", "Clip", false]);
  assert.ok(env.badges.includes("+"));
  assert.equal(env.store.recent.length, 0);              // it has not been cast yet
});

test("an older FlingPort is not asked for a queue", async () => {
  const env = load({ status: { features: ["actions"] } });
  const r = await env.send({ type: "castUrl", body: { url: "https://example.com/a", queue: true } }, own);
  assert.deepEqual([r.ok, r.error, env.posts.length], [false, "needNewApp", 0]);
});

test("a private window, or remembering switched off, is said with the cast", async () => {
  for (const [opts, want] of [[{ tab: { incognito: true } }, true], [{ conf: { keepRecent: false } }, true], [{}, false]]) {
    const env = load({ status: NEW, post: { ok: true, started: false }, ...opts });
    await env.send({ type: "castUrl", body: { url: "https://example.com/a", queue: true } }, own);
    assert.equal(env.posts.at(-1).private, want);
  }
});

test("right-click: a link goes to the queue", async () => {
  const env = load({ status: NEW, post: { ok: true, started: false } });
  await env.click({ menuItemId: "fling-queue-link", linkUrl: "https://example.com/v?utm_source=x", linkText: "V" }, { id: 1 });
  assert.deepEqual([env.posts.at(-1).action, env.posts.at(-1).url], ["queue_add", "https://example.com/v"]);
});

test("a chosen video keeps its place; an address that is not a web one is refused", async () => {
  const env = load({ status: NEW, post: { ok: true, started: false } });
  await env.send({ type: "castUrl", body: { url: "https://cdn.example/a.mp4", start: 120, queue: true } }, own);
  assert.equal(env.posts.at(-1).start, 120);
  for (const url of ["file:///c:/x.mp4", "javascript:1", null]) {
    assert.equal((await env.send({ type: "castUrl", body: { url } }, own)).ok, false);
  }
  assert.equal(env.posts.length, 1);
});

test("the recent list is FlingPort's when it has one, else this browser's", async () => {
  const mine = [{ url: "https://example.com/", title: "Old" }];
  let env = load({ status: NEW, conf: { recent: mine } });
  let r = await env.send({ type: "recent" }, own);
  assert.deepEqual([r.shared, r.recent[0].title], [true, "Film"]);
  await env.send({ type: "clearRecent" }, own);
  assert.deepEqual([env.store.recent.length, env.posts.at(-1).action], [0, "recent_clear"]);
  env = load({ conf: { recent: mine } });
  r = await env.send({ type: "recent" }, own);
  assert.deepEqual([r.shared, r.recent[0].title], [undefined, "Old"]);
  env = load({ status: NEW, conf: { keepRecent: false } });
  r = await env.send({ type: "recent" }, own);
  assert.deepEqual([r.keep, r.recent.length], [false, 0]);
});

test("a refusal is told in the browser's language", async () => {
  const env = load({ post: { http: 409, ok: false, code: "queue_full", error: "the queue is full" } });
  const r = await env.send({ type: "action", body: { action: "queue_move" } }, own);
  assert.equal(r.error, "errQueueFull");
});

// ------------------------------------------------------------ which TV

const page = { id: "extid", url: "https://www.youtube.com/watch?v=x", tab: { id: 1, url: "https://www.youtube.com/watch?v=x", title: "V" } };

test("every way to send names the TV the person saw", async () => {
  const queued = { status: NEW, post: { ok: true, started: false } };
  let env = load(queued);
  await env.send({ type: "castTab", body: { queue: true, tv: "192.0.2.99" } }, own);         // the popup still showed that one
  assert.equal(env.posts.at(-1).tv, "192.0.2.99");
  await env.send({ type: "castUrl", body: { url: "https://example.com/a", queue: true, tv: "192.0.2.99" } }, own);
  assert.equal(env.posts.at(-1).tv, "192.0.2.99");
  await env.click({ menuItemId: "fling-queue-page" }, { id: 1, url: "https://vimeo.com/1" });   // nothing was shown: the chosen one
  assert.equal(env.posts.at(-1).tv, "192.0.2.20");
  env = load({ post: { http: 409, ok: false, code: "other_tv", error: "x" } });
  const r = await env.send({ type: "ytCast", body: { ip: "192.0.2.20" } }, page);
  assert.deepEqual([r.ok, r.error, env.posts.length, env.posts[0].tv], [false, "errOtherTv", 1, "192.0.2.20"]);   // once, not tried again
});

test("the TV chosen when the shortcut was pressed, not when the page has answered", async () => {
  let ip = "192.0.2.20";
  const env = load({ fetchFn: async (u, init) => ({ ok: true, status: 200, json: async () => (u.includes("ping") ? { app: "fling" }
    : init.body ? { ok: false } : { ok: true, device: { ip }, devices: [], ...NEW }) }) });
  env.api.scripting.executeScript = async () => { await new Promise((r) => setTimeout(r, 50)); ip = "192.0.2.21"; return []; };
  await env.click({ menuItemId: "fling-page" }, { id: 1, url: "https://vimeo.com/1" });
  assert.equal(env.posts.at(-1).tv, "192.0.2.20");
});

test("no shortcut works while the person types in the page", async (t) => {
  const awake = setInterval(() => {}, 100);                                    // load() lets its own timers go
  t.after(() => clearInterval(awake));
  const tab = { id: 1, url: "https://vimeo.com/1", title: "Clip" };
  const all = ["cast-tab", "cast-tab-now", "play-pause", "seek-back", "seek-forward", "volume-up", "volume-down"];
  for (const cmd of all) {
    for (const [answer, typing] of [[async () => [{ result: false }, { result: true }], true], [async () => [{ result: false }], false],
                                    [async () => { throw new Error("a page of the browser's own"); }, false]]) {
      const env = load({ status: { ...NEW, volume: 20, features: ["for_tv", "volume_step"] }, post: { ok: true } });
      env.api.scripting.executeScript = async (o) => (o.func.name === "typingInPage" ? answer() : []);
      await env.press(cmd, tab);
      assert.equal(env.posts.filter((p) => p.action).length, typing ? 0 : 1, `${cmd} ${typing}`);
      if (typing) assert.equal(env.badges[0], "!");
    }
  }
});

test("a shortcut's cast is for the TV of that moment, not of when the page has answered", async (t) => {
  const awake = setInterval(() => {}, 100);                                    // load() lets its own timers go
  t.after(() => clearInterval(awake));
  let ip = "192.0.2.20";
  const env = load({ fetchFn: async (u, init) => ({ ok: true, status: 200, json: async () => (u.includes("ping") ? { app: "fling" }
    : init.body ? { ok: false } : { ok: true, device: { ip }, devices: [], ...NEW }) }) });
  env.api.scripting.executeScript = async () => { await new Promise((r) => setTimeout(r, 50)); ip = "192.0.2.21"; return []; };
  await env.press("cast-tab", { id: 1, url: "https://vimeo.com/1" });
  assert.equal(env.posts.at(-1).tv, "192.0.2.20");
});

test("text sent to the TV goes as it is, once, and stays nowhere", async (t) => {
  const awake = setInterval(() => {}, 100);                                    // load() lets its own timers go
  t.after(() => clearInterval(awake));
  const said = [];
  const env = load({ status: { ...NEW, remote: { ready: true } }, post: { ok: true } });
  env.ctx.console = { log: (...a) => said.push(a), error: (...a) => said.push(a), warn: (...a) => said.push(a) };
  await env.click({ menuItemId: "fling-text", selectionText: "  Ёжик 42 & «Привет, TV!» 🦔 " }, { id: 1, url: "https://vimeo.com/1" });
  const sent = env.posts.filter((p) => p.action === "text");
  assert.deepEqual(sent.map((p) => [p.text, p.tv]), [["Ёжик 42 & «Привет, TV!» 🦔", "192.0.2.20"]]);
  assert.equal(JSON.stringify([env.store, said]).includes("Ёжик"), false);
  await env.click({ menuItemId: "fling-text", selectionText: "a" + "🦔".repeat(600) }, { id: 1, url: "https://vimeo.com/1" });
  assert.equal(env.posts.at(-1).text, "a" + "🦔".repeat(499));
});

test("text the TV doesn't confirm is not called typed", async () => {
  for (const [answer, badge] of [[{ typed: "check", message: "Look at the TV's screen." }, "?"], [{ typed: "sent" }, "✓"], [{}, "✓"],
                                 [{ ok: false, error: "This app takes no such letters" }, "!"]]) {
    const env = load({ status: { ...NEW, remote: { ready: true } }, post: { ok: true, ...answer } });
    await env.click({ menuItemId: "fling-text", selectionText: "abc" }, { id: 1, url: "https://vimeo.com/1" });
    assert.equal(env.badges.filter(Boolean).at(-1), badge);
  }
});

test("the clipboard is never read", () => {
  for (const f of ["background.js", "popup.js", "options.js"]) {
    assert.equal(/clipboard|execCommand/.test(fs.readFileSync(path.join(__dirname, "..", "src", f), "utf8")), false, f);
  }
});

test("a cast is not called sent when the TV was changed or FlingPort started anew", async () => {
  for (const [after, badge] of [[{ device: { ip: "192.0.2.21" }, casting: false }, ""], [{ device: { ip: "192.0.2.20" }, casting: false, panel: "idle" }, "!"],
                                [{ device: { ip: "192.0.2.20" }, casting: false, panel: "casting" }, "▶"]]) {
    let asked = 0;
    const env = load({ fetchFn: async (u, init) => {
      if (init.body) return { ok: true, status: 200, json: async () => ({ ok: true, casting: true }) };
      if (u.includes("status") && ++asked === 1) throw new TypeError("refused");                    // it is being started
      return { ok: true, status: 200, json: async () => (u.includes("ping") ? { app: "fling" } : { ok: true, devices: [], ...after }) };
    } });
    const awake = setInterval(() => {}, 100);
    await env.send({ type: "castUrl", body: { url: "https://example.com/a", tv: "192.0.2.20" } }, own);
    clearInterval(awake);
    assert.equal(env.badges.at(-1), badge);
  }
});

test("busy is not the same as not running", async () => {
  const ping = { ok: true, json: async () => ({ app: "fling" }) };
  let env = load({ fetchFn: async (u) => (u.includes("ping") ? ping : { ok: false, status: 503, json: async () => ({}) }) });
  let r = await env.send({ type: "status" }, own);
  assert.deepEqual([r.busy, r.offline], [true, undefined]);
  env = load({ fetchFn: async (u) => { if (u.includes("ping")) return ping; throw Object.assign(new Error("x"), { name: "AbortError" }); } });
  r = await env.send({ type: "status" }, own);
  assert.equal(r.busy, true);
  env = load({ fetchFn: async () => { throw new TypeError("refused"); } });
  r = await env.send({ type: "status" }, own);
  assert.equal(r.offline, true);
});

test("reading goes by POST; GET is for a FlingPort that knows no other, path by path", async () => {
  const run = async (answer, calls) => {
    const seen = [];
    const env = load({ fetchFn: async (u, init) => {
      const p = new URL(u).pathname;
      if (p === "/v1/ping") return { ok: true, status: 200, json: async () => ({ app: "fling" }) };
      seen.push(`${init.method} ${p}`);
      const [status, body] = answer(init.method, p, seen.length);
      return { ok: status < 300, status, json: async () => body };
    } });
    const out = [];
    for (const p of calls) out.push(await env.ctx.__t.fling(p));
    return { seen, out };
  };
  const S = "/v1/status", R = "/v1/recent", no = { ok: true, code: "not_allowed", error: "x" };
  let r = await run(() => [200, { ok: true }], [S, R]);
  assert.deepEqual(r.seen, [`POST ${S}`, `POST ${R}`]);
  r = await run((m) => (m === "POST" ? [404, {}] : [200, { ok: true }]), [S, S]);                   // 0.13.6
  assert.deepEqual(r.seen, [`POST ${S}`, `GET ${S}`, `GET ${S}`]);
  assert.ok(r.out.every((x) => x.ok));
  r = await run((m, p) => (p === R ? [404, {}] : [200, { ok: true }]), [R, S]);                      // no recent list at all
  assert.deepEqual([r.seen.at(-1), r.out[1].ok], [`POST ${S}`, true]);
  r = await run((m, p, n) => (n === 1 ? [404, {}] : n === 2 ? [200, { ok: true }] : m === "GET" ? [200, no] : [200, { ok: true, now: 1 }]), [S, S]);
  assert.deepEqual([r.seen.length, r.seen.at(-1), r.out[1].now], [4, `POST ${S}`, 1]);               // updated meanwhile
  r = await run((m) => (m === "POST" ? [404, {}] : [403, { code: "not_allowed" }]), [S]);            // neither: it ends
  assert.deepEqual([r.seen.length, r.out[0].ok], [2, false]);
});

test("a cast is kept in the browser only when FlingPort has no list of its own", async () => {
  for (const [status, kept] of [[{ features: ["queue", "recent"] }, 0], [{ features: ["actions"] }, 1]]) {
    const env = load({ status });
    const awake = setInterval(() => {}, 100);              // the cast looks at the status after a second, on an unref'd timer
    await env.send({ type: "castUrl", body: { url: "https://example.com/a" } }, own);
    await new Promise((r) => setTimeout(r, 20));
    clearInterval(awake);
    assert.equal(env.store.recent.length, kept);
  }
});

test("nothing may send the browser on from FlingPort's address", async () => {
  const seen = [];
  const env = load({ fetchFn: async (u, init) => { seen.push(init.redirect); return { ok: true, status: 200, json: async () => ({ ok: true, app: "fling" }) }; } });
  await env.send({ type: "status" }, own);
  await env.send({ type: "action", body: { action: "stop" } }, own);
  assert.ok(seen.length >= 3 && seen.every((x) => x === "error"));
});

test("several videos on a page: each once, the page's own player as the page", () => {
  const { ctx } = load();
  const tab = { url: "https://news.example/story?utm_source=x", title: "Story" };
  const v = (o) => ({ src: "", title: "", time: 0, duration: 0, area: 90000, ...o });
  const frames = [
    { frameId: 0, result: [
      v({ title: "Main", duration: 600, time: 100 }), v({ area: 20000 }),              // two that hide their address
      v({ src: "https://cdn.example/%E0%A4%A.mp4" }), v({ src: "https://cdn.example/clip.mp4", title: "Clip" }),
      v({ embed: "https://www.youtube.com/embed/dQw4w9WgXcQ", title: "Song" }), v({ embed: "https://ads.example/x" }),
    ] },
    { frameId: 7, result: [v({}), v({ src: "https://cdn.example/clip.mp4" })] }, null, { frameId: 9, result: null },
  ];
  const got = JSON.parse(JSON.stringify(ctx.__t.videoChoices(tab, frames)));
  assert.deepEqual(got.map((x) => [x.url, x.title, x.page, x.start]), [
    ["https://news.example/story", "Main", true, 100],
    ["https://cdn.example/%E0%A4%A.mp4", "", false, null],
    ["https://cdn.example/clip.mp4", "Clip", false, null],
    ["https://www.youtube.com/watch?v=dQw4w9WgXcQ", "Song", false, null],
  ]);
  assert.equal(ctx.__t.videoChoices(tab, [{ frameId: 0, result: [v({ title: "Only" })] }]).length, 0);
});

test("no cookies of 127.0.0.1 go along, and no login of a page's address", async () => {
  const seen = [];
  const env = load({ tab: { url: "https://name:secret@nas.example/film?x=1" }, fetchFn: async (u, init) => {
    seen.push(init.credentials);
    return { ok: true, status: 200, json: async () => ({ ok: true, app: "fling" }) };
  } });
  await env.send({ type: "status" }, own);
  await env.send({ type: "reportTab" }, own);
  assert.ok(seen.length >= 3 && seen.every((x) => x === "omit"));
  const tab = env.posts.at(-1);
  assert.deepEqual([tab.url, tab.reads], ["https://nas.example/film?x=1", "post"]);
});
