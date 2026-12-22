(function(root){"use strict";
function tvId(s){if(!s||!s.tv||s.tv.online!==true)return"";const n=typeof s.tv.name==="string"?s.tv.name.trim():"";return n}
function canPress(s,b){return!b&&tvId(s)!==""}
function level(s){const v=s&&s.volume;return(typeof v==="number"&&Number.isFinite(v))?Math.round(v):null}
const api={tvId,canPress,level};if(typeof module==="object"&&module.exports)module.exports=api;else root.FlingPortVolStep=api})(globalThis);
