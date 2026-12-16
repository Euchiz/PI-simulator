const feeds = ['queue','calendar','agents','knowledge','data','bookshelf'];
const headers = {'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'};
const json = (data,status=200) => Response.json(data,{status,headers});
const schema = {
  agents: ['id','kind','status','seen','role','state'],
  knowledge: ['id','kind','parent','title','status','detail','setting','author','card','review','source'],
  data: ['id','study_name','accession','subset','location','tags','samples','status_line','verified','usage','updated_by'],
  bookshelf: ['id','title','aliases','authors','year','doi','status','summary','tags','card'],
  queue: ['id','name','partition','agent','state','elapsed','limit','reason'],
  calendar: ['id','title','on_date','at_time','tz','owner','kind','status']
};

async function read(bucket, key) {
  const obj = await bucket.get(key);
  return obj ? await obj.json() : null;
}
function validSnapshot(feed, s) {
  if (!s || s.version !== 1 || typeof s.at !== 'string' || !Number.isFinite(Date.parse(s.at))) return false;
  if (!Array.isArray(s.rows) || s.rows.length > 20000 || typeof s.ack !== 'string' || s.ack.length > 64) return false;
  return s.rows.every(row => {
    if (!row || typeof row !== 'object') return false;
    let fields = schema[feed];
    if (feed==='bookshelf' && Object.hasOwn(row,'kind')) fields=[...fields,'kind'];
    // The outgoing relay may submit its final pre-cutover snapshot.
    if (feed==='queue' && !Object.hasOwn(row,'partition')) fields=fields.map(k=>k==='partition'?'user':k);
    return Object.keys(row).length===fields.length && fields.every(k=>
      typeof row[k]==='string' && row[k].length <= (k==='card'?98304:k==='kind'?120:16384));
  });
}
async function save(bucket, feed, s) {
  const key = 'snap/' + feed;
  const count = feed==='knowledge' ? s.rows.filter(r=>r.kind==='aim' && r.review).length : feed==='agents' ? s.rows.filter(r=>r.status==='LIVE'||(r.seen && Date.parse(s.at)-Date.parse(r.seen)<21600000)).length : s.rows.length;
  const customMetadata={at:s.at,count:String(count),ack:s.ack};
  for (let attempt = 0; attempt < 3; attempt++) {
    const prior = await bucket.get(key);
    if (prior) {
      const old = await prior.json();
      if (Date.parse(old.at) > Date.parse(s.at)) return json({error:'Older observation'},409);
      if (old.at === s.at && old.ack && !s.ack) s.ack = old.ack;
    }
    const onlyIf = prior ? {etagMatches:prior.etag} : {etagDoesNotMatch:'*'};
    if (await bucket.put(key,JSON.stringify(s),{onlyIf,customMetadata})) return json({at:s.at,count:s.rows.length,ack:s.ack});
  }
  return json({error:'Concurrent upload. Retry.'},409);
}
async function requestRefresh(bucket, feed) {
  const key = 'request/' + feed;
  for (let attempt = 0; attempt < 3; attempt++) {
    const [prior,snap] = await Promise.all([bucket.get(key),read(bucket,'snap/' + feed)]);
    const pending = prior && await prior.json();
    if (pending && pending.id !== snap?.ack) return pending;
    const next = {id:crypto.randomUUID(),after:snap?.at || '',requestedAt:new Date().toISOString()};
    const onlyIf = prior ? {etagMatches:prior.etag} : {etagDoesNotMatch:'*'};
    if (await bucket.put(key,JSON.stringify(next),{onlyIf})) return next;
  }
  throw Error('Refresh contention');
}
export default {async fetch(req,env) {
  const url = new URL(req.url);
  const path = url.pathname;
  if (path==='/api/decisions' || path.startsWith('/api/decisions/') || path==='/api/sync/decisions') return decisionRoute(req,env,url);
  if (path==='/api/supply' || path.startsWith('/api/supply/')) return supplyRoute(req,env,url);
  if (req.method === 'GET' && ['/','/supply',...feeds.map(f=>'/'+f),...Object.keys(assets).map(f=>'/'+f)].includes(path)) {
    const file = path.includes('.') ? path.slice(1) : 'index.html';
    const mime = {'index.html':'text/html','portal.js':'text/javascript','inventory.js':'text/javascript','apps.js':'text/javascript','visuals.js':'text/javascript','aim-map.js':'text/javascript','portal.css':'text/css'}[file];
    return new Response(assets[file], {headers:{...headers,'Content-Type':mime+'; charset=utf-8','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'"}});
  }
  const bucket = env.BUCKET;
  if ((path === '/api/state' || path.startsWith('/api/views/')) && req.method === 'GET') {
    const result = {};
    const view = path.startsWith('/api/views/') ? path.slice('/api/views/'.length) : '';
    const requested = view==='overview' ? ['queue','calendar'] : view==='agents' ? ['agents','queue'] : view ? [view] : url.searchParams.get('feeds')?.split(',') || ['queue','calendar'];
    if(requested.some(f=>!feeds.includes(f))) return json({error:'Unknown feed'},400);
    await Promise.all([...new Set(requested)].map(async feed => {
      const [snapshot,refresh] = await Promise.all([read(bucket,'snap/'+feed),read(bucket,'request/'+feed)]);
      result[feed] = {snapshot, pending:refresh && refresh.id !== snapshot?.ack ? refresh : null};
    }));
    if(view==='overview'||url.searchParams.has('overview')){
      result.summary={};
      await Promise.all(['agents','knowledge'].map(async feed=>{
        const [head,r]=await Promise.all([bucket.head('snap/'+feed),read(bucket,'request/'+feed)]);
        const m=head?.customMetadata;
        result.summary[feed]=m?{count:Number(m.count),at:m.at,pending:!!r && r.id!==m.ack}:null;
      }));
    }
    return json(result);
  }
  if ((path === '/api/refresh'||path.startsWith('/api/refresh/')) && req.method === 'POST') {
    if (!req.headers.get('oai-authenticated-user-id') || req.headers.get('Origin') !== url.origin) return json({error:'Signed-in same-site request required'},403);
    const scope = path.startsWith('/api/refresh/') ? path.slice('/api/refresh/'.length) : url.searchParams.get('feed');
    if (!(scope === 'all' || feeds.includes(scope))) return json({error:'Unknown feed'},400);
    await Promise.all((scope === 'all' ? ['queue','calendar','agents','knowledge'] : [scope]).map(f => requestRefresh(bucket,f)));
    return json({requested:scope},202);
  }
  if (path.startsWith('/api/sync/')) {
    // Dispatch admits only the owner or an authenticated service on this private Site.
    if (req.headers.has('Origin') || req.headers.has('oai-authenticated-user-id')) return json({error:'Service access required'},403);
    if (path === '/api/sync/requests' && req.method === 'GET') {
      const entries = await Promise.all(feeds.map(async feed => {
        const [r,s] = await Promise.all([read(bucket,'request/'+feed),bucket.head('snap/'+feed)]);
        return [feed,{request:r,exists:!!s}];
      }));
      return json(Object.fromEntries(entries));
    }
    const feed = path.slice('/api/sync/'.length);
    if (feeds.includes(feed) && req.method === 'PUT') {
      const body = await req.text();
      if (body.length > 8000000) return json({error:'Too large'},413);
      let s;
      try { s = JSON.parse(body); } catch { return json({error:'Invalid JSON'},400); }
      const digest = typeof s?.digest === 'string' && /^[a-f0-9]{64}$/.test(s.digest) ? s.digest : '';
      if(s && !('rows' in s) && digest){
        const prior = await read(bucket,'snap/'+feed);
        if(!prior || prior.digest!==digest) return json({error:'Full snapshot needed'},409);
        s.rows=prior.rows;
      }
      if (!validSnapshot(feed,s)) return json({error:'Invalid snapshot'},400);
      return save(bucket,feed,{version:1,at:s.at,rows:s.rows,ack:s.ack,digest});
    }
  }
  return json({error:'Unknown route'},404);
}};
