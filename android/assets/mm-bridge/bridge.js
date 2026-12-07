/* Flingport for Android: the first script of a widget's page, before the runtime and the module. MIT.
 *
 * 1. Takes away WebRTC. It is the one way to the network that neither WebViewClient, the proxy
 *    (WidgetView) nor the page's policy stops: it would show the phone's own address and reach the
 *    home network. A new frame would bring it back with a fresh window, so no frame can be made
 *    here at all. Nothing a module changes later (String, RegExp, arrays) is used in these checks.
 * 2. Takes away <link>: rel=dns-prefetch asks the phone's DNS for any name, past the policy and the
 *    proxy, and a name can carry data. <x-link> stands in for it and loads style sheets only.
 * 3. Short texts only towards Flingport: one of 200 MB would end the whole app in the web view's own
 *    code, before Flingport sees it. (What still gets through this way: WidgetsPanel.held.)
 * 4. __flingportCall / __flingportEvent over a message port that Flingport gives to this page alone;
 *    a module can't get hold of the port itself. */
(function () {
  "use strict";
  var apply = Reflect.apply, define = Object.defineProperty, own = Object.getOwnPropertyDescriptor, names = Object.getOwnPropertyNames;
  var lower = String.prototype.toLowerCase, find = String.prototype.indexOf, cut = String.prototype.slice;
  var D = Document.prototype, E = Element.prototype, S = ShadowRoot.prototype;
  var byName = D.getElementsByTagNameNS, remove = E.remove;
  var FRAMES = ["iframe", "frameset", "frame", "object", "embed", "fencedframe", "portal", "link"], COUNT = FRAMES.length;

  names(window).forEach(function (k) { if (/^(webkit|moz)?RTC/.test(k)) delete window[k]; });

  function swap(name) {                                      // the harmless name for an element that isn't allowed, else null
    var n = apply(lower, name, []), at = apply(find, n, [":"]);
    if (at >= 0) n = apply(cut, n, [at + 1]);
    for (var i = 0; i < COUNT; i++) if (n === FRAMES[i]) return "x-" + n;
    return null;
  }
  // "<iframe" in a text for the HTML parser becomes "<x-iframe", an element that does nothing
  function html(v) {
    var s = v === null ? "" : "" + v, low = apply(lower, s, []);
    for (var i = 0; i < COUNT; i++) {
      for (var at = 0; (at = apply(find, low, ["<" + FRAMES[i], at])) >= 0; at += 3) {
        if (low.length !== s.length) return "";
        s = apply(cut, s, [0, at]) + "<x-" + apply(cut, s, [at + 1]);
        low = apply(cut, low, [0, at]) + "<x-" + apply(cut, low, [at + 1]);
      }
    }
    return s;
  }
  function purge(doc) {                                      // a document made from XML, not shown yet
    if (!doc) return doc;
    for (var i = 0; i <= COUNT; i++) {
      var l = apply(byName, doc, ["*", i < COUNT ? FRAMES[i] : "template"]);
      while (l[0]) apply(remove, l[0], []);
    }
    return doc;
  }
  function method(on, name, make) {
    var f = on && on[name];
    if (typeof f === "function") define(on, name, { value: make(f), writable: false, configurable: false, enumerable: true });
  }
  function text(at) {                                        // a method whose argument `at` is HTML
    return function (f) { return function () { var a = arguments; if (a.length > at) a[at] = html(a[at]); return apply(f, this, a); }; };
  }
  function setter(on, name) {
    var d = own(on, name);
    if (d && d.set) define(on, name, { get: d.get, set: function (v) { apply(d.set, this, [html(v)]); }, configurable: false, enumerable: true });
  }
  function getter(on, name) {
    var d = own(on, name);
    if (d && d.get) define(on, name, { get: function () { var v = apply(d.get, this, []); return v instanceof Document ? purge(v) : v; }, set: d.set, configurable: false, enumerable: true });
  }

  setter(E, "innerHTML"); setter(E, "outerHTML"); setter(S, "innerHTML");
  method(E, "insertAdjacentHTML", text(1));
  [E, S].forEach(function (p) { method(p, "setHTML", text(0)); method(p, "setHTMLUnsafe", text(0)); });
  method(Document, "parseHTML", text(0)); method(Document, "parseHTMLUnsafe", text(0));
  method(Range.prototype, "createContextualFragment", text(0));
  method(D, "execCommand", text(2));
  method(D, "write", function () { return function () {}; });
  method(D, "writeln", function () { return function () {}; });
  method(D, "createElement", function (f) {
    return function (name, o) { name = "" + name; var x = swap(name); return apply(f, this, x ? [x] : o === undefined ? [name] : [name, o]); };
  });
  method(D, "createElementNS", function (f) {
    return function (ns, name, o) { name = "" + name; var x = swap(name); return apply(f, this, x ? [ns, x] : o === undefined ? [ns, name] : [ns, name, o]); };
  });
  method(DOMParser.prototype, "parseFromString", function (f) {
    return function (s, type) { type = "" + type; return purge(apply(f, this, [type === "text/html" ? html(s) : s, type])); };
  });
  method(CustomElementRegistry.prototype, "define", function (f) {
    return function (name, c, o) {
      var base = o && o.extends;
      if (base === undefined || base === null) return apply(f, this, [name, c]);
      base = "" + base;
      if (swap(base)) throw new TypeError("no frames in a widget");
      return apply(f, this, [name, c, { extends: base }]);
    };
  });
  getter(XMLHttpRequest.prototype, "responseXML"); getter(XMLHttpRequest.prototype, "response");
  delete window.XSLTProcessor;
  // ways from a text to elements that don't exist yet
  var KNOWN = ["innerHTML", "outerHTML", "insertAdjacentHTML", "getHTML", "setHTML", "setHTMLUnsafe", "parseHTML", "parseHTMLUnsafe"];
  [E, S, D, Document, Range.prototype, DocumentFragment.prototype, Node.prototype].forEach(function (o) {
    names(o).forEach(function (k) { if (/html/i.test(k) && KNOWN.indexOf(k) < 0) delete o[k]; });
  });

  // ------------------------------------------------------------ <x-link>

  var create = D.createElement, append = Node.prototype.appendChild, LINK = ["rel", "href", "type", "media"];
  class Link extends HTMLElement {
    static get observedAttributes() { return LINK; }
    connectedCallback() { this.style.display = "none"; this.load(); }
    attributeChangedCallback() { if (this.isConnected) this.load(); }
    load() {
      var self = this, href = this.getAttribute("href");
      if (!/(^|\s)stylesheet(\s|$)/i.test(this.getAttribute("rel") || "") || !href) return;
      var url, s = apply(create, document, ["style"]);
      try { url = new URL(href, document.baseURI).href; } catch (e) { return; }
      if (this.was === url + " " + this.media) return;
      this.was = url + " " + this.media;
      s.textContent = '@import "' + url.replace(/["\\]/g, encodeURIComponent) + '"' + (this.media ? " " + this.media.replace(/[;{}]/g, "") : "") + ";";
      ["load", "error"].forEach(function (k) { s.addEventListener(k, function () { self.dispatchEvent(new Event(k)); }); });
      while (this.firstChild) this.firstChild.remove();
      apply(append, this, [s]);
    }
    get sheet() { return this.firstChild && this.firstChild.sheet; }
  }
  LINK.forEach(function (k) {
    define(Link.prototype, k, { get: function () { return this.getAttribute(k) || ""; }, set: function (v) { this.setAttribute(k, v); } });
  });
  customElements.define("x-link", Link);

  // ------------------------------------------------------------ short texts

  var LONG = 2000, str = String, get = function (on, name) { return own(on, name).get; };
  names(console).forEach(function (k) {
    var f = console[k];
    if (typeof f !== "function") return;
    console[k] = function () {
      var a = [];
      for (var i = 0; i < arguments.length && i < 10; i++) {
        var v = arguments[i];
        if (typeof v !== "number" && typeof v !== "boolean") { try { v = apply(cut, str(v), [0, LONG]); } catch (e) { v = "?"; } }
        define(a, i, { value: v, writable: true, enumerable: true, configurable: true });
      }
      return apply(f, console, a);
    };
  });
  var message = get(ErrorEvent.prototype, "message"), reason = get(PromiseRejectionEvent.prototype, "reason"), quiet = Event.prototype.preventDefault;
  addEventListener("error", function (e) {
    if (e instanceof ErrorEvent && apply(message, e, []).length > LONG) apply(quiet, e, []);
  }, true);
  addEventListener("unhandledrejection", function (e) {
    var long = true;
    try { long = str(apply(reason, e, [])).length > LONG; } catch (x) {}
    if (long) apply(quiet, e, []);
  }, true);
  ["alert", "confirm", "prompt", "print"].forEach(function (k) {
    define(window, k, { value: function () { return k === "confirm" ? false : k === "prompt" ? null : undefined; }, writable: false, configurable: false });
  });

  // ------------------------------------------------------------ the bridge

  var json = JSON.stringify, parse = JSON.parse, port = null, wait = [], calls = new Map(), n = 0, post = MessagePort.prototype.postMessage;
  var data = get(MessageEvent.prototype, "data"), ports = get(MessageEvent.prototype, "ports");
  var onmessage = own(MessagePort.prototype, "onmessage").set, only = Event.prototype.stopImmediatePropagation;
  var now = own(window, "event");
  if (now && now.get) define(window, "event", { get: function () { var e = apply(now.get, window, []); return e instanceof MessageEvent ? undefined : e; }, configurable: false });
  function send(o) {
    var t = json(o);
    if (t.length > 262144) return false;
    if (port) apply(post, port, [t]); else if (wait.length < 200) wait.push(t);
    return true;
  }
  addEventListener("message", function took(e) {
    if (port || !(e instanceof MessageEvent) || apply(data, e, []) !== "flingport-port") return;
    var p = apply(ports, e, [])[0];
    if (!p) return;
    apply(only, e, []);
    removeEventListener("message", took, true);
    port = p;
    apply(onmessage, port, [function (m) {
      var d = parse(apply(data, m, []));
      if ("ping" in d) { send({ pong: d.ping, frames: window.length }); return; }
      if ("ev" in d) { var f = window.__flingportEvent; if (typeof f === "function") f(d.ev, json(d.v)); return; }
      var c = calls.get(d.i);
      calls.delete(d.i);
      if (c) { if ("e" in d) c[1](new Error(d.e)); else c[0](json(d.v === undefined ? null : d.v)); }
    }]);
    wait.forEach(function (t) { apply(post, port, [t]); });
    wait = [];
  }, true);
  define(window, "__flingportCall", { value: function (method, args) {
    return new Promise(function (ok, no) {
      var a = {};
      try { if (args) a = typeof args === "string" ? parse(args) : args; } catch (e) { no(new Error("args")); return; }
      calls.set(++n, [ok, no]);
      if (!send({ i: n, m: "" + method, a: a })) { calls.delete(n); no(new Error("quota")); }
    });
  } });
  fetch("/.flingport/ready").catch(function () {});
})();
