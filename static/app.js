const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let data = null, filter = 'all', search = '', sort = 'name', reverse = false, selected = null, detailTab = 'overview', loading = false, detailVersion = 0;
const icons = {Import:'⇣',Backup:'▱',Report:'▤',Reminder:'♧',Upload:'↥',Pipeline:'⌘',Automation:'◷'};
const validDate = s => s && !/^(0001|1899|1999-11-30)/.test(s) && !isNaN(new Date(s));
const date = (s, options) => validDate(s) ? new Date(s).toLocaleString(undefined, options) : 'Not recorded';
const day = s => date(s, {month:'short', day:'numeric',year:'numeric'});
const clock = s => date(s,{hour:'numeric', minute:'2-digit'});
const full = s => date(s,{month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'});
function relative(s) {
  if(!validDate(s)) return 'Not scheduled';
  const mins = Math.round((new Date(s)-Date.now())/60000);
  if(mins<0) return 'Scheduled time passed';
  if(mins<1) return 'In less than a minute';
  if(mins<60) return `In ${mins} min`;
  if(mins<1440) return `In ${Math.floor(mins/60)} hr ${mins%60} min`;
  return `In ${Math.floor(mins/1440)} days`;
}
function badge(t){return `<span class="badge ${esc(t.status)}"><i></i>${esc(t.status==='running'?'Running':t.status==='disabled'?'Disabled':t.result.label)}</span>`;}
async function api(path){const response=await fetch(path,{cache:'no-store'});const value=await response.json();if(!response.ok)throw Error(value.error||'Could not load data');return value;}
async function refresh(){
  if(loading)return;loading=true;$('#refresh').disabled=true;
  try{
    data=await api('/api/tasks');
    $('#banner').hidden=!data.stale && data.mode!=='Inspection snapshot';
    $('#banner').textContent=data.stale?`Connection interrupted. Showing the last successful read from ${full(data.updatedAt)}. ${data.error}`:data.mode==='Inspection snapshot'?`Offline inspection snapshot · loaded ${full(data.updatedAt)}. Displayed runs are from the saved inspection, not live Windows data.`:'';
    $('#mode').textContent=data.mode;
    $('#connection').textContent=data.stale?'Connection needs attention':data.mode==='Inspection snapshot'?'Offline inspection snapshot':'Connected to Task Scheduler';
    render();
  }catch(error){$('#banner').hidden=false;$('#banner').textContent=error.message;$('#connection').textContent='Unable to connect';if(!data)$('#tasks').innerHTML='<tr><td colspan="6" class="empty">Could not read Mine tasks. See the connection message above, then try Refresh.</td></tr>';}
  finally{loading=false;$('#refresh').disabled=false;}
}
function render(){
  if(!data)return;
  const tasks=data.tasks;
  const counts={all:tasks.length,attention:tasks.filter(t=>t.status==='attention').length,running:tasks.filter(t=>t.status==='running').length,success:tasks.filter(t=>t.status==='success').length};
  $('#stats').innerHTML=[['Total automations',counts.all,'In your Mine folder','▦',''],['Completed last run',counts.success,'Scheduler reported exit code 0','✓',''],['Needs attention',counts.attention,'Nonzero last run results','!','attention'],['Running now',counts.running,'Currently active in Windows','◷','']].map(([label,note,sub,icon,cls])=>`<div class="stat ${cls}"><div class="stat-label">${label}</div><span class="stat-icon">${icon}</span><strong>${note}</strong><small>${sub}</small></div>`).join('');
  $('#task-count').textContent=tasks.length;
  let visible=tasks.filter(t=>(filter==='all'||t.status===filter)&&`${t.title} ${t.name} ${t.category}`.toLowerCase().includes(search.toLowerCase()));
  visible.sort((a,b)=>{let c=sort==='name'?a.title.localeCompare(b.title):(validDate(a.nextRun)?new Date(a.nextRun).getTime():Infinity)-(validDate(b.nextRun)?new Date(b.nextRun).getTime():Infinity);return reverse?-c:c;});
  $('#tasks').innerHTML=visible.length?visible.map(t=>`<tr data-name="${esc(t.name)}"><td class="name-cell"><span class="task-icon">${icons[t.category]||'◷'}</span><div><div class="task-title">${esc(t.title)}</div><div class="task-category">${esc(t.category)}</div></div></td><td>${badge(t)}</td><td class="schedule">${esc(t.schedules.join('; ')||'No triggers')}</td><td class="date">${validDate(t.nextRun)?esc(clock(t.nextRun)):'—'}<small>${validDate(t.nextRun)?esc(day(t.nextRun)):'Not scheduled'}</small></td><td class="date">${validDate(t.lastRun)?esc(clock(t.lastRun)):'—'}<small>${validDate(t.lastRun)?esc(day(t.lastRun)):'Not recorded'}</small></td><td><button class="chevron" aria-label="View ${esc(t.title)} details">›</button></td></tr>`).join(''):'<tr><td colspan="6" class="empty">No automations match this filter.</td></tr>';
  $('#shown').textContent=`Showing ${visible.length} of ${tasks.length} automations`;
  $('#updated').textContent=`Read ${clock(data.updatedAt)} · refreshes every 30 sec`;
  const upcoming=tasks.filter(t=>t.status!=='disabled'&&validDate(t.nextRun)&&new Date(t.nextRun)>=new Date()).sort((a,b)=>new Date(a.nextRun)-new Date(b.nextRun)).slice(0,3);
  $('#upcoming').innerHTML=upcoming.length?upcoming.map(t=>`<div class="upcoming-item"><div class="upcoming-time">${esc(clock(t.nextRun))}<small>${esc(new Date(t.nextRun).toDateString()===new Date().toDateString()?'Today':date(t.nextRun,{month:'short',day:'numeric'}))}</small></div><span class="task-icon">${icons[t.category]||'◷'}</span><div class="upcoming-name">${esc(t.title)}<small>${esc(relative(t.nextRun))}</small></div></div>`).join(''):'<p class="muted">No upcoming runs reported by Task Scheduler.</p>';
  if(selected){const latest=tasks.find(t=>t.name===selected.name);if(latest){selected=latest;if(detailTab==='overview')renderDetail();}}
}
function renderDetail(){
  if(!selected)return;
  const t=selected;
  $('#detail-content').innerHTML=`${badge(t)}<h2 id="detail-title">${esc(t.title)}</h2><p>${esc(t.summary)}</p><div class="registered">\\Mine\\${esc(t.name)}</div><div class="detail-tabs"><button data-tab="overview" class="${detailTab==='overview'?'selected':''}">Overview</button><button data-tab="logs" class="${detailTab==='logs'?'selected':''}">Local logs</button><button data-tab="history" class="${detailTab==='history'?'selected':''}">Windows history</button></div><div id="tab-content"></div>`;
  $('#detail').setAttribute('aria-labelledby','detail-title');
  if(detailTab==='overview'){
    $('#tab-content').innerHTML=`<div class="facts"><div><span>NEXT RUN</span><strong>${esc(validDate(t.nextRun)?full(t.nextRun):'Not scheduled')}</strong></div><div><span>LAST RUN</span><strong>${esc(full(t.lastRun))}</strong></div><div><span>WINDOWS STATE</span><strong>${esc(t.state)}</strong></div><div><span>LAST RESULT</span><strong>${esc(t.result.hex)} · ${t.result.code}</strong></div><div><span>MISSED RUNS</span><strong>${t.missedRuns}</strong></div><div><span>WINDOWS ACCOUNT</span><strong>${esc(t.user||'Not reported')}</strong></div></div><p>${esc(t.result.detail)}</p><h3>Schedule</h3>${t.schedules.map(s=>`<div class="detail-box">${esc(s)}</div>`).join('')||'<p>No triggers registered.</p>'}<h3>What to know</h3><ul class="note-list">${t.notes.map(s=>`<li>${esc(s)}</li>`).join('')}</ul><h3>Registered actions</h3>${t.actions.map(a=>`<div class="detail-box"><b>Program</b><div class="path">${esc(a.execute)}</div><b>Arguments</b><div class="path">${esc(a.arguments||'None')}</div><b>Start in</b><div class="path">${esc(a.workingDirectory||'Not specified')}</div></div>`).join('')}<h3>Inspected scripts</h3>${t.scripts.map(s=>`<div class="detail-box"><div class="path">${esc(s.path)}</div><span>${s.exists?'Found locally':'Missing or inaccessible'}</span></div>`).join('')||'<p>No script profile yet.</p>'}<h3>Windows settings</h3><div class="detail-box">${Object.entries(t.settings).map(([k,v])=>`<div><b>${esc(k)}</b>: ${esc(v||'Not specified')}</div>`).join('')}</div>`;
  }else loadEvidence();
}
async function loadEvidence(){
  const version=++detailVersion, name=selected.name, tab=detailTab;
  $('#tab-content').innerHTML='<p class="empty">Reading evidence…</p>';
  try{
    const result=await api(`/api/${tab==='logs'?'logs':'history'}?name=${encodeURIComponent(name)}`);
    if(version!==detailVersion||selected?.name!==name||detailTab!==tab)return;
    if(tab==='logs'){
      $('#tab-content').innerHTML='<p class="evidence-note">Existing local logs · up to 120 recent lines per file. Sensitive lines are omitted. Log evidence can predate the latest run; compare timestamps. Network report paths are not read automatically.</p>'+(result.logs.length?result.logs.map(log=>`<h3>${esc(log.path.split('\\').pop())}</h3><div class="path">${esc(log.path)}</div>${log.available?`<p>File modified ${esc(full(log.modified))}${log.truncated?' · showing tail':''}</p><pre>${esc(log.content||'(Empty log)')}</pre>`:`<div class="detail-box">${esc(log.message)}</div>`}`).join(''):'<p class="empty">No dedicated local log was identified for this task. Check Windows history and the script-specific notes.</p>');
    }else{
      $('#tab-content').innerHTML=`<p class="evidence-note">${esc(result.message)}</p>`+(result.events?.length?result.events.map(e=>`<div class="event"><time>${esc(full(e.time))} · Event ${e.id} · ${esc(e.level)}</time><p>${esc(e.message)}</p></div>`).join(''):'<p class="empty">No events available.</p>');
    }
  }catch(error){if(version===detailVersion)$('#tab-content').innerHTML=`<p class="empty">${esc(error.message)}</p>`;}
}
$('#refresh').addEventListener('click',refresh);
$('#search').addEventListener('input',e=>{search=e.target.value;render();});
$('#filters').addEventListener('click',e=>{const button=e.target.closest('[data-filter]');if(!button)return;filter=button.dataset.filter;$('#filters').querySelectorAll('button').forEach(b=>b.classList.toggle('selected',b===button));render();});
$('#sort-name').addEventListener('click',()=>{reverse=sort==='name'?!reverse:false;sort='name';render();});
$('#sort-next').addEventListener('click',()=>{reverse=sort==='next'?!reverse:false;sort='next';render();});
$('#tasks').addEventListener('click',e=>{const row=e.target.closest('[data-name]');if(!row)return;selected=data.tasks.find(t=>t.name===row.dataset.name);detailTab='overview';renderDetail();$('#detail').showModal();});
$('#close-detail').addEventListener('click',()=>$('#detail').close());
$('#detail').addEventListener('close',()=>{selected=null;detailVersion++;});
$('#detail-content').addEventListener('click',e=>{const button=e.target.closest('[data-tab]');if(button){detailTab=button.dataset.tab;renderDetail();}});
refresh();setInterval(refresh,30000);
