import test from 'node:test';
import assert from 'node:assert/strict';
import worker from '../dist/server/index.js';
class Bucket {
  entries = new Map();
  async get(k){return this.entries.get(k) || null;}
  async head(k){return this.get(k);}
  async put(k,v,{onlyIf}={}) {
    const old=this.entries.get(k);
    if (onlyIf && ((old && onlyIf.etagDoesNotMatch==='*') || (onlyIf.etagMatches && old?.etag!==onlyIf.etagMatches))) return null;
    const entry={etag:crypto.randomUUID(),json:async()=>JSON.parse(v)};
    this.entries.set(k,entry); return entry;
  }
}
test('pages, role boundaries, refresh, older observations and empty snapshots',async()=>{
 const env={BUCKET:new Bucket()}, origin='https://pilot.invalid';
 const api=(p,opts)=>worker.fetch(new Request(origin+p,opts),env);
 for(const p of ['/','/calendar','/queue','/portal.css','/portal.js']) assert.equal((await api(p)).status,200);
 const url='/api/refresh?feed=all', browser={Origin:origin,'oai-authenticated-user-id':'owner'};
 assert.equal((await api(url,{method:'POST'})).status,403);
 assert.equal((await api(url,{method:'POST',headers:browser})).status,202);
 const requests=await (await api('/api/sync/requests')).json();
 assert.ok(requests.queue.request.id);
 await api(url,{method:'POST',headers:browser});
 const again=await (await api('/api/sync/requests')).json();
 assert.equal(again.queue.request.id,requests.queue.request.id);
 const update={at:'2026-12-08T02:00:00Z',ack:requests.queue.request.id,version:1,rows:[]};
 const put=(headers={},payload=update)=>api('/api/sync/queue',{method:'PUT',headers,body:JSON.stringify(payload)});
 assert.equal((await put(browser)).status,403);
 assert.equal((await put()).status,200);
 const state=await (await api('/api/state')).json();
 assert.equal(state.queue.pending,null); assert.deepEqual(state.queue.snapshot.rows,[]); assert.ok(state.calendar.pending);
 assert.equal((await put({},{...update,at:'2026-01-01T00:00:00Z'})).status,409);
 assert.equal((await put({},{...update,rows:[{rogue:'field'}]})).status,400);
});

test('bookshelf accepts both existing and categorized records and rejects unrelated fields',async()=>{
  const env={BUCKET:new Bucket()};
  const row=Object.fromEntries(['id','title','aliases','authors','year','doi','status','summary','tags','card'].map(k=>[k,'']));
  const upload=record=>worker.fetch(new Request('https://pilot.invalid/api/sync/bookshelf',{
    method:'PUT',body:JSON.stringify({version:1,at:new Date().toISOString(),ack:'',rows:[record]})
  }),env);
  assert.equal((await upload(row)).status,200);
  assert.equal((await upload({...row,kind:'preprint'})).status,200);
  assert.equal((await upload({...row,extra:'irrelevant'})).status,400);
});

test('queue accepts local partitions and the previous collector format during cutover',async()=>{
  const env={BUCKET:new Bucket()};
  const job={id:'42',name:'test',agent:'lab',state:'PENDING',elapsed:'0:00',limit:'1:00',reason:'Priority'};
  const put=row=>worker.fetch(new Request('https://pilot.invalid/api/sync/queue',{method:'PUT',body:JSON.stringify({version:1,at:new Date().toISOString(),ack:'',rows:[row]})}),env);
  assert.equal((await put({...job,user:'test'})).status,200);
  for(const partition of ['accelerator','general']) {
    assert.equal((await put({...job,partition})).status,200);
    const live=await (await worker.fetch(new Request('https://pilot.invalid/api/views/queue'),env)).json();
    assert.equal(live.queue.snapshot.rows[0].partition,partition);
  }
});
