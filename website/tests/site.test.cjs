const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const {step,directAsset,cases}=require("../dist/app.js");
const base="https://daymark.example/preview/";
test("single-use approval protects the run and can be declined",()=>{
  assert.equal(step("draft","run"),"draft");assert.equal(step("review","run"),"review");
  assert.equal(["stage","approve","approve","run"].reduce(step,"draft"),"result");
  assert.equal(["stage","decline","run"].reduce(step,"draft"),"declined");
  assert.equal(["stage","approve","cancel","run"].reduce(step,"draft"),"cancelled");
});
test("example outputs contain only source text and projects have distinct memories",()=>{
  assert.notEqual(cases[0].memory,cases[1].memory);for(const c of cases)for(const v of c.output)assert(c.notes.includes(v));
});
test("only release EXEs at configured safe locations are accepted",()=>{
  for(const bad of ["","//evil.example/downloads/Daymark.exe","javascript:alert(1)","https://github.com/other/work/releases/download/v1/a.exe","https://github.com/sivasaiboggu/daymark-workbench","../downloads/a.exe","downloads/a.exe?x=x","downloads/a%2eexe","http://daymark.example/downloads/setup.exe","https://evil.com/files/a.exe","https://x@github.com/sivasaiboggu/daymark-workbench/releases/download/v1/a.exe"])assert.equal(directAsset(bad,base),"",bad);
  for(const good of ["downloads/Daymark-0.2.exe","https://github.com/sivasaiboggu/daymark-workbench/releases/download/v0.2/Daymark.Setup.exe"])assert.equal(directAsset(good,base),new URL(good,base).href);
});
const src=fs.readFileSync("dist/app.js","utf8");
const html=fs.readFileSync("dist/index.html","utf8");
class E{constructor(){this.attrs={};this.handlers={};this.classList={toggle(){},remove(){},add(){}};}addEventListener(k,f){this.handlers[k]=f;}click(){this.handlers.click?.();}setAttribute(k,v){this.attrs[k]=v;}removeAttribute(k){delete this.attrs[k];}replaceChildren(...c){this.children=c;}focus(){this.focused=true;}}
function mount(release={}){let els=Object.fromEntries(Array.from(html.matchAll(/\sid="([^"]+)"/g),m=>[m[1],new E()]));const group={"[data-case]":[new E(),new E()],"[data-step]":[new E(),new E(),new E(),new E()],".github":[new E(),new E()],".download":[new E(),new E()],".release-note":[new E(),new E()]};let doc={getElementById:id=>els[id],querySelectorAll:s=>group[s],createElement:()=>new E()};vm.runInNewContext(src,{window:{document:doc,location:{href:base},DAYMARK_RELEASE:release},URL});return {els,group};}
test("review → approve → queue → result, selection resets the workbench",()=>{
  const {els,group}=mount();els.advance.click();assert.equal(els.phase.textContent,"Needs review");els.advance.click();assert.equal(els.phase.textContent,"Queued");els.advance.click();
  assert.equal(els.phase.textContent,"Complete");assert.equal(els.lines.children.length,2);assert.equal(group["[data-step]"][3].attrs["aria-current"],"step");
  group["[data-case]"][1].click();assert.equal(els.phase.textContent,"Draft");assert.equal(els.memory.textContent,cases[1].memory);
});
test("keyboard decline, cancel, reset restore useful focus",()=>{
  const {els}=mount();els.advance.click();els.decline.click();assert.equal(els.phase.textContent,"Declined");assert(els.advance.focused);
  els.advance.click();els.advance.click();els.advance.click();els.decline.click();assert.equal(els.phase.textContent,"Cancelled");els.advance.click();els.advance.click();els.reset.click();assert.equal(els.phase.textContent,"Draft");
});
test("unconfigured/invalid release offers no simulated download; configured file wired to both CTAs",()=>{
  for(const release of [{},{windows:"javascript:alert(1)"}]){let x=mount(release);assert(x.group[".download"].every(v=>!v.href));assert(x.group[".release-note"][0].textContent.includes("not yet available"));}
  let x=mount({windows:"downloads/Daymark.exe",repositoryPublic:true,installerNote:"Windows x64 • unsigned preview."});assert(x.group[".download"].every(v=>v.href.endsWith("downloads/Daymark.exe")));assert.match(x.group[".release-note"][0].textContent,/unsigned preview.*Public GitHub/);
});
test("all internal anchors exist, media and resources are local, and motion can be reduced",()=>{
 let ids=Array.from(html.matchAll(/\sid="([^"]+)"/g),m=>m[1]);assert.equal(new Set(ids).size,ids.length);
 for(const h of html.matchAll(/href="#([^"]+)"/g))assert(ids.includes(h[1]));
 for(const r of html.matchAll(/(?:src|href)="([^"#][^"]*)"/g))if(!r[1].startsWith("https:"))assert(fs.existsSync("dist/"+r[1]));
 assert.match(fs.readFileSync("dist/styles.css","utf8"),/prefers-reduced-motion:reduce/);assert(!html.includes("http://"));
});
