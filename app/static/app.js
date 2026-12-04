const $=id=>document.getElementById(id);let token='',role='';
const config={students:[['name','text'],['phone','text'],['status',['active','inactive']]],courses:[['name','text'],['price','number']],groups:[['name','text'],['course_id','number'],['teacher_id','number'],['capacity','number']],enrollments:[['student_id','number'],['group_id','number']],attendance:[['enrollment_id','number'],['day','date'],['status',['present','absent','late','excused']]],invoices:[['enrollment_id','number'],['amount','number'],['period','month']],payments:[['invoice_id','number'],['amount','number'],['receipt','text']]};
function node(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;}
async function api(path,method='GET',body){const headers={'Content-Type':'application/json'};if(token)headers.Authorization='Bearer '+token;const r=await fetch('/api/v1/'+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:JSON.stringify(d.detail));return d;}
function safe(fn){return async e=>{try{$('error').textContent='';await fn(e)}catch(err){$('error').textContent=err.message}}}
$('loginform').onsubmit=safe(async e=>{e.preventDefault();const d=await api('login','POST',Object.fromEntries(new FormData(e.target)));token=d.token;role=d.role;e.target.reset();$('login').hidden=true;$('workspace').hidden=false;$('logout').hidden=false;nav();await show('dashboard')});
$('logout').onclick=safe(async()=>{await api('logout','POST');location.reload()});
function nav(){const pages=role==='admin'?['dashboard','students','teachers','courses','groups','enrollments','attendance','invoices','payments']:role==='teacher'?['dashboard','students','courses','groups','enrollments','attendance']:['dashboard','students','courses','groups','enrollments','invoices','payments'];$('nav').replaceChildren(...pages.map(p=>{const b=node('button',p[0].toUpperCase()+p.slice(1));b.onclick=safe(()=>show(p));return b}));}
function writable(p){return role==='admin'||role==='teacher'&&p==='attendance'||role==='accountant'&&['invoices','payments'].includes(p)}
function form(p,item){const f=node('form');for(const [key,type] of config[p]){const l=node('label',key.replaceAll('_',' '));const input=node(Array.isArray(type)?'select':'input');input.name=key;input.required=key!=='phone';if(Array.isArray(type)){for(const v of type){const o=node('option',v);o.value=v;input.append(o)}}else input.type=type;if(item)input.value=item[key];l.append(input);f.append(l)}const b=node('button',item?'Save changes':'Create');f.append(b);f.onsubmit=safe(async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(f));for(const [k,t] of config[p])if(t==='number')d[k]=Number(d[k]);await api(p+(item?'/'+item.id:''),item?'PUT':'POST',d);await show(p)});return f}
const pageSize = 25;
const directory = { q: '', status: '', offset: 0 };
let requestNumber = 0;

function directoryTools(container, records) {
    const filters = node('form');
    filters.className = 'directory-filters';
    const searchLabel = node('label', 'Student name');
    const search = node('input');
    search.type = 'search';
    search.value = directory.q;
    searchLabel.append(search);
    const statusLabel = node('label', 'Student status');
    const status = node('select');
    for (const [value, label] of [['', 'All students'], ['active', 'Active'], ['inactive', 'Inactive']]) {
        status.add(new Option(label, value));
    }
    status.value = directory.status;
    statusLabel.append(status);
    filters.append(searchLabel, statusLabel, node('button', 'Search'));
    filters.onsubmit = safe(async event => {
        event.preventDefault();
        Object.assign(directory, { q: search.value.trim(), status: status.value, offset: 0 });
        await show('students');
    });

    const pager = node('div');
    pager.className = 'pager';
    const previous = node('button', 'Previous');
    const next = node('button', 'Next');
    previous.disabled = directory.offset === 0;
    next.disabled = records.length <= pageSize;
    previous.onclick = safe(() => { directory.offset -= pageSize; return show('students'); });
    next.onclick = safe(() => { directory.offset += pageSize; return show('students'); });
    const count = Math.min(pageSize, records.length);
    const range = node('span', count ? `Students ${directory.offset + 1}–${directory.offset + count}` : 'No matching students');
    range.setAttribute('role', 'status');
    pager.append(previous, range, next);
    container.append(filters, pager);
}

async function show(p){const request = ++requestNumber;
for (const button of $('nav').children) {
    if (button.textContent.toLowerCase() === p) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
}$('heading').textContent=p[0].toUpperCase()+p.slice(1);const c=$('content');c.replaceChildren();const params = new URLSearchParams({q: directory.q, offset: directory.offset, limit: pageSize + 1});
if (directory.status) params.set('status', directory.status);
let d = await api(p === 'students' ? p + '?' + params : p);
if (request !== requestNumber) return;
if (p === 'students') {
    if (!d.length && directory.offset) {
        directory.offset = Math.max(0, directory.offset - pageSize);
        return show(p);
    }
    directoryTools(c, d);
    d = d.slice(0, pageSize);
}if(p==='dashboard'){const cards=node('div');cards.className='cards';for(const [k,v] of Object.entries(d)){const a=node('div');a.className='card';a.append(node('small',k.toUpperCase()),node('strong',Number(v).toLocaleString()+(k==='attendance'?'%':'')));cards.append(a)}c.append(cards);return}if(config[p]&&writable(p)){c.append(node('p','Use IDs from the related tables to create linked records.'),form(p))}if(!d.length){if(p!=='students')c.append(node('p','No records yet.'));return}const wrap=node('div');wrap.className='table';const t=node('table');const keys=Object.keys(d[0]);const h=node('tr');keys.forEach(k=>h.append(node('th',k)));if(['students','courses','groups'].includes(p)&&role==='admin')h.append(node('th','Actions'));t.append(h);for(const item of d){const tr=node('tr');keys.forEach(k=>tr.append(node('td',String(item[k]??''))));if(['students','courses','groups'].includes(p)&&role==='admin'){const td=node('td');const edit=node('button','Edit');edit.onclick=()=>{c.prepend(form(p,item))};const del=node('button','Delete');del.onclick=safe(async()=>{if(confirm('Delete this record?')){await api(p+'/'+item.id,'DELETE');await show(p)}});td.append(edit,del);tr.append(td)}t.append(tr)}wrap.append(t);c.append(wrap)}
