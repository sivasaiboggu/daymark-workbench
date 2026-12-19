(function(root) {
  "use strict";
  const cases = [
    {name:"Project desk", theme:"fern", job:"Follow-ups", prompt:"Pull out the next steps from these meeting notes.", memory:"Keep actions in the order they were raised.", draft:"I can stage a follow-up list.",
      input:["We reviewed the prototype.","TODO: Share the revised sketch.","Action: Book a test session."], result:"Found two follow-ups.", resultLabel:"Extracted actions", output: ["TODO: Share the revised sketch.","Action: Book a test session."]},
    {name:"Reading room", theme:"mica", job:"Brief", prompt:"Give me a short brief from these archive notes.", memory:"Keep the source wording in a brief.", draft:"I can stage a source-order brief.",
      input:["The archive opened in April.","Its first collection holds thirty maps.","The catalogue is available in the reading room."], result:"Brief ready.", resultLabel:"Brief from source sentences", output:["The archive opened in April.","Its first collection holds thirty maps.","The catalogue is available in the reading room."]},
    {name:"Study desk", theme:"nova", job:"Reading digest", prompt:"Make a reading digest of the two study passages.", memory:"Separate passages and keep their original order.", draft:"I can stage a numbered digest.",
      input:["A node represents an entity in a graph.","An edge represents a relationship between two nodes."], result:"Digest ready.", resultLabel:"Numbered digest", output:["1. A node represents an entity in a graph.","2. An edge represents a relationship between two nodes."]}
  ];
  function step(current, action) {
    if (action === "reset") return "draft";
    return ({draft:{stage:"review"},review:{approve:"queue",decline:"declined"},queue:{run:"result",cancel:"cancelled"}}[current] || {})[action] || current;
  }
  function directAsset(value, base) {
    if (typeof value !== "string" || !value || /[\\?#%]|(^|\/)\.\.(\/|$)/.test(value)) return "";
    try {
      const u=new URL(value,base),site=new URL(base);
      if (u.protocol!=="https:" || u.username || u.password || u.port || !/^[-_a-zA-Z0-9./]+$/.test(u.pathname)) return "";
      const release=u.hostname==="github.com" && /^\/sivasaiboggu\/daymark-workbench\/releases\/download\/[\w.-]+\/[\w.-]+\.exe$/i.test(u.pathname);
      const same=u.origin===site.origin && /\/downloads\/[\w.-]+\.exe$/i.test(u.pathname);
      return release||same?u.href:"";
    } catch (_) { return ""; }
  }
  if (typeof module!=="undefined" && module.exports) module.exports={cases,step,directAsset};
  const d=root.document;if(!d)return;
  const q=id=>d.getElementById(id),all=sel=>Array.from(d.querySelectorAll(sel));
  const release=root.DAYMARK_RELEASE||{}, file=directAsset(release.windows,root.location.href);
  const visibility=release.repositoryPublic===true?"":" GitHub repository is private.";
  all(".release-note").forEach(n=>n.textContent=(file?(release.installerNote||"Windows .exe. Open it after downloading."):"The public Windows installer isn’t available yet.")+visibility);
  if(visibility)all(".github").forEach(n=>n.setAttribute("aria-label","View Daymark on GitHub."+visibility));
  if(file)all(".download").forEach(n=>{n.hidden=false;n.href=file;n.setAttribute("download","");n.removeAttribute("aria-disabled");n.removeAttribute("role");});

  const reduced=()=>root.matchMedia && root.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function runMotion(el, frames, options) {
    if(root.DaymarkStory){root.DaymarkStory.animate(el,frames,options);return;}
    if (!el || reduced() || typeof root.Motion?.animate!=="function")return;
    try {root.Motion.animate(el,frames,options);}catch(_){/* Visual effects never gate the controls. */}
  }
  let active=0,current="draft",next="stage",other="";
  function render(animate=true) {
    const c=cases[active];
    const map={
      draft:["Draft",c.draft,"This job uses only the text you’ve provided here.","Supplied notes",c.input,"Stage job","stage","",0],
      review:["Needs review","Ready for your review.","Nothing is running yet. Check the exact text, then approve once or decline.","Text submitted for review",c.input,"Approve once","approve","decline",1],
      queue:["Queued","Queued for the worker.","Daymark dispatches approved jobs locally. Run this sample to see the result, or cancel it now.","Approved input",c.input,"Run sample","run","cancel",2],
      result:["Complete",c.result,"The demo used only the supplied text. No model or account was contacted.",c.resultLabel,c.output,"Try again","reset","",3],
      declined:["Declined","This job won’t run.","You declined the proposal. The notes were not changed and there is no result.","Sample history",["Job staged","Review declined"],"Try again","reset","",1],
      cancelled:["Cancelled","Removed from the queue.","You cancelled before the sample worker ran. No result was recorded.","Sample history",["Job approved","Queued job cancelled"],"Try again","reset","",2]
    };
    const [label,title,description,paper,lines,action,nextStep,otherStep,index]=map[current];
    q("case-avatar").className="avatar "+c.theme;q("case-name").textContent=c.name;q("case-job").textContent=c.job+" · Local task";q("speaker").textContent=c.name;
    q("sample-prompt").textContent=c.prompt;q("memory").textContent=c.memory;
    q("phase").textContent=label;q("phase").setAttribute("data-phase",current);q("sample-title").textContent=title;q("sample-desc").textContent=description;q("paper-title").textContent=paper;
    q("lines").replaceChildren(...lines.map(line=>{const li=d.createElement("li");li.textContent=line;return li;}));
    q("advance").textContent=action+" →";next=nextStep;other=otherStep;q("decline").hidden=!other;q("decline").textContent=other==="cancel"?"Cancel job":"Decline";q("reset").hidden=!(current==="review"||current==="queue");
    all("[data-case]").forEach((b,i)=>{b.classList.toggle("current",i===active);b.setAttribute("aria-pressed",String(i===active));});
    all("[data-step]").forEach((n,i)=>{if(i===index)n.setAttribute("aria-current","step");else n.removeAttribute("aria-current");n.setAttribute("data-done",String(i<index));});

    const workshop=q("workbench");
    workshop.setAttribute("data-task-stage",String(index));
    workshop.setAttribute("data-task-state",current);
    if(animate){
      runMotion(q("sample-content"),{opacity:[0.64,1],y:[8,0]},{duration:.29,ease:"easeOut"});
      if(root.DaymarkStory){
        runMotion(q("phase"),{scale:[.92,1.04,1]},{duration:.32,ease:"easeInOut"});
        runMotion(all("[data-step]")[index],{x:[-3,0],opacity:[.55,1]},{duration:.23,ease:"easeOut"});
      }
    }
  }
  all("[data-case]").forEach((b,i)=>b.addEventListener("click",()=>{active=i;current="draft";render();}));
  q("advance").addEventListener("click",()=>{current=step(current,next);render();});
  q("decline").addEventListener("click",()=>{current=step(current,other);render();q("advance").focus();});
  q("reset").addEventListener("click",()=>{current="draft";render();q("advance").focus();});
  render(false);
  if(root.DaymarkStory)return;
  runMotion(all(".hero-intro")[0],{opacity:[.65,1],y:[8,0]},{duration:.35,ease:"easeOut"});
  runMotion(all(".window")[0],{opacity:[.72,1],y:[15,0]},{duration:.45,delay:.09,ease:"easeOut"});
  if(!reduced() && root.IntersectionObserver){
    const observer=new root.IntersectionObserver(entries=>entries.forEach(entry=>{
      if(entry.isIntersecting){runMotion(entry.target,{opacity:[.75,1],y:[8,0]},{duration:.31,ease:"easeOut"});observer.unobserve(entry.target);}
    }),{threshold:.22});
    all(".feature-card").forEach(el=>observer.observe(el));
  }
})(typeof window === "undefined" ? globalThis : window);
