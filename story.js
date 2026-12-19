(function (root) {
  "use strict";
  function motionAllowed(reduced,paused,library) { return !reduced && !paused && typeof library === "function"; }
  if(typeof module!=="undefined" && module.exports) module.exports={motionAllowed};
  const d=root.document;if(!d)return;
  const media=root.matchMedia("(prefers-reduced-motion: reduce)");
  const later=new Set(), handles=new Map();
  const api=root.Motion;
  let paused=false;
  const canAnimate=()=>motionAllowed(media.matches,paused,api?.animate);
  const q=(s)=>d.querySelector(s);
  const all=(s)=>Array.from(d.querySelectorAll(s));
  const toggle=q("#motion-toggle"),replay=q("#trace-play"),tools=q("#motion-tools");
  function cancel(el) {
    const old=handles.get(el);if(!old)return;
    handles.delete(el);
    try {old.cancel();} catch(_) { /* The element is already static. */ }
  }
  function clearEffects(){
    for(const id of later)root.clearTimeout(id);later.clear();
    for(const el of handles.keys())cancel(el);
  }
  function effect(el,frames,options) {
    if(!el || !canAnimate())return;
    cancel(el);
    try {
      const control=api.animate(el,frames,options);handles.set(el,control);
      Promise.resolve(control.finished).then(()=>{if(handles.get(el)===control)handles.delete(el);},()=>{});
    } catch(_) { /* A visual effect never blocks the example. */ }
  }
  function after(fn,ms) {
    const id=root.setTimeout(()=>{later.delete(id);if(canAnimate())fn();},ms);
    later.add(id);
  }
  const trace=q(".fiber-route"), ports=all(".fiber-ports circle");
  function playRoute() {
    if(!canAnimate() || trace.closest?.("details:not([open])"))return;
    for(const id of later)root.clearTimeout(id);later.clear();
    for(const port of ports)cancel(port);
    effect(trace,{strokeDashoffset:[1,0]},{duration:1.8,ease:"easeInOut"});
    [160,640,1130,1570].forEach((at,i)=>after(()=>{
      effect(ports[i],{scale:[1,2.1,1],opacity:[.7,1,1]},{duration:.42,ease:"easeInOut"});
    },at));
  }
  function setTools() {
    tools.hidden=typeof api?.animate!=="function";
    toggle.disabled=media.matches;
    replay.disabled=media.matches || paused;
    toggle.textContent=media.matches?"Reduced motion":paused?"Resume motion":"Pause motion";
    toggle.setAttribute("aria-pressed",String(paused||media.matches));
    d.body.setAttribute("data-motion",canAnimate()?"on":"off");
    if(!canAnimate())clearEffects();
  }
  root.DaymarkStory=Object.freeze({animate:effect,isActive:canAnimate});
  setTools();
  replay.addEventListener("click",playRoute);
  q(".route-appendix")?.addEventListener("toggle",e=>{if(e.currentTarget.open)playRoute();});
  toggle.addEventListener("click",()=>{
    paused=!paused;setTools();if(!paused)playRoute();
  });
  media.addEventListener?.("change",setTools);
  if(canAnimate()){
    all(".hero-intro > :is(.badge,h1,p:not(.release-note),.ctas,.see-demo)").forEach((el,i)=>{
      effect(el,{opacity:[.60,1],y:[10,0]},{duration:.42,delay:i*.048,ease:[.16,1,.3,1]});
    });
    effect(q(".field-guide"),{opacity:[.74,1],y:[14,0],scale:[.991,1]},{duration:.55,ease:[.16,1,.3,1]});
    playRoute();
  }
  if(root.IntersectionObserver) {
    const observer=new root.IntersectionObserver(entries=>{
      entries.forEach(ev=>{
        if(!ev.isIntersecting)return;
        effect(ev.target,{opacity:[.72,1],y:[14,0]},{duration:.44,ease:[.16,1,.3,1]});
        observer.unobserve(ev.target);
      });
    },{threshold:.22,rootMargin:"0px 0px -24px 0px"});
    all(".product,.feature-card,.model-items article,.setup-content,.faq").forEach(el=>observer.observe(el));
  }
})(typeof window==="undefined"?globalThis:window);
