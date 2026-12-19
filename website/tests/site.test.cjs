const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),crypto=require("node:crypto");
const {step,directAsset,cases}=require("../dist/app.js");
const base="https://daymark.example/";
const valid="https://github.com/sivasaiboggu/daymark-workbench/releases/download/v0.2.0/Daymark-Setup-0.2.0.exe";
const js=fs.readFileSync("dist/app.js","utf8"),html=fs.readFileSync("dist/index.html","utf8");
test("every workflow gates execution on explicit approval and cancel prevents a result",()=>{
  assert.equal(step("draft","run"),"draft");assert.equal(step("review","run"),"review");
  assert.equal(["stage","approve","approve","run"].reduce(step,"draft"),"result");
  assert.equal(["stage","decline","run"].reduce(step,"draft"),"declined");
  assert.equal(["stage","approve","cancel","run"].reduce(step,"draft"),"cancelled");
});
test("all three distinct team roles only use original supplied sample text",()=>{
  assert.equal(new Set(cases.map(c=>c.memory)).size,3);
  for(const c of cases)for(const line of c.output)assert(c.input.includes(line.replace(/^\d+\. /,"")));
  assert.equal(cases[0].output.length,2);assert.equal(cases[1].output.length,3);assert.match(cases[2].output[1],/^2\. /);
});
test("only the public release asset shape or local EXE download is permitted",()=>{
  for(const bad of ["","//evil.example/downloads/a.exe","javascript:alert(1)","https://github.com/other/work/releases/download/v1/a.exe","https://github.com/sivasaiboggu/daymark-workbench","../downloads/a.exe","downloads/a.exe?x=x","downloads/a%2eexe","http://daymark.example/downloads/setup.exe","https://evil.com/files/a.exe","https://x@github.com/sivasaiboggu/daymark-workbench/releases/download/v1/a.exe",valid+".zip",valid.replace("/download/","/tag/")]) assert.equal(directAsset(bad,base),"",bad);
  for(const good of ["downloads/Daymark-0.2.exe",valid])assert.equal(directAsset(good,base),new URL(good,base).href);
});
class E{constructor(){this.attrs={};this.handlers={};this.classList={toggle(){}};}addEventListener(k,f){this.handlers[k]=f;}click(){this.handlers.click?.();}setAttribute(k,v){this.attrs[k]=v;}removeAttribute(k){delete this.attrs[k];}replaceChildren(...c){this.children=c;}focus(){this.focused=true;}}
function mount({release={repositoryPublic:true},reduced=false,fault=false,virtualMotion=true}={}){
  const records=[];
  const ids=Object.fromEntries(Array.from(html.matchAll(/\sid="([^"]+)"/g),m=>[m[1],new E()]));
  const groups=Object.fromEntries(Object.entries({"[data-case]":3,"[data-step]":4,".github":3,".download":2,".release-note":2,".hero-intro":1,".window":1,".feature-card":3}).map(([sel,n])=>[sel,Array.from({length:n},()=>new E())]));
  const doc={getElementById:id=>ids[id],querySelectorAll:s=>groups[s],createElement:()=>new E()};
  const win={document:doc,location:{href:base},DAYMARK_RELEASE:release,matchMedia:()=>({matches:reduced})};
  if(virtualMotion)win.Motion={animate: (...a)=>{if(fault)throw Error("Unavailable");records.push(a);}};
  vm.runInNewContext(js,{window:win,URL});
  return {ids,groups,records};
}
test("select any of three teammates and simulate staging, approving and processing its sample",()=>{
  const {ids,groups}=mount();
  for(let index=0;index<3;index++){
    groups["[data-case]"][index].click();assert.equal(ids["case-name"].textContent,cases[index].name);assert.equal(ids.phase.textContent,"Draft");assert.equal(ids.memory.textContent,cases[index].memory);
    ids.advance.click();assert.equal(ids.phase.textContent,"Needs review");ids.advance.click();assert.equal(ids.phase.textContent,"Queued");ids.advance.click();assert.equal(ids.phase.textContent,"Complete");
    assert.deepEqual(Array.from(ids.lines.children,e=>e.textContent),cases[index].output);assert.equal(groups["[data-step]"][3].attrs["aria-current"],"step");
  }
});
test("decline, reset, and cancel do not trap keyboard focus",()=>{
  const {ids}=mount();ids.advance.click();ids.decline.click();assert.equal(ids.phase.textContent,"Declined");assert(ids.advance.focused);
  ids.advance.click();ids.advance.click();ids.reset.click();assert.equal(ids.phase.textContent,"Draft");
  ids.advance.click();ids.advance.click();ids.decline.click();assert.equal(ids.phase.textContent,"Cancelled");
});
test("default download disabled, enabled only at configured valid URL; public repo correctly labeled",()=>{
  assert.match(fs.readFileSync("dist/release.js","utf8"),/windows: ""/);
  for(const windows of ["","javascript:alert(1)"]){let {groups}=mount({release:{windows,repositoryPublic:true}});assert(groups[".download"].every(v=>!v.href));assert(groups[".release-note"].every(v=>/isn’t available yet/.test(v.textContent)&&!v.textContent.includes("private")));}
  const {groups}=mount({release:{windows:valid,repositoryPublic:true,installerNote:"Windows x64 • Unsigned preview."}});assert(groups[".download"].every(v=>v.href===valid&&v.attrs.download===""));assert(groups[".release-note"].every(v=>v.textContent.includes("Unsigned preview")));
});
test("vendor integrity, licensing, local resources, and resilience to no or reduced motion",()=>{
 const vendor=fs.readFileSync("dist/vendor/motion-12.23.26.min.js");
 assert.equal(crypto.createHash("sha256").update(vendor).digest("hex"),"58ad8252f2a96b06d7a08c89bf1c7750c75b72b3502a4b536fe6b4605b90a01e");
 assert.match(fs.readFileSync("dist/vendor/MOTION-LICENSE.md","utf8"),/Permission is hereby granted/);
 assert.equal(typeof require("../dist/vendor/motion-12.23.26.min.js").animate,"function");
 let ids=Array.from(html.matchAll(/\sid="([^"]+)"/g),m=>m[1]);assert.equal(new Set(ids).size,ids.length);
 for(const h of html.matchAll(/(?:href|aria-describedby)="#?([a-z][-\w]+)"/g))assert(ids.includes(h[1]));
 for(const r of html.matchAll(/(?:src|href)="([^"#][^"]*)"/g))if(!r[1].startsWith("https:"))assert(fs.existsSync("dist/"+r[1]));
 for(const flags of [{reduced:true},{virtualMotion:false},{fault:true},{}]) {
  const {ids,records}=mount(flags);ids.advance.click();assert.equal(ids.phase.textContent,"Needs review");
  assert.equal(records.length,Object.keys(flags).length?0:3);
 }
 assert.match(fs.readFileSync("dist/styles.css","utf8"),/prefers-reduced-motion:reduce/);
});
const story=fs.readFileSync("dist/story.js","utf8");
const {motionAllowed}=require("../dist/story.js");
test("Motion is skipped with OS reduced motion, explicit pause, or no library",()=>{
  assert.equal(motionAllowed(false,false,()=>{}),true);
  assert.equal(motionAllowed(true,false,()=>{}),false);
  assert.equal(motionAllowed(false,true,()=>{}),false);
  assert.equal(motionAllowed(false,false,null),false);
});
function mountStory(reduced=false, withLibrary=true) {
  const controls=[],records=[], timers=new Map(), media={matches:reduced,addEventListener(_e,f){this.change=f;}};
  const els={"#motion-toggle":new E(),"#trace-play":new E(),"#motion-tools":new E(),".fiber-route":new E(),".field-guide":new E()};
  const ports=[new E(),new E(),new E(),new E()];
  const body=new E();
  const d={body,querySelector:k=>els[k],querySelectorAll:k=>k===".fiber-ports circle"?ports:[]};
  const win={document:d,matchMedia:()=>media,setTimeout:f=>{const key=Symbol();timers.set(key,f);return key;},clearTimeout:k=>timers.delete(k)};
  if (withLibrary)win.Motion={animate:(...a)=>{records.push(a);const control={finished:new Promise(()=>{}),cancel(){this.cancelled=true;}};controls.push(control);return control;}};
  vm.runInNewContext(story,{window:win});
  return {els, win, body, media, controls, records, timers};
}
test("replay animates the route; pausing cancels the path and scheduled port effects",()=>{
  const t=mountStory();
  assert.match(t.els["#motion-toggle"].textContent,/Pause/);
  assert.equal(t.records[1][0],t.els[".fiber-route"]);
  assert.equal(t.timers.size,4);
  t.els["#motion-toggle"].click();assert.equal(t.body.attrs["data-motion"],"off");
  assert(t.controls.every(c=>c.cancelled));assert.equal(t.timers.size,0);assert(t.els["#trace-play"].disabled);
  t.els["#trace-play"].click();assert.equal(t.timers.size,0);
  t.els["#motion-toggle"].click();assert.equal(t.body.attrs["data-motion"],"on");assert.equal(t.timers.size,4);
  const n=t.records.length;t.els["#trace-play"].click();assert.equal(t.records.length,n+1);assert.equal(t.timers.size,4);
});
test("system preference starts static, toggles safely and has no hidden fallback motion",()=>{
  const t=mountStory(true); assert.equal(t.body.attrs["data-motion"],"off");assert.equal(t.records.length,0);assert.equal(t.timers.size,0);
  assert(t.els["#motion-toggle"].disabled);assert(t.els["#trace-play"].disabled);
  t.media.matches=false;t.media.change();assert.equal(t.body.attrs["data-motion"],"on");
  t.els["#trace-play"].click();assert.equal(t.timers.size,4);
  t.media.matches=true;t.media.change();assert.equal(t.timers.size,0);assert(t.controls.every(c=>c.cancelled));
  const noLib=mountStory(false,false);assert(noLib.els["#motion-tools"].hidden);assert.equal(noLib.records.length,0);
});
test("the workflow art is local and effects import no fonts, analytics, or new network assets",()=>{
  const art=fs.readFileSync("dist/thread-plate.svg","utf8");
  assert.match(html,/src="thread-plate\.svg"/);assert.match(art,/viewBox="0 0 576 434"/);
  for(const resource of html.matchAll(/(?:src|href)="(https?:[^"]+)"/g))assert.match(resource[1],/^https:\/\/(github\.com\/sivasaiboggu\/daymark-workbench|ollama\.com\/download)$/);
  assert(!story.includes("fetch("));assert(!js.includes("fetch("));assert(!art.includes("<image"));assert(!art.includes("<script"));
});

test("field guide is four independently inspectable local scenes, with honest sample and release descriptions",()=>{
  for (const name of ['schedule','review','worker','result']){
    assert.match(html,new RegExp('name="guide-stop" value="'+name+'"'));
    assert.match(html,new RegExp('class="guide-scene '+name+'-scene"'));
  }
  assert(html.includes('this page does not run a job.'));
  assert(html.includes('class="button primary try-workbench" href="#demo"'));
  assert(html.includes('no hosted VM'));
  assert.equal(fs.readFileSync("dist/field-notes-sorted.txt","utf8"),"Compass card\nField map\nTide chart\n");
});

test("the scheduled walkthrough is separate from the sample sandbox and approval remains explicit",()=>{
  assert.match(html,/A routine puts a note in Review while Daymark runs/);
  assert.match(html,/id="ledger-play"/);
  assert.match(html,/id="ledger-reset"/);
  assert.equal((html.match(/name="guide-stop"/g)||[]).length,4);
  const ledger=fs.readFileSync("dist/ledger.js","utf8");
  assert(!ledger.includes("fetch("));
  assert.match(ledger,/index === 1/);
});

test("the complete layout ships atomically with the HTML", () => {
 const html=fs.readFileSync("dist/index.html","utf8");
 const match=html.match(/<style id="daymark-layout">\n([\s\S]*?)\n<\/style>/);
 assert.ok(match, "the page must be styled without fetching an external stylesheet");
 assert.doesNotMatch(html,/<link[^>]+rel="stylesheet"/);
 const css=["dist/styles.css","dist/ledger.css"].map(path=>fs.readFileSync(path,"utf8").trimEnd()).join("\n");
 assert.equal(match[1],css,"refresh the inline styles after editing their source files");
});
