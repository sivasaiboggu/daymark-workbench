'use strict';
const $=id=>document.getElementById(id), views={
  chat:['Desk','The desk.','Choose an agent, work through an idea, and decide what to keep.'],
  review:['Review','Review desk.','Check proposed notes and handoffs from every agent before anything is saved.'],
  tasks:['Tasks','The task board.','Turn supplied text into a local work order, one approved job at a time.'],
  notes:['Notes','Field notes.','The decisions and details you chose to keep.'],
  routines:['Routines','A steady rhythm.','Set recurring prompts for the work worth doing again.'],
  log:['Activity','The record.','See what happened across your workspace and when.'],
  team:['Agents','Your team.','Give each agent a distinct role and memory.'],
  settings:['Setup','Connections.','Local by default. Cloud only when you choose it.']
};
let state={bots:[],messages:[],actions:[],notes:[],routines:[],events:[],providers:{}}, active='', requestCounter=0, loaded=false, busy=false, memoryOwner=null, memorySaved='', jobAttempt=null;
const el=(tag,txt,cls)=>{const e=document.createElement(tag);if(txt!=null)e.textContent=String(txt);if(cls)e.className=cls;return e};
const item=(field,id)=>state[field].find(x=>String(x.id)===String(id));
const selected=()=>item('bots',active);
const activeOnly=rows=>rows.filter(x=>String(x.bot_id)===String(active));
const asDate=x=>{if(x==null||x==='')return '';let v=x;if(typeof v==='number'||/^\d+(\.\d+)?$/.test(v)){v=Number(v);if(v<1e12)v*=1000;}const dt=new Date(v);return Number.isNaN(dt.getTime())?'':new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}).format(dt)};
const msg=(text,err=false)=>{$('sysmsg').textContent=text;$('sysmsg').classList.toggle('error',err)};
function sectionRoute(){
 const [route, fragment]=location.hash.slice(1).split('/');
 const view=Object.hasOwn(views,route)?route:'chat';
 const target=view==='settings'&&['model','editor'].includes(fragment)?$('setup-'+fragment):null;
 return {view,target};
}
function nav(){
 const {view:v}=sectionRoute();
 document.body.dataset.view=v;
 for(const k of Object.keys(views))$('view-'+k).hidden=k!==v;
 document.querySelectorAll('nav a').forEach(a=>{
   if(a.hash==='#'+v)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
 });
 $('crumb').textContent=views[v][0];$('section-no').textContent=String(Object.keys(views).indexOf(v)+1).padStart(2,'0');
 $('heading').textContent=views[v][1];$('subtitle').textContent=views[v][2];
 document.querySelector('.context').hidden=['log','settings'].includes(v);
 $('agent-label').textContent=v==='review'?'Propose as':'Working with';
 $('desk-aside').hidden=v!=='chat';document.title=views[v][0]+' · Daymark Workbench';
}
const taskStages={pending:'Needs approval',queued:'Queued',running:'Running',done:'Complete',cancelled:'Cancelled',expired:'Expired',failed:'Failed'};
const jobGlyphs={pending:'M6 1.8 10.2 6 6 10.2 1.8 6Z',queued:'M3 6h6',running:'M4 2.6 8 6l-4 3.4',done:'m2.3 6.2 2.4 2.4 5-5',cancelled:'m3 3 6 6m0-6L3 9',failed:'M6 2.5v4M6 9.5v.1',expired:'M6 3v3l2 1.3M10.5 6a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0Z'};
const taskAdvance={pending:['queued','running','done'],queued:['running','done'],running:['done']};
function taskBadge(job, label, previous, visible){
 if(previous?.dataset.state===job.status&&previous.textContent===label)return previous;
 const badge=el('span',null,'job-state');badge.dataset.state=job.status;
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('viewBox','0 0 12 12');svg.setAttribute('aria-hidden','true');svg.setAttribute('class','job-mark');
 const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',jobGlyphs[job.status]||jobGlyphs.pending);
 path.setAttribute('pathLength','1');svg.append(path);badge.append(svg,label);
 // Do not replay status feedback for an initial snapshot, a re-render or a filtered row.
 if(visible&&taskAdvance[previous?.dataset.state]?.includes(job.status)){
   requestAnimationFrame(()=>{
     if(!badge.isConnected||!badge.getClientRects().length||document.hidden||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
     path.animate?.([{strokeDashoffset:1},{strokeDashoffset:0}],{duration:job.status==='done'?220:170,easing:'cubic-bezier(.17,.72,.24,1)'});
   });
 }
 return badge;
}
const openTask=s=>s==='queued'||s==='running';
const groupWeight=s=>s==='pending'?0:openTask(s)?1:2;
const counted=(n,label)=>n+' '+label+(n===1?'':'s');
function seal(b){
 const initials=b.name.trim().split(/\s+/u).slice(0,2).map(x=>Array.from(x)[0]).join('').toUpperCase();
 const badge=el('span',initials,'agent-seal seal-'+((Number(b.id)-1)%3));badge.setAttribute('aria-hidden','true');return badge;
}
function markRecord(r,key){
 r.dataset.record=key;r.querySelector('h3')?.setAttribute('tabindex','-1');return r;
}
// Restore within the same view and record. If it left the queue, land on an
// inert heading or filter, never the next approval button.
const rowFallbacks={queue:'review-landmark','job-list':'job-filter'};
const openTraces=new Set();
function focusAnchor(){
 const focused=document.activeElement, record=focused?.closest('[data-record]');
 if(!record)return null;
 const list=record.parentElement.id;
 return {view:sectionRoute().view,list,key:record.dataset.record,tag:focused.tagName,text:focused.textContent,
   next:record.nextElementSibling?.dataset.record,previous:record.previousElementSibling?.dataset.record};
}
function restoreAnchor(anchor){
 if(!anchor||anchor.view!==sectionRoute().view)return;
 const list=$(anchor.list);
 if(!list||list.closest('[hidden]'))return;
 const records=[...list.children];
 const record=records.find(r=>r.dataset.record===anchor.key);
 if(record){
   const same=[record,...record.querySelectorAll('button,summary,h3')].find(e=>!e.disabled&&
     e.tagName===anchor.tag&&(anchor.tag==='SUMMARY'||e.textContent===anchor.text));
   if(same)same.focus({preventScroll:true});else record.querySelector('h3')?.focus();
   return;
 }
 const fallback=rowFallbacks[anchor.list];
 if(!fallback)return;
 const neighbor=(anchor.next&&records.find(r=>r.dataset.record===anchor.next))||
                (anchor.previous&&records.find(r=>r.dataset.record===anchor.previous));
 (neighbor?.querySelector('h3')||$(fallback))?.focus();
}
const textEmpty=(title,body)=>{const n=el('div',null,'empty');n.append(el('b',title),el('p',body));return n;};
function button(label,style,fn){const b=el('button',label,'btn '+(style||''));b.type='button';b.disabled=busy;b.addEventListener('click',fn);return b;}
function row(title,body,meta,buttons=[]){const r=el('div',null,'list-row'), d=el('div',null,'record');d.append(el('h3',title));if(body)d.append(el('p',body));if(meta)d.append(el('small',meta));r.append(d);if(buttons.length){const bar=el('div',null,'line-actions');bar.append(...buttons);r.append(bar);}return r;}
function list(id,nodes,ttl,empty){$(id).replaceChildren(...(nodes.length?nodes:[textEmpty(ttl,empty)]));}
function options(select,rows,chosen){select.replaceChildren(...rows.map(b=>{const o=el('option',b.name);o.value=String(b.id);return o;}));if(rows.some(b=>String(b.id)===String(chosen)))select.value=String(chosen);}
function providerInfo(){const p=$('provider').value, providers=state.providers;$('local-setup-link').hidden=p!=='ollama';$('consent-wrap').hidden=p!=='openai';if(p!=='openai')$('consent').checked=false;$('provider-info').textContent=p==='worksheet'?'Local template, not AI. No internet, model or key required.':p==='openai'?'Cloud model: '+(providers.cloud_model||'not configured')+'. Nothing is sent until you consent and press Send.':'Local inference: '+(providers.local_model||'see Setup')+'. Install the local runtime and model first.';}
let workerCheckFailed=false;
const desktopKind=k=>k.startsWith('desktop-');
const workerAvailable=()=>loaded&&!workerCheckFailed&&state.private_display?.installed===true;
function replaceText(node,value){if(node.textContent!==value)node.textContent=value;}
function displayInfo(){
 const yes=workerAvailable(), kind=$('job-kind').value, missing=desktopKind(kind)&&!yes;
 const status=workerCheckFailed?'Check failed':!loaded?'Not checked yet':yes?'Detected at last check':'Not detected';
 for(const id of ['task-worker-status','setup-worker-status']){
   const node=$(id);replaceText(node,status);node.dataset.status=yes?'available':workerCheckFailed?'unknown':'unavailable';
 }
 for(const option of $('job-kind').options)if(desktopKind(option.value))option.disabled=!yes;
 $('prepare-task').disabled=!loaded||busy||!selected()||missing;
 replaceText($('private-display-info'),missing
    ?'The private editor became unavailable. Your text is still here. Recheck the worker or choose a different operation.'
    :desktopKind(kind)?'Use up to 24 lines of 100 characters per line. The worker opens a temporary Linux editor, not your desktop.':'Text tasks don’t need a private editor or a model.');
}
function checkWorker(){
 const control=$('check-worker');
 if(control.disabled)return;
 control.disabled=true;
 return refresh().then(()=>msg('Checked private editor availability.')).catch(e=>{
   workerCheckFailed=true;displayInfo();msg(e.message||'Could not check editor availability.',true);
 }).finally(()=>{control.disabled=false;});
}
function render(){
 const focus=focusAnchor();
 for(const trace of $('job-list').querySelectorAll('.trace')){
   const key=trace.closest('[data-record]').dataset.record;
   if(trace.open)openTraces.add(key);else openTraces.delete(key);
 }
 const currentTasks=new Set((state.jobs||[]).map(j=>'job-'+j.id));
 for(const key of openTraces)if(!currentTasks.has(key))openTraces.delete(key);
 const bot=selected();options($('agent'),state.bots,active);$('agent').disabled=!bot||busy;
 $('agent-role').textContent=bot?.role||'Create an agent in Agents to start.';$('memory-name').textContent=bot?.name||'this agent';
 if(memoryOwner!==active||$('memory').value===memorySaved){$('memory').value=bot?.memory||'';memorySaved=$('memory').value;memoryOwner=active;}
 const target=$('target-agent');options(target,state.bots.filter(b=>String(b.id)!==String(active)),target.value);
 const p=state.providers;$('provider').querySelector('[value="openai"]').disabled=!p.cloud_available;if(!p.cloud_available&&$('provider').value==='openai')$('provider').value='ollama';providerInfo();
 $('model-cmd').textContent=p.local_model?.includes('native GGUF')?'Native GGUF runner configured':'ollama pull '+(p.local_model||'configured-model');$('model-notice').textContent='Configured model: '+(p.local_model||'unknown')+'. A configured name does not verify that the model can run.';$('cloud-setup').textContent=p.cloud_available?'Server credentials configured. Model: '+(p.cloud_model||'configured by your server')+'.':'Cloud is not configured. Optional server setup is documented in the project README.';
 const count=state.actions.filter(a=>a.status==='pending').length;$('pending-pill').hidden=!count;$('pending-pill').textContent=count;
 $('review-total').textContent=count;
 $('desk-roster').replaceChildren(...state.bots.map(b=>{
    const pick=el('button',null,'roster-pick');pick.type='button';pick.disabled=busy;
    const chosen=String(b.id)===String(active);pick.setAttribute('aria-pressed',String(chosen));
    pick.title=b.role;pick.append(seal(b),el('span',b.name));pick.dataset.record='roster-'+b.id;
    pick.addEventListener('click',()=>{choose(String(b.id));$('prompt').focus();});return pick;
 }));
 const recent=activeOnly(state.messages).slice().sort((a,b)=>Number(a.id)-Number(b.id));const thr=$('thread');const nearBottom=thr.scrollTop+thr.clientHeight>=thr.scrollHeight-12;
 list('thread',recent.map(m=>{const d=el('article',null,'msg '+(m.role==='user'?'user':'assistant')),head=el('header');head.append(el('span',m.role==='user'?'You':m.role==='assistant'?(bot?.name||'Agent'):m.role),el('span',asDate(m.at)));d.append(head,el('p',m.content));return d;}),'Your desk is clear.','Start with a question, a short brief, or a decision you want to think through.');
 $('thread-count').textContent=recent.length?counted(recent.length,'message'):'No messages yet';
 if(!recent.length){
    const quick=button('Use Worksheet','subtle',()=>{$('provider').value='worksheet';providerInfo();$('prompt').focus();});
    quick.title='Select a local template without sending a message.';thr.querySelector('.empty').append(quick);
 }
 if(nearBottom)thr.scrollTop=thr.scrollHeight;
 const pending=state.actions.filter(a=>a.status==='pending');
 list('queue',pending.map(a=>{const agency=item('bots',a.bot_id)?.name||'Agent';const dest=item('bots',a.target_bot)?.name||'';return markRecord(row(a.title,a.body,agency+' · '+(a.kind==='handoff'?'Handoff to '+dest:'Save note')+' · '+asDate(a.at),[button('Approve','',()=>decide(a,'approve')),button('Reject','risk',()=>decide(a,'reject'))]),'proposal-'+a.id);}),'Nothing needs approval.','Propose a note or handoff below. Review shows pending requests from every agent.');
 const jobs=activeOnly(state.jobs||[]).slice().sort((a,b)=>groupWeight(a.status)-groupWeight(b.status)||Number(b.id)-Number(a.id));
 $('desk-task-count').textContent=String(jobs.filter(j=>j.status==='pending').length);
 const filter=$('job-filter').value;
 const shown=jobs.filter(j=>filter==='all'||(filter==='running'?openTask(j.status):filter==='closed'?groupWeight(j.status)===2:j.status===filter));
 $('job-total').textContent=filter==='all'?counted(jobs.length,'task'):shown.length+' of '+counted(jobs.length,'task');
 const visibleTasks=document.body.dataset.view==='tasks'&&sectionRoute().view==='tasks'&&!document.hidden;
 const previousBadges=new Map([...$('job-list').querySelectorAll('.job-state')].map(b=>[b.closest('[data-record]').dataset.record,b]));
 const jobAnnouncements=[];
 list('job-list',shown.map(j=>{const name={brief:'Prepare a brief',followups:'Extract follow-ups',digest:'Create a digest','desktop-list':'Private editor · checklist','desktop-order':'Private editor · sorted document'}[j.kind]||j.kind;
 const awaiting=j.status==='pending';
 const actions=[];if(awaiting)actions.push(button('Approve task','',()=>write('/api/job-decision',{bot_id:selected().id,id:j.id,decision:'approve'},'Task approved.')));if(awaiting||j.status==='queued'||j.status==='running')actions.push(button('Cancel task','subtle',()=>write('/api/job-decision',{bot_id:selected().id,id:j.id,decision:'cancel'},'Task cancelled.')));
 const retryDate=j.status==='queued'&&Number.isFinite(j.retry_at)?asDate(j.retry_at):'';
 const status=retryDate?'Retry scheduled · '+retryDate:(j.status||'unknown').replaceAll('_',' ');
 const r=markRecord(row(name,j.text,status+(j.created?' · Created '+asDate(j.created):''),actions),'job-'+j.id);
 const previous=previousBadges.get(r.dataset.record);
 const badge=taskBadge(j,retryDate?'Retry scheduled':taskStages[j.status]||'Unknown',previous,visibleTasks);
 if(visibleTasks&&taskAdvance[previous?.dataset.state]?.includes(j.status)&&j.status!=='queued'){
   jobAnnouncements.push(name+': '+taskStages[j.status]+'.');
 }
 r.querySelector('.record').prepend(badge);
 if(Array.isArray(j.history)&&j.history.length){
   const fold=el('details',null,'trace'), events=el('ol');
   for(const e of j.history){const li=el('li',e.event);li.append(el('time',asDate(e.at)));events.append(li);}
   fold.append(el('summary','Task history ('+j.history.length+')'),events);fold.open=openTraces.has(r.dataset.record);
   r.querySelector('.record').append(fold);
 }
 if(j.status==='failed'&&j.kind.startsWith('desktop-'))r.querySelector('.record').append(el('p','The private editor did not finish. Check that this Linux host permits local X11 sockets and has a working Xvfb, xauth and Tk installation. No document was returned.','hint'));
 if(j.output){const o=el('div',null,'job-output');o.append(el('b','Result'),el('p',typeof j.output==='string'?j.output:JSON.stringify(j.output,null,2)));if(j.kind.startsWith('desktop-')){o.append(button('Download document','subtle',()=>{const u=URL.createObjectURL(new Blob([j.output+'\n'],{type:'text/plain;charset=utf-8'}));const a=el('a');a.href=u;a.download='daymark-document-'+j.id+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}));}r.querySelector('.record').append(o);}
 return r;}),jobs.length?'No matching tasks.':'No tasks for this agent.',jobs.length?'Choose All tasks to see other stages.':'Add a source below to prepare your first local work order.');
 if(jobAnnouncements.length)$('job-announcements').textContent=jobAnnouncements.length>3?'Statuses changed for '+counted(jobAnnouncements.length,'visible task')+'.':jobAnnouncements.join(' ');
 list('notes-list',activeOnly(state.notes).slice().reverse().map(n=>row(n.title,n.body,asDate(n.at))),'No notes for this agent yet.','Propose a note in Review and approve it to add it here.');
 list('routine-list',activeOnly(state.routines).map(r=>{const on=!!r.enabled;return markRecord(row(r.title,r.body,(on?'Enabled':'Paused')+' · Every '+r.minutes+' min'+(on?' · Next '+asDate(r.next_due):''),[button(on?'Pause':'Resume','subtle',()=>write('/api/routine-toggle',{id:r.id,enabled:!on},on?'Routine paused.':'Routine resumed.'))]),'routine-'+r.id);}),'No routines for this agent.','Choose a recurring prompt below. Closing the server pauses the scheduler.');
 list('event-list',state.events.slice().sort((a,b)=>Number(b.id)-Number(a.id)).map(e=>row(e.detail,'',asDate(e.at))),'Nothing recorded yet.','Changes to your workspace will appear here.');
 list('bot-list',state.bots.map(b=>row(b.name,b.role,b.id===bot?.id?'Active agent':'',[button(b.id===bot?.id?'Open desk':'Work with agent','subtle',()=>{choose(String(b.id));location.hash='chat';})])),'No agents yet.','Create one below to give it a role and a desk.');
 document.querySelectorAll('form button').forEach(b=>{b.disabled=busy||(!bot&&b.closest('form').id!=='bot-form');});
 displayInfo();
 if(!busy)restoreAnchor(focus);
}
async function refresh(){const n=++requestCounter,r=await fetch('/api/state',{cache:'no-store'});if(!r.ok)throw Error('Could not load the workspace. Check that your Daymark server is running.');const st=await r.json();if(n!==requestCounter)return;for(const k of ['bots','messages','actions','notes','routines','events'])if(!Array.isArray(st[k]))throw Error('The server returned an incomplete workspace.');state={...st,providers:st.providers||{}};if(!selected())active=String(state.bots[0]?.id??'');loaded=true;workerCheckFailed=false;render();nav();}
async function checkLocalConnection(){
 const button=$('check-local'), status=$('check-local-status');
 if(button.disabled)return;
 button.disabled=true;
 status.textContent='Checking local setup…';
 const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),10000);
 try{
  const response=await fetch('/api/providers/check',{cache:'no-store',mode:'same-origin',redirect:'error',signal:controller.signal});
  if(!response.ok)throw Error('Unable to check local setup. Check that the Daymark server is running and try again.');
  const result=await response.json();
  const label={ready:'Setup looks ready',unreachable:'Local service unreachable',model_missing:'Model missing',misconfigured:'Setup incomplete',error:'Check failed',checking:'Check still running'};
  if(!result||!['ollama','gguf'].includes(result.engine)||!Object.hasOwn(label,result.status))throw Error('The server returned an unexpected setup result. Try again.');
  const engine=result.engine==='ollama'?'Ollama':'Native GGUF';
  const detail=typeof result.message==='string'&&result.message.trim();
  status.textContent=engine+' · '+label[result.status]+'.'+(detail?' '+detail:'');
 }catch(error){
  status.textContent=controller.signal.aborted?'The local setup check timed out. Try again.':error instanceof SyntaxError||error instanceof TypeError?'Could not reach the local setup check. Check that the Daymark server is running and try again.':error.message;
 }finally{
  clearTimeout(timer);
  button.disabled=false;
 }
}
async function write(path,data,success,fn){
 if(!loaded||busy)return;const before=focusAnchor();busy=true;render();msg('Working…');let saved=false;
 try{const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Daymark-Request':'1'},body:JSON.stringify(data)});let result;try{result=await res.json();}catch{result={};}if(!res.ok)throw Error(result.error||result.detail||'The server could not complete this request.');saved=true;if(fn)fn(result);await refresh();msg(success);}
 catch(e){msg(saved?'Saved, but the workspace could not refresh. Use Refresh to check.':(e.message||'Request failed.'),true);}finally{busy=false;render();if(document.activeElement===document.body)restoreAnchor(before);}
}
function choose(id){if(busy)return;active=id;memoryOwner=null;$('job-filter').value='all';$('consent').checked=false;render();$('thread').scrollTop=$('thread').scrollHeight;msg('');}
function decide(a,decision){write('/api/decide',{id:a.id,decision},decision==='approve'?'Request approved.':'Request rejected.');}
function listenForm(name,fn){$(name).addEventListener('submit',e=>{e.preventDefault();if(!busy&&loaded)fn();});}
$('agent').addEventListener('change',()=>choose($('agent').value));$('provider').addEventListener('change',providerInfo);
$('job-filter').addEventListener('change',render);
document.querySelector('.skip').addEventListener('click',e=>{e.preventDefault();$('main').focus();});
$('check-worker').addEventListener('click',checkWorker);
$('job-kind').addEventListener('change',displayInfo);
$('check-local').addEventListener('click',checkLocalConnection);
$('action-kind').addEventListener('change',()=>{$('target-wrap').hidden=$('action-kind').value!=='handoff';});
listenForm('chat-form',()=>{const text=$('prompt').value.trim(),provider=$('provider').value;if(!text)return;if(provider==='openai'&&!$('consent').checked){msg('Review and check the cloud consent box before sending.',true);return;}const confirmed=provider==='openai'&&$('consent').checked;$('consent').checked=false;write('/api/chat',{bot_id:selected().id,text,provider,cloud_consent:confirmed},'Reply saved.',()=>{$('prompt').value='';$('consent').checked=false;});});
listenForm('action-form',()=>{const kind=$('action-kind').value, title=$('action-title').value.trim(),body=$('action-body').value.trim(),target=item('bots',$('target-agent').value);if(kind==='handoff'&&!target){msg('Create a second agent before proposing a handoff.',true);return;}write('/api/actions',{bot_id:selected().id,kind,title,body,...(kind==='handoff'?{target_bot:target.id}:{})},'Proposal added to Review.',()=>{$('action-title').value='';$('action-body').value='';});});
listenForm('job-form',()=>{const bot_id=selected().id,kind=$('job-kind').value,text=$('job-text').value.trim(),fingerprint=JSON.stringify([bot_id,kind,text]);if(!text)return;
 if(desktopKind(kind)&&!workerAvailable()){displayInfo();return;}
 if(!jobAttempt||jobAttempt.input!==fingerprint)jobAttempt={input:fingerprint,key:crypto.randomUUID()};
 write('/api/jobs',{bot_id,kind,text,idempotency_key:jobAttempt.key},'Task prepared for review.',()=>{$('job-form').reset();jobAttempt=null;});
});
listenForm('routine-form',()=>write('/api/routines',{bot_id:selected().id,title:$('routine-title').value.trim(),body:$('routine-body').value.trim(),minutes:Number($('minutes').value)},'Routine saved.',()=>{$('routine-form').reset();}));
listenForm('memory-form',()=>write('/api/memory',{bot_id:selected().id,memory:$('memory').value},'Agent memory saved.',()=>{memoryOwner=null;}));
listenForm('bot-form',()=>write('/api/bots',{name:$('bot-name').value.trim(),role:$('bot-role').value.trim()},'Agent created.',()=>{$('bot-form').reset();}));
$('refresh').addEventListener('click',()=>{if(!busy)refresh().then(()=>msg('Workspace refreshed.')).catch(e=>msg(e.message,true));});
window.addEventListener('hashchange',()=>{
 nav();msg('');
 const {target}=sectionRoute();
 if(target)target.focus();else{$('heading').focus({preventScroll:true});window.scrollTo(0,0);}
});
nav();refresh().catch(e=>msg(e.message,true));
setInterval(()=>{
 const {view}=sectionRoute();
 if(!busy&&document.visibilityState==='visible'&&['routines','review','tasks','log','settings'].includes(view))refresh().catch(()=>{
   if(['tasks','settings'].includes(view)){workerCheckFailed=true;displayInfo();}
 });
},10000);

let pullTimer;
async function updateDownload(){
 const b=$('download-model');
 try{
  const r=await fetch('/api/model-download',{cache:'no-store'});if(!r.ok)throw Error();
  const d=await r.json();const active=d.state==='downloading';
  b.disabled=!d.available||active||d.state==='downloaded';
  let text=!d.available?'Disabled for the configured custom or native model.':({idle:'No download started.',downloading:'Ollama is downloading the standard model.',downloaded:'Download complete. Choose Local model on the Desk and send a short message to test it.',failed:'Download not completed. Make sure Ollama is running, check free disk space and the connection, then try again.'}[d.state]||'Unknown download state.');
  if(active&&d.layer_total)text+=' Current layer: '+Math.round(d.layer_bytes/d.layer_total*100)+'%.';
  $('download-state').textContent=text;
  clearTimeout(pullTimer);if(active)pullTimer=setTimeout(updateDownload,1500);
 }catch{b.disabled=true;$('download-state').textContent='Cannot check the local model download. Reopen Setup to retry.';}
}
$('download-model').addEventListener('click',async()=>{
 const b=$('download-model');if(b.disabled)return;b.disabled=true;
 try{const r=await fetch('/api/model-download',{method:'POST',headers:{'Content-Type':'application/json','X-Daymark-Request':'1'},body:JSON.stringify({confirm_model:'qwen2.5:0.5b'})});if(!r.ok)throw Error();await updateDownload();}
 catch{b.disabled=false;$('download-state').textContent='Could not start the download. Check that your local server is running.';}
});
window.addEventListener('hashchange',()=>{if(sectionRoute().view==='settings')updateDownload();});
if(sectionRoute().view==='settings'){updateDownload();sectionRoute().target?.focus();}
