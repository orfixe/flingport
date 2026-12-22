// SPDX-License-Identifier: MIT
// Address helpers of the extension's background (no browser needed):
//   node --test extension/tests/urls.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// background.js wires itself to the browser at load: every api.* call is a no-op here
function stub() {
  const f = function () { return stub(); };
  return new Proxy(f, { get: (t, k) => (k === "then" ? undefined : stub()), apply: () => stub() });
}
const code = fs.readFileSync(path.join(__dirname, "..", "src", "background.js"), "utf8");
const ctx = { chrome: stub(), navigator: { userAgent: "Chrome/130" }, URL, URLSearchParams,
              setTimeout, clearTimeout, console };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(code + "\n;globalThis.__t = { cleanUrl, embedPage, castTarget, urlStart, parseClock, ytVideo, startPoint, resumePoint, exactPoint, bridgeUrl, fromThisExtension };", ctx);
const B = ctx.__t;

test("embedded players → the video's own page", () => {
  const cases = {
    "https://www.youtube.com/embed/dQw4w9WgXcQ?si=x": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?start=95": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=95",
    "https://player.vimeo.com/video/76979871?h=8272103f6e": "https://vimeo.com/76979871/8272103f6e",
    "https://player.vimeo.com/video/76979871": "https://vimeo.com/76979871",
    "https://vk.com/video_ext.php?oid=-22277933&id=456242645&hash=abc": "https://vkvideo.ru/video-22277933_456242645",
    "https://rutube.ru/play/embed/19df14b989e4a73cc8e7a90119a91135": "https://rutube.ru/video/19df14b989e4a73cc8e7a90119a91135/",
    "https://player.twitch.tv/?video=v2960555530&parent=example.com": "https://www.twitch.tv/videos/2960555530",
    "https://player.twitch.tv/?channel=twitch&parent=example.com": "https://www.twitch.tv/twitch",
    "https://www.dailymotion.com/embed/video/x8abcde": "https://www.dailymotion.com/video/x8abcde",
    "https://geo.dailymotion.com/player/xabc.html?video=x8abcde": "https://www.dailymotion.com/video/x8abcde",
  };
  for (const [src, want] of Object.entries(cases)) assert.equal(B.embedPage(src), want, src);
});

test("unknown or odd frames stay null", () => {
  for (const src of ["https://example.com/embed/x", "http://www.youtube.com/embed/abc", "not a url",
                     "https://vk.com/video_ext.php?oid=abc&id=1", "https://player.twitch.tv/?channel=a/b",
                     "https://www.youtube.com/embed/a%22b"]) {
    assert.equal(B.embedPage(src), null, src);
  }
});

test("tracking and one-time tokens are dropped, the rest stays as it was", () => {
  assert.equal(B.cleanUrl("https://vimeo.com/76979871?turnstile=abc.def"), "https://vimeo.com/76979871");
  assert.equal(B.cleanUrl("https://youtu.be/x?t=90&utm_source=tg&fbclid=1"), "https://youtu.be/x?t=90");
  const same = "https://www.youtube.com/watch?v=x&list=PL1#t=5";
  assert.equal(B.cleanUrl(same), same);
  assert.equal(B.cleanUrl("nonsense"), "nonsense");
});

test("cast target: the embed only when the page has no player of its own", () => {
  const tab = { url: "https://blog.example/post?utm_medium=x" };
  const yt = { embed: "https://www.youtube.com/embed/dQw4w9WgXcQ", time: 0 };
  assert.deepEqual({ ...B.castTarget(tab, yt) }, { url: "https://www.youtube.com/watch?v=dQw4w9WgXcQ", embedded: true });
  assert.deepEqual({ ...B.castTarget(tab, null) }, { url: "https://blog.example/post", embedded: false });
  assert.deepEqual({ ...B.castTarget(tab, { embed: "https://example.com/x" }) }, { url: "https://blog.example/post", embedded: false });
});

test("timestamps in links", () => {
  assert.equal(B.urlStart("https://www.youtube.com/watch?v=x&t=1m30s"), 90);
  assert.equal(B.urlStart("https://www.twitch.tv/videos/1?t=1h2m3s"), 3723);
  assert.equal(B.urlStart("https://vimeo.com/1#t=90s"), 90);
  assert.equal(B.urlStart("https://example.com/a.mp4#t=2"), null);       // ≤ 3 s: from the start
});

test("where the TV starts", () => {
  const at = (time) => ({ time, duration: 600, ended: false });
  const link = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=90";
  assert.equal(B.startPoint("start", at(200), link), 0);          // not null: null lets the app use ?t=
  assert.equal(B.startPoint("auto", at(200), link), 200);
  assert.equal(B.startPoint("auto", null, link), 90);
  assert.equal(B.startPoint("now", at(4), link), 4);
});

test("from the beginning is 0, even with a resume point or a timestamp in the link", () => {
  const mid = { time: 200, duration: 600, ended: false };
  const link = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=90";
  assert.equal(B.startPoint("start", mid, link), 0);
  assert.equal(B.startPoint("start", null, link), 0);
  assert.equal(B.startPoint("start", { time: 4, duration: 600, ended: false }, link), 0);
  assert.equal(B.startPoint("auto", null, link), 90);
  assert.equal(B.resumePoint({ time: 4, duration: 600, ended: false }), null);   // under 5 s: not a resume
});

test("a video playing inside an article goes as the video", () => {
  const tab = { url: "https://blog.example/post" };
  const t = B.castTarget(tab, { time: 42, duration: 600, embed: "https://www.youtube.com/embed/dQw4w9WgXcQ" });
  assert.equal(t.url, "https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  assert.equal(B.castTarget(tab, { time: 42, embed: "https://ads.example/frame" }).url, tab.url);
});

test("volume: a level that isn't known is never made up", async () => {
  const run = async (status) => {
    const sent = [];
    ctx.fling = async () => ({ ok: true, ...status });
    ctx.quick = async (b) => { sent.push({ ...b }); };
    await ctx.volumeStep(1);
    return sent;
  };
  assert.deepEqual(await run({ features: ["volume_step"], volume: null }), [{ action: "volume_step", delta: 2 }]);
  assert.deepEqual(await run({ volume: null }), []);
  assert.deepEqual(await run({ volume: 20 }), [{ action: "volume", level: 25 }]);
  assert.deepEqual(await run({ volume: null, remote: { ready: true } }), [{ action: "key", key: "vol_up" }]);
});
