import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import worker from '../dist/server/index.js';
test('inventory Save, retry, conflicting edits, ordered mirror feed and read-only access',async()=>{
 const sql=new DatabaseSync(':memory:');sql.exec(readFileSync('drizzle/0000_supply_rack.sql','utf8'));
 function statement(q,params=[]){
   const p=sql.prepare(q);
   return {bind:(...values)=>statement(q,values),first:async()=>p.get(...params),all:async()=>({results:p.all(...params)})};
 }
 const env={DB:{prepare:q=>statement(q)}},origin='https://pilot.invalid';
 const api=(path,options)=>worker.fetch(new Request(origin+path,options),env);
 const save=(cmd,headers={Origin:origin,'oai-authenticated-user-id':'bench-user'})=>api('/api/supply',{method:'POST',headers,body:JSON.stringify(cmd)});
 const base={operation:crypto.randomUUID(),itemId:'test-item',lotId:'test-lot',action:'create',name:'Bench fixture',category:'Fixture',unit:'boxes',threshold:'1',label:'A',location:'Test shelf',expiry:'',amount:'2.250'};
 assert.equal((await save(base,{})).status,403);
 const first=await (await save(base)).json();assert.equal(first.item.lots[0].balance,2250);
 assert.deepEqual(await (await save(base)).json(),first);
 const use={...base,action:'use',amount:'1.125',operation:crypto.randomUUID()};
 const results=await Promise.all([save(use),save(use)]);
 assert.deepEqual(await results[0].json(),await results[1].json());
 const restock={...base,action:'restock',amount:'1',operation:crypto.randomUUID()};
 const another={...restock,operation:crypto.randomUUID()};
 await Promise.all([save(restock),save(another)]);
 assert.equal((await save({...use,operation:crypto.randomUUID(),amount:'5'})).status,409);
 assert.equal((await save({...base,action:'edit',expectedRevision:1,operation:crypto.randomUUID()})).status,409);
 const changes=await(await api('/api/supply/changes?after=1')).json();
 assert.equal(changes.changes.length,3);assert.equal(changes.changes.at(-1).item.lots[0].balance,3125);
 const snap=await(await api('/api/supply')).json();assert.equal(snap.items.length,1);assert.equal(snap.revision,4);
 const add={...base,action:'add-lot',lotId:'second',operation:crypto.randomUUID(),amount:'0'};await save(add);
 const edit={...base,action:'edit',operation:crypto.randomUUID(),expectedRevision:5,category:'General'};assert.equal((await save(edit)).status,200);
 assert.equal((await save({...base,action:'archive',lotId:'second',expectedRevision:6,operation:crypto.randomUUID()})).status,200);
 assert.equal((await(await api('/api/supply/history?item=test-item')).json()).length,7);
 for(const route of ['agents','knowledge','data','supply','bookshelf'])assert.equal((await api('/'+route)).status,200);
 sql.close();
});

test('portal and agent share order revisions, receipt creates one lot, reorders preserve stock',async()=>{
  const sql=new DatabaseSync(':memory:');
  sql.exec(readFileSync('drizzle/0000_supply_rack.sql','utf8'));
  function statement(q,params=[]){
    const p=sql.prepare(q);
    return {bind:(...values)=>statement(q,values),first:async()=>p.get(...params),all:async()=>({results:p.all(...params)})};
  }
  const env={DB:{prepare:q=>statement(q)}}, origin='https://pilot.invalid';
  const browser={Origin:origin,'oai-authenticated-user-id':'bench-user'};
  const post=(data,relay=false,headers=relay?{}:browser)=>worker.fetch(
    new Request(origin+(relay?'/api/supply/orders':'/api/supply'),{
      method:relay?'PUT':'POST',headers,body:JSON.stringify(data)
    }),env);
  const action=(action,version,extra={})=>({
    operation:crypto.randomUUID(),agent:'tester',action,orderVersion:version,
    itemId:'boxes',orderId:'first',...extra
  });
  const plan=action('plan',0,{newItem:true,amount:'2',unit:'boxes',name:'Supplies',vendor:'A'});
  assert.equal((await post(plan,true,browser)).status,403);
  assert.equal((await post(action('use',0),true)).status,400);
  assert.equal((await post({...plan,amount:'0'},true)).status,400);
  const planned=await (await post(plan,true)).json();
  assert.deepEqual(planned.item.lots,[]);
  assert.deepEqual(await (await post(plan,true)).json(),planned);
  assert.equal((await post(action('receive',1))).status,409);
  const edit=action('edit-order',1,{amount:'2.125',vendor:'B'});
  assert.equal((await post(edit)).status,200);
  assert.equal((await post(action('ordered',1),true)).status,409);
  assert.equal((await post(action('ordered',2),true)).status,200);
  const delivery=action('receive',3,{location:'Shelf',label:'A',expiry:''});
  const saved=await (await post(delivery)).json();
  assert.equal(saved.item.lots[0].balance,2125);
  assert.equal(saved.item.orders[0].status,'received');
  assert.deepEqual(await (await post(delivery)).json(),saved);
  assert.equal((await post({...delivery,operation:crypto.randomUUID()},true)).status,409);
  const repeat=await (await post(action('plan',0,{orderId:'next',amount:'6'}))).json();
  assert.deepEqual(repeat.item.lots,saved.item.lots);
  assert.equal((await post(action('cancel-order',1,{orderId:'next'}),true)).status,200);
  assert.equal((await post(action('ordered',2,{orderId:'next'}))).status,409);
  sql.close();
});
