'use strict';
const $ = selector => document.querySelector(selector);
const stages = ['Saved', 'Submitted', 'Closed'];
const stageLabel = stage => stage === 'Saved' ? 'Filtered' : stage;
let jobs=[], current='Saved', visible=[], token, selected;
let listings=[], page=0;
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
    $('#tools').hidden=data.demo;
    if(current==='All jobs') {
      const response=await fetch('/listings');
      if(!response.ok) throw Error();
      listings=await response.json();
    }
    const scan=$('#scan'), s=data.scan;
    scan.hidden=!s;
    scan.replaceChildren();
    if (s) {
      element('small','LAST SEARCH',scan);
      for (const [label,count] of [['listings',s.received],['in target locations',s.location],
          ['matching titles there',s.title],['below experience floor',s.below_experience],
          ['to verify',s.verify],['shortlisted',s.shortlisted]]) {
        const item=element('span','',scan);
        element('strong',count.toLocaleString(),item);
        item.append(' '+label);
      }
      if(s.errors) element('span',s.errors+' source errors',scan);
    }
    $('#mode').textContent=data.demo?'Demo • Fictional jobs':'Private • Local database';
    render();
  } catch { $('#message').textContent='Unable to load jobs. Check the local server and refresh.'; }
}
function render() {
  $('nav').replaceChildren();
  for (const name of stages) {
    const button=element('button',stageLabel(name),$('nav'));
    element('b',jobs.filter(j=>j.stage===name).length,button);
    button.setAttribute('aria-pressed',name===current);
    button.onclick=()=>{current=name; page=0; render();};
  }
  const all=current==='All jobs';
  $('#heading').textContent=all?current:stageLabel(current)+' roles';
  $('#browse').setAttribute('aria-pressed',all);
  $('#filter').hidden=$('#sort').hidden=!$('#tools').hidden && all;
  const q=$('#q').value.trim().toLowerCase();
  const filter=$('#filter').selectedIndex;
  visible=(all?listings:jobs).filter(j=>(all||j.stage===current) && [j.title,j.company,j.location].join(' ').toLowerCase().includes(q)
    && (all || !filter || (filter===1 && j.action?.startsWith('Verify'))
        || (filter===2 && j.score!=null) || (filter===3 && j.action==='Read full listing')));
  if (!$('#sort').selectedIndex) visible.sort((a,b)=>(b.score??-1)-(a.score??-1));
  $('#message').textContent=visible.length ? visible.length+' shown · Scores estimate fit, not hiring odds.' :
    jobs.length?'No matches in this view.':'No results yet. Run a search or send tracker rows, then refresh.';
  $('#list').replaceChildren();
  const pages=Math.ceil(visible.length/25);
  page=Math.max(0,Math.min(page,pages-1));
  $('#pages').hidden=!all||pages<2;
  $('#prev').disabled=page===0;
  $('#next').disabled=page>=pages-1;
  $('#page').textContent='Page '+(page+1)+' of '+pages;
  if(all) $('#message').textContent=visible.length.toLocaleString()+' listings · Latest download · 25 per page';
  for (const j of all?visible.slice(page*25,page*25+25):visible) {
    const row=element('article','',$('#list'));
    const label=element('div','',row);
    element('strong',j.title||'Untitled role',label);
    element('span',[j.company,j.location].filter(Boolean).join(' · '),label);
    if(all) {
      row.classList.add('listing');
      element('span',j.action,row);
      if(/^https:\/\//i.test(j.url)) {
        const link=element('a','Open listing ↗',row);
        link.href=j.url;
        link.target='_blank';
        link.rel='noopener noreferrer';
      }
      continue;
    }
    const score=element('div','',row);
    element('b',j.score==null?'Unscored':j.score+' / 10',score);
    element('em',j.method||(j.action?.startsWith('Verify')?'Needs verification':'Partial listing'),score);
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
  const link=$('dialog a');
  link.hidden=!/^https:\/\//i.test(j.url);
  link.href=link.hidden?'#':j.url;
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
for (const field of ['#q','#filter','#sort']) $(field).oninput=()=>{page=0;render();};
$('#browse').onclick=()=>{current='All jobs';page=0;$('#q').value='';refresh();};
for (const id of ['prev','next']) $('#'+id).onclick=()=>{
  page+=id==='next'?1:-1;
  render();
  $('#message').scrollIntoView();
};
$('#csv').onclick=()=>{
  const cols=['company','title','location','url','stage','score','method','action','salary','visa','note'];
  const quote=value=>'"'+String(value??'').replace(/^\s*[=+\-@]/,m=>"'"+m).replaceAll('"','""')+'"';
  const text=[cols.join(','),...visible.map(j=>cols.map(k=>quote(k==='stage'?stageLabel(j[k]):j[k])).join(','))].join('\r\n');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob(['\ufeff',text],{type:'text/csv'}));
  link.download=stageLabel(current)+'.csv';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
refresh();
const prefs=$('#prefs'), feedback=$('#feedback');
const lists=['titles','locations','include_keywords','exclude_keywords','require_visa_in','require_base_in'];
const lines=id=>$('#'+id).value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
const headers=()=>({'Content-Type':'application/json','X-Board':token});
$('#settings').onclick=async()=>{
  try {
    const response=await fetch('/settings',{headers:headers()});
    if(!response.ok) throw Error();
    const s=await response.json();
    for(const key of lists) $('#'+key).value=s[key].join('\n');
    for(const key of ['minimum_score','experience_floor','work_mode','posted_days']) $('#'+key).value=s[key];
    $('#include_unknown_experience').checked=s.include_unknown_experience;
    for(const [currency,scale] of Object.entries({INR:100000,AED:12,EUR:1})) {
      const field=$('#'+currency);
      field.value=s.annual_floors[currency]/scale||'';
      field.required=Boolean(s.annual_floors[currency]);
    }
    $('#boards').value=s.boards.map(b=>b.join(' ')).join('\n');
    $('#employerCount').textContent='Employer boards ('+s.boards.length+')';
    feedback.textContent='';
    prefs.showModal();
    prefs.scrollTop=0;
  } catch { $('#message').textContent='Unable to load settings. Refresh the page and try again.'; }
};
$('#back').onclick=()=>prefs.close();
prefs.oncancel=e=>{if($('#apply').disabled)e.preventDefault();};
$('#searchForm').onsubmit=async e=>{
  e.preventDefault();
  const search=e.submitter?.value==='search';
  const s=Object.fromEntries(lists.map(key=>[key,lines(key)]));
  s.boards=lines('boards').map(line=>line.split(/\s+/));
  for(const key of ['minimum_score','experience_floor','posted_days']) s[key]=Number($('#'+key).value);
  s.work_mode=$('#work_mode').value;
  s.include_unknown_experience=$('#include_unknown_experience').checked;
  s.annual_floors={INR:Math.round($('#INR').value*100000),AED:$('#AED').value*12,EUR:Number($('#EUR').value)};
  const controls=Array.from(e.currentTarget.elements);
  controls.forEach(el=>el.disabled=true);
  feedback.textContent=search?'Fetching listings. This may take a minute…':'Filtering stored listings…';
  try {
    const res=await fetch(search?'/search':'/apply',{method:'POST',headers:headers(),body:JSON.stringify(s)});
    if(!res.ok) throw Error();
    const result=await res.json();
    if(!result.saved){feedback.textContent=result.error;return;}
    prefs.close();
    current='Saved';
    $('#q').value='';
    $('#filter').selectedIndex=0;
    await refresh();
    $('#message').textContent='Settings saved. '+$('#message').textContent+
      (result.errors.length?' Failed sources — '+result.errors.join(', '):'');
  } catch { feedback.textContent='Could not save. Check the values and remove any duplicate boards.'; }
  finally { controls.forEach(el=>el.disabled=false); }
};
