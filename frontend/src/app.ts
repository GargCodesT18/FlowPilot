import {money,sum} from './money.js'
import type {Account,Workflow,Detail,Status} from './types.js'

let dispose: (()=>void) | undefined
// Only literals and other templates can supply markup. Escape all API values.
class Markup {
  constructor(readonly value: string) {}
}
function escape(value: unknown): string {
  if (value instanceof Markup) return value.value
  if (Array.isArray(value)) return value.map(escape).join('')
  return String(value ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;')
    .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
}
function html(parts:TemplateStringsArray, ...values:unknown[]) {
  return new Markup(parts.reduce((out, part, i) => out + part + escape(values[i]), ''))
}

const $ = <T extends HTMLElement=HTMLElement>(selector:string) => document.querySelector<T>(selector)!
const app = $('#app')
const notice = $('#notice')
const brand = html`<a class="brand" href="#overview"><img width="35" height="35" src="/mark.svg" alt="">FlowPilot</a>`
const names:Record<string,string> = {overview:'Overview', invoices:'Invoices', reviews:'Approvals', workflows:'Workflows',
  activity:'Transactions', audit:'Audit log', settings:'Settings', new:'New invoice', detail:'Proposal review'}
const paths:Record<string,string> = {
  overview:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  invoices:'M5 3h14v18l-4-2-3 2-3-2-4 2zM9 8h6M9 12h6',
  reviews:'M9 12l3 3 9-10M20 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h10',
  workflows:'M4 3h6v6H4zM14 15h6v6h-6zM7 9v9h7M17 3v7m-3-3 3 3 3-3',
  activity:'M3 8h18l-5-5M21 16H3l5 5',
  audit:'M12 2l9 4v6q-1 6-9 10-8-4-9-10V6zM8 12l3 3 5-6',
  settings:'M3 7h7m4 0h7M3 17h11m4 0h3M10 4v6m6 4v6',
  new:'M12 4v16M4 12h16'
}
const icon = (key:string) => html`<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`
const create = html`<a class="btn" href="#new">${icon('new')} New invoice</a>`
const date = (seconds:number) => new Date(seconds * 1000).toLocaleString('en-US',{
  dateStyle:'medium',timeStyle:'medium',timeZone:localStorage.utc==='yes'?'UTC':undefined
}) + (localStorage.utc==='yes'?' UTC':'')
const labels:Record<Status,string> = {PROPOSED:'Needs review',EXECUTING:'Executing',APPROVED:'Approved',EXPIRED:'Expired',
  MOCK_DRAFT_CREATED:'Mock draft',PROVIDER_DRAFT_CREATED:'Sandbox draft',FAILED:'Failed',
  REJECTED:'Rejected',UNKNOWN:'Verification pending'}
const badge = (status:Status) => html`<span class="badge ${status}">${labels[status]}</span>`
const errors:Record<number,string> = {400:'Invalid request.',401:'Sign in again to continue.',403:'Access denied. Check your membership.',
  404:'This record is unavailable.',409:'This request has changed or already ran. Check workflows before retrying.',
  422:'Check the recipient, USD amount and discount. The net amount must be positive.',
  429:'Too many requests. Wait a minute and try again.'}
async function api<T=unknown>(path:string, data?:unknown, method = 'POST'):Promise<T> {
  const response = await fetch('/api/v1/'+path, data ? {
    method,headers:{'Content-Type':'application/json','X-FlowPilot':'1'},body:JSON.stringify(data)
  } : {})
  if (!response.ok) {
    const info = await response.json().catch(()=>({}))
    throw new Error((errors[response.status] || 'Service unavailable. Check workflows before retrying.') +
      (info.correlation_id?' Reference '+info.correlation_id.slice(0,10):''))
  }
  return response.json()
}
let account:Account, timer:number, sessionTimer:number, generation=0
function landing() {
  return html`<main id="main" tabindex="-1" class="landing">
    <header>${brand}<span class="badge">Sandbox only</span></header>
    <div class="hero"><section><small>INVOICE OPERATIONS</small>
    <h1>Every draft.<br><em>Your call.</em></h1>
    <p>Prepare an invoice, check the numbers and decide what happens next. Follow every decision in one place.</p>
    <div class="route"><span>01 &nbsp; Prepare</span>→<span>02 &nbsp; Review</span>→<span>03 &nbsp; Draft</span></div></section>
    <form id="login" class="panel"><img width="48" src="/mark.svg" alt="">
    <h2>${account.demo?'Explore the workspace':'Sign in to FlowPilot'}</h2>
    ${account.demo?html`<p>Try a local demo with a simulated identity and mock drafts. Use synthetic data only.</p>`:
      html`<label>Work email<input type="email" name="email" autocomplete="username" required></label>
      <label>Password<input type="password" name="password" autocomplete="current-password" required></label>`}
    <button>${account.demo?'Enter local demo':'Sign in'} →</button>
    <p class="hint">No invoice delivery or money movement.</p></form></div></main>`
}
function shell(page:string,content:Markup) {
  return html`<div class="layout"><aside>${brand}<nav aria-label="Workspace">
    ${Object.keys(paths).filter(k=>k!=='new').map(k=>html`<a href="#${k}" aria-current="${page===k?'page':'false'}">${icon(k)}${names[k]}</a>`)}
    </nav><footer><strong>${account.demo?'Demo workspace':'Organization '+account.tenant.slice(0,8)}</strong>
    <button class="plain" id="logout">Sign out ↗</button></footer></aside>
    <main id="main" tabindex="-1"><header><span class="trust">${account.provider} · No real money</span>
    <a href="#settings">${account.demo?'Demo operator':'Account '+account.actor.slice(0,8)}</a></header>
    <div class="heading"><h1>${names[page]}</h1>${page==='new'||page==='detail'?'':create}</div>
    ${content}</main></div>`
}

function table(rows:Workflow[],empty='No invoices yet',filter=false) {
  return html`<div class="panel">
    ${filter?html`<div class="filters"><input id="search" aria-label="Search records" placeholder="Search recipient or reference">
    <select aria-label="Status" id="status"><option value="">All statuses</option>
    ${Object.entries(labels).map(([k,v])=>html`<option value="${k}">${v}</option>`)}</select>
    <button class="secondary" id="sort">Newest first ↓</button></div>`:''}
    ${rows.length?html`<div class="scroll"><table><thead><tr><th>Recipient</th><th>Created</th><th>Status</th><th>USD</th></tr></thead>
    <tbody>${rows.map(w=>html`<tr data-state="${w.status}" data-ref="${w.operation} ${w.provider_id} ${w.id}">
    <td><a href="#detail/${w.id}">${w.invoice.customer_name}</a><code>${w.provider_id||w.id.slice(0,10)}</code></td>
    <td>${date(w.created)}</td><td>${badge(w.status)}</td><td>${money(w.total)}</td></tr>`)}</tbody></table></div>
    <p id="none" hidden>No matching records.</p>`:html`<div class="empty">${icon('invoices')}<h3>${empty}</h3>
    <a href="#new">Prepare an invoice →</a></div>`}</div>`
}
function pageContent(page:string,rows:Workflow[]) {
  const pending=rows.filter(w=>w.status==='PROPOSED')
  const drafts=rows.filter(w=>w.status.endsWith('DRAFT_CREATED'))
  const activity=rows.filter(w=>w.events.some(([event])=>event==='EXECUTING'))
  const events=rows.flatMap(w=>w.events.map(([event,at])=>({w,event,at}))).sort((a,b)=>b.at-a.at)
  switch(page) {
    case 'overview':return html`<section class="metrics">
      <a href="#invoices"><span>Draft value · USD</span><b>${sum(drafts)}</b>${drafts.length} ${drafts.length===1?'draft':'drafts'} ↗</a>
      <a href="#reviews"><span>Awaiting approval</span><b>${pending.length}</b>${sum(pending)} to review ↗</a>
      <a href="#activity"><span>Execution attempts</span><b>${activity.length}</b>${activity.filter(w=>w.status==='UNKNOWN').length} unverified ↗</a>
      </section><div class="heading"><h2>Recent workflows</h2><a href="#workflows">View all →</a></div>
      ${table(rows.slice(0,5))}`
    case 'workflows':return html`<section class="panel distribution"><div><h2>Workflow distribution</h2>
    <p>Explore the current status of each workflow. Select a stage to filter the list.</p>
    <div class="stages">${Object.entries(labels).map(([state,title])=>{
      const count=rows.filter(row=>row.status===state).length
      return count?html`<button class="secondary" data-stage="${state}">${title} · ${count}</button>`:''
    })}</div></div>
    ${rows.length?html`<button class="secondary" id="visual">View 3D breakdown</button>`:html`<p>No activity yet.</p>`}</section>
    ${table(rows,'No workflows yet',true)}`
    case 'reviews':return table(pending,'All caught up',true)
    case 'invoices':return table(drafts,'Approved drafts will appear here',true)
    case 'activity':return html`<p>${account.provider} draft attempts only. No payments are processed.</p>${table(activity,'No execution attempts',true)}`
    case 'audit':return html`<div class="panel"><h2>Security activity</h2><p>${account.demo?'Simulated identity':'Verified identity'} · Recent sessions on this worker</p>
      ${account.activity.map(([action,at])=>html`<div class="line"><strong>${action}</strong><span>${date(at)}</span></div>`)}
      <h2>Workflow events</h2>${events.length?events.map(({w,event,at})=>html`<div class="line">${badge(event)}
      <a href="#detail/${w.id}">${w.id.slice(0,10)}</a><span>${date(at)}</span></div>`):'No decisions recorded.'}</div>`
    default:return table(rows,'No workflows yet',true)
  }
}
function editor() {
  return html`<div class="columns"><form id="prepare" class="panel"><h2>Invoice details</h2>
  <label>Recipient name<input name="customer_name" maxlength="100" value="Demo Studio" ${account.recipient?'readonly':''} required></label>
  <label>Service description (internal)<input name="description" maxlength="250" placeholder="Design services"></label>
  <div class="filters"><label>Amount in USD<input name="amount" inputmode="decimal" placeholder="200.00" required></label>
  <label>Discount (%)<input name="discount_percent" inputmode="decimal" value="0" required></label></div>
  <button>Review proposal →</button></form>
  <section class="panel soft"><small>MOCK PLANNER</small><h2>Try the sample request</h2>
  <p id="example">Prepare an invoice for Demo Studio for USD 200 with a 10% discount.</p>
  <button id="sample" class="secondary">Prepare example</button>
  <p class="hint">Fixed fixture. No AI call. Both paths require a separate decision.</p></section></div>`
}
function detail(w:Detail) {
  const i=w.invoice
  const line=(title:string,value:string)=>html`<div class="line"><span>${title}</span><strong>${value}</strong></div>`
  return html`<a href="#workflows">← Workflows</a><div class="columns"><section class="panel">
    ${badge(w.status)}<h2>${i.customer_name}</h2><p>${account.recipient||'Mock recipient · no delivery'}</p>
    <p>${i.description}</p>${line('Subtotal','USD '+i.amount)}${line('Discount',i.discount_percent+'%')}
    ${line('Draft total','USD '+w.total)}${line('Action','Create '+account.provider+' draft')}
    ${line('Expires',date(w.expires))}${w.provider_id?line('Draft reference',w.provider_id):''}
    ${w.status==='PROPOSED'?html`<p>No invoice will be sent.</p><div class="filters">
    <button id="approve">Create ${account.provider} draft</button><button class="secondary" id="reject">Reject</button></div>`:
    w.status==='UNKNOWN'?'Verification pending. Ask an operator to reconcile before creating another draft.':
    w.status==='EXPIRED'?html`<a href="#new">Prepare a new proposal →</a>`:''}
    </section><section class="panel"><h2>Execution history</h2>
    ${w.history.map(status=>html`<p>${badge(status)}</p>`)}
    <h3>Immutable proposal</h3><code>${w.proposal}</code><h3>Review digest</h3><code>${w.digest}</code>
    <h3>Operation</h3><code>${w.operation}</code></section></div>`
}
function settings() {
  return html`<div class="columns"><section class="panel"><h2>Account</h2><code>${account.actor}</code>
    <p>Session expires ${date(account.until)}</p><h2>Organization</h2><code>${account.tenant}</code>
    <p>Member · Own invoices only. An administrator manages membership.</p></section>
    <section class="panel"><h2>Application</h2><p>${account.provider} · Drafts only</p>
    <label>Display times in<select id="zone"><option value="no">Local time</option><option value="yes">UTC</option></select></label>
    <p class="hint">Saved on this device.</p></section></div>`
}

function bind<T extends HTMLElement=HTMLElement>(selector:string,event:string,callback:(element:T)=>unknown) {
  const target=$<T>(selector)
  if (!target) return
  target.addEventListener(event,async e=>{
    e.preventDefault()
    notice.textContent=''
    const controls=[...app.querySelectorAll('button')]
    if (event==='submit'||event==='click') controls.forEach(b=>b.disabled=true)
    try { await callback(target) }
    catch(error) { notice.textContent=error instanceof Error?error.message:'Unable to load. Try again.' }
    finally { controls.forEach(b=>b.disabled=false) }
  })
}
function filters() {
  const filter=()=>{
    const query=$<HTMLInputElement>('#search').value.toLowerCase().trim()
    const status=$<HTMLSelectElement>('#status').value
    for (const row of document.querySelectorAll<HTMLElement>('tbody tr')) {
      row.hidden=!(row.textContent+' '+row.dataset.ref).toLowerCase().includes(query) ||
        Boolean(status && row.dataset.state!==status)
    }
    if ($('#none')) $('#none').hidden=Boolean($('tbody tr:not([hidden])'))
  }
  bind('#search','input',filter)
  bind('#status','change',filter)
  bind<HTMLButtonElement>('#sort','click',b=>{
    if (!$('tbody')) return
    $('tbody').append(...Array.from($('tbody').children).reverse())
    b.textContent=b.textContent?.includes('Newest')?'Oldest first ↑':'Newest first ↓'
  })
}
function navigate(to:string) {
  if (location.hash==='#'+to) return render()
  location.hash=to
}
async function render() {
  dispose?.()
  dispose=undefined
  const current=++generation
  clearTimeout(timer)
  clearTimeout(sessionTimer)
  notice.textContent=''
  app.innerHTML='<main role="status">Loading workspace…</main>'
  try {
    let [page,id]=location.hash.slice(1).split('/')
    if (!Object.hasOwn(names,page)) page='overview'
    const user=await api<Account>('session')
    if(current!==generation)return
    account=user
    if (!user.actor) {
      document.title='Sign in · FlowPilot'
      app.innerHTML=landing().value
      bind<HTMLFormElement>('#login','submit',async form=>{
        await api('session',Object.fromEntries(new FormData(form)))
        navigate('overview')
      })
      return
    }
    sessionTimer=setTimeout(render,Math.max(100,user.until*1000-Date.now()+200))
    let content:Markup, w:Detail|undefined, rows:Workflow[]=[]
    if(page==='detail') {
      if(!/^[a-f0-9]{32}$/.test(id))throw new Error(errors[404])
      w=await api<Detail>('workflows/'+id)
      content=detail(w)
    } else if(page==='new') content=editor()
    else if(page==='settings') content=settings()
    else {
      rows=await api<Workflow[]>('workflows')
      while(rows.length && rows.length%50===0 && current===generation) {
        const older=await api<Workflow[]>('workflows?before='+rows[rows.length-1].cursor)
        if(!older.length)break
        rows=rows.concat(older)
      }
      content=pageContent(page,rows)
    }
    if(current!==generation)return
    document.title=names[page]+' · FlowPilot'
    app.innerHTML=shell(page,content).value
    $('#main').focus({preventScroll:true})
    window.scrollTo(0,0)
    bind('#logout','click',async()=>{await api('session',{},'DELETE');navigate('overview')})
    if($('#zone')) $<HTMLSelectElement>('#zone').value=localStorage.utc||'no'
    bind<HTMLSelectElement>('#zone','change',field=>{localStorage.utc=field.value;render()})
    const request_id=crypto.randomUUID()
    const prepare=async (data:object)=>{
      const result=await api<{id:string}>('workflows',{request_id,...data})
      navigate('detail/'+result.id)
    }
    bind<HTMLFormElement>('#prepare','submit',form=>{
      const invoice=Object.fromEntries(new FormData(form))
      invoice.currency='USD'
      if(!invoice.description) delete invoice.description
      return prepare({invoice})
    })
    bind('#sample','click',()=>prepare({text:$('#example').textContent}))
    if(w?.status==='PROPOSED') {
      timer=setTimeout(render,Math.max(1000,w.expires*1000-Date.now()+200))
      for(const decision of ['approve','reject']) bind('#'+decision,'click',async()=>{
        await api('workflows/'+id+'/decision',{decision,digest:w!.digest})
        await render()
      })
    } else if(['APPROVED','EXECUTING'].includes(w?.status??'')) timer=setTimeout(render,5000)
    filters()
    const choose=(state:string)=>{
      const field=$<HTMLSelectElement>('#status')
      field.value=field.value===state?'':state
      field.dispatchEvent(new Event('change'))
    }
    for(const button of document.querySelectorAll<HTMLButtonElement>('[data-stage]')){
      button.onclick=()=>choose(button.dataset.stage!)
    }
    bind('#visual','click',async button=>{
      if(matchMedia('(prefers-reduced-motion: reduce)').matches || !document.createElement('canvas').getContext('webgl2')){
        button.textContent='Use the stage filters'
        return
      }
      const {chart}=await import('./chart.js')
      if(current===generation)dispose=chart(button,rows,labels,choose)
    })
  } catch(error) {
    if(current!==generation)return
    notice.textContent=error instanceof Error?error.message:'Unable to load. Try again.'
    app.innerHTML='<main><a href="#overview">Overview</a> <button id="retry">Reload</button></main>'
    bind('#retry','click',render)
  }
}
window.addEventListener('hashchange',render)
window.addEventListener('pageshow',e=>{if(e.persisted)render()})
render()
