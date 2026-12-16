'use strict';
// Loaded only on loopback. No credentials in URLs, cookies or persistent storage.
const partitionLabels = new Map();
const labLocal = (() => {
  let token = '', deadline = 0, idle = 0, lastTouch = 0, checking = false;
  const form = document.getElementById('unlock'), code = document.getElementById('code');
  const message = document.getElementById('gate-msg');
  const launch = document.querySelector('meta[name="lab-launch"]');
  if (launch) {
    history.replaceState(null,'',launch.dataset.route);
    launch.remove();
  }
  const channel = typeof BroadcastChannel==='function' ? new BroadcastChannel('lab-updates') : null;

  function forget() {
    ++pageVersion;
    ++decisionLoad;
    for (const key of Object.keys(state)) delete state[key];
    stockItems=[];
    stockLoaded=false;
    stockRevision=0;
    decisionRows=null;
    stockDraft=null;
    changesShown.clear();
    expandedStock.clear();
    stockMessage=stockSearch=directorySearch=decisionNotice='';
    byId('content').replaceChildren();
    byId('notice').textContent='';
  }

  function lock(reason) {
    if (!token) return;
    const auth = token;
    token = '';
    document.querySelectorAll('dialog[open]').forEach(d=>d.close());
    document.body.className = 'locked';
    document.title = 'Local portal';
    forget();
    message.textContent = reason;
    code.value = '';
    code.focus();
    fetch('/api/logout',{method:'POST',headers:{Authorization:auth},keepalive:true}).catch(()=>{});
  }

  async function request(path, options={}) {
    if (!token || !path.startsWith('/api/') || Date.now() >= deadline) {
      lock('Tab locked. Run lab portal --browser to open a new tab.');
      throw Error('Locked');
    }
    const auth = token;
    const r = await fetch(path, {...options, redirect:'error', credentials:'omit',
      headers:{...options.headers, Authorization:auth}});
    if (auth!==token) throw Error('Locked');
    if (r.status===401) lock('Session expired. Run lab portal --browser to open a new tab.');
    if (r.ok && options.method==='POST' && /^\/api\/(supply|tasks|decisions)/.test(path)) {
      channel?.postMessage('changed');
    }
    return r;
  }

  async function verify() {
    if (!token || checking) return;
    checking = true;
    const auth=token;
    try {
      const r = await request('/api/session',{signal:AbortSignal.timeout(4000)});
      if (!r.ok) throw Error();
      if (!document.hidden) document.body.classList.remove('covered');
    } catch {
      if (token===auth) lock('Connection lost. Check lab portal status in your terminal.');
    } finally { checking = false; }
  }

  async function touch(event) {
    if (!event.isTrusted || document.hidden || !token || Date.now()-lastTouch < 10000) return;
    const now = lastTouch = Date.now(), auth = token;
    try {
      const r = await request('/api/activity',{method:'POST',signal:AbortSignal.timeout(4000)});
      if (r.ok && token===auth) deadline = now + idle;
    } catch { await verify(); }
  }

  let lastRoute=location.href;
  function navigate(url, push) {
    if (stockDraft && (savingStock || !confirm('Discard your unsaved inventory draft?'))) {
      if (!push) history.pushState({},'',lastRoute);
      return;
    }
    if (push) history.pushState({},'',url);
    lastRoute=url.href;
    stockDraft=null;
    stockMessage=stockSearch=directorySearch=refreshMessage='';
    query=url.searchParams;
    page=url.pathname.slice(1)||'overview';
    queueFilter=query.get('state')||'ALL';
    queuePartition=query.get('partition')||'ALL';
    directoryFilter=query.get('scope')||'all';
    stockLow=directoryFilter==='low';
    rackPage=directoryFilter==='orders'?'orders':'stock';
    calFilter=query.get('scope')||'open';
    selectedAim=aimScale=null;
    byId('content').replaceChildren();
    document.querySelector('nav a[data-page="'+page+'"]')?.scrollIntoView({block:'nearest',inline:'nearest'});
    window.scrollTo(0,0);
    openPage();
  }

  function start() {
    const nav=document.querySelector('nav');
    for (const key of ['tasks','decisions']) {
      const link=anchor(appTitles[key],'/'+key);
      link.dataset.page=key;
      nav.append(link);
    }
    const end=node('button','Lock tab');
    end.id='lock-tab';
    end.onclick=()=>lock('Tab locked.');
    const actions=node('div');
    actions.id='local-actions';
    byId('refresh').before(actions);
    actions.append(end,byId('refresh'));
    document.querySelector('aside small').textContent='PI-simulator · Local';
    document.addEventListener('click',e=>{
      const a=e.target.closest('a');
      if (!a || !token || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey ||
          a.origin!==location.origin || a.target) return;
      e.preventDefault();
      navigate(new URL(a.href),true);
    });
    window.addEventListener('popstate',()=>{if(token)navigate(new URL(location.href),false);});
    for (const type of ['keydown','pointerdown','wheel','touchstart']) {
      document.addEventListener(type,touch,{passive:true});
    }
    document.addEventListener('visibilitychange',()=>{
      if (!token) return;
      if (document.hidden) document.body.classList.add('covered');
      else void verify();
    });
    window.addEventListener('pagehide',()=>lock('Run lab portal --browser to open a new tab.'));
    setInterval(()=>{if(token && (!document.hidden || Date.now()>=deadline)) void verify();},5000);
    if (channel) channel.onmessage=()=>{
      if (!token) return;
      if (stockDraft || page==='tasks') {
        byId('notice').textContent='Another tab saved changes. Refresh to review them.';
      } else if (['supply','decisions','overview'].includes(page)) void load();
    };
    async function signIn(value) {
      const button=form.querySelector('button');
      button.disabled=true;
      message.textContent='Signing in…';
      try {
        code.value='';
        const r=await fetch('/api/login',{method:'POST',redirect:'error',credentials:'omit',
          headers:{'Content-Type':'application/json'}, body:JSON.stringify({code:value}),
          signal:AbortSignal.timeout(5000)});
        if (!r.ok) {message.textContent='Invalid or expired code. Try a fresh code.';return;}
        const info=await r.json();
        token='Bearer '+info.token;
        idle=1000*info.idle;
        deadline=Date.now()+idle;
        // Reset prior observations before revealing a previously locked tab.
        forget();
        document.body.className=document.hidden?'covered':'';
        navigate(new URL(location.href),false);
      } catch {message.textContent='Connection failed. Check lab portal status.';}
      finally {button.disabled=false;document.body.classList.remove('signing-in');}
    }
    form.onsubmit=e=>{
      e.preventDefault();
      void signIn(code.value.trim());
    };
    if (launch) {
      void signIn(launch.content);
      launch.content='';
    }
  }

  return {start, request, active:()=>!!token};
})();
