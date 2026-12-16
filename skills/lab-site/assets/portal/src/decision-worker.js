const decisionId = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;

async function decisionRoute(req, env, url) {
  if (url.pathname === '/api/decisions' && req.method === 'GET') {
    const {results} = await env.DB.prepare(
      'SELECT id, agent, requested_at, question FROM decision_request WHERE cleared_at IS NULL ORDER BY requested_at DESC, id'
    ).all();
    return json({requests: results});
  }
  if (url.pathname === '/api/sync/decisions' && req.method === 'PUT') {
    if (req.headers.has('Origin') || req.headers.has('oai-authenticated-user-id')) return json({error:'Service access required'},403);
    const body = await req.text();
    if (body.length > 50000) return json({error:'Too large'},413);
    let rows;
    try { rows = JSON.parse(body); } catch { return json({error:'Invalid JSON'},400); }
    if (!Array.isArray(rows) || !rows.length || rows.length > 25 || !rows.every(r =>
      r && typeof r.id === 'string' && decisionId.test(r.id) &&
      typeof r.agent === 'string' && /^[a-z0-9-]{1,50}$/.test(r.agent) &&
      typeof r.question === 'string' && r.question.trim() && [...r.question].length <= 240 && !/[\r\n]/.test(r.question) &&
      typeof r.requested_at === 'string' && Number.isFinite(Date.parse(r.requested_at))
    )) return json({error:'Invalid decision request'},400);
    const insert = env.DB.prepare('INSERT INTO decision_request (id, agent, requested_at, question) VALUES (?,?,?,?) ON CONFLICT(id) DO NOTHING');
    await env.DB.batch(rows.map(r => insert.bind(r.id, r.agent, new Date(r.requested_at).toISOString(), r.question)));
    return json({accepted:rows.map(r=>r.id)});
  }
  const id = url.pathname.slice('/api/decisions/'.length);
  if (decisionId.test(id) && req.method === 'POST') {
    if (req.headers.get('Origin') !== url.origin || !req.headers.get('oai-authenticated-user-id')) return json({error:'Signed-in same-site request required'},403);
    await env.DB.prepare('UPDATE decision_request SET cleared_at=? WHERE id=? AND cleared_at IS NULL')
      .bind(new Date().toISOString(),id).run();
    return json({cleared:id});
  }
  return json({error:'Unknown decision route'},404);
}
