function svgElement(tag, attrs) {
  const el = document.createElementNS('http://www.w3.org/2000/svg',tag);
  for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value);
  return el;
}
function queueSummary(jobs) {
  const box=panel('Queue snapshot');
  if (!jobs) { box.append(node('p','Waiting for a scheduler observation.','empty')); return box; }
  const byPartition=new Map(Array.from(partitionLabels.keys(),key=>[key,[]]));
  for(const job of jobs){
    const partition=job.partition||'Unreported';
    if(!byPartition.has(partition))byPartition.set(partition,[]);
    byPartition.get(partition).push(job);
  }
  if (!byPartition.size) { box.append(node('p','No jobs in the queue.','empty')); return box; }
  const plots=node('div',undefined,'queue-charts');
  for(const [partition,items] of byPartition){
    const name=partitionLabels.get(partition)||'Partition';
    plots.append(partitionChart(items,partition,name));
  }
  box.append(plots);return box;
}
function partitionChart(jobs,partition,name){
  const states=new Map([['RUNNING',0],['PENDING',0]]), agents=new Map();
  for (const job of jobs) {
    states.set(job.state,(states.get(job.state)||0)+1);
    const who=job.agent||'Unrecorded'; agents.set(who,(agents.get(who)||0)+1);
  }
  const grid=node('section',undefined,'partition-chart'),heading=node('h3',name);
  heading.append(node('span',partition,'tag'));
  grid.append(heading);grid.setAttribute('aria-label',name+' job summary');
  const composition=node('div',undefined,'composition');
  const ring=svgElement('svg',{viewBox:'0 0 128 128','aria-hidden':'true',class:'queue-ring'});
  const arc={cx:64,cy:64,r:50,fill:'none','stroke-width':13,pathLength:100};
  ring.append(svgElement('circle',{...arc,stroke:'#e0eae5'}));
  const legend=node('div',undefined,'chart-legend');
  let offset=0;
  for (const [label,n] of states) {
    const part=jobs.length?100*n/jobs.length:0;
    const tone=label==='RUNNING'?'running':label==='PENDING'?'pending':'other';
    if (part) ring.append(svgElement('circle',{...arc,class:'stroke-'+tone,'stroke-dasharray':part+' '+(100-part),'stroke-dashoffset':-offset,transform:'rotate(-90 64 64)'}));
    offset+=part;
    const b=node('button',undefined,'legend-item');b.type='button';
    b.setAttribute('aria-pressed',String(queueFilter===label && queuePartition===partition));
    b.setAttribute('aria-label','Filter '+partition+' '+label.toLowerCase()+' jobs, '+n);
    b.onclick=()=>{
      const reset=queueFilter===label && queuePartition===partition;
      queuePartition=reset?'ALL':partition;
      queueFilter=reset?'ALL':label;
      render();
    };
    b.append(node('span',undefined,'swatch '+tone),node('span',label.toLowerCase().replaceAll('_',' ')),node('strong',n));
    legend.append(b);
  }
  const center=svgElement('text',{x:64,y:64,'text-anchor':'middle',class:'ring-total'});center.textContent=jobs.length;
  const caption=svgElement('text',{x:64,y:85,'text-anchor':'middle',class:'ring-caption'});caption.textContent=jobs.length===1?'job':'jobs';
  ring.append(center,caption);composition.setAttribute('aria-label',jobs.length+' jobs by state');composition.append(ring,legend);
  const ranking=node('section',undefined,'ranking');ranking.append(node('h4','Top submitting agents'));
  const top=[...agents.entries()].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,5);
  for (const [who,count] of top) {
    const row=node('div',undefined,'rank-row');
    const plot=svgElement('svg',{viewBox:'0 0 100 7',preserveAspectRatio:'none','aria-hidden':'true'});
    plot.append(svgElement('rect',{width:100,height:7,fill:'#e2ece8'}),svgElement('rect',{width:100*count/top[0][1],height:7,fill:'#377484'}));
    row.append(node('span',who),plot,node('strong',count));ranking.append(row);
  }
  if (!top.length) ranking.append(node('p','No jobs in this partition.','empty'));
  grid.append(composition,ranking);return grid;
}

let dataSort='study_name', sortDirection=1;
const openedDatasets=new Set();
function datasetTable(target,rows) {
  if(!rows.length){target.append(node('p','No matching datasets.','empty'));return;}
  const columns=[['study_name','Study'],['accession','Accession'],['subset','Subset'],['verified','Verification'],['updated_by','Responsible agent']];
  const box=node('div',undefined,'tablebox dataset-box');box.tabIndex=0;box.setAttribute('role','region');box.setAttribute('aria-label','Scrollable dataset catalog');
  const table=node('table',undefined,'dataset-table');table.setAttribute('aria-label','Datasets');
  const tr=table.createTHead().insertRow(),body=table.createTBody(),headButtons=new Map();
  for(const [field,title] of columns) {
    const th=node('th');th.scope='col';
    const b=node('button',title);b.type='button';b.onclick=()=>{
      sortDirection=dataSort===field?-sortDirection:1;dataSort=field;paint();
    };
    headButtons.set(field,{th,b,title});th.append(b);tr.append(th);
  }
  function paint() {
    for(const [key,{th,b,title}] of headButtons){
      if(key===dataSort)th.setAttribute('aria-sort',sortDirection===1?'ascending':'descending');else th.removeAttribute('aria-sort');
      b.textContent=title+(key===dataSort?(sortDirection===1?' ↑':' ↓'):'');
    }
    body.replaceChildren();
    const sorted=[...rows].sort((a,b)=>sortDirection*((a[dataSort]||'').localeCompare(b[dataSort]||'',undefined,{numeric:true}) || a.id.localeCompare(b.id)));
    for (const r of sorted) {
      const row=body.insertRow(),name=row.insertCell(),trigger=node('button',r.study_name||r.id,'study-trigger');trigger.type='button';
      name.append(trigger,node('small',r.id,'meta'));row.insertCell().textContent=r.accession||'—';row.insertCell().textContent=r.subset||'—';
      row.insertCell().append(node('span',r.verified==='1'?'Verified':'Unverified','tag '+(r.verified==='1'?'running':'')));
      row.insertCell().textContent=r.updated_by||'—';
      const detail=body.insertRow();detail.className='dataset-detail';detail.id='dataset-'+r.id;
      const cell=detail.insertCell();cell.colSpan=columns.length;
      for(const [key,label] of Object.entries({location:'Storage location',tags:'Tags',samples:'Samples',status_line:'Status',usage:'Usage'}))labeled(cell,label,r[key]);
      const toggle=open=>{detail.hidden=!open;trigger.setAttribute('aria-expanded',String(open));};
      trigger.setAttribute('aria-controls',detail.id);toggle(openedDatasets.has(r.id));
      trigger.onclick=()=>{if(detail.hidden)openedDatasets.add(r.id);else openedDatasets.delete(r.id);toggle(openedDatasets.has(r.id));};
    }
  }
  paint();box.append(table);target.append(box);
}

const expandedShelves=new Set();
const publicationTypes=new Map([['article','Articles'],['preprint','Preprints'],['protocol','Protocols'],['report','Reports'],['white paper','White papers']]);
function openPaper(r,opener) {
  const dialog=node('dialog',undefined,'paper-dialog'),close=node('button','Close');
  const title=node('h2',r.title||r.id);title.id='paper-title';dialog.setAttribute('aria-labelledby',title.id);
  const bar=node('div',undefined,'section-head');bar.append(node('span',r.kind||'Paper','tag'),close);
  close.onclick=()=>dialog.close();dialog.addEventListener('close',()=>{dialog.remove();if(opener.isConnected)opener.focus();},{once:true});
  dialog.append(bar,title);
  for(const [key,label] of Object.entries({authors:'Authors',year:'Year',status:'Availability',aliases:'Aliases',tags:'Topics',summary:'Summary'})) labeled(dialog,label,r[key]);
  if(r.doi)dialog.append(anchor(r.doi,'https://doi.org/'+encodeURI(r.doi),'link'));
  textCard(dialog,'Paper card',r.card);
  document.body.append(dialog);dialog.showModal();
}
function bookShelves(target,rows) {
  if(!rows.length){target.append(node('p','No matching papers.','empty'));return;}
  const groups=new Map();
  for(const r of rows) {
    const type=r.kind?.trim().toLowerCase()||'uncategorized';
    if(!groups.has(type))groups.set(type,[]);
    groups.get(type).push(r);
  }
  const keys=[...publicationTypes.keys(),...Array.from(groups.keys()).filter(k=>!publicationTypes.has(k)).sort()];
  for(const key of keys) {
    const books=groups.get(key);if(!books)continue;
    books.sort((a,b)=>(Number(b.year)||0)-(Number(a.year)||0)||a.title.localeCompare(b.title));
    const section=node('section',undefined,'book-shelf'),header=node('div',undefined,'section-head');
    const name=publicationTypes.get(key)||key.charAt(0).toUpperCase()+key.slice(1);
    const heading=node('h3',name);heading.append(node('span',String(books.length),'shelf-count'));header.append(heading);
    const rack=node('div',undefined,'books');let more;
    function show() {
      const all=expandedShelves.has(key)||!!directorySearch.trim();
      rack.replaceChildren();
      for(const r of (all?books:books.slice(0,5))){
        const cover=node('button',undefined,'book-cover');cover.type='button';cover.onclick=()=>openPaper(r,cover);
        const top=node('span',r.year||'Year unknown','book-year');
        const availability=node('span',r.status==='wanted'?'Wanted':r.status==='have'?'In collection':r.status||'Unknown','book-status');top.append(availability);
        cover.append(top,node('strong',r.title||r.id,'book-title'),node('small',r.authors||'','book-authors'));
        cover.title=r.title;cover.setAttribute('aria-label',[r.title,r.year,availability.textContent].filter(Boolean).join(', '));
        rack.append(cover);
      }
      if(more){more.textContent=all?'Show fewer':'Show all '+books.length;more.setAttribute('aria-expanded',String(all));}
    }
    if(books.length>5&&!directorySearch.trim()){
      more=node('button');more.onclick=()=>{if(expandedShelves.has(key))expandedShelves.delete(key);else expandedShelves.add(key);show();};header.append(more);
    }
    section.dataset.kind=key;section.append(header,rack);target.append(section);show();
  }
}
