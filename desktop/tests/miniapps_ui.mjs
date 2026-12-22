// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// The bundled mini apps, pressed like a person would: their real code in a page made of plain
// objects. The pages have no prompt windows (WebView2, Qt and WKWebView all refuse them), so
// every setting must be reachable with the keys on the card.   node desktop/tests/miniapps_ui.mjs
import fs from "node:fs"; import vm from "node:vm"; import { fileURLToPath } from "node:url";
const dir = fileURLToPath(new URL("../mm/modules", import.meta.url));
class El{constructor(t){this.tag=t;this.kids=[];this.attrs={};this.ls={};this.hidden=false;this.disabled=false;this.dataset={};this.textContent="";this.classList={toggle(){}}}
 setAttribute(k,v){this.attrs[k]=v} append(...k){this.kids.push(...k)} addEventListener(e,f){this.ls[e]=f} click(){if(!this.disabled&&!this.hidden)return this.ls.click()}}
function run(name,files,cfg,fp){
 let mod; const store={};
 const ctx={document:{createElement:t=>new El(t)},Module:{register:(n,d)=>{mod=d}},setInterval:()=>1,clearInterval(){},Date,Math,Number,String,Object,JSON,Promise,console};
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
  const line=d.editor.kids[2]; line.kids[5].click(); line.kids[4].click(); ok(mod.levels.loud===56&&d.vals.loud.textContent==="56","volume: +5 +1 makes Loud 56");
  ok(store.levels&&store.levels.loud===56,"volume: levels saved"); ok(d.btns.loud.textContent==="Громко · 56","volume: key shows the new level");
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
