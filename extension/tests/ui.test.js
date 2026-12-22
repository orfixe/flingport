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
  assert.match(read("popup.js"), /title\.textContent = item\.title/);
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

test("visible name is FlingPort in both languages", () => {
  for (const lang of ["en", "ru"]) {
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
