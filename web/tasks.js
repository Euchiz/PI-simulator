'use strict';
let showClosed=false;
function taskPanel() {
  const box=panel('Lab tasks'), rows=state.tasks?.snapshot?.rows||[];
  const add=node('button','New task','save');
  const toggle=button(showClosed?'Open only':'Include history',()=>{showClosed=!showClosed;});
  box.querySelector('.section-head').append(toggle,add);
  const form=node('form');
  form.id='task-form';
  const feedback=node('p','','warn');
  feedback.setAttribute('role','status');
  box.append(form,feedback);
  function edit(action, row={}) {
    form.replaceChildren(node('h3',action==='new task'?'New task':action[0].toUpperCase()+action.slice(1)+' · '+row.title));
    const fields=node('div',undefined,'gridform');
    const keys=action==='new task' ? [['title','Title',160],['desc','Description',1000],['priority','Priority',30]]
      : action==='finish'?[['note','Completion note',500]]:[];
    for (const [name,label,maxLength] of keys) {
      const field=node('label',label);
      field.append(Object.assign(node('input'),{name,maxLength,required:['title','desc'].includes(name)}));
      fields.append(field);
    }
    const save=node('button','Save','save'), cancel=node('button','Cancel'), actions=node('div',undefined,'rackactions');
    cancel.type='button';
    cancel.onclick=()=>{feedback.textContent='';form.replaceChildren();};
    actions.append(save,cancel);
    form.append(fields,actions);
    form.scrollIntoView({block:'nearest'});
    (form.querySelector('input')||save).focus();
    form.onsubmit=async e=>{
      e.preventDefault();
      const data={...Object.fromEntries(new FormData(form)),action,id:row.id};
      save.disabled=true;
      try {
        const r=await api('/api/tasks',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify(data),signal:AbortSignal.timeout(15000)});
        if (!r.ok) { feedback.textContent=(await r.json()).error;return; }
        await load();
      } catch {feedback.textContent='Check the task list before retrying.';}
      finally {save.disabled=false;}
    };
  }
  add.onclick=()=>edit('new task');
  const visible=rows.filter(r=>showClosed || ['open','taken'].includes(r.status));
  if (!visible.length) box.append(node('p','No tasks in this view.','empty'));
  for (const row of visible) {
    const line=node('article',undefined,'task-row');
    line.append(node('strong','#'+row.id+' · '+row.title),
      node('p',[row.status,row.taken_by,row.priority,row.created_by && 'Created by '+row.created_by].filter(Boolean).join(' · '),'meta'),
      node('p',row.description));
    if (row.note) line.append(node('p',row.note,'fine'));
    const actions=node('div',undefined,'rackactions');
    for (const action of row.status==='open'?['take','finish']:row.status==='taken'?['release','finish']:[]) {
      const btn=node('button',action[0].toUpperCase()+action.slice(1));
      btn.onclick=()=>edit(action,row);
      actions.append(btn);
    }
    line.append(actions);box.append(line);
  }
  return box;
}
