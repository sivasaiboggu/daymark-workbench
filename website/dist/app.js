(function (root) {
  "use strict";
  const cases = [
    { code:"A / FOLLOW-UPS", task:"Find the next steps.", memory:"Keep actions in the order they were raised.", desk:"project desk",
      notes:["We reviewed the first prototype.","TODO: Share the revised sketch.","Action: Book a test session."],
      output:["TODO: Share the revised sketch.","Action: Book a test session."], result:"Two explicit actions", kind:"follow-up", resultKind:"EXTRACTED FOLLOW-UPS" },
    { code:"B / BRIEF", task:"Keep the useful lines.", memory:"Preserve the source wording in a brief.", desk:"reading room",
      notes:["The archive opened in April.","Its first collection holds thirty maps.","The catalogue is available in the reading room."],
      output:["The archive opened in April.","Its first collection holds thirty maps.","The catalogue is available in the reading room."], result:"A three-sentence brief", kind:"brief", resultKind:"SOURCE-ORDER BRIEF" }
  ];
  function step(current,action) {
    if (action === "reset") return "draft";
    return ({draft:{stage:"review"},review:{approve:"queue",decline:"declined"},queue:{run:"result",cancel:"cancelled"}}[current] || {})[action] || current;
  }
  function directAsset(value, base) {
    if (typeof value !== "string" || !value || /[\\?#%]|(^|\/)\.\.(\/|$)/.test(value)) return "";
    try {
      const u = new URL(value, base), site = new URL(base);
      if (u.protocol !== "https:" || u.username || u.password || u.port || !/^[-_a-zA-Z0-9./]+$/.test(u.pathname)) return "";
      const github = u.hostname === "github.com" && /^\/sivasaiboggu\/(?:daymark-workbench|daymark-releases|daymark-downloads)\/releases\/download\/[\w.-]+\/[\w.-]+\.exe$/i.test(u.pathname);
      const local = u.origin === site.origin && /\/downloads\/[\w.-]+\.exe$/i.test(u.pathname);
      return github || local ? u.href : "";
    } catch (_) { return ""; }
  }
  if (typeof module !== "undefined" && module.exports) module.exports = {step,directAsset,cases};
  const d = root.document; if (!d) return;
  const q=id=>d.getElementById(id), all=sel=>Array.from(d.querySelectorAll(sel));
  const release = root.DAYMARK_RELEASE || {}, download = directAsset(release.windows,root.location.href);
  const visibility = release.repositoryPublic === true ? "Public GitHub repository." : "GitHub repository is private.";
  all(".release-note").forEach(n=>n.textContent=(download ? (typeof release.installerNote === "string" && release.installerNote.trim() ? release.installerNote.trim() : "Windows .exe • Open it to install.") : "Public installer not yet available.")+" "+visibility);
  all(".github").forEach(n=>n.setAttribute("aria-label","View Daymark on GitHub. "+visibility));
  if(download) all(".download").forEach(n=>{n.href=download;n.setAttribute("download","");n.removeAttribute("aria-disabled");});
  let active=0,current="draft",next="stage",other="";
  function render(animate=true) {
    const c=cases[active];
    const content={
      draft:["Draft",c.task,"This "+c.desk+" has a saved preference and three lines of source text. Stage them as a local "+c.kind+" job.","PROVIDED NOTES",c.notes,"Stage job →","stage","",0],
      review:["Needs review","Read before you approve.","The draft is not running. Approve once to queue this work, or decline and leave the notes untouched.","TEXT SUBMITTED FOR REVIEW",c.notes,"Approve once →","approve","decline",1],
      queue:["Queued","Ready for the worker.","The proposal has been approved. In Daymark, the local worker picks it up. Advance this sample to see its output, or cancel the job.","APPROVED INPUT",c.notes,"Run sample job →","run","cancel",2],
      result:["Complete",c.result+".","The local worker produced a result from the supplied text. This example made no model call and sent nothing outside this page.",c.resultKind,c.output,"Try again ↺","reset","",3],
      declined:["Declined","The work stops here.","You declined the proposal. No job was dispatched, no result was written, and the input was unchanged.","SAMPLE HISTORY",["Proposal staged","Review declined"],"Try again ↺","reset","",1],
      cancelled:["Cancelled","Removed from the queue.","You cancelled the approved job before this sample worker ran. No result was created.","SAMPLE HISTORY",["Review approved","Queued job cancelled"],"Try again ↺","reset","",2]
    }[current];
    const [label,title,description,paper,lines,btn,action,extra,num]=content;
    q("memory").textContent=c.memory;q("case-ref").textContent="CASE "+c.code;q("phase").textContent=label;q("sample-title").textContent=title;q("sample-desc").textContent=description;q("paper-title").textContent=paper;
    q("lines").replaceChildren(...lines.map(line=>{const li=d.createElement("li");li.textContent=line;return li;}));
    q("advance").textContent=btn;next=action;other=extra;q("decline").hidden=!extra;q("decline").textContent=extra==="cancel"?"Cancel job":"Decline";q("reset").hidden=!(current==="review"||current==="queue");
    all("[data-case]").forEach((b,i)=>{b.classList.toggle("current",i===active);b.setAttribute("aria-pressed",String(i===active));});
    all("[data-step]").forEach((n,i)=>{if(i===num)n.setAttribute("aria-current","step");else n.removeAttribute("aria-current");});
    if(animate){const node=q("sample-content");node.classList.remove("stage-entry");void node.offsetWidth;node.classList.add("stage-entry");}
  }
  all("[data-case]").forEach((b,i)=>b.addEventListener("click",()=>{active=i;current="draft";render();}));
  q("advance").addEventListener("click",()=>{current=step(current,next);render();});
  q("decline").addEventListener("click",()=>{current=step(current,other);render();q("advance").focus();});
  q("reset").addEventListener("click",()=>{current="draft";render();q("advance").focus();});
  render(false);
})(typeof window === "undefined" ? globalThis : window);
