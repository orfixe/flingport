// SPDX-License-Identifier: MIT
// The extension popup on demo data, for docs/screenshots: a stand-in for the browser's API.
"use strict";
(() => {
  const msgs = window.DEMO_MESSAGES || {};
  const ru = /[а-я]/i.test(msgs.offlineTitle?.message || "");
  const home = ru ? "Гостиная" : "Living room", bedroom = ru ? "Спальня" : "Bedroom";
  const apps = [
    ["YouTube", "com.google.android.youtube.tv"], ["Netflix", "com.netflix.ninja"],
    ["Prime Video", "com.amazon.amazonvideo.livingroom"], ["VLC", "org.videolan.vlc"]].map(([name, pkg]) => ({ name, pkg }));
  const status = {
    ok: true, catt: true, browser_api: 1, features: ["queue", "recent"], panel: "idle", volume: 40, cast_volume: true,   // the Cast slider: as with no paired remote
    device: { name: home, ip: "192.0.2.20" },
    devices: [{ name: home, ip: "192.0.2.20" }, { name: bedroom, ip: "100.64.0.21" }],
    remote: { paired: true, ready: true, on: true, app: "YouTube", pkg: "com.google.android.youtube.tv" },
    tv_apps: apps, os: "Windows", queue: { items: [], count: 0, index: 0 },
  };
  const answers = {
    hello: { ok: true, api: 1 }, status, action: status, recent: { recent: [], keep: true }, ytAllowed: { allowed: true, dismissed: true },
    probe: { tab: { title: "Big Buck Bunny", url: "https://vimeo.com/1084537" } },
  };
  // the state shown: demo.html#casting, #resume, #embedded, #offline, #nodevice, #nocatt, #volume
  const state = (location.hash || "#idle").slice(1);
  if (state === "casting") {
    Object.assign(status, { panel: "casting", cast_volume: true, volume: 35, media: {
      state: "PLAYING", title: "Big Buck Bunny", subtitle: "Blender Foundation", elapsed: 312, duration: 596 } });
  } else if (state === "volume") {
    status.cast_volume = true;
  } else if (state === "resume") {
    answers.probe = { tab: { title: "Big Buck Bunny", url: "https://vimeo.com/1084537" },
                      media: { time: 754, duration: 1200 }, resume: 754, now: 754 };
    answers.recent = { keep: true, recent: [
      { url: "https://www.youtube.com/watch?v=aqz-KE-bpKQ", title: "Big Buck Bunny 60fps 4K" },
      { url: "https://www.twitch.tv/videos/2960555530", title: "Patch Notes Ep51" }] };
  } else if (state === "embedded") {
    answers.probe = { tab: { title: "Ten open films worth a weekend", url: "https://blog.example/open-films" },
                      media: { time: 0, duration: 0, embed: "https://www.youtube.com/embed/aqz-KE-bpKQ" },
                      embedded: "https://www.youtube.com/watch?v=aqz-KE-bpKQ" };
  } else if (state === "offline") {
    answers.status = answers.action = { ok: false, offline: true, error: "offline" };
  } else if (state === "nodevice") {
    Object.assign(status, { device: null, devices: [], scanning: false });
  } else if (state === "nocatt") {
    status.catt = false;
  }
  const api = {
    i18n: {
      getMessage: (k, subs) => {
        const m = msgs[k];
        if (!m) return "";
        let s = m.message;
        (subs || []).forEach((v, i) => { s = s.split("$" + (i + 1)).join(v); });
        if (m.placeholders) for (const [n, p] of Object.entries(m.placeholders)) s = s.split("$" + n.toUpperCase() + "$").join(p.content.replace(/\$(\d)/, (_, d) => (subs || [])[d - 1] ?? ""));
        return s;
      },
      getUILanguage: () => (ru ? "ru" : "en"),
    },
    runtime: { sendMessage: async (m) => answers[m.type] ?? null, openOptionsPage() {} },
    commands: { getAll: async () => [{ name: "cast-tab", shortcut: "Alt+Shift+C" }] },
    permissions: { request: async () => true },
    storage: { local: { get: async () => ({ ytOfferDismissed: true }), set: async () => {} } },
  };
  globalThis.chrome = api;
})();
