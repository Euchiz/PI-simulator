'use strict';
const local = typeof labLocal !== 'undefined';
const api = local ? labLocal.request : window.fetch.bind(window);
if (local) Object.assign(appTitles,{tasks:'Tasks',decisions:'Decisions'});
let page = location.pathname.slice(1) || 'overview';

const byId = id => document.getElementById(id);
const node = (tag,text,cls) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const anchor = (text,href,cls) => Object.assign(node('a',text,cls),{href});
const state = {queue:null, calendar:null};
let query = new URLSearchParams(location.search);
let queueFilter = query.get('state') || 'ALL';
let queuePartition = query.get('partition') || 'ALL';
let calFilter = query.get('scope') || 'open';
let mode = 'agenda', month = new Date(), busy = false, requestFailed = false, refreshMessage = '';
const dateKey = d => [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
const nextWeek = () => {
  const today = new Date(), end = new Date(today);
  end.setDate(end.getDate()+6);
  return [dateKey(today),dateKey(end)];
};
function upcoming(entries) {
  const [from,to] = nextWeek();
  return entries.filter(e => e.kind === 'deadline' && e.status === 'open' && e.on_date >= from && e.on_date <= to);
}
function observations(feed) {
  const s = state[feed]?.snapshot;
  const el = node('p',undefined,'fine fresh');
  if (state[feed]?.message) {
    el.textContent=state[feed].message;
  } else if (!s) {
    el.textContent = 'Waiting for first ' + feed + ' observation';
  } else {
    const stale = Date.now()-Date.parse(s.at) > (feed === 'queue' ? 150000 : 900000);
    el.textContent = (stale ? 'Update overdue · ' : '') + 'Observed ' + new Date(s.at).toLocaleString();
    if (stale) el.classList.add('warn');
  }
  if (state[feed]?.pending) el.append(' · Refresh requested');
  return el;
}
function panel(label,link) {
  const el = node('section',undefined,'panel'), h = node('div',undefined,'section-head');
  h.append(node('h2',label));
  if (link) h.append(anchor('View all',link,'link'));
  el.append(h);
  return el;
}
function metric(label,count,href,note) {
  const el = anchor('',href,'metric');
  el.append(node('span',label),node('strong',count ?? '—'),node('small',note,'meta'));
  return el;
}
function agenda(container,rows,empty) {
  if (!rows.length) container.append(node('p',empty,'empty'));
  for (const row of rows) {
    const line = node('div',undefined,'item'), detail = node('div');
    const when = [row.on_date,row.at_time,row.tz].filter(Boolean).join(' ');
    detail.append(node('strong',row.title),node('small',[row.kind,row.owner,row.status].filter(Boolean).join(' · '),'meta'));
    line.append(node('span',when,'stamp'),detail);
    container.append(line);
  }
}
function queueTable(container,jobs,compact) {
  if (!jobs.length) { container.append(node('p','No jobs in this view.','empty')); return; }
  const box = node('div',undefined,'tablebox'), table = node('table'), head = table.createTHead().insertRow();
  const columns = compact ? ['Name','Agent','State'] : ['Job ID','Name','Agent','Node type','State','Elapsed','Time limit','Pending reason'];
  for (const c of columns) head.append(node('th',c));
  const body = table.createTBody();
  for (const j of jobs) {
    const row = body.insertRow();
    const values = compact ? [j.name,j.agent || 'Unrecorded',j.state] : [j.id,j.name,j.agent || 'Unrecorded',j.partition,j.state,j.elapsed,j.limit,j.reason];
    values.forEach((v,i) => {
      const cell = row.insertCell();
      if (columns[i] === 'State') cell.append(node('span',v,'tag '+v.toLowerCase()));
      else cell.textContent = v || '—';
    });
  }
  box.append(table); container.append(box);
}
function select(label,choices,value,onchange) {
  const el = node('label',label), field = node('select');
  for (const [id,text] of choices) field.append(new Option(text,id));
  field.value = value;
  field.onchange = () => { onchange(field.value); render(); };
  el.append(field); return el;
}
function button(label,action,pressed) {
  const el = node('button',label);
  el.onclick = () => { action(); render(); };
  if (pressed !== undefined) el.setAttribute('aria-pressed',String(pressed));
  return el;
}
function renderMonth(container,rows) {
  const y=month.getFullYear(), m=month.getMonth();
  const day1 = new Date(y,m,1), days = new Date(y,m+1,0).getDate();
  const bar = node('div',undefined,'controls');
  bar.append(button('‹ Previous',()=>{month=new Date(y,m-1,1);}),node('strong',day1.toLocaleDateString(undefined,{month:'long',year:'numeric'})),button('Next ›',()=>{month=new Date(y,m+1,1);}));
  const grid = node('div',undefined,'month');
  for (const d of ['Sun','Mon','Tue','Wed','Thu','Fri','Sat']) grid.append(node('div',d,'weekday'));
  for (let i=0;i<day1.getDay();i++) grid.append(node('div'));
  for (let i=1;i<=days;i++) {
    const key = dateKey(new Date(y,m,i)), cell = node('div',i,'cell');
    if (key === dateKey(new Date())) cell.classList.add('today');
    for (const r of rows.filter(e=>e.on_date===key)) cell.append(node('span',r.title));
    grid.append(cell);
  }
  container.append(bar,grid);
}
let decisionRows = null;
let decisionLoad = 0;
let decisionNotice = '';
const clearing = new Set();
async function loadDecisions() {
  const version = ++decisionLoad;
  try {
    const r = await api('/api/decisions', {cache:'no-store',signal:AbortSignal.timeout(15000)});
    if (!r.ok) throw Error();
    const data = await r.json();
    if (version === decisionLoad) {
      decisionRows = data.requests;
      if (decisionNotice.startsWith('Could not load')) decisionNotice = '';
    }
  } catch {
    if (version === decisionLoad) decisionNotice = 'Could not load decision reminders. Try Refresh.';
  }
  if (page==='overview'||page==='decisions') render();
}
async function clearDecision(id) {
  if (clearing.has(id)) return;
  clearing.add(id);
  render();
  try {
    const r = await api('/api/decisions/'+id, {method:'POST',signal:AbortSignal.timeout(15000)});
    if (!r.ok) throw Error();
    ++decisionLoad;
    decisionRows = decisionRows.filter(x=>x.id!==id);
    decisionNotice = '';
  } catch {
    decisionNotice = 'Could not confirm Clear. Refresh or try again.';
  } finally {
    clearing.delete(id);
    if (page==='overview'||page==='decisions') render();
  }
}
function decisionsPanel() {
  const box = panel(local?'Decisions waiting for you':'Web reminders');
  if (decisionNotice) box.append(node('p',decisionNotice,'warn'));
  if (!decisionRows) {
    if (!decisionNotice) box.append(node('p','Loading reminders…','meta'));
    return box;
  }
  if (!decisionRows.length) box.append(node('p',local?'No pending decisions.':'No pending web requests. Terminal reminders stay on the HPC.','meta'));
  for (const r of decisionRows) {
    const row = node('div',undefined,'decision-row'), info = node('div');
    const when = node('time',new Date(r.requested_at).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}));
    when.dateTime = r.requested_at;
    const meta = node('small',r.agent+' · ','meta');
    meta.append(when);
    info.append(node('strong',r.question),meta);
    const clear = node('button',clearing.has(r.id)?'Clearing…':'Clear');
    clear.setAttribute('aria-label','Clear request from '+r.agent+': '+r.question);
    clear.disabled = clearing.has(r.id);
    clear.onclick = ()=>clearDecision(r.id);
    row.append(info,clear);
    box.append(row);
  }
  return box;
}
function render() {
  if (local && !labLocal.active()) return;
  const out = byId('content');
  const focused = document.activeElement;
  const focusIndex = [...out.querySelectorAll('button,select,a')].indexOf(focused);
  out.replaceChildren();
  const jobs = state.queue?.snapshot?.rows, events = state.calendar?.snapshot?.rows;
  if (page === 'overview') {
    const metrics=node('section',undefined,'metrics');
    metrics.append(metric('Running jobs',jobs?.filter(x=>x.state==='RUNNING').length,'/queue?state=RUNNING','Slurm queue'),metric('Pending jobs',jobs?.filter(x=>x.state==='PENDING').length,'/queue?state=PENDING','Slurm queue'),metric('Deadlines',events && upcoming(events).length,'/calendar?scope=week','Next 7 days'));
    const summary=node('div',undefined,'summary'), q=panel('Job queue','/queue'), c=panel('Calendar','/calendar');
    if (jobs) queueTable(q,jobs.slice(0,5),true);
    if (events) agenda(c,events.filter(e=>e.status==='open' && e.on_date>=dateKey(new Date())).slice(0,4),'No upcoming entries.');
    q.append(observations('queue')); c.append(observations('calendar'));
    summary.append(q,c); out.append(decisionsPanel(),metrics,summary);
    const summaryMetric=(key,label,href,desc)=>{
      const v=state.summary?.[key];
      const link=metric(label,v?.count,href,desc);
      if(v)link.append(node('small',(v.pending?'Refresh requested · ':'')+new Date(v.at).toLocaleString(),'meta'));
      return link;
    };
    metrics.append(summaryMetric('agents','Agents seen','/agents?scope=recent','Live or active in last 6h'),summaryMetric('knowledge','Aims in review','/knowledge?scope=review','With pending proposals'),metric('Low stock',stockLoaded?stockItems.filter(isLow).length:undefined,'/supply?scope=low','At or below reorder level'));
  } else if (page==='supply') {
    out.append(inventoryView());
  } else if (local && page==='tasks') {
    out.append(taskPanel());
  } else if (local && page==='decisions') {
    out.append(decisionsPanel());
  } else if (appTitles[page]) {
    out.append(appDirectory(page));
  } else if (page === 'queue') {
    if(!state.queue?.message) out.append(queueSummary(jobs));
    const p=panel('Jobs'), bar=node('div',undefined,'controls');
    bar.append(select('State',[['ALL','All states'],...Array.from(new Set(['RUNNING','PENDING',...(jobs||[]).map(j=>j.state),...(queueFilter==='ALL'?[]:[queueFilter])])).map(s=>[s,s.slice(0,1)+s.slice(1).toLowerCase()])],queueFilter,v=>{queueFilter=v;}));
    const partitions=new Set([...partitionLabels.keys(),...(jobs||[]).map(j=>j.partition||'Unreported')]);
    if(queuePartition!=='ALL') partitions.add(queuePartition);
    bar.append(select('Node type',[['ALL','All node types'],...Array.from(partitions,p=>[p,p])],queuePartition,v=>{queuePartition=v;}));
    p.append(bar);
    if (jobs) queueTable(p,jobs.filter(x=>(queueFilter==='ALL'||x.state===queueFilter) && (queuePartition==='ALL'||(x.partition||'Unreported')===queuePartition)),false);
    p.append(observations('queue')); out.append(p);
  } else {
    const p=panel('Schedule'), bar=node('div',undefined,'controls');
    bar.append(button('Agenda',()=>{mode='agenda';},mode==='agenda'),button('Month',()=>{mode='month';},mode==='month'),select('Show',[['open','Open entries'],['week','Deadlines in next 7 days'],['all','All entries']],calFilter,v=>{calFilter=v;}));
    p.append(bar);
    const rows = !events ? [] : calFilter==='week' ? upcoming(events) : events.filter(e=>calFilter==='all'||e.status==='open');
    if (events && mode==='month') renderMonth(p,rows);
    if (events && mode==='agenda') agenda(p,rows,'No matching calendar entries.');
    p.append(observations('calendar')); out.append(p);
  }
  if (focusIndex >= 0) out.querySelectorAll('button,select,a')[focusIndex]?.focus({preventScroll:true});
  byId('notice').textContent = requestFailed ? 'Could not refresh. Showing the last data received.' : refreshMessage;
}
async function load(manual=false) {
  if (local && !labLocal.active()) return;
  if (busy) return;
  const version=pageVersion;
  busy=true; byId('refresh').disabled=true;
  if (page==='overview'||page==='decisions') void loadDecisions();
  try {
    if (!local && manual && page!=='supply') {
      const scope=page==='overview'?'all':page;
      const r=await api('/api/refresh/'+scope,{method:'POST',signal:AbortSignal.timeout(15000)});
      if(!r.ok) throw Error('Refresh request failed');
      refreshMessage='Refresh requested from the lab.';
    }
    if(page==='supply') await loadStock();
    if(page==='overview') {try{await loadStock();}catch{stockLoaded=false;}}
    if (version!==pageVersion) return;
    if(page!=='supply' && page!=='decisions'){
      const res=await api('/api/views/'+page+(local&&manual?'?refresh=1':''),{cache:'no-store',signal:AbortSignal.timeout(15000)});
      if(!res.ok) throw Error('Read failed');
      const data=await res.json();
      if(version!==pageVersion)return;
      Object.assign(state,data);
    }
    requestFailed=false;
    if(local && manual) refreshMessage='Updated '+new Date().toLocaleTimeString();
    const watched=page==='overview'?['queue','calendar']:[page];
    if (!local && refreshMessage && watched.every(f=>!state[f]?.pending) && (page!=='overview'||!Object.values(state.summary||{}).some(x=>x?.pending))) refreshMessage='Latest observation received.';
  } catch { requestFailed=true; }
  finally { if(version===pageVersion){busy=false; byId('refresh').disabled=false; render();} }
}
let pageVersion=0;
function openPage() {
  pageVersion++;
  busy=requestFailed=false;
  const title={...appTitles,overview:'Lab overview',queue:'Job queue',calendar:'Lab calendar'}[page];
  document.querySelector('[aria-current=page]')?.removeAttribute('aria-current');
  document.querySelector('[data-page="'+page+'"]')?.setAttribute('aria-current','page');
  document.title=title+' · Research Lab';
  byId('title').textContent=title;
  byId('notice').textContent='';
  byId('date').textContent=new Date().toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric',year:'numeric'});
  byId('refresh').onclick=()=>load(true);
  load();
}
if (local) labLocal.start();
else openPage();
setInterval(()=>{if(!document.hidden && (['queue','calendar','overview','decisions'].includes(page)||state[page]?.pending)) load();},20000);
