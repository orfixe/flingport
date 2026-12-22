// SPDX-License-Identifier: MIT
// Which player on the page is chosen (probeMedia):
//   node --test extension/tests/player.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function video(opts) {
  return {
    tagName: opts.audio ? "AUDIO" : "VIDEO",
    clientWidth: opts.w ?? 640, clientHeight: opts.h ?? 360,
    paused: opts.paused !== false, currentTime: opts.time || 0, duration: opts.duration ?? 600,
    ended: !!opts.ended, muted: !!opts.muted,
    currentSrc: opts.src || "", src: opts.src || "",
    closest: (sel) => (opts.ad && String(sel).includes("ad-showing") ? {} : null),
  };
}

function load(page) {
  const videos = page.videos || [];
  const iframes = page.iframes || [];
  const document = {
    querySelectorAll(sel) {
      if (sel === "video, audio") return videos;
      if (sel === "*") return page.shadowHosts || [];
      if (sel === "iframe") return iframes;
      return [];
    },
    querySelector(sel) {
      if (String(sel).includes("og:video")) return page.og || null;
      if (String(sel).includes("video-ad")) return page.twitchAd ? {} : null;
      return null;
    },
  };
  function stub() {
    const f = function () { return stub(); };
    return new Proxy(f, { get: (t, k) => (k === "then" ? undefined : stub()), apply: () => stub() });
  }
  const ctx = {
    chrome: stub(),
    navigator: { userAgent: "Chrome/130", mediaSession: page.session || null },
    URL, URLSearchParams, setTimeout, clearTimeout, console,
    document, location: { hostname: page.host || "example.com", href: page.href || "https://example.com/watch" },
    window: null,
  };
  ctx.window = ctx;
  ctx.window.top = page.frame ? {} : ctx.window;
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  const code = fs.readFileSync(path.join(__dirname, "..", "src", "background.js"), "utf8");
  vm.runInContext(code + "\n;globalThis.__t = { probeMedia };", ctx);
  return ctx.__t.probeMedia;
}

test("the film that is playing wins over a muted preview", () => {
  const probe = load({ videos: [
    video({ w: 160, h: 90, paused: false, muted: true, time: 2, src: "https://cdn.example/preview.mp4" }),
    video({ w: 800, h: 450, paused: false, muted: false, time: 40, src: "https://cdn.example/film.mp4" }),
  ] });
  const m = probe("");
  assert.equal(m.src, "https://cdn.example/film.mp4");
  assert.equal(m.time, 40);
});

test("a paused film halfway wins over a small muted clip", () => {
  const probe = load({ videos: [
    video({ w: 200, h: 80, paused: false, muted: true, time: 1, src: "https://cdn.example/ad.mp4" }),
    video({ w: 720, h: 400, paused: true, muted: false, time: 120, src: "https://cdn.example/film.mp4" }),
  ] });
  assert.equal(probe("").src, "https://cdn.example/film.mp4");
});

test("the player that was clicked is the one taken", () => {
  const probe = load({ videos: [
    video({ w: 800, h: 450, paused: false, time: 10, src: "https://cdn.example/a.mp4" }),
    video({ w: 320, h: 180, paused: true, time: 50, src: "https://cdn.example/b.mp4" }),
  ] });
  assert.equal(probe("https://cdn.example/b.mp4").src, "https://cdn.example/b.mp4");
});

test("a thumbnail that never played is ignored", () => {
  const probe = load({ videos: [
    video({ w: 30, h: 20, paused: true, time: 0, src: "https://cdn.example/thumb.mp4" }),
  ] });
  assert.equal(probe(""), null);
});

test("an embedded YouTube player is used when the page has none of its own", () => {
  const probe = load({
    videos: [],
    iframes: [{ src: "https://www.youtube.com/embed/dQw4w9WgXcQ", clientWidth: 640, clientHeight: 360 }],
  });
  const m = probe("");
  assert.equal(m.embed, "https://www.youtube.com/embed/dQw4w9WgXcQ");
});

test("YouTube's ad clock is not the video's", () => {
  const probe = load({ videos: [
    video({ w: 800, h: 450, paused: false, time: 12, duration: 15, ad: true, src: "https://cdn.example/ad.mp4" }),
  ] });
  const m = probe("");
  assert.equal(m.time, 0);
  assert.equal(m.duration, 0);
});
