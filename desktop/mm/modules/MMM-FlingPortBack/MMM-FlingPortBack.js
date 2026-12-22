/* global Module, FlingPortBack */
Module.register("MMM-FlingPortBack",{defaults:{},requiresVersion:"2.1.0",
getScripts(){return[this.file("back-model.js")]},getStyles(){return[this.file("MMM-FlingPortBack.css")]},
getTranslations(){return{en:"translations/en.json",ru:"translations/ru.json"}},
start(){this.raw=null;this.busy=false;this.build();if(!window.flingport){this.draw();return}const t=s=>{this.raw=s||{};this.draw()};flingport.on("state",t);flingport.state().then(t,()=>{this.raw={};this.draw()})},
getDom(){return this.dom.root},
build(){const m=(t,n,p={},...k)=>{const e=Object.assign(document.createElement(t),p);if(n)e.className="fpb-"+n;e.append(...k);return e};const d=this.dom={};d.btn=m("button","btn",{type:"button",textContent:this.translate("BACK")});d.btn.onclick=()=>this.press();d.note=m("div","note",{role:"status"});d.root=m("div","card",{},d.btn,d.note);this.draw()},
async press(){if(!FlingPortBack.canPress(this.raw,this.busy))return;this.busy=true;this.draw();try{await flingport.key("BACK");this.dom.note.textContent=""}catch(e){this.dom.note.textContent=this.translate("FAILED")}finally{this.busy=false;this.draw()}},
draw(){const d=this.dom;if(!window.flingport){d.btn.hidden=true;d.note.textContent=this.translate("ONLY");return}d.btn.hidden=false;const ok=FlingPortBack.canPress(this.raw,this.busy);d.btn.disabled=!ok;if(!ok&&!this.busy)d.note.textContent=this.translate(FlingPortBack.tvId(this.raw)?"BUSY":"AWAY");else if(!this.busy&&d.note.textContent===this.translate("BUSY"))d.note.textContent=""}});
