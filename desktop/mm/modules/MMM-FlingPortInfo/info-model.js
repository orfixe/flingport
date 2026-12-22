(function(root){"use strict";
function tvId(s){if(!s||!s.tv||s.tv.online!==true)return"";const n=typeof s.tv.name==="string"?s.tv.name.trim():"";return n}
function canPress(s,b){return!b&&tvId(s)!==""}
const api={tvId,canPress};if(typeof module==="object"&&module.exports)module.exports=api;else root.FlingPortInfo=api})(globalThis);
