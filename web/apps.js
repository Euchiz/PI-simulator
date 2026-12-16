const appTitles={agents:'Agents',knowledge:'Knowledge map',data:'Data store',bookshelf:'Bookshelf',supply:'Supply rack'};
function labeled(parent,label,value){
  if(!value) return;
  const p=node('p');p.append(node('strong',label+' · '),document.createTextNode(value));parent.append(p);
}
function textCard(parent,title,body){
  if(!body) return;
  const d=node('details');d.append(node('summary',title),node('pre',body,'cardtext'));parent.append(d);
}
function directoryRows(target,rows,feed){
  const term=(directorySearch||'').toLowerCase().trim();
  const fields={bookshelf:['title','aliases','authors','year','doi','tags','kind'],agents:['id','kind','role','status'],data:['id','study_name','accession','subset','tags','samples','usage','location']};
  const filtered=rows.filter(r=>fields[feed].some(k=>r[k]?.toLowerCase().includes(term)) && !(feed==='agents' && query.get('scope')==='recent' && !isRecentAgent(r)) && !(feed==='bookshelf' && directoryFilter==='wanted' && r.status!=='wanted'));
  target.replaceChildren(node('p',filtered.length+' of '+rows.length+' records','meta'));
  if(feed==='data'){datasetTable(target,filtered);return;}
  if(feed==='bookshelf'){bookShelves(target,filtered);return;}
  for(const r of filtered){
    const d=node('details'),head=node('summary',r.id);
    if(r.status)head.append(node('span',r.status,'tag'));
    d.append(head);labeled(d,'Agent type',r.kind);labeled(d,'Role',r.role);labeled(d,'Observed state',r.state);
    labeled(d,'Last activity',r.seen?new Date(r.seen).toLocaleString():'Unknown');
    const jobs=state.queue?.snapshot?.rows?.filter(j=>j.agent===r.id)||[];
    labeled(d,'Jobs in current snapshot',jobs.map(j=>j.id+' '+j.name).join(', ')||'None attributed');
    target.append(d);
  }
}
function isRecentAgent(r){
  return r.status==='LIVE' || (!!r.seen && Date.now()-Date.parse(r.seen)<6*3600000);
}
let directorySearch='',directoryFilter=new URLSearchParams(location.search).get('scope')||'all';
function appDirectory(feed){
  const rows=state[feed]?.snapshot?.rows,p=panel(appTitles[feed]);
  if(rows){
    const bar=node('div',undefined,'controls'), search=node('input');
    search.type='search';search.value=directorySearch;search.placeholder='Search '+appTitles[feed].toLowerCase();search.setAttribute('aria-label',search.placeholder);bar.append(search);
    const body=node('div',undefined,feed==='knowledge'?'tree':'records');
    const paint=()=>feed==='knowledge'?mapRows(body,rows):directoryRows(body,rows,feed);
    search.oninput=()=>{directorySearch=search.value;paint();};
    if(feed==='bookshelf'||feed==='knowledge')bar.append(select('Show',feed==='bookshelf'?[['all','All papers'],['wanted','Wanted']]:[['all','All aims and claims'],['review','Awaiting review']],directoryFilter,v=>{directoryFilter=v;}));
    p.append(bar,body);paint();
  }
  p.append(observations(feed));return p;
}
