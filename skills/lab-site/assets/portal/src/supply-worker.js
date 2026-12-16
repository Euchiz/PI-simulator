const inventoryLatest = 'SELECT e.rev,e.item_id,e.record FROM supply_event e WHERE e.rev=(SELECT MAX(s.rev) FROM supply_event s WHERE s.item_id=e.item_id) ORDER BY e.item_id';
const supplyId = /^[a-z0-9][a-z0-9-]{0,79}$/;
class SupplyError extends Error {
  constructor(message,status=400){super(message);this.status=status;}
}
function requiredText(x,label,max=160,optional=false){
  if(typeof x!=='string' || x.trim().length>max || (!optional && !x.trim())) throw new SupplyError('Check '+label+'.');
  return x.trim();
}
function quantity(x,label){
  if(typeof x!=='string' || !/^\d{1,9}(?:\.\d{1,3})?$/.test(x)) throw new SupplyError('Enter '+label+' with up to three decimal places.');
  return Math.round(Number(x)*1000);
}
function lotFields(x){
  const expiry=requiredText(x.expiry,'expiry',10,true);
  if(expiry && (!/^\d{4}-\d\d-\d\d$/.test(expiry) || !Number.isFinite(Date.parse(expiry)) || new Date(expiry).toISOString().slice(0,10)!==expiry)) throw new SupplyError('Check the expiry date.');
  return {label:requiredText(x.label,'lot label',120,true),location:requiredText(x.location,'location'),expiry};
}
function applySupply(cmd,old){
  if(!supplyId.test(cmd.itemId) || typeof cmd.itemId!=='string') throw new SupplyError('Invalid item ID.');
  const item=old ? JSON.parse(old.record) : null;
  if (orderActions.has(cmd.action)) return applyOrder(cmd,item);
  if(cmd.action==='create' && item) throw new SupplyError('This item ID already exists.',409);
  if(cmd.action!=='create' && !item) throw new SupplyError('Item could not be found.',404);
  const metadata=['edit','archive'].includes(cmd.action);
  if(metadata && cmd.expectedRevision!==old.rev) throw new SupplyError('This item changed. Refresh and review the current record before saving.',409);
  if(cmd.action==='create' || cmd.action==='edit'){
    const fields={name:requiredText(cmd.name,'item name'),category:requiredText(cmd.category,'category',120,true),threshold:cmd.threshold===''?null:quantity(cmd.threshold,'the reorder level')};
    if(item) Object.assign(item,fields);
    else return {...fields,id:cmd.itemId,unit:requiredText(cmd.unit,'unit',32),lots:[newLot(cmd)]};
  }
  if(cmd.action==='add-lot'){
    if(item.lots.some(x=>x.id===cmd.lotId)) throw new SupplyError('Lot ID already exists.',409);
    item.lots.push(newLot(cmd)); return item;
  }
  const lot=item.lots.find(x=>x.id===cmd.lotId);
  if(!lot || lot.archived) throw new SupplyError('Select an active lot.',409);
  if(cmd.action==='edit') Object.assign(lot,lotFields(cmd));
  else if(cmd.action==='archive'){
    if(lot.balance!==0) throw new SupplyError('Use or move remaining stock before archiving.',409);
    lot.archived=true;
  } else if(['use','restock'].includes(cmd.action)){
    const delta=quantity(cmd.amount,'the stock change');
    if(delta<=0) throw new SupplyError('The stock change must be positive.');
    const balance=lot.balance+(cmd.action==='use'?-delta:delta);
    if(balance<0 || !Number.isSafeInteger(balance)) throw new SupplyError('Change exceeds the available quantity or supported range.',409);
    lot.balance=balance;
  } else throw new SupplyError('Unknown stock action.');
  return item;
}
function newLot(cmd){
  if(typeof cmd.lotId!=='string'||!supplyId.test(cmd.lotId)) throw new SupplyError('Invalid lot ID.');
  return {...lotFields(cmd),id:cmd.lotId,balance:quantity(cmd.amount,'opening quantity'),archived:false};
}
async function saveInventory(db,cmd,actor){
  if(!cmd || typeof cmd.operation!=='string' || !/^[a-zA-Z0-9-]{16,80}$/.test(cmd.operation)) throw new SupplyError('Missing operation ID.');
  const request=JSON.stringify(cmd,Object.keys(cmd).sort());
  const lookup=()=>db.prepare('SELECT rev,request,actor,record FROM supply_event WHERE operation=?').bind(cmd.operation).first();
  for(let i=0;i<6;i++){
    const previous=await lookup();
    if(previous){
      if(previous.request!==request || previous.actor!==actor) throw new SupplyError('Operation ID was already used.',409);
      return {revision:previous.rev,item:JSON.parse(previous.record)};
    }
    const old=await db.prepare('SELECT rev,record FROM supply_event WHERE item_id=? ORDER BY rev DESC LIMIT 1').bind(String(cmd.itemId)).first();
    let item;
    try { item=applySupply(cmd,old); } catch(err) {
      if(await lookup()) continue;
      throw err;
    }
    // One SQLite statement commits the new balance, audit record, revision and retry receipt.
    const write=await db.prepare('INSERT INTO supply_event(operation,item_id,actor,at,action,request,record) SELECT ?,?,?,?,?,?,? WHERE COALESCE((SELECT MAX(rev) FROM supply_event WHERE item_id=?),0)=? ON CONFLICT(operation) DO NOTHING RETURNING rev')
      .bind(cmd.operation,item.id,actor,new Date().toISOString(),cmd.action,request,JSON.stringify(item),item.id,old?.rev||0).first();
    if(write) return {revision:write.rev,item};
  }
  throw new SupplyError('Inventory is busy. Retry Save.',409);
}
async function supplyRoute(req,env,url){
  if(req.method==='GET' && url.pathname==='/api/supply'){
    const {results}=await env.DB.prepare(inventoryLatest).all();
    return json({version:1,revision:results.reduce((n,r)=>Math.max(n,r.rev),0),items:results.map(r=>({...JSON.parse(r.record),revision:r.rev}))});
  }
  if(req.method==='GET' && (url.pathname==='/api/supply/changes'||/^\/api\/supply\/changes\/\d+$/.test(url.pathname))){
    const cursor=Number(url.pathname.split('/')[4]||url.searchParams.get('after')||0);
    if(!Number.isSafeInteger(cursor)||cursor<0) return json({error:'Invalid cursor'},400);
    const {results}=await env.DB.prepare('SELECT rev,record,action,at FROM supply_event WHERE rev>? ORDER BY rev LIMIT 100').bind(cursor).all();
    return json({version:1,changes:results.map(r=>({revision:r.rev,item:JSON.parse(r.record),action:r.action,at:r.at}))});
  }
  if(req.method==='GET' && (url.pathname==='/api/supply/history'||url.pathname.startsWith('/api/supply/history/'))){
    const id=url.pathname.split('/')[4]||url.searchParams.get('item')||'';
    const {results}=await env.DB.prepare('SELECT rev,action,at,actor,request FROM supply_event WHERE item_id=? ORDER BY rev DESC LIMIT 30').bind(id).all();
    return json(results.map(r=>({revision:r.rev,action:r.action,at:r.at,actor:r.actor,amount:JSON.parse(r.request).amount||''})));
  }
  const relay = req.method==='PUT' && url.pathname==='/api/supply/orders';
  if (relay || (req.method==='POST' && url.pathname==='/api/supply')) {
    let actor = req.headers.get('oai-authenticated-user-id');
    if (relay) {
      if (req.headers.has('Origin') || req.headers.has('oai-authenticated-user-id')) return json({error:'Service access required'},403);
    } else if (!actor || req.headers.get('Origin')!==url.origin) return json({error:'Sign in to save inventory.'},403);
    const raw=await req.text();
    if(raw.length>5000) return json({error:'Form too large.'},413);
    try {
      const cmd=JSON.parse(raw);
      if (relay) {
        if (!orderActions.has(cmd?.action) || typeof cmd.agent!=='string' || !/^[a-z0-9-]{1,50}$/.test(cmd.agent)) {
          throw new SupplyError('Invalid agent order operation.');
        }
        actor='lab/'+cmd.agent;
      }
      return json(await saveInventory(env.DB,cmd,actor));
    }
    catch(e){if(e instanceof SyntaxError || e instanceof SupplyError) return json({error:e.message},e.status||400);throw e;}
  }
  return json({error:'Unknown inventory route'},404);
}
