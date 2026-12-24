// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// The bundled mini apps, pressed like a person would: their real code in a page made of plain
// objects. The pages have no prompt windows (WebView2, Qt and WKWebView all refuse them), so
// every setting must be reachable with the keys on the card.   node desktop/tests/miniapps_ui.mjs
import fs from "node:fs"; import vm from "node:vm"; import { fileURLToPath } from "node:url";
const dir = fileURLToPath(new URL("../mm/modules", import.meta.url));
class El{constructor(t){this.tag=t;this.kids=[];this.attrs={};this.ls={};this.hidden=false;this.disabled=false;this.dataset={};this.textContent="";this.classList={toggle(){}};this.style={setProperty(k,v){this[k]=v}}}
 setAttribute(k,v){this.attrs[k]=v} removeAttribute(k){delete this.attrs[k]} append(...k){this.kids.push(...k)} replaceChildren(...k){this.kids=k} appendChild(k){this.kids.push(k);return k} addEventListener(e,f){this.ls[e]=f} click(){if(!this.disabled&&!this.hidden)return this.ls.click()}}
function run(name,files,cfg,fp){
 let mod; const store={};
 const ctx={document:{createElement:t=>new El(t),createElementNS:(n,t)=>new El(t)},Module:{register:(n,d)=>{mod=d}},setInterval:()=>1,clearInterval(){},Date,Math,Number,String,Object,JSON,Promise,console};
 ctx.window=ctx; ctx.globalThis=ctx; if(fp) ctx.flingport=fp(store);
 ctx.prompt=()=>{throw new Error("prompt called")};
 ctx.alert=()=>{throw new Error("alert called")};
 ctx.confirm=()=>{throw new Error("confirm called")};
 vm.createContext(ctx);
 for(const f of files) vm.runInContext(fs.readFileSync(`${dir}/MMM-FlingPort${name}/${f}`,"utf8"),ctx);
 const tr=JSON.parse(fs.readFileSync(`${dir}/MMM-FlingPort${name}/translations/ru.json`,"utf8"));
 mod.config={...mod.defaults,...cfg}; mod.file=x=>x;
 mod.translate=(k,v={})=>{if(!(k in tr))throw new Error("no text "+k);return tr[k].replace(/\{(\w+)\}/g,(_,n)=>v[n])};
 mod.start(); return {mod,store};
}
const ok=(c,w)=>{if(!c){console.log("FAIL",w);process.exitCode=1}else console.log("ok",w)};
const wait=()=>new Promise(r=>setTimeout(r,10));
function tvfp(st,sent){let onst; return {on(ev,f){if(ev==="state")onst=f},state:async()=>st,key:async k=>{sent.push(k)},push(){if(onst)onst(st)}}}
{ const {mod}=run("Break",["break-model.js","MMM-FlingPortBreak.js"],{minutes:10},s=>({store:{get:async()=>null,set:async(k,v)=>{s[k]=v}}}));
  const d=mod.dom; ok(d.step.hidden,"break: stepper hidden at first"); d.custom.click(); ok(!d.step.hidden,"break: Custom opens the stepper");
  d.stepBtns[3].click(); d.stepBtns[2].click(); d.stepBtns[2].click(); ok(d.face.textContent==="17:00"&&d.stepVal.textContent==="17 мин","break: +5 +1 +1 gives 17:00 ("+d.face.textContent+")");
  ok(!d.step.hidden,"break: stepper stays open while stepping"); d.start.click(); ok(d.step.hidden&&mod.timer.phase==="running","break: starts, stepper hides");
  d.reset.click(); d.presetBtns[5].click(); ok(d.face.textContent==="5:00"&&d.step.hidden,"break: preset closes the stepper");
  d.custom.click(); for(let i=0;i<3;i++)d.stepBtns[0].click(); ok(d.face.textContent==="1:00"&&d.stepBtns[0].disabled,"break: floor of 1 min"); }
{ let sent=[]; const st={tv:{name:null,online:true},volume:20,playing:false};
  const {mod,store}=run("Volume",["volume-model.js","MMM-FlingPortVolume.js"],{},s=>({store:{get:async()=>null,set:async(k,v)=>{s[k]=v}},on(){},state:async()=>st,volume:async l=>{sent.push(l)}}));
  await wait(); const d=mod.dom;
  ok(!d.btns.quiet.disabled,"volume: a TV without a name can be used"); ok(d.editor.hidden,"volume: editor hidden at first");
  d.edit.click(); ok(!d.editor.hidden&&d.edit.textContent==="Готово","volume: Levels opens the editor");
  const r=d.ranges.loud; ok(r.value==="50","volume: the slider stands at the level"); r.value="56"; r.ls.input(); ok(mod.levels.loud===56&&d.vals.loud.textContent==="56"&&!store.levels,"volume: the slider makes Loud 56"); r.ls.change();
  ok(store.levels&&store.levels.loud===56,"volume: levels saved"); ok(d.shown.loud.textContent==="56","volume: key shows the new level");
  d.edit.click(); await d.btns.loud.click(); await wait(); ok(sent.length===1&&sent[0]===56,"volume: one press sends 56 once ("+sent+")"); }
{ const st={tv:{name:"A",online:true},playing:false,volume:null};
  const {mod}=run("Now",["now-model.js","MMM-FlingPortNow.js"],{},s=>({on(){},state:async()=>st})); await wait();
  ok(mod.dom.play.textContent!=="Пауза"&&!/пауз/i.test(mod.dom.play.textContent),"now: nothing on is not 'paused' ("+mod.dom.play.textContent+")"); }
async function keyCard(name, files, btn, want){
  let sent=[]; const st={tv:{name:null,online:true},playing:false,volume:12};
  let api; const {mod}=run(name, files, {}, s=>{api=tvfp(st,sent); return api});
  await wait(); const d=mod.dom, b=typeof btn==="function"?btn(d):d[btn];
  ok(!b.disabled, name+": a TV without a name can be used");
  await b.click(); await wait();
  ok(sent.length===1&&sent[0]===want, name+": one press sends "+want+" once ("+sent+")");
  st.tv={name:"A",online:false}; api.push();
  ok(b.disabled, name+": away disables the key");
  ok(/недоступен|выключен/i.test(d.note.textContent), name+": away says so ("+d.note.textContent+")");
  const n=sent.length; await b.click(); await wait();
  ok(sent.length===n, name+": away sends nothing");
  st.tv={name:"A",online:true}; api.push();
  ok(!b.disabled&&d.note.textContent==="", name+": the TV is back: the key works, the away text is gone ("+d.note.textContent+")");
  await b.click(); await wait();
  ok(sent.length===n+1&&sent[n]===want, name+": and a press sends "+want+" again");
}
await keyCard("Back",["back-model.js","MMM-FlingPortBack.js"],"btn","BACK");
await keyCard("Home",["home-model.js","MMM-FlingPortHome.js"],"btn","HOME");
await keyCard("Info",["info-model.js","MMM-FlingPortInfo.js"],"btn","INFO");
await keyCard("Source",["source-model.js","MMM-FlingPortSource.js"],"btn","INPUT");
await keyCard("Mute",["mute-model.js","MMM-FlingPortMute.js"],"btn","MUTE");
await keyCard("Play",["play-model.js","MMM-FlingPortPlay.js"],"btn","PLAY_PAUSE");
await keyCard("Channels",["channels-model.js","MMM-FlingPortChannels.js"],d=>d.up,"CHANNEL_UP");
await keyCard("VolStep",["volstep-model.js","MMM-FlingPortVolStep.js"],d=>d.up,"VOLUME_UP");
{ let sent=[]; const st={tv:{name:"A",online:true},playing:false,volume:12};
  let api; const {mod}=run("Channels",["channels-model.js","MMM-FlingPortChannels.js"],{},s=>{api=tvfp(st,sent);return api});
  await wait(); await mod.dom.down.click(); await wait();
  ok(sent.length===1&&sent[0]==="CHANNEL_DOWN","channels: down sends CHANNEL_DOWN ("+sent+")"); }
{ let sent=[]; const st={tv:{name:"A",online:true},playing:false,volume:12};
  const {mod}=run("VolStep",["volstep-model.js","MMM-FlingPortVolStep.js"],{},s=>tvfp(st,sent));
  await wait(); await mod.dom.down.click(); await wait();
  ok(sent.length===1&&sent[0]==="VOLUME_DOWN","volstep: down sends VOLUME_DOWN ("+sent+")");
  ok(mod.dom.cur.textContent==="Сейчас 12","volstep: shows the real level ("+mod.dom.cur.textContent+")"); }
// What a card says and shows when there is no TV to talk to, and what it leaves out
{ let sent=[]; const st={tv:{name:null,online:false},playing:false,volume:30};
  const {mod}=run("VolStep",["volstep-model.js","MMM-FlingPortVolStep.js"],{},s=>tvfp(st,sent)); await wait();
  ok(mod.dom.cur.hidden,"volstep: no TV: no level is shown as the current one");
  ok(/Выберите ТВ/.test(mod.dom.note.textContent),"volstep: no TV chosen: says what to do ("+mod.dom.note.textContent+")"); }
{ const st={tv:{name:"A",online:false},playing:true,volume:25};
  const {mod}=run("Volume",["volume-model.js","MMM-FlingPortVolume.js"],{},s=>({store:{get:async()=>null,set:async()=>{}},on(){},state:async()=>st,volume:async()=>{}}));
  await wait(); const d=mod.dom;
  ok(d.current.hidden&&d.btns.normal.disabled,"volume: a TV that is away shows no level as the current one");
  ok(/не отвечает/.test(d.note.textContent),"volume: away says so ("+d.note.textContent+")"); }
{ const st={tv:{name:"A",online:true},app:"YouTube",title:null,playing:false,volume:null};
  const {mod}=run("Now",["now-model.js","MMM-FlingPortNow.js"],{},s=>({on(){},state:async()=>st})); await wait(); const d=mod.dom;
  ok(d.title.textContent==="YouTube"&&d.row.hidden,"now: no title: the open app is the big line, no 'unknown' lines ("+d.title.textContent+")");
  st.app=null; mod.raw=st; mod.draw();
  ok(d.title.textContent==="Сейчас ничего не играет.","now: nothing on says so ("+d.title.textContent+")");
  st.tv={name:null,online:false}; mod.draw();
  ok(d.title.hidden&&/Выберите ТВ/.test(d.note.textContent),"now: no TV chosen: says what to do ("+d.note.textContent+")"); }
{ const {mod}=run("Break",["break-model.js","MMM-FlingPortBreak.js"],{minutes:10},s=>({store:{get:async()=>null,set:async()=>{}}}));
  const d=mod.dom; ok(d.reset.hidden&&d.finish.hidden&&!d.start.hidden,"break: before the start only Start is offered");
  d.start.click(); ok(!d.reset.hidden&&!d.finish.hidden&&!d.pause.hidden&&d.start.hidden,"break: running: Pause, Reset, Finish");
  d.finish.click(); ok(d.start.textContent==="Ещё раз"&&d.finish.hidden&&d.note.textContent==="Перерыв окончен.","break: over: says so, offers Again ("+d.start.textContent+")"); }
// «Таймер сна»: the timer is FlingPort's (flingport.sleep); the card shows it and asks for changes
function sleepfp(st,box){return s=>({on(ev,f){box["on"+ev]=f},state:async()=>st,store:{get:async()=>null,set:async(k,v)=>{s[k]=v}},
  sleep:{get:async()=>box.now,set:async m=>{if(box.fail)throw Object.assign(new Error("failed"),{code:"failed"});box.calls.push(m);box.now={until:m?Date.now()+m*60000:null,fired:false};return box.now}}})}
{ const st={tv:{name:"A",online:true},playing:true}, box={now:{until:null,fired:false},calls:[]};
  const {mod,store}=run("Sleep",["sleep-model.js","MMM-FlingPortSleep.js"],{},sleepfp(st,box)); await wait(); const d=mod.dom;
  ok(d.run.hidden&&!d.idle.hidden&&!d.presetBtns[30].disabled&&d.note.textContent==="","sleep: at rest it offers the lengths");
  await d.presetBtns[30].click(); await wait();
  ok(box.calls.join()==="30"&&!d.run.hidden&&d.idle.hidden&&/^(30:00|29:5\d)$/.test(d.face.textContent),"sleep: one press starts 30 minutes ("+d.face.textContent+")");
  box.now={until:Date.now()+90*60000,fired:false}; box.onsleep(box.now);
  ok(/^1:(30:00|29:5\d)$/.test(d.face.textContent)&&box.calls.length===1,"sleep: a timer set in the menu shows on the card ("+d.face.textContent+")");
  st.tv={name:"A",online:false}; box.onstate(st); ok(!d.run.hidden&&!d.cancel.disabled&&d.note.textContent==="","sleep: a running timer stays and can be cancelled with the TV away");
  await d.cancel.click(); await wait(); ok(box.calls.join()==="30,0"&&d.run.hidden&&!d.idle.hidden,"sleep: Cancel cancels");
  ok(d.presetBtns[15].disabled&&d.custom.disabled&&/не отвечает/.test(d.note.textContent),"sleep: TV away: no timer can be set, and the card says why ("+d.note.textContent+")");
  await d.presetBtns[15].click(); await wait(); ok(box.calls.length===2,"sleep: away sends nothing");
  st.tv={name:"A",online:true}; box.onstate(st);
  d.custom.click(); ok(!d.step.hidden&&d.stepVal.textContent==="45 мин","sleep: Custom opens its keys at 45");
  d.stepBtns[3].click(); d.stepBtns[1].click(); ok(d.stepVal.textContent==="49 мин"&&store.minutes===49&&box.calls.length===2,"sleep: +5 −1 gives 49, kept, nothing started yet");
  await d.go.click(); await wait(); ok(box.calls[2]===49&&!d.run.hidden,"sleep: Start starts 49 minutes");
  st.tv={name:"A",online:false}; st.playing=false; box.onstate(st); box.now={until:null,fired:true}; box.onsleep(box.now);
  ok(d.run.hidden&&d.note.textContent==="ТВ выключен по таймеру.","sleep: after the timer the card says the TV was turned off ("+d.note.textContent+")");
  st.tv={name:"A",online:true}; st.playing=true; box.onstate(st); ok(d.note.textContent===""&&!d.presetBtns[15].disabled,"sleep: the TV plays again: the line is gone");
  box.now={until:null,fired:false}; box.onsleep(box.now); box.fail=true; await d.presetBtns[15].click(); await wait();
  ok(d.note.textContent==="Таймер не запустился. Нажмите ещё раз."&&d.run.hidden&&!d.presetBtns[15].disabled,"sleep: a start that failed says so and can be pressed again ("+d.note.textContent+")");
  box.fail=false; await d.presetBtns[15].click(); await wait(); ok(!d.run.hidden&&d.note.textContent==="","sleep: and the next press works"); }
{ const st={tv:{name:"A",online:true},playing:true};
  const {mod}=run("Sleep",["sleep-model.js","MMM-FlingPortSleep.js"],{},s=>({on(){},state:async()=>st})); await wait(); const d=mod.dom;
  ok(d.run.hidden&&d.idle.hidden&&d.note.textContent==="В этой версии FlingPort таймера сна нет.","sleep: a FlingPort without the timer: one line, no dead keys ("+d.note.textContent+")"); }
{ const st={tv:{name:"A",online:true},playing:true}; let why="unknown method";
  const {mod}=run("Sleep",["sleep-model.js","MMM-FlingPortSleep.js"],{},s=>({on(){},state:async()=>st,sleep:{get:async()=>{throw Object.assign(new Error(why),{code:why})},set:async()=>{}}})); await wait(); const d=mod.dom;
  ok(d.idle.hidden&&d.note.textContent==="В этой версии FlingPort таймера сна нет.","sleep: sleep.get refused as unknown: the same one line");
  why="denied"; mod.resume(); await wait();
  ok(d.idle.hidden&&/в его настройках/.test(d.note.textContent),"sleep: the permission is off: says where to turn it on ("+d.note.textContent+")"); }
{ // MMM-WiFiPassword's QR library with FlingPort's mend: the bytes that go into the code are the text's UTF-8
  const legacy=fs.readFileSync(fileURLToPath(new URL("../mm/runtime/legacy.js",import.meta.url)),"utf8"), from=legacy.indexOf("function mendQrCode");
  const ctx={navigator:{userAgent:""},document:{documentElement:{tagName:"svg"}},TextEncoder}; vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(`${dir}/MMM-WiFiPassword/qrcode.min.js`,"utf8").replace("a.prototype={getLength","globalThis.Bytes=a;a.prototype={getLength"),ctx);
  const bytes=t=>Buffer.from([].concat(new ctx.Bytes(t).parsedData).map(b=>b&255)).toString("utf8");
  ok(bytes("Дом 1")!=="Дом 1","qr: the library alone still spoils Cyrillic (if not, the mend may go)");
  let got; ctx.QRCode.prototype.makeCode=function(t){got=t};
  vm.runInContext(legacy.slice(from,legacy.indexOf(";",legacy.indexOf("globalThis.flingportMendQrCode"))),ctx); vm.runInContext("flingportMendQrCode()",ctx);
  const put=t=>{ctx.t=t;vm.runInContext("QRCode.prototype.makeCode.call({},t)",ctx);return bytes(got)};
  for(const t of ["WIFI:T:WPA;S:Дом у моря;P:пароль 12;H:false;","WIFI:T:WPA;S:Café 🏠 家;P:a\\;b;H:false;"]) ok(put(t)===t+";","qr: "+t);
  ok(put("WIFI:S:a;P:b\\;")==="WIFI:S:a;P:b\\;"&&put("WIFI:S:a;;")==="WIFI:S:a;;"&&put("https://example.com/;")==="https://example.com/;","qr: nothing else is added");
  ok(String(got).length===Buffer.byteLength("https://example.com/;"),"qr: the size is chosen by bytes"); }
{ // The languages of the pages: the runtime's own functions, with the files read from the disk
  const root=fileURLToPath(new URL("../mm/",import.meta.url)), src=fs.readFileSync(root+"runtime/main.js","utf8").replace(/\r/g,"");
  const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
  const html={}; const ctx={console,document:{documentElement:html,querySelector:()=>({}),getElementById:()=>({addEventListener(){}})},Translator:{translations:{},translationsFallback:{}},
    fetch:async p=>fs.existsSync(root+p)?{ok:true,json:async()=>JSON.parse(fs.readFileSync(root+p,"utf8"))}:{ok:false}};
  vm.createContext(ctx);
  vm.runInContext(cut("const LANGUAGES","function fail")+cut("function translateOwn","/** MMM-WiFi")+";globalThis.L={LANGUAGES,known,say,speak,translateOwn}",ctx);
  const {LANGUAGES,known,say,speak,translateOwn}=ctx.L;
  ok(LANGUAGES.length===31&&LANGUAGES.every(l=>l==="en"||fs.existsSync(`${root}runtime/words/${l}.json`)),"languages: 31, each with its words");
  ok(known("de-AT")==="de"&&known("PT_br")==="pt"&&known("xx")==="en"&&known(null)==="en","languages: a region is dropped, an unknown one is English");
  await speak("ar"); ok(html.lang==="ar"&&html.dir==="rtl","languages: Arabic runs right to left");
  await speak("de"); ok(html.dir==="ltr"&&say("Pause")!==""&&say("no such line")==="no such line","languages: a line without a translation stays English");
  const en=JSON.parse(fs.readFileSync(`${dir}/MMM-FlingPortBreak/translations/en.json`,"utf8")), T=ctx.Translator;
  for(const name of ["MMM-FlingPortBreak","MMM-FlingportBreak","MMM-Someone"]) T.translationsFallback[name]={...en,OWN_LINE:"A line of its author"};
  for(const name of ["MMM-FlingPortBreak","MMM-FlingportBreak","MMM-Someone"]) translateOwn(name);
  const start=Object.keys(en).find(k=>en[k]==="Break is over.");
  ok(T.translations["MMM-FlingPortBreak"][start]==="Die Pause ist vorbei."&&T.translations["MMM-FlingportBreak"][start]==="Die Pause ist vorbei.","languages: own cards speak German, under the old name too");
  ok(!("OWN_LINE" in T.translations["MMM-FlingPortBreak"])&&!T.translations["MMM-Someone"],"languages: unknown lines and other people's modules are left alone");
  T.translations["MMM-FlingPortBreak"]={[start]:"own"}; translateOwn("MMM-FlingPortBreak");
  ok(T.translations["MMM-FlingPortBreak"][start]==="own","languages: a module's own translation wins"); }
{ // "Fling Agent": one key by the state, one call at a time; dimming is another card
  let tell, fail=false, hold=null; const sent=[];
  const at=(state,more={})=>({state,code:9,problems:[],dim:null,busy:"",online:true,...more});
  const {mod}=run("Agent",["agent-model.js","MMM-FlingPortAgent.js"],{},()=>({on(e,f){tell=f},agent:{get:async()=>at("missing"),
    run:async a=>{sent.push(a);if(hold)await hold;if(fail)throw new Error("failed");return a==="clean"?{ram:300*2**20,disk:12*2**20}:true}}}));
  await wait(); const d=mod.dom, key=(s,m)=>{tell(at(s,m));return d.key.hidden?"":d.key.textContent};
  ok(["checking","asking","noadb","missing","old","silent","ok"].map(s=>key(s)).join("|")==="|Подключить ADB|Подключить ADB|Установить|Обновить Fling Agent|Запустить|","agent: the key of each state");
  ok(key("ok",{online:false})==="Подключить ADB","agent: a TV asleep offers the way back");
  let free; hold=new Promise(r=>free=r); key("missing"); d.key.click(); d.key.click(); ok(sent.length===1&&d.key.disabled,"agent: two presses are one install"); free(); await wait(); hold=null;
  tell(at("missing",{busy:"install"})); ok(d.key.disabled&&d.note.textContent.includes("Подтвердите"),"agent: says to look at the TV"); d.key.click(); ok(sent.length===1,"agent: busy takes no press");
  fail=true; key("missing"); await d.key.click(); await wait(); ok(d.note.textContent.startsWith("Не получилось"),"agent: a refusal is said"); fail=false;
  key("missing"); ok(!d.why.hidden&&!d.rest.hidden&&d.rest.textContent.includes("110 КБ"),"agent: two lines say what it is for"); key("ok",{dim:40}); ok(d.why.hidden&&d.rest.hidden&&!d.levels,"agent: and are gone once it is there");
  hold=new Promise(r=>free=r); key("ok",{tvId:"a"}); d.clean.click(); tell(at("ok",{tvId:"b"})); ok(!d.clean.disabled&&d.note.textContent==="","agent: another TV: its keys don't wait for the old one"); free(); await wait(); hold=null;
  ok(d.note.textContent==="","agent: what the old TV freed isn't said about the new one"); sent.length=0;
  const facts={ramFree:612e6,ramTotal:2e9,temp:91,rssi:-61}; key("ok",{facts,problems:[{code:"hot",detail:"91 °C"},{code:"disk_low",detail:"300 MB"}]});
  ok(d.tiles.kids.length===3&&!d.tiles.hidden&&d.problems.kids.length===1,"agent: the numbers, and only the warning no number shows");
  hold=new Promise(r=>free=r); d.clean.click(); d.clean.click(); ok(sent.filter(x=>x==="clean").length===1&&d.clean.disabled&&d.clean.textContent==="Очищаю…","agent: one clean-up at a time"); free(); await wait(); hold=null;
  ok(d.note.textContent.startsWith("Освобождено: 312"),"agent: says how much was freed"); tell(at("ok",{facts})); ok(d.note.textContent.startsWith("Освобождено"),"agent: news of the TV leaves that there");
  key("ok"); ok(d.tiles.hidden,"agent: no numbers, no tiles"); key("missing"); ok(d.clean.hidden&&!d.again.hidden,"agent: nothing to clear without the agent");
  ok(["noadb","missing","old","silent"].every(s=>{key(s,{facts});return !d.key.hidden&&d.clean.hidden}),"agent: one big key at a time");
  key("noadb"); const adb=d.why.textContent; ok(!d.why.hidden&&adb.includes("ADB"),"agent: says what the ADB key is for"); key("missing"); ok(!d.why.hidden&&d.why.textContent!==adb,"agent: and what the helper is"); key("ok"); ok(d.why.hidden,"agent: no lecture once it runs");
  key("noadb",{again:true}); ok(!d.why.hidden&&d.why.textContent!==adb&&d.why.textContent.includes("Подключить ADB")&&d.key.textContent==="Подключить ADB","agent: ADB that was set up and is away for now is not called new"); }
{ // "Dimming": the level the TV told, one missing step at a time, a late answer of another TV is dropped
  let tell, ag, why="", hold=null; const sent=[];
  const at=(state,more={})=>({state,dim:null,dims:state==="ok",busy:"",online:true,tvId:"a",...more});
  const {mod}=run("Dim",["dim-model.js","MMM-FlingPortDim.js"],{},()=>({on(e,f){tell=f},agent:ag={get:async()=>at("ok",{dim:0}),
    run:async a=>{sent.push(a);return true},dim:async l=>{sent.push(l);if(hold)await hold;if(why)throw Object.assign(new Error(why),{code:why})}}}));
  await wait(); const d=mod.dom, on=()=>d.levels.findIndex(b=>b.attrs["aria-pressed"]==="true");
  ok(!d.row.hidden&&on()===0&&d.key.hidden&&!d.why.hidden,"dim: the levels, Off in force, what it is");
  ok(d.now.textContent==="Сейчас не затемнено","dim: said in words that it is off");
  await d.levels[2].click(); await wait(); ok(sent.join()==="40"&&on()===0,"dim: a press is not the TV's answer: the mark waits for it");
  tell(at("ok",{dim:40})); ok(on()===2&&d.now.textContent==="Сейчас затемнено на 40%","dim: the level the TV told is marked and said ("+d.now.textContent+")");
  why="noway"; await d.levels[3].click(); await wait(); ok(/Нет связи с ТВ по ADB/.test(d.note.textContent)&&!d.key.hidden&&d.key.textContent==="Подключить ADB"&&!d.row.hidden,"dim: no way to the TV: what to do, the way to connect, the levels stay");
  why=""; await d.key.click(); await wait(); ok(sent.at(-1)==="connect"&&d.key.hidden,"dim: the key opens the connection");
  tell(at("noadb",{dims:true})); ok(!d.row.hidden&&d.key.hidden&&d.now.hidden,"dim: the connection is gone: the levels wait for a press, no level is claimed"); tell(at("ok",{dim:40}));
  why="overlay"; await d.levels[3].click(); await wait(); ok(/не разрешает/.test(d.note.textContent)&&on()===2,"dim: the TV's refusal is said as it is ("+d.note.textContent+")");
  why="failed"; await d.levels[3].click(); await wait(); ok(/Не получилось/.test(d.note.textContent),"dim: no answer is said");
  why=""; let free; hold=new Promise(r=>free=r); d.levels[4].click(); d.levels[4].click(); ok(sent.filter(x=>x===80).length===1&&d.levels[4].disabled,"dim: one call at a time");
  why="failed"; tell(at("ok",{dim:0,tvId:"b"})); ok(!d.levels[4].disabled&&on()===0,"dim: another TV: its own level, its keys work"); free(); await wait(); ok(d.note.textContent==="","dim: the old TV's failure isn't said about the new one"); hold=null; why="";
  ok(d.hours.hidden,"dim: a helper that keeps no hours: nothing is shown of them");
  const h={on:false,level:40,from:1260,to:420,skew:0}; tell(at("ok",{dim:0,tvId:"b",hours:h}));
  ok(d.hours.hidden,"dim: nor by a FlingPort without the call");
  ag.hours=async c=>{asked.push(c);if(hold)await hold;if(why)throw Object.assign(new Error(why),{code:why})}; const asked=[], is=()=>d.toggle.attrs["aria-checked"];
  tell(at("ok",{dim:0,tvId:"b",hours:h})); ok(!d.hours.hidden&&d.more.hidden&&d.skew.hidden&&/^По часам: .*21:00.7:00.*, 40%$/.test(d.line.textContent)&&is()==="false","dim: by the hour, in one line ("+d.line.textContent+")");
  hold=new Promise(r=>free=r); d.toggle.click(); d.toggle.click(); ok(asked.length===1&&asked[0].on===true&&is()==="false"&&d.toggle.disabled,"dim: the switch waits for the TV"); free(); await wait(); hold=null;
  tell(at("ok",{dim:40,tvId:"b",hours:{...h,on:true}})); ok(is()==="true"&&on()===2,"dim: on when the TV says so, its level in the steps");
  asked.length=0; d.line.click(); d.steps[3].click(); d.steps[2].click(); d.steps[5].click(); d.dark[2].click(); ok(!d.more.hidden&&d.times.from.textContent==="22:15"&&d.times.to.textContent==="6:45"&&!asked.length,"dim: the times are set in place, nothing is sent yet");
  why="bad_hours"; d.save.click(); await wait(); ok(/не принял/.test(d.note.textContent)&&!d.more.hidden,"dim: hours the TV doesn't take: said, and open to be put right");
  why=""; d.save.click(); await wait(); ok(JSON.stringify(asked.at(-1))==='{"from":1335,"to":405,"level":60}'&&d.more.hidden,"dim: one change with all of it");
  why="overlay"; d.toggle.click(); await wait(); ok(/не разрешает/.test(d.note.textContent)&&is()==="true","dim: a refusal leaves the switch as the TV has it"); why="";
  tell(at("ok",{dim:0,tvId:"b",hours:{...h,on:true,skew:-180}})); ok(!d.skew.hidden&&/180/.test(d.skew.textContent),"dim: the TV's clock is off: said");
  d.line.click(); tell(at("ok",{dim:0,tvId:"c",hours:h})); ok(d.more.hidden&&d.note.textContent==="","dim: another TV: its own hours, closed");
  tell(at("ok")); ok(on()===-1&&/не сообщил/.test(d.note.textContent),"dim: an unknown level is not Off");
  const step=(s,m)=>{tell(at(s,m));return d.row.hidden?d.key.textContent:"levels"};
  ok(["noadb","missing","old","silent"].map(s=>step(s)).join("|")==="Подключить ADB|Установить|Обновить Fling Agent|Запустить"&&!d.why.hidden,"dim: the one step that is missing, and why"); }
{ // "TV tools": the restart is asked about on the card, and a refused action is said
  let sent=[], tell, fail=false; const all={actions:["screenshot","input","settings","optimize","reboot"],online:true};
  El.prototype.focus=()=>{};
  const {mod}=run("Tools",["tools-model.js","MMM-FlingPortTools.js"],{},()=>({on(e,f){tell=f},tools:{get:async()=>all,run:async a=>{sent.push(a);if(fail)throw new Error("failed")}}}));
  await wait(); const d=mod.dom;
  ok(d.sure.hidden&&!d.grid.hidden&&d.more.hidden,"tools: the keys, no question");
  d.keys.reboot.click(); ok(!sent.length&&!d.sure.hidden&&d.grid.hidden,"tools: Reboot asks first");
  d.no.click(); ok(!sent.length&&d.sure.hidden,"tools: Cancel sends nothing");
  d.keys.reboot.click(); await d.yes.click(); await wait(); ok(sent.join()==="reboot"&&d.note.textContent==="ТВ перезагружается…","tools: yes restarts it once");
  d.keys.reboot.click(); tell({...all,online:false}); ok(d.sure.hidden&&d.keys.screenshot.disabled,"tools: TV gone, no question left");
  tell({actions:["settings","connect"],online:false}); ok(d.keys.reboot.hidden&&!d.more.hidden&&!d.connect.disabled,"tools: the way to ADB is there with the TV off");
  tell(all); fail=true; await d.keys.screenshot.click(); await wait(); ok(/не дошла/.test(d.note.textContent),"tools: a failure is said"); fail=false;
  tell({...all,tvId:"a",name:"Кухня"}); d.keys.reboot.click(); ok(/Кухня/.test(d.which.textContent),"tools: the question names the TV ("+d.which.textContent+")");
  tell({...all,tvId:"b",name:"Зал"}); ok(d.sure.hidden&&!d.grid.hidden,"tools: another TV: the question about the first is gone"); }
{ // quick keys and another TV: the steps left, the old level and the failure stay with the first one
  let sent=[], tell, go, saved; const at=(id,volume=30)=>({tv:{name:"TV",id,online:true},playing:false,volume,can:{keys:["HOME","PLAY_PAUSE"],volume:true,launch:true}});
  const keys=[{name:"Two",steps:[{key:"HOME"},{key:"PLAY_PAUSE"}]},{name:"QUIET",steps:[{quiet:10}]}];
  const fp=s=>({on(e,f){if(e==="state")tell=f},state:async()=>at("a"),key:async k=>{sent.push(k);if(k==="HOME")await new Promise(r=>go=r)},volume:async v=>{sent.push(v)},store:{get:async()=>saved,set:async(k,v)=>{saved=v}}});
  let {mod}=run("Keys",["MMM-FlingPortKeys.js"],{keys},fp); mod.getDom(); await wait(); let r=mod.rows;
  r[0].b.click(); await wait(); tell(at("b")); go(); await wait(); ok(sent.join()==="HOME"&&/другой ТВ/.test(mod.say.textContent),"keys: the second step doesn't go to a TV of the same name chosen meanwhile ("+sent+")");
  sent.length=0; tell(at("a",42)); await r[1].b.click(); await wait(); ok(sent.join()==="10"&&r[1].label.textContent==="Как было","keys: Quiet"); await r[1].b.click(); await wait(); ok(sent.join()==="10,42","keys: and back to 42");
  sent.length=0; await r[1].b.click(); await wait(); tell(at("b",20)); ok(r[1].label.textContent==="Тише","keys: another TV has no level to go back to"); await r[1].b.click(); await wait(); ok(sent.join()==="10,10","keys: it is made quiet, not 42");
  sent.length=0; tell(at("c",null)); await r[1].b.click(); await wait(); ok(sent.join()==="10"&&r[1].label.textContent==="Тише","keys: a level the TV never told is not made up");
  saved={level:42,tv:"z"}; ({mod}=run("Keys",["MMM-FlingPortKeys.js"],{keys},fp)); mod.getDom(); await wait(); ok(mod.before===null,"keys: a level kept for another TV isn't used after a restart"); }
{ // quick keys: the level "quiet" took the TV from outlives a restart, for that TV only, until somebody else sets the volume
  let sent=[], tell, saved, st; const at=(key,volume,id="x"+Math.random())=>({tv:{name:"TV",id,key,online:true},playing:false,volume,sound:{level:volume,max:100,of:null},can:{keys:[],volume:true,launch:true}});
  const keys=[{name:"QUIET",steps:[{quiet:10}]}], fp=()=>({on(e,f){if(e==="state")tell=f},state:async()=>st,volume:async v=>{sent.push(v)},store:{get:async()=>saved&&JSON.parse(JSON.stringify(saved)),set:async(k,v)=>{saved=v}}});
  const start=async s=>{st=s; sent=[]; const {mod}=run("Keys",["MMM-FlingPortKeys.js"],{keys},fp); mod.getDom(); await wait(); return mod.rows[0]};
  let k=await start(at("a",42)); await k.b.click(); await wait(); tell(at("a",10,st.tv.id)); ok(sent.join()==="10","keys: quiet");
  k=await start(at("b",30)); ok(k.label.textContent==="Тише"&&!sent.length,"keys: restarted with another TV: nothing is sent, nothing to go back to"); await k.b.click(); await wait(); tell(at("b",10,st.tv.id));
  k=await start(at("a",10)); ok(k.label.textContent==="Как было"&&!sent.length,"keys: restarted: the level is remembered, and not brought back by itself"); await k.b.click(); await wait(); ok(sent.join()==="42","keys: the same key brings 42 back after a restart ("+sent+")");
  k=await start(at("b",10)); await k.b.click(); await wait(); ok(sent.join()==="30","keys: and the other TV its own 30 ("+sent+")");
  k=await start(at("a",42)); await k.b.click(); await wait(); tell(at("a",10,st.tv.id)); tell(at("a",25,st.tv.id)); ok(k.label.textContent==="Тише"&&!saved,"keys: the volume was set by other means: the old level is dropped"); await k.b.click(); await wait(); ok(sent.join()==="10,10","keys: and it is made quiet again");
  k=await start(at("a",42)); saved=null; await k.b.click(); await wait(); tell(at("a",10,st.tv.id)); k=await start(at("a",35)); ok(k.label.textContent==="Тише"&&!saved,"keys: set by other means while FlingPort was closed: dropped too");
  k=await start(at("a",6)); await k.b.click(); await wait(); ok(!sent.length&&!saved,"keys: quieter already: it isn't made louder"); }
{ // the volume as its output counts it, and whose it is; nothing is claimed that isn't told
  const st={tv:{name:"Box",online:true},playing:false,volume:27,sound:{level:4,max:15,muted:true,of:"Зал"},can:{keys:["MUTE","VOL_UP","VOL_DOWN"],volume:true,launch:false}}; let tell;
  const fp=s=>({store:{get:async()=>null,set:async()=>{}},on(e,f){if(e==="state")tell=f},state:async()=>st,key:async()=>{},volume:async()=>{}});
  let {mod}=run("Volume",["volume-model.js","MMM-FlingPortVolume.js"],{},fp); await wait(); let d=mod.dom;
  ok(d.current.textContent==="Сейчас 4 · Зал"&&d.shown.normal.textContent==="25%"&&!d.btns.normal.disabled,"volume: 4 of 15 is 4, and the TV behind the box is named ("+d.current.textContent+")");
  const steps={...st,volume:null,sound:undefined,can:{...st.can,volume:false}}; tell(steps); ok(d.btns.normal.disabled&&d.bar.hidden&&d.current.textContent==="ТВ не сообщает громкость."&&d.note.textContent==="","volume: only steps: no number, no level to press");
  ({mod}=run("VolStep",["volstep-model.js","MMM-FlingPortVolStep.js"],{},fp)); await wait(); d=mod.dom; ok(d.cur.textContent==="Сейчас 4 · Зал","volstep: the same number"); tell(steps); ok(d.bar.hidden&&!/\d/.test(d.cur.textContent)&&!d.up.disabled,"volstep: only steps: − and + without a number");
  ({mod}=run("Mute",["mute-model.js","MMM-FlingPortMute.js"],{},fp)); await wait(); d=mod.dom; ok(d.btn.attrs["aria-pressed"]==="true","mute: off as the TV tells"); tell({...st,sound:{...st.sound,muted:null}}); ok(!("aria-pressed" in d.btn.attrs),"mute: not told: nothing is claimed");
  ({mod}=run("Now",["now-model.js","MMM-FlingPortNow.js"],{},fp)); await wait(); d=mod.dom; ok(!d.vol&&!d.num&&!/27|Зал/.test(d.title.textContent+d.row.textContent),"now: the volume is the panel's own row, not here"); }
{ // favourites: one link is one tile
  const items=[{name:"YT",url:"https://www.youtube.com/"},{name:"Two",url:"https://youtube.com"},{name:"A",url:"https://a.example/x?p=1"},{name:"B",url:"https://a.example/x?p=2"}];
  let mod; { const f=fs.readFileSync(`${dir}/MMM-FlingPortFavorites/MMM-FlingPortFavorites.js`,"utf8"); const ctx={URL,Set,String,Array,console,document:{createElement:t=>Object.assign(new El(t),{classList:{add(){},remove(){},toggle(){}}})},Module:{register:(n,d)=>{mod=d}}}; ctx.window=ctx; ctx.flingport={on(){},state:async()=>({})}; vm.createContext(ctx); vm.runInContext(f,ctx); }
  mod.config={items}; mod.translate=k=>k; mod.start(); mod.getDom(); ok(mod.tiles.map(t=>t.title).join()==="YT,A,B","favourites: one link is one tile, links with other parameters stay ("+mod.tiles.map(t=>t.title)+")"); }
{ // volume: the level shown is the TV's; sleep: "sent" until the TV is away
  let st={tv:{name:"A",online:true},volume:20,playing:false};
  const {mod}=run("Volume",["volume-model.js","MMM-FlingPortVolume.js"],{},s=>({store:{get:async()=>null,set:async()=>{}},on(){},state:async()=>st,volume:async()=>{}}));
  await wait(); await mod.dom.btns.loud.click(); await wait(); ok(mod.raw.volume===20,"volume: the pressed level isn't shown before the TV tells it");
  st={tv:{name:"A",online:true},playing:false}; const box={now:{until:null,fired:true},calls:[]}, s=run("Sleep",["sleep-model.js","MMM-FlingPortSleep.js"],{},sleepfp(st,box)).mod; await wait();
  ok(/отправлена/.test(s.dom.note.textContent),"sleep: a TV that still answers isn't called off ("+s.dom.note.textContent+")"); st.tv={name:"A",online:false}; box.onstate(st); ok(/ТВ выключен/.test(s.dom.note.textContent),"sleep: it is once it is away"); }
{ // quick keys: only those the TV takes; a step that can't is passed over
  let sent=[], tell; const st={tv:{name:"A",online:true},playing:false,volume:null,can:{keys:["PLAY_PAUSE"],volume:false,launch:false}};
  const keys=[{name:"YouTube",steps:[{launch:"https://www.youtube.com/"}]},{name:"PAUSE",steps:[{key:"PLAY_PAUSE"}]},{name:"Both",steps:[{quiet:10},{key:"play_pause"}]}];
  const {mod}=run("Keys",["MMM-FlingPortKeys.js"],{keys},()=>({on(e,f){if(e==="state")tell=f},state:async()=>st,key:async k=>{sent.push(k)},launch:async u=>{sent.push(u)},volume:async v=>{sent.push(v)},store:{get:async()=>null,set:async()=>{}}}));
  mod.getDom&&mod.getDom(); await wait(); const r=mod.rows;
  ok(r[0].b.hidden&&!r[1].b.hidden&&!r[2].b.hidden,"keys: what can't work isn't shown");
  await r[2].b.click(); await wait(); ok(sent.join()==="play_pause","keys: the step that can't is passed over ("+sent+")");
  tell({...st,can:undefined}); ok(!r[0].b.hidden,"keys: a FlingPort that doesn't say shows them all");
  tell({...st,twice:[1]}); ok(r[1].b.hidden&&!r[2].b.hidden,"keys: one the panel beside has isn't shown");
  tell(st); ok(!r[1].b.hidden,"keys: it is back when the panel lost it"); }
