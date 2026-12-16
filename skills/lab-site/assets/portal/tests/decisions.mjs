import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import worker from '../dist/server/index.js';

test('two requests, manual clear, replay, and browser/service boundaries',async()=>{
  const db=new DatabaseSync(':memory:');
  db.exec(readFileSync('drizzle/0001_decision_request.sql','utf8'));
  function statement(sql, values=[]) {
    const prepared=db.prepare(sql);
    return {bind:(...args)=>statement(sql,args),run:()=>prepared.run(...values),
      all:()=>({results:prepared.all(...values)})};
  }
  const env={DB:{prepare:statement,batch:batch=>batch.map(s=>s.run())}};
  const origin='https://test.invalid';
  const browser={Origin:origin,'oai-authenticated-user-id':'owner'};
  const api=(path, options)=>worker.fetch(new Request(origin+path,options), env);
  const a={id:crypto.randomUUID(),agent:'agent-a',question:'Approve option A?',requested_at:new Date().toISOString()};
  const b={...a,id:crypto.randomUUID(),agent:'agent-b'};
  const put=(rows,headers={})=>api('/api/sync/decisions',{method:'PUT',headers,body:JSON.stringify(rows)});
  const clear=headers=>api('/api/decisions/'+a.id,{method:'POST',headers});
  const list=async()=>(await (await api('/api/decisions')).json()).requests;
  assert.equal((await put([a],browser)).status,403);
  assert.equal((await put([{...a,question:''}])).status,400);
  assert.deepEqual((await (await put([a,b])).json()).accepted,[a.id,b.id]);
  assert.equal((await list()).length,2);
  assert.equal((await clear({})).status,403);
  assert.equal((await clear({...browser,Origin:'https://elsewhere.invalid'})).status,403);
  assert.equal((await clear(browser)).status,200);
  assert.equal((await clear(browser)).status,200);
  await put([a,b]);
  assert.deepEqual(await list(),[b]);
  db.close();
});
