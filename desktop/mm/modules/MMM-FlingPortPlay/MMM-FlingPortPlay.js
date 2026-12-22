/* global Module, FlingPortPlay */
Module.register("MMM-FlingPortPlay",{defaults:{},requiresVersion:"2.1.0",
getScripts(){return[this.file("play-model.js")]},getStyles(){return[this.file("MMM-FlingPortPlay.css")]},
getTranslations(){return{en:"translations/en.json",ru:"translations/ru.json"}},
start(){this.raw=null;this.busy=false;this.build();if(!window.flingport){this.draw();return}const t=s=>{this.raw=s||{};this.draw()};flingport.on("state",t);flingport.state().then(t,()=>{this.raw={};this.draw()})},
getDom(){return this.dom.root},
build(){const m=(t,n,p={},...k)=>{const e=Object.assign(document.createElement(t),p);if(n)e.className="fpp-"+n;e.append(...k);return e};const d=this.dom={};d.btn=m("button","btn",{type:"button"});d.btn.onclick=()=>this.press();d.note=m("div","note",{role:"status"});d.root=m("div","card",{},d.btn,d.note);this.draw()},
async press(){if(!FlingPortPlay.canPress(this.raw,this.busy))return;this.busy=true;this.draw();try{await flingport.key("PLAY_PAUSE");const f=await flingport.state();this.raw=f||{};this.dom.note.textContent=""}catch(e){this.dom.note.textContent=this.translate("FAILED")}finally{this.busy=false;this.draw()}},
draw(){const d=this.dom;if(!window.flingport){d.btn.hidden=true;d.note.textContent=this.translate("ONLY");return}d.btn.hidden=false;const on=FlingPortPlay.playing(this.raw);d.btn.textContent=on?this.translate("PAUSE"):this.translate("PLAY");d.btn.classList.toggle("fpp-on",on);const ok=FlingPortPlay.canPress(this.raw,this.busy);d.btn.disabled=!ok;if(!ok&&!this.busy)d.note.textContent=this.translate(FlingPortPlay.tvId(this.raw)?"BUSY":"AWAY");else if(!this.busy&&d.note.textContent===this.translate("BUSY"))d.note.textContent=""}});
