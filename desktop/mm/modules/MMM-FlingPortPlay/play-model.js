(function(root){"use strict";
function tvId(s){if(!s||!s.tv||s.tv.online!==true)return"";const n=typeof s.tv.name==="string"?s.tv.name.trim():"";return n}
function canPress(s,b){return!b&&tvId(s)!==""}
function playing(s){return !!(s&&s.playing===true)}
const api={tvId,canPress,playing};if(typeof module==="object"&&module.exports)module.exports=api;else root.FlingPortPlay=api})(globalThis);
