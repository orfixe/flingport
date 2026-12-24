// SPDX-License-Identifier: MIT
// Popup / options: names, XSS-safe text, locales, branding.
//   node --test extension/tests/ui.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const SRC = path.join(__dirname, "..", "src");
const read = (...p) => fs.readFileSync(path.join(SRC, ...p), "utf8");

test("page titles go in as text, never as HTML", () => {
  const js = read("popup.js") + read("options.js") + read("background.js");
  assert.equal(/\.(inner|outer)HTML\s*=/.test(js), false);
  assert.equal(/insertAdjacentHTML/.test(js), false);
  assert.match(read("popup.js"), /\$\("tabTitle"\)\.textContent/);
  assert.match(read("popup.js"), /\$\("nowTitle"\)\.textContent/);
  assert.match(read("popup.js"), /s\.textContent = text/);          // the rows of the lists
});

test("icon buttons have a name a screen reader can read", () => {
  const html = read("popup.html");
  for (const key of ["prevVideo", "back30", "playPause", "fwd30", "nextVideo", "stop", "ytLater"]) {
    assert.match(html, new RegExp(`data-i18n-title="${key}"`));
  }
  assert.match(read("popup.js"), /setAttribute\("aria-label"/);
  assert.match(html, /data-i18n-aria="volumeAria"/);
  assert.match(html, /data-i18n-aria="deviceAria"/);
});

test("empty states say what to do", () => {
  const html = read("popup.html");
  assert.match(html, /data-i18n="offlineTitle"/);
  const js = read("popup.js");
  assert.match(js, /t\("pickTv"\)/);
  assert.match(js, /t\("noTvHint"\)/);
});

test("every text the code asks for is in every language, and none is left over", () => {
  const src = ["popup.html", "options.html", "popup.js", "options.js", "background.js"].map((f) => read(f)).join("\n")
    + fs.readFileSync(path.join(SRC, "..", "build.py"), "utf8");
  const langs = fs.readdirSync(path.join(SRC, "_locales"));
  const all = Object.fromEntries(langs.map((l) => [l, JSON.parse(read("_locales", l, "messages.json"))]));
  const asked = new Set(["why_no_network", "why_other_network", "why_vpn", "why_vpn_or_off", "why_off"]);
  for (const re of [/data-i18n(?:-\w+)?="(\w+)"/g, /\bt\("(\w+)"/g, /getMessage\("(\w+)"/g, /\bm(?:sg)?\("(\w+)"\)/g, /__MSG_(\w+)__/g, /: "(err[A-Z]\w+|pickTv|notWebPage)"/g])
    for (const m of src.matchAll(re)) asked.add(m[1]);
  for (const l of langs) {
    for (const k of asked) assert.ok(all[l][k] && all[l][k].message.trim(), `${l}: ${k}`);
    for (const [k, v] of Object.entries(all[l])) {
      assert.ok(src.includes(k) || asked.has(k), `${l}: ${k} is not used`);
      const subs = (s) => JSON.stringify([...new Set((JSON.stringify(s).match(/\$\d/g) || []))].sort());
      assert.equal(subs(v), subs(all.en[k]), `${l}: ${k}`);
    }
  }
});

// The app's 31 languages under the browsers' names for them. The stores know no plain "pt" or "zh", and a
// browser in Traditional Chinese looks for "zh" when there is no zh_TW: as the app, it gets the one Chinese there is
// (the source package for addons.mozilla.org comes without the app: nothing to compare with there)
const PACKS = path.join(SRC, "..", "..", "desktop", "i18n");
const APP = fs.existsSync(PACKS) ? fs.readdirSync(PACKS).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5)) : [];
const FOLDERS = { pt: ["pt_BR", "pt_PT"], zh: ["zh_CN", "zh"] };
test("the extension speaks every language the app does", { skip: !APP.length }, () => {
  const want = ["en", "ru", ...APP].flatMap((l) => FOLDERS[l] || [l]).sort();
  assert.deepEqual(fs.readdirSync(path.join(SRC, "_locales")).sort(), want);
  for (const l of want) {
    const m = JSON.parse(read("_locales", l, "messages.json"));
    assert.equal(m.locale.message, l.split("_")[0]);              // what the pages put into <html lang>
    assert.ok(m.extName.message.length <= 45 && m.extDesc.message.length <= 132, l);
    assert.equal(/[{}]/.test(JSON.stringify(Object.values(m).map((x) => x.message))), false, l);
    assert.deepEqual(m.embeddedVideo.placeholders, { host: { content: "$1" } }, l);
    assert.ok(m.embeddedVideo.message.includes("$HOST$") && m.tvSilent.message.includes("$NAME$") && m.menuTypeOnTv.message.includes("%s"), l);
  }
  for (const [a, b] of Object.values(FOLDERS)) assert.equal(read("_locales", a, "messages.json"), read("_locales", b, "messages.json"));
});

test("a button is called the same in the app and in the extension", () => {
  for (const l of APP) {
    const app = JSON.parse(fs.readFileSync(path.join(PACKS, `${l}.json`), "utf8")).by_en;
    const m = JSON.parse(read("_locales", (FOLDERS[l] || [l])[0], "messages.json"));
    assert.equal(m.castTab.message, app["Cast this tab"], l);
    assert.ok(m.errNotAllowed.message.includes(app.Allow), `${l}: the button FlingPort shows`);
    assert.ok(m.noTvHint.message.includes(m.rescan.message), l);
    assert.ok(m.optNotifyHint.message.includes(app["Notify when the video changes"]), l);
  }
});

test("one volume control and no second list of the TV's apps", () => {
  const html = read("popup.html"), js = read("popup.js");
  assert.equal((html.match(/type="range"/g) || []).length, 1);
  assert.match(html, /type="range" id="volume" min="0" max="100"/);     // per cent, as "volume" in /v1/status and in the action
  assert.equal(/tv_apps|action: "launch"/.test(js), false);             // they are in FlingPort's panel
});

test("no press waits for an animation to end", () => {
  assert.equal(/transitionend|animationend|requestAnimationFrame/.test(read("popup.js") + read("options.js") + read("background.js")), false);
});

test("Arabic runs from right to left, time does not", () => {
  for (const f of ["popup.js", "options.js"]) assert.match(read(f), /documentElement\.dir = t\("locale"\) === "ar" \? "rtl" : "ltr"/);
  assert.match(read("popup.css"), /\.progress, \.times, \.transport, \.vol input \{ direction: ltr; \}/);
});

test("visible name is FlingPort in every language", () => {
  for (const lang of fs.readdirSync(path.join(SRC, "_locales"))) {
    const msgs = JSON.parse(read("_locales", lang, "messages.json"));
    const blob = JSON.stringify(msgs);
    assert.equal(/Flingport/.test(blob), false, lang);
    assert.match(msgs.extName.message, /FlingPort/);
    assert.match(msgs.extDesc.message, /FlingPort/);
    assert.ok(msgs.volumeAria && msgs.deviceAria);
  }
  const en = Object.keys(JSON.parse(read("_locales", "en", "messages.json"))).sort();
  const ru = Object.keys(JSON.parse(read("_locales", "ru", "messages.json"))).sort();
  assert.deepEqual(en, ru);
});

test("popup and options follow the browser's colour scheme and font size", () => {
  assert.match(read("popup.css"), /prefers-color-scheme:\s*dark/);
  assert.match(read("options.css"), /prefers-color-scheme:\s*dark/);
  assert.match(read("popup.css"), /font-size:\s*100%/);
  assert.match(read("options.css"), /font-size:\s*100%/);
  assert.match(read("popup.css"), /--btn-r:\s*8px/);
  assert.match(read("popup.css"), /--card-r:\s*12px/);
  assert.match(read("popup.html"), /<html lang=/);
  assert.match(read("options.html"), /options\.css/);
});
