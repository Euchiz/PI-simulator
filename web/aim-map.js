// Place leaves in successive rows and center each parent between its outermost
// children, using the same left-to-right layout as PI-simulator's lab map.
function layoutAims(aims) {
  const width=218,height=86,xStep=264,yStep=106,margin=16;
  const ids=new Set(aims.map(a=>a.id)),children=new Map(),positions=new Map();
  for(const a of aims){
    if(!children.has(a.parent))children.set(a.parent,[]);
    children.get(a.parent).push(a);
  }
  let cursor=margin;
  function visit(a,depth){
    const kids=children.get(a.id)||[];
    let y=cursor;
    if(kids.length){
      const places=kids.map(k=>visit(k,depth+1));
      y=(places[0]+places.at(-1))/2;
    }else cursor+=yStep;
    positions.set(a.id,{x:margin+depth*xStep,y});
    return y;
  }
  for(const root of aims.filter(a=>!ids.has(a.parent))){visit(root,0);cursor+=16;}
  const points=[...positions.values()];
  return {width,height,positions,w:Math.max(width,...points.map(p=>p.x+width))+margin,h:Math.max(height,...points.map(p=>p.y+height))+margin};
}

let selectedAim=null,aimScale=null;
function mapRows(target,rows) {
  const natural=(a,b)=>a.id.localeCompare(b.id,undefined,{numeric:true});
  const aims=rows.filter(r=>r.kind==='aim').sort(natural), claims=rows.filter(r=>r.kind==='claim');
  const byAim=new Map(aims.map(a=>[a.id,a])),linked=new Map();
  for(const c of claims){
    const id=byAim.has(c.parent)?c.parent:'';
    if(!linked.has(id))linked.set(id,[]);
    linked.get(id).push(c);
  }
  const term=directorySearch.trim().toLowerCase(),review=directoryFilter==='review';
  const matches=r=>!term||[r.id,r.title,r.detail,r.setting,r.status,r.author].some(v=>(v||'').toLowerCase().includes(term));
  const hits=aims.filter(a=>(!review||a.review)&&(matches(a)||(linked.get(a.id)||[]).some(matches)));
  const visible=new Set();
  for(const a of hits){
    let ancestor=a;
    while(ancestor&&!visible.has(ancestor.id)){visible.add(ancestor.id);ancestor=byAim.get(ancestor.parent);}
  }
  const displayed=aims.filter(a=>visible.has(a.id)),unassigned=review?[]:(linked.get('')||[]).filter(matches);
  target.replaceChildren();
  if(!displayed.length&&!unassigned.length){target.append(node('p','No matching aims or claims.','empty'));return;}
  if(!(hits.some(a=>a.id===selectedAim)||(selectedAim===''&&unassigned.length))) selectedAim=hits[0]?.id||'';

  const toolbar=node('div',undefined,'map-toolbar'),chooser=node('select'),jump=node('label','Aim ');
  chooser.setAttribute('aria-label','Choose aim');
  for(const a of displayed)chooser.append(new Option(a.id+' · '+a.title,a.id));
  if(unassigned.length)chooser.append(new Option('Unassigned claims ('+unassigned.length+')',''));
  jump.append(chooser);toolbar.append(jump);
  const frame=node('div',undefined,'map-frame');
  frame.tabIndex=0;frame.setAttribute('role','region');frame.setAttribute('aria-label','Scrollable aim tree');
  const detail=node('section',undefined,'aim-detail');detail.tabIndex=-1;detail.setAttribute('aria-label','Selected aim evidence');
  const layout=layoutAims(displayed);
  const diagram=svgElement('svg',{class:'aim-diagram',viewBox:'0 0 '+layout.w+' '+layout.h,role:'group','aria-label':'Aims connected from parent to child'});
  frame.append(diagram);
  const buttons=new Map();
  for(const a of displayed){
    const p=layout.positions.get(a.parent),q=layout.positions.get(a.id);
    if(!p||!q)continue;
    const x1=p.x+layout.width,y1=p.y+layout.height/2,y2=q.y+layout.height/2,mid=(x1+q.x)/2;
    diagram.append(svgElement('path',{class:'aim-edge','aria-hidden':'true',d:'M '+x1+' '+y1+' C '+mid+' '+y1+' '+mid+' '+y2+' '+q.x+' '+y2}));
  }
  for(const a of displayed){
    const point=layout.positions.get(a.id),fo=svgElement('foreignObject',{x:point.x,y:point.y,width:layout.width,height:layout.height});
    const b=node('button',undefined,'aim-node');
    const heading=node('span',a.id,'aim-id');heading.append(node('small',a.status||'Unknown','verdict'));
    b.append(heading,node('span',a.title,'aim-title'));b.title=a.title;
    b.setAttribute('aria-label','Aim '+a.id+', '+a.title+', '+a.status);
    b.dataset.verdict=a.status;b.onclick=()=>choose(a.id,false);
    buttons.set(a.id,b);fo.append(b);diagram.append(fo);
  }
  function drawDetail(){
    detail.replaceChildren();const a=byAim.get(selectedAim);
    const entries=a?(linked.get(a.id)||[]).filter(c=>matches(a)||matches(c)):unassigned;
    const heading=node('h3',a?'Aim '+a.id+' · '+a.title:'Unassigned claims');
    detail.append(heading);
    if(a){
      detail.append(node('span',a.status,'tag'));
      labeled(detail,'Aim',a.detail);labeled(detail,'Verdict rationale',a.setting);labeled(detail,'Pending review',a.review);
    }
    detail.append(node('h4',entries.length+' '+(entries.length===1?'claim':'claims')));
    for(const r of entries){
      const d=node('details'),summary=node('summary',r.title);
      summary.append(node('span',r.status,'tag'));d.append(summary);
      labeled(d,'Claim',r.id);labeled(d,'Setting',r.setting);labeled(d,'Evidence',r.detail);labeled(d,'Author',r.author);labeled(d,'Source',r.source);
      textCard(d,'Experiment card',r.card);detail.append(d);
    }
  }
  function centerOnAim(){
    const p=layout.positions.get(selectedAim);if(!p)return;
    frame.scrollLeft=(p.x+layout.width/2)*aimScale-frame.clientWidth/2;
    frame.scrollTop=(p.y+layout.height/2)*aimScale-frame.clientHeight/2;
  }
  function choose(id,center){
    selectedAim=id;chooser.value=id;
    for(const [key,b] of buttons)b.setAttribute('aria-pressed',String(key===id));
    drawDetail();if(center)centerOnAim();
  }
  chooser.onchange=()=>choose(chooser.value,true);
  function size(scale){
    aimScale=scale;diagram.setAttribute('width',Math.round(layout.w*scale));diagram.setAttribute('height',Math.round(layout.h*scale));
  }
  function fitScale(){return Math.min(1,frame.clientWidth/layout.w,frame.clientHeight/layout.h);}
  if(displayed.length){
    const zoom=node('div',undefined,'map-zoom');
    for(const [title,label,action] of [
      ['Zoom out','−',()=>{size(Math.max(fitScale(),aimScale/1.25));centerOnAim();}],
      ['Zoom in','+',()=>{size(Math.min(2,aimScale*1.25));centerOnAim();}],
      ['Fit whole tree','Fit',()=>{size(fitScale());frame.scrollTo(0,0);}],
      ['Read selected evidence','Evidence',()=>{detail.focus();detail.scrollIntoView({block:'nearest'});}]
    ]){
      const b=node('button',label);b.title=title;b.setAttribute('aria-label',title);b.onclick=action;zoom.append(b);
    }
    toolbar.append(zoom);
    let drag=null;
    frame.onpointerdown=e=>{
      if(e.pointerType!=='mouse'||e.button!==0||e.target.closest('button'))return;
      drag={x:e.clientX,y:e.clientY,left:frame.scrollLeft,top:frame.scrollTop};frame.setPointerCapture(e.pointerId);
    };
    frame.onpointermove=e=>{if(drag){frame.scrollLeft=drag.left+drag.x-e.clientX;frame.scrollTop=drag.top+drag.y-e.clientY;}};
    frame.onlostpointercapture=()=>{drag=null;};
  }
  target.append(toolbar);if(displayed.length)target.append(frame);target.append(detail);
  choose(selectedAim,false);
  requestAnimationFrame(()=>{
    if(!frame.isConnected)return;
    size(aimScale??Math.max(0.85,fitScale()));centerOnAim();
  });
}
