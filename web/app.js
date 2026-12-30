'use strict';
const $ = selector => document.querySelector(selector);
const stages = ['Saved', 'Submitted', 'Closed'];
let jobs=[], current='Saved', visible=[], token, selected;
function element(tag, text, parent) {
  const node=document.createElement(tag);
  node.textContent=text;
  parent.append(node);
  return node;
}
async function refresh() {
  try {
    const response=await fetch('/jobs');
    if (!response.ok) throw Error();
    const data=await response.json();
    jobs=data.jobs;
    token=data.token;
    $('#mode').textContent=data.demo?'Demo • Fictional jobs':'Private • Local database';
    render();
  } catch { $('#message').textContent='Unable to load jobs. Check the local server and refresh.'; }
}
function render() {
  $('nav').replaceChildren();
  for (const name of stages) {
    const button=element('button',name,$('nav'));
    element('b',jobs.filter(j=>j.stage===name).length,button);
    button.setAttribute('aria-pressed',name===current);
    button.onclick=()=>{current=name; render();};
  }
  $('#heading').textContent=current+' roles';
  const q=$('#q').value.trim().toLowerCase();
  const filter=$('#filter').selectedIndex;
  visible=jobs.filter(j=>j.stage===current && [j.title,j.company,j.location].join(' ').toLowerCase().includes(q)
    && (!filter || (filter===1 ? j.action==='Verify'||j.score==null : j.score!=null)));
  if (!$('#sort').selectedIndex) visible.sort((a,b)=>(b.score??-1)-(a.score??-1));
  $('#message').textContent=visible.length ? visible.length+' shown · Scores estimate fit, not hiring odds.' :
    jobs.length?'No matches in this view.':'No results yet. Run a search or send tracker rows, then refresh.';
  $('#list').replaceChildren();
  for (const j of visible) {
    const row=element('article','',$('#list'));
    const label=element('div','',row);
    element('strong',j.title||'Untitled role',label);
    element('span',[j.company,j.location].filter(Boolean).join(' · '),label);
    const score=element('div','',row);
    element('b',j.score==null?'Unscored':j.score+' / 10',score);
    element('em',j.method||'Partial listing',score);
    const decision=element('div',j.action,row);
    element('span',j.event,decision);
    element('button','View details',row).onclick=()=>openJob(j);
  }
}
function openJob(j) {
  selected=j;
  $('#company').textContent=j.company;
  $('h2').textContent=j.title;
  $('#details').replaceChildren();
  for (const [label,value] of Object.entries({'Location':j.location,'Pay':j.salary,
    'Pay check':j.pay_status,'Sponsorship':j.visa,'Listing evidence':j.visa_evidence,
    'Match':j.matched,'Gaps':j.gaps,'First seen':j.first_seen?.slice(0,10)})){
    if(value) element('p',label+' · '+value,$('#details'));
  }
  $('#stage').value=j.stage;
  $('#notes').value=j.note;
  $('#error').textContent='';
  $('a').hidden=!/^https:\/\//i.test(j.url);
  $('a').href=$('a').hidden?'#':j.url;
  $('dialog').showModal();
}
$('form').onsubmit=async event=>{
  event.preventDefault();
  const change={url:selected.url,stage:$('#stage').value,note:$('#notes').value};
  try {
    const result=await fetch('/status',{method:'POST',headers:{'Content-Type':'application/json','X-Board':token},body:JSON.stringify(change)});
    if(!result.ok) throw Error();
    $('dialog').close();
    current=change.stage;
    await refresh();
  } catch { $('#error').textContent='Unable to save. Refresh the board and retry.'; }
};
$('#cancel').onclick=()=>$('dialog').close();
$('#refresh').onclick=refresh;
for (const field of ['#q','#filter','#sort']) $(field).oninput=render;
$('#csv').onclick=()=>{
  const cols=['company','title','location','url','stage','score','method','action','salary','visa','note'];
  const quote=value=>'"'+String(value??'').replace(/^\s*[=+\-@]/,m=>"'"+m).replaceAll('"','""')+'"';
  const text=[cols.join(','),...visible.map(j=>cols.map(k=>quote(j[k])).join(','))].join('\r\n');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob(['\ufeff',text],{type:'text/csv'}));
  link.download=current+'.csv';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
refresh();
