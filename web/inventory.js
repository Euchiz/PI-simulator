let stockItems=[],stockLoaded=false,stockRevision=0,stockDraft=null,stockMessage='',savingStock=false,stockSearch='';
let stockLow=new URLSearchParams(location.search).get('scope')==='low';
const changesShown=new Map();
const expandedStock=new Set();
const amountText=n=>String(n/1000);
const stockTotal=item=>item.lots.reduce((n,l)=>n+(l.archived?0:l.balance),0);
const isLow=item=>item.threshold!==null && stockTotal(item)<=item.threshold;
async function loadStock(){
  const r=await api('/api/supply',{cache:'no-store',signal:AbortSignal.timeout(15000)});
  if(!r.ok)throw Error('Inventory could not be loaded');
  const data=await r.json();
  if (data.revision < stockRevision) return;
  stockItems=data.items;
  stockRevision=data.revision;
  stockLoaded=true;
}
function beginStock(action,item,lot){
  if(stockDraft && !confirm('Discard your current inventory draft?'))return;
  const fresh=action==='create'||action==='add-lot';
  stockDraft={action,operation:crypto.randomUUID(),itemId:item?.id||crypto.randomUUID(),lotId:fresh?crypto.randomUUID():lot?.id,expectedRevision:item?.revision||0,name:item?.name||'',unit:item?.unit||'',category:item?.category||'',threshold:item?.threshold!=null?amountText(item.threshold):'',label:fresh?'':lot?.label||'',location:fresh?'':lot?.location||'',expiry:fresh?'':lot?.expiry||'',amount:fresh?'0':'',locked:false};
  stockMessage='';render();document.querySelector('#stock-form input, #stock-form .save')?.focus();
}
async function submitStock(form){
  if(savingStock||!form.reportValidity()) return;
  savingStock=true;stockDraft.locked=true;stockMessage='Saving…';render();
  const {locked,...cmd}=stockDraft;
  try{
    const r=await api('/api/supply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cmd),signal:AbortSignal.timeout(15000)});
    const result=await r.json();
    if(!r.ok){
      stockMessage=result.error||'Could not save.';
      if(r.status<500){
        stockDraft.locked=false;stockDraft.operation=crypto.randomUUID();
        if(r.status===409 && !orderLabels[cmd.action]){await loadStock();stockDraft.conflict=local||cmd.action==='edit'||cmd.action==='archive';}
      }
      if (r.status===409 && orderLabels[cmd.action]) {
        stockDraft=null;
        await loadStock().catch(()=>{ stockMessage+=' Refresh to reload orders.'; });
      }
      return;
    }
    stockDraft=null;
    const item={...result.item,revision:result.revision};
    if (!stockItems.some(i=>i.id===item.id && i.revision>item.revision)) {
      stockItems=stockItems.filter(i=>i.id!==item.id).concat(item);
    }
    stockRevision=Math.max(stockRevision,item.revision);
    changesShown.delete(item.id);
    stockMessage=orderLabels[cmd.action] && cmd.action!=='receive' ? 'Saved · '+item.name : 'Saved · '+item.name+' · '+amountText(stockTotal(item))+' '+item.unit+' on hand.';
  }catch{stockMessage='Save outcome is unknown. Retry Save to check the same transaction.';}
  finally{savingStock=false;render();}
}
function stockForm(){
  const d=stockDraft, form=node('form');form.id='stock-form';
  const names={...orderLabels,create:'New item and first lot','add-lot':'Add lot',edit:'Edit item and lot',use:'Use stock',restock:'Restock',archive:'Archive empty lot'};
  form.append(node('h2',names[d.action]),node('p',orderLabels[d.action]?'':[d.name,d.label,d.location].filter(Boolean).join(' · '),'fine'));
  const fields=node('div',undefined,'gridform');
  function input(key,label,attrs={}){
    const wrapper=node('label',label),el=node('input');
    Object.assign(el,attrs);el.value=d[key]||'';el.disabled=d.locked||savingStock;
    el.oninput=()=>{d[key]=el.value;};wrapper.append(el);fields.append(wrapper);
  }
  if (orderLabels[d.action]) orderFormFields(d,form,fields,input);
  if(['create','edit'].includes(d.action)){
    input('name','Item name',{required:true,maxLength:160});
    if(d.action==='create') input('unit','Unit',{required:true,placeholder:'e.g. boxes',maxLength:32});
    input('category','Category',{maxLength:120});input('threshold','Reorder at or below',{inputMode:'decimal',placeholder:'Optional'});
  }
  if(['create','edit','add-lot'].includes(d.action)){
    input('label','Lot label',{maxLength:120});input('location','Storage location',{required:true,maxLength:160});input('expiry','Expiry date',{type:'date'});
  }
  if(['create','add-lot','use','restock'].includes(d.action))input('amount',['create','add-lot'].includes(d.action)?'Opening quantity':'Quantity ('+d.unit+')',{required:true,inputMode:'decimal'});
  form.append(fields);
  if(d.conflict){
    const current=stockItems.find(i=>i.id===d.itemId),currentLot=current?.lots.find(l=>l.id===d.lotId);
    form.append(node('p','Current record · '+[current?.name,current?.category,currentLot?.label,currentLot?.location,currentLot?.expiry,currentLot?amountText(currentLot.balance)+' '+current.unit:'',current?'reorder '+(current.threshold==null?'unset':amountText(current.threshold)):''].filter(Boolean).join(' · '),'editerr'));
    if((currentLot&&!currentLot.archived)||d.action==='add-lot'){const review=node('button','Use current revision with my draft');review.type='button';review.onclick=()=>{d.expectedRevision=current.revision;delete d.conflict;render();};form.append(review);}
  }
  const bar=node('div',undefined,'rackactions'),save=node('button',savingStock?'Saving…':d.locked?'Retry Save':'Save','save');
  save.type='submit';save.disabled=savingStock||!!d.conflict;
  const cancel=node('button','Cancel');cancel.type='button';cancel.disabled=savingStock;
  cancel.onclick=()=>{if(confirm('Discard this draft?')){stockDraft=null;stockMessage='';render();}};
  bar.append(save,cancel);form.append(bar);form.onsubmit=e=>{e.preventDefault();submitStock(form);};
  return form;
}
function stockAction(parent,label,fn){
  const btn=node('button',label);btn.disabled=!!stockDraft||savingStock;btn.onclick=fn;parent.append(btn);
}
function inventoryRecords(body){
  body.replaceChildren();
  const term=stockSearch.trim().toLowerCase();
  const list=stockItems.filter(i=>i.lots.length && (!stockLow||isLow(i)) && [i.name,i.category,i.id,...i.lots.flatMap(l=>[l.label,l.location])].some(t=>t.toLowerCase().includes(term))).sort((a,b)=>a.name.localeCompare(b.name));
  if(!list.length){body.append(node('p',stockLoaded?(stockItems.length?'No matching supplies.':'The rack is empty. Add your first item to record stock.'):'Loading inventory…','empty'));return;}
  const header=node('div',undefined,'stock-columns stock-head');
  header.setAttribute('aria-hidden','true');
  for(const label of ['Item','Location','On hand','Actions'])header.append(node('span',label));
  body.append(header);
  for(const item of list) body.append(stockRow(item,term));
}

function stockRow(item,term){
  const wrapper=node('article',undefined,'stock-entry');
  const row=node('div',undefined,'stock-columns stock-row');
  const heading=node('h3'),toggle=node('button',undefined,'stock-toggle');
  const arrow=node('span','▸','stock-arrow');arrow.setAttribute('aria-hidden','true');
  toggle.append(arrow,node('span',item.name));heading.append(toggle);
  const activeLots=item.lots.filter(l=>!l.archived);
  const locations=[...new Set(activeLots.map(l=>l.location))];
  const match=term && activeLots.find(l=>[l.location,l.label].some(v=>v.toLowerCase().includes(term)));
  const first=match?match.location:locations[0];
  const location=node('div',first||'No active lots','stock-location');
  if(locations.length>1)location.append(node('small',' +'+(locations.length-1)+' more','stock-extra'));
  location.title=locations.join(' · ');
  const quantity=node('div',undefined,'stock-quantity');
  quantity.append(node('strong',amountText(stockTotal(item))+' '+item.unit));
  if(isLow(item))quantity.append(node('span','Low stock','stock-low'));
  const actions=node('div',undefined,'rackactions stock-quick');
  actions.setAttribute('role','group');actions.setAttribute('aria-label','Stock actions for '+item.name);
  const detail=node('div',undefined,'stock-details');detail.id='stock-detail-'+item.id;
  toggle.setAttribute('aria-controls',detail.id);
  function expand(open){
    toggle.setAttribute('aria-expanded',String(open));detail.hidden=!open;
    if(open){
      expandedStock.add(item.id);
      if(!detail.hasChildNodes())stockDetails(detail,item,activeLots.length);
    }else expandedStock.delete(item.id);
  }
  if(activeLots.length===1){
    stockAction(actions,'Use',()=>beginStock('use',item,activeLots[0]));
    stockAction(actions,'Restock',()=>beginStock('restock',item,activeLots[0]));
  }else if(activeLots.length){
    stockAction(actions,'Choose lot',()=>{
      expand(true);
      const selected=match||activeLots[0];
      detail.querySelector('[data-lot-id="'+CSS.escape(selected.id)+'"] button')?.focus();
    });
  }else stockAction(actions,'Add lot',()=>beginStock('add-lot',item));
  toggle.onclick=()=>expand(detail.hidden);
  row.append(heading,location,quantity,actions);wrapper.append(row,detail);
  expand(expandedStock.has(item.id));return wrapper;
}

function stockDetails(detail,item,activeCount){
  const metadata=[item.category,item.threshold===null?'':'Reorder level '+amountText(item.threshold)+' '+item.unit].filter(Boolean);
  if(metadata.length)detail.append(node('p',metadata.join(' · '),'fine'));
  for(const lot of item.lots){
    const line=node('div',undefined,'stock-lot'),info=node('div');
    line.dataset.lotId=lot.id;
    info.append(node('strong',lot.label||'Unlabeled lot'),node('small',[lot.location,lot.expiry?'Expires '+lot.expiry:'',amountText(lot.balance)+' '+item.unit,lot.archived?'Archived':''].filter(Boolean).join(' · '),'meta'));
    line.append(info);
    if(!lot.archived){
      const bar=node('div',undefined,'rackactions');bar.setAttribute('role','group');
      bar.setAttribute('aria-label',[item.name,lot.label||'Unlabeled lot',lot.location].join(' · '));
      if(activeCount>1){
        stockAction(bar,'Use',()=>beginStock('use',item,lot));
        stockAction(bar,'Restock',()=>beginStock('restock',item,lot));
      }
      stockAction(bar,'Edit',()=>beginStock('edit',item,lot));
      if(lot.balance===0)stockAction(bar,'Archive',()=>beginStock('archive',item,lot));
      line.append(bar);
    }
    detail.append(line);
  }
  const bar=node('div',undefined,'rackactions');
  stockAction(bar,'Plan order',()=>openOrder('plan',item));
  if(activeCount)stockAction(bar,'Add lot',()=>beginStock('add-lot',item));
  stockAction(bar,changesShown.has(item.id)?'Hide history':'History',async()=>{
    try{
      if(changesShown.has(item.id))changesShown.delete(item.id);
      else{
        const r=await api('/api/supply/history/'+encodeURIComponent(item.id));if(!r.ok)throw Error();
        changesShown.set(item.id,await r.json());
      }
    }catch{stockMessage='Could not load history.';}
    render();
  });
  detail.append(bar);
  for(const h of changesShown.get(item.id)||[]) detail.append(node('p',[h.action,h.amount,new Date(h.at).toLocaleString(),'revision '+h.revision,'by '+h.actor].filter(Boolean).join(' · '),'fine'));
}
function inventoryView(){
  const wrapper=node('div'),p=panel(local?'In stock · local inventory':'In stock · web inventory'),tools=node('div',undefined,'controls');
  const entries=stockItems.flatMap(item=>(item.orders||[]).map(order=>({item,order})));
  const orderTime=o=>o.receivedAt || o.orderedAt || o.plannedAt;
  entries.sort((a,b)=>orderTime(b.order).localeCompare(orderTime(a.order)));
  const pending=entries.filter(e=>['planned','ordered'].includes(e.order.status)).length;
  const tabs=node('div',undefined,'rack-tabs');
  for (const [key,label] of [['stock','In stock'],['orders','Order sheet · '+pending]]) {
    const btn=button(label,()=>{rackPage=key;stockMessage='';},rackPage===key);
    btn.disabled=!!stockDraft;
    tabs.append(btn);
  }
  wrapper.append(tabs);
  if (rackPage==='orders') {
    wrapper.append(orderSheet(entries));
    return wrapper;
  }
  const add=node('button','Add item','save');add.onclick=()=>beginStock('create');add.disabled=!!stockDraft;
  const search=node('input');search.type='search';search.placeholder='Find an item, lot or location';search.setAttribute('aria-label',search.placeholder);search.value=stockSearch;
  const body=node('div',undefined,'stock-list');search.oninput=()=>{stockSearch=search.value;inventoryRecords(body);};
  tools.append(add,search,select('Show',[['all','All stock'],['low','Low stock']],stockLow?'low':'all',v=>{stockLow=v==='low';}));
  p.append(tools,node('p',stockMessage||('Inventory revision '+stockRevision),'minihelp'));if(stockDraft)p.append(stockForm());
  inventoryRecords(body);p.append(body);wrapper.append(p);return wrapper;
}
window.addEventListener('beforeunload',e=>{if(stockDraft){e.preventDefault();e.returnValue='';}});

let rackPage = new URLSearchParams(location.search).get('scope')==='orders' ? 'orders' : 'stock';
const orderLabels = {
  plan:'Plan an order', 'edit-order':'Edit order', ordered:'Mark ordered',
  receive:'Receive delivery', 'cancel-order':'Cancel order'
};
function openOrder(action,item,order) {
  if (stockDraft || savingStock) return;
  rackPage='orders';
  const draft = {
    action, operation:crypto.randomUUID(), itemId:item?.id || crypto.randomUUID(),
    orderId:order?.id || crypto.randomUUID(), orderVersion:order?.version,
    newItem:!item, locked:false
  };
  if(local) draft.expectedRevision=item?.revision||0;
  if (action==='plan' || action==='edit-order') {
    Object.assign(draft,{
      amount:order ? amountText(order.amount) : '1', vendor:order?.vendor || '',
      catalog:order?.catalog || '', note:order?.note || ''
    });
    if (!item || (action==='edit-order' && !item.lots.length && item.orders.length===1)) {
      draft.name=item?.name || '';
      draft.unit=item?.unit || '';
    }
  }
  if (action==='receive') {
    draft.label='';
    draft.expiry='';
    draft.location='';
  }
  stockDraft=draft;
  stockMessage='';
  render();
  document.querySelector('#stock-form input, #stock-form .save')?.focus();
}
function orderFormFields(d,form,fields,input) {
  const item=stockItems.find(i=>i.id===d.itemId);
  const order=item?.orders?.find(o=>o.id===d.orderId);
  if (d.action==='plan') {
    const label=node('label','Supply'), choose=node('select');
    choose.disabled=d.locked;
    choose.append(new Option('New item',''));
    for(const i of stockItems.filter(i=>i.lots.length || i.orders?.some(o=>o.status!=='cancelled')).sort((a,b)=>a.name.localeCompare(b.name))) {
      choose.append(new Option(i.name+' · '+i.unit,i.id));
    }
    choose.value=item?.id || '';
    choose.onchange=()=>{
      d.newItem=!choose.value;
      d.itemId=choose.value || crypto.randomUUID();
      if(local) d.expectedRevision=stockItems.find(i=>i.id===d.itemId)?.revision||0;
      if (d.newItem) { d.name=''; d.unit=''; }
      else { delete d.name; delete d.unit; }
      render();
    };
    label.append(choose);
    fields.append(label);
  }
  if (item) {
    const size=order ? amountText(order.amount)+' '+item.unit : 'Order in '+item.unit;
    form.append(node('p',[item.name,size,order?.vendor,order?.catalog].filter(Boolean).join(' · ')));
  }
  if (d.action==='plan' || d.action==='edit-order') {
    if ('name' in d) {
      input('name','Item name',{required:true,maxLength:160});
      input('unit','Unit',{required:true,maxLength:32,placeholder:'e.g. boxes'});
    }
    input('amount','Quantity',{required:true,inputMode:'decimal'});
    input('vendor','Vendor',{maxLength:160});
    input('catalog','Catalog number',{maxLength:120});
    input('note','Notes',{maxLength:500,placeholder:'Pack size, price or PO'});
  } else if (d.action==='receive') {
    input('location','Storage location',{required:true,maxLength:160});
    input('label','Lot label',{maxLength:120});
    input('expiry','Expiry date',{type:'date'});
    form.append(node('p','Save adds the full quantity as a new lot.','fine'));
  } else if (d.action==='ordered') {
    form.append(node('p','Save records a purchase you already made.','fine'));
  } else {
    form.append(node('p','Save removes this line from the open order sheet.','fine'));
  }
}
function orderSheet(entries) {
  const box=panel(local?'Order sheet · local inventory':'Order sheet · web inventory');
  const add=node('button','Plan order','save');
  add.onclick=()=>openOrder('plan');
  add.disabled=!!stockDraft || !stockLoaded;
  box.querySelector('.section-head').append(add);
  if (stockMessage) box.append(node('p',stockMessage,'minihelp'));
  if (stockDraft) box.append(stockForm());
  if (!stockLoaded) {
    box.append(node('p','Waiting for inventory…','empty'));
    return box;
  }
  const groups=[['planned','Planning to order'],['ordered','Awaiting delivery'],['received','Received']];
  for (const [status,title] of groups) {
    const lines=entries.filter(e=>e.order.status===status);
    const done=status==='received';
    const section=node(done?'details':'section',undefined,'order-group '+status);
    section.append(node(done?'summary':'h3',title+' · '+lines.length));
    if (!lines.length) section.append(node('p','No items here.','fine'));
    for (const {item,order} of lines) {
      const row=node('article',undefined,'order-line');
      const info=node('div'), actions=node('div',undefined,'rackactions');
      const date=new Date(order.receivedAt || order.orderedAt || order.plannedAt);
      const stamp=({received:'Received',ordered:'Ordered',planned:'Added'})[status]+' '+date.toLocaleDateString();
      info.append(node('strong',item.name),node('small',[order.vendor,order.catalog,stamp].filter(Boolean).join(' · '),'meta'));
      if (order.note) info.append(node('p',order.note,'fine'));
      if (!done) {
        const action=status==='planned'?'ordered':'receive';
        stockAction(actions,status==='planned'?'Mark ordered':'Receive',()=>openOrder(action,item,order));
        stockAction(actions,'Edit',()=>openOrder('edit-order',item,order));
        stockAction(actions,'Cancel order',()=>openOrder('cancel-order',item,order));
      } else {
        const lot=item.lots.find(l=>l.id===order.id);
        actions.append(node('small',[lot?.label,lot?.location].filter(Boolean).join(' · '),'meta'));
      }
      row.append(info,node('strong',amountText(order.amount)+' '+item.unit),actions);
      section.append(row);
    }
    box.append(section);
  }
  return box;
}
