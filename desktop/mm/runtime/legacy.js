/*
 * Globals that older modules use: Class (js/class.js) and performWebRequest (modules/default/utils.js) of
 * MagicMirror² 2.33.0, commit b0c5924, MIT License, Copyright © Michael Teeuw and the MagicMirror² contributors:
 * see licenses/MagicMirror.txt. Class is "Simple JavaScript Inheritance" by John Resig, MIT.
 * Changed for FlingPort: in a function scope; a wish for MagicMirror's CORS proxy is ignored, as there is no server.
 */
(() => {
const cloneObject = (obj) => globalThis.cloneObject(obj);
(function () {
	let initializing = false;
	const fnTest = (/xyz/).test(function () {
		xyz;
	})
		? /\b_super\b/
		: /.*/;

	// The base Class implementation (does nothing)
	globalThis.Class = function () {};

	// Create a new Class that inherits from this class
	Class.extend = function (prop) {
		let _super = this.prototype;

		/*
		 * Instantiate a base class (but only create the instance,
		 * don't run the init constructor)
		 */
		initializing = true;
		const prototype = new this();
		initializing = false;

		// Make a copy of all prototype properties, to prevent reference issues.
		for (const p in prototype) {
			prototype[p] = cloneObject(prototype[p]);
		}

		// Copy the properties over onto the new prototype
		for (const name in prop) {
			// Check if we're overwriting an existing function
			prototype[name]
				= typeof prop[name] === "function" && typeof _super[name] === "function" && fnTest.test(prop[name])
					? (function (name, fn) {
						return function () {
							const tmp = this._super;

							/*
							 * Add a new ._super() method that is the same method
							 * but on the super-class
							 */
							this._super = _super[name];

							/*
							 * The method only need to be bound temporarily, so we
							 * remove it when we're done executing
							 */
							const ret = fn.apply(this, arguments);
							this._super = tmp;

							return ret;
						};
					}(name, prop[name]))
					: prop[name];
		}

		/**
		 * The dummy class constructor
		 */
		function Class () {
			// All construction is actually done in the init method
			if (!initializing && this.init) {
				this.init.apply(this, arguments);
			}
		}

		// Populate our constructed prototype object
		Class.prototype = prototype;

		// Enforce the constructor to be what we expect
		Class.prototype.constructor = Class;

		// And make this class extendable
		Class.extend = arguments.callee;

		return Class;
	};
}).call(globalThis);

async function performWebRequest (url, type = "json", useCorsProxy = false, requestHeaders = undefined, expectedResponseHeaders = undefined) {
	const request = {};
	request.headers = getHeadersToSend(requestHeaders);
	const response = await fetch(url, request);
	const data = await response.text();

	if (type === "xml") {
		return new DOMParser().parseFromString(data, "text/html");
	} else {
		if (!data || !data.length > 0) return undefined;

		const dataResponse = JSON.parse(data);
		if (!dataResponse.headers) {
			dataResponse.headers = getHeadersFromResponse(expectedResponseHeaders, response);
		}
		return dataResponse;
	}
}

const getHeadersToSend = (requestHeaders) => {
	const headersToSend = {};
	if (requestHeaders) {
		for (const header of requestHeaders) {
			headersToSend[header.name] = header.value;
		}
	}

	return headersToSend;
};

const getHeadersFromResponse = (expectedResponseHeaders, response) => {
	const responseHeaders = [];

	if (expectedResponseHeaders) {
		for (const header of expectedResponseHeaders) {
			const headerValue = response.headers.get(header);
			responseHeaders.push({ name: header, value: headerValue });
		}
	}

	return responseHeaders;
};

globalThis.performWebRequest = performWebRequest;

/*
 * qrcodejs (davidshimjs), which MMM-WiFiPassword and other modules bring along, draws a wrong code for any
 * text outside ASCII: it puts a byte order mark first, which no phone expects before "WIFI:", adds a stray
 * byte to every Latin letter after the first Cyrillic one, and breaks emoji in two. Modules stay as their
 * authors wrote them, so the text is handed over as its UTF-8 bytes: an object with the two things the
 * library asks of a string. Its last step keeps the low 8 bits, and a number under 128, a negative one
 * too, goes through as it is. A Wi-Fi text also gets the second ";" that closes it.
 */
function mendQrCode () {
	const proto = typeof globalThis.QRCode === "function" && globalThis.QRCode.prototype;
	if (!proto || typeof proto.makeCode !== "function" || proto.makeCode.mended) return;
	const make = proto.makeCode;
	proto.makeCode = function (value) {
		let text = String(value);
		if (/^WIFI:.*[^;\\];$/s.test(text)) text += ";";
		if (/^[\0-\x7f]*$/.test(text)) return make.call(this, text);
		const bytes = new TextEncoder().encode(text), ascii = "x".repeat(bytes.length);
		const result = make.call(this, { length: bytes.length, charCodeAt: (i) => (bytes[i] < 128 ? bytes[i] : bytes[i] - 256), toString: () => ascii });
		if (this._el) this._el.title = text;               // the library's tooltip: the text, not the stand-in
		return result;
	};
	proto.makeCode.mended = true;
}
globalThis.flingportMendQrCode = mendQrCode;
})();
