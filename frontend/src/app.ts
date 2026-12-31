import {money,sum,dailyDrafts} from './money.js'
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
  activity:'Transactions', audit:'Audit log', settings:'Settings', new:'New invoice',assistant:'Task assistant', detail:'Proposal review'}
const paths:Record<string,string> = {
  overview:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  assistant:'M3 5h18v12H9l-6 4zM7 9h10M7 13h6',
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
  502:'Planner unavailable. Use manual entry or check the configured free model.',
  429:'Too many requests. Wait a minute and try again.'}
async function api<T=unknown>(path:string, data?:unknown, method = 'POST'):Promise<T> {
  const response = await fetch('/api/v1/'+path, data ? {
    method,headers:{'Content-Type':'application/json','X-FlowPilot':'1'},body:JSON.stringify(data)
  } : {}).catch(()=>{throw new Error('Connection interrupted. Check Workflows before submitting again.')})
  if (!response.ok) {
    const info = await response.json().catch(()=>({}))
    const hint=response.status===422 && data && typeof data==='object' && 'task' in data
      ? 'Check the format. Try “Invoice Demo Studio for USD 200 with 10% off” and optionally add “; description: Design services”.'
      : errors[response.status]
    throw new Error((hint || 'Service unavailable. Check workflows before retrying.') +
      (info.correlation_id?' Reference '+info.correlation_id.slice(0,10):''))
  }
  return response.json()
}
let account:Account, timer:number, sessionTimer:number, generation=0
function landing() {
  return html`<main id="main" tabindex="-1" class="landing">
    <header>${brand}<span class="badge">Sandbox only</span></header>
    <div class="hero"><section><small>INVOICE OPERATIONS</small>
    <h1>Invoice review<br><em>workspace</em></h1>
    <p>Prepare an invoice, check the numbers and decide what happens next. Follow every decision in one place.</p>
    <div class="route"><span>01 Prepare</span> / <span>02 Review</span> / <span>03 Draft</span></div></section>
    <form id="login" class="panel"><img width="48" src="/mark.svg" alt="">
    <h2>${account.demo?'Explore the workspace':'Sign in to FlowPilot'}</h2>
    ${account.demo?html`<p>Try a local demo with a simulated identity and mock drafts. Use synthetic data only.</p>`:
      html`<label>Work email<input type="email" name="email" autocomplete="username" required></label>
      <label>Password<input type="password" name="password" autocomplete="current-password" required></label>`}
    <button>${account.demo?'Enter local demo':'Sign in'} →</button>
    <p class="hint">No invoice delivery or money movement.</p></form></div></main>`
}
const avatar=(name:string)=>html`<span class="avatar" aria-hidden="true">${name.split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase()}</span>`

function shell(page:string,content:Markup) {
  const group=(title:string,links:string[])=>html`<small>${title}</small>${links.map(key=>html`
    <a href="#${key}" aria-current="${key===page?'page':'false'}">${icon(key)}${names[key]}</a>`)}`
  const actor=account.demo?'Demo operator':'Operator '+account.actor.slice(0,8)
  return html`<div class="layout"><aside>${brand}
    <nav aria-label="Workspace">
      ${group('Workspace',['overview','assistant','invoices','reviews'])}
      ${group('Operations',['workflows','activity','audit','settings'])}
    </nav>
    <footer><strong>${account.demo?'Demo workspace':'Org '+account.tenant.slice(0,8)}</strong>
      <button class="plain" id="logout">Sign out ↗</button></footer></aside>
    <main id="main" tabindex="-1"><header>
      <span class="trust">Sandbox · ${account.provider} · No real money</span>
      <a class="profile" href="#settings">${avatar(actor)}${actor}</a>
    </header>
    <div class="heading"><h1>${names[page]}</h1><div class="actions">
      ${page==='overview'?html`<a class="btn secondary" href="#assistant">${icon('assistant')}Plan a task</a>`:''}
      ${['new','detail','settings','assistant'].includes(page)?'':create}
      ${page==='detail'?html`<a href="#workflows">All workflows →</a>`:''}</div>
    </div>${content}</main></div>`
}

function breakdown(rows:Workflow[],drafts:number,pending:number){
  const counts=[drafts,pending,rows.filter(w=>['UNKNOWN','EXECUTING','APPROVED'].includes(w.status)).length]
  counts.push(rows.length-counts.reduce((a,b)=>a+b,0))
  const titles=['Drafts','Needs review','In progress','Closed without draft']
  const links=['invoices','reviews','workflows','workflows']
  let start=0
  return html`<section class="panel composition"><div class="axis"><h2>Workflow mix</h2><a href="#workflows">Explore ↗</a></div>
    <div class="mix"><div class="ring">
    <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="50" stroke="var(--line)"/>
    ${counts.map((count,i)=>{
      if(!count)return ''
      const share=count/rows.length*100
      const offset=start
      start+=share
      return html`<circle cx="60" cy="60" r="50" pathLength="100" class="tone${i}" stroke-dasharray="${share===100?100:Math.max(.1,share-.65)} 100" stroke-dashoffset="-${offset}"/>`
    })}</svg><div><b>${rows.length}</b>workflows</div></div>
    <div class="legend">${counts.map((n,i)=>html`<a href="#${links[i]}"><i class="tone${i}"></i>${titles[i]}<strong>${n}</strong></a>`)}</div></div></section>`
}

const attemptStatuses:readonly Status[]=[
  'EXECUTING','MOCK_DRAFT_CREATED','PROVIDER_DRAFT_CREATED','FAILED','UNKNOWN'
]
const allStatuses=Object.keys(labels) as Status[]

function table(rows:Workflow[],empty='No invoices yet',statuses?:readonly Status[],queue=false) {
  const filter=statuses && rows.length>0
  return html`<div class="panel records">
    ${filter?html`<div class="filters"><input id="search" aria-label="Search records" placeholder="Search recipient or reference">
    <select aria-label="Status" id="status"><option value="">All statuses</option>
    ${statuses.map(state=>html`<option value="${state}">${labels[state]}</option>`)}</select>
    <select aria-label="Sort records" id="sort">
      ${queue?html`<option value="deadline">Soonest expiry</option>`:''}
      <option value="recent">Newest first</option><option value="old">Oldest first</option>
      <option value="high">Highest amount</option><option value="low">Lowest amount</option>
    </select></div>`:''}
    ${rows.length?html`<div class="scroll" tabindex="0" role="region" aria-label="Invoice records"><table><thead><tr><th>Recipient</th><th>${queue?'Expires':'Created'}</th><th>Discount</th><th>Status</th><th>USD</th></tr></thead>
    <tbody>${rows.map((w,index)=>html`<tr data-index="${index}" data-expiry="${w.expires}" data-cents="${w.total.replace('.','')}" data-state="${w.status}" data-ref="${w.operation} ${w.provider_id} ${w.id}">
    <td><a class="recipient" href="#detail/${w.id}">${avatar(w.invoice.customer_name)}<span>${w.invoice.customer_name}<code>${w.provider_id?.startsWith('mock-')?w.provider_id.slice(0,15)+'…':w.provider_id||w.id.slice(0,10)}</code></span></a></td>
    <td>${queue?html`<span class="deadline">Due · ${date(w.expires)}</span>`:date(w.created)}</td><td class="discount">${w.invoice.discount_percent}%</td><td>${badge(w.status)}</td><td>${money(w.total)}</td></tr>`)}</tbody></table></div>
    <p id="none" role="status" hidden>No matching records. <button id="reset" class="plain">Reset filters</button></p>
    ${filter?html`<div class="axis pager"><output id="matches"></output><div class="actions"><button id="prev" class="secondary">Previous</button><button id="next" class="secondary">Next</button></div></div>`:''}`:html`<div class="empty">${icon('invoices')}<h3>${empty}</h3>
    <a href="#new">Prepare an invoice →</a></div>`}</div>`
}
function volume(rows:Workflow[],days:number) {
  const utc=localStorage.utc==='yes'
  const buckets=dailyDrafts(rows,days,utc)
  const peak=buckets.reduce((a,b)=>b.cents>a?b.cents:a,0n)
  const total=buckets.reduce((a,b)=>a+b.cents,0n)
  const usd=(n:bigint)=>money(String(n/100n)+'.'+String(n%100n).padStart(2,'0'))
  const day=(d:Date)=>d.toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:utc?'UTC':undefined})
  if(!peak)return html`<div class="empty"><h3>No drafts in this period</h3><p>Only completed drafts contribute to this chart.</p><a href="#assistant">Preview a request →</a></div>`
  const busiest=buckets.slice().reverse().find(b=>b.cents===peak)!
  return html`<div class="axis period"><strong>${usd(total)} USD</strong><span>Peak · ${day(busiest.date)} · ${usd(peak)}</span></div><div class="plot days${days}" tabindex="0" role="region" aria-label="Daily draft values"><div class="bars">${buckets.map(b=>{
    const label=day(b.date)+' · '+b.count+(b.count===1?' draft · ':' drafts · ')+usd(b.cents)
    return html`<button class="bar" aria-pressed="${b===busiest}" aria-label="${label}" title="${label}">
      <svg viewBox="0 0 20 100" preserveAspectRatio="none" aria-hidden="true">
      <rect x="3.5" y="0" width="13" height="100" rx="2" fill="#202c40"/>
      <rect x="3.5" y="${100-Number(b.cents*10000n/peak)/100}" width="13" height="${Number(b.cents*10000n/peak)/100}" rx="2" fill="#779bff"/></svg>
    </button>`
  })}</div><div class="axis ticks">${buckets.map((b,i)=>html`<span>${i%Math.ceil(days/7)===0?day(b.date):''}</span>`)}</div>
  </div><output id="point">${day(busiest.date)} · ${busiest.count} ${busiest.count===1?'draft':'drafts'} · ${usd(peak)}</output>`
}

function pageContent(page:string,rows:Workflow[]) {
  const pending=rows.filter(w=>w.status==='PROPOSED')
  const drafts=rows.filter(w=>w.status.endsWith('DRAFT_CREATED'))
  const activity=rows.filter(w=>w.events.some(([event])=>event==='EXECUTING'))
  const events=rows.flatMap(w=>w.events.slice().reverse().map(([event,at])=>({w,event,at}))).sort((a,b)=>b.at-a.at)
  switch(page) {
    case 'overview':return html`<section class="metrics">
      <a href="#invoices"><span>${icon("invoices")} Draft value · USD</span><b>${sum(drafts)}</b>${drafts.length} ${drafts.length===1?'draft':'drafts'} ↗</a>
      <a href="#reviews"><span>${icon("reviews")} Awaiting approval</span><b>${pending.length}</b>${sum(pending)} to review ↗</a>
      <a href="#activity"><span>${icon("activity")} Execution attempts</span><b>${activity.length}</b>${activity.filter(w=>w.status==='UNKNOWN').length} unverified ↗</a>
      </section>
      <div class="columns insights">
        <section class="panel"><div class="axis"><h2>Draft volume</h2>
        <select id="range" aria-label="Draft volume period"><option value="7">Last 7 days</option><option value="14">Last 14 days</option><option value="30">Last 30 days</option></select></div>
        <div id="volume">${volume(drafts,7)}</div></section>
        ${breakdown(rows,drafts.length,pending.length)}
      </div>
      <div class="heading"><h2>Recent workflows</h2><a href="#workflows">View all →</a></div>
      ${table(rows.slice(0,5))}`
    case 'workflows':return html`<section class="panel distribution"><div><h2>Workflow explorer</h2>
    <p>Filter by current status, then inspect the recorded path and time between events.</p>
    <button class="plain" id="refresh">Refresh history ↻</button>
    <div class="stages">${Object.entries(labels).map(([state,title])=>{
      const count=rows.filter(row=>row.status===state).length
      return count?html`<button class="secondary" aria-pressed="false" data-stage="${state}">${title} · ${count}</button>`:''
    })}</div></div>
    ${rows.length?html`<button class="secondary" id="visual">Inspect event path →</button>`:html`<p>No activity yet.</p>`}</section>
    ${table(rows,'No workflows yet',allStatuses)}`
    case 'reviews':return html`<div class="summary"><span>${icon("reviews")} ${pending.length} pending</span><b>${sum(pending)} USD</b>
    <span>${pending.length?'Next expiry · '+date(pending.reduce((t,w)=>Math.min(t,w.expires),Infinity)):'No decisions due'}</span></div>${table(pending,'All caught up',allStatuses,true)}`
    case 'invoices':return html`<div class="summary"><span>${icon("invoices")} ${drafts.length} ${drafts.length===1?'draft':'drafts'}</span><b>${sum(drafts)} USD</b><span>Created drafts only · No delivery</span></div>${table(drafts,'Approved drafts will appear here',allStatuses)}`
    case 'activity':return html`<p>${account.provider} draft attempts only. No payments are processed.</p>${table(activity,'No execution attempts',attemptStatuses)}`
    case 'audit':return html`<div class="columns"><section class="panel"><h2>Workflow timeline</h2>
      <label>Find an event<input id="auditSearch" type="search" placeholder="Name, reference or event"></label>
      <ol class="timeline">${events.map(({w,event,at})=>html`<li data-ref="${w.operation} ${w.id} ${w.provider_id??''}">${badge(event)} <time>${date(at)}</time>
        <a href="#detail/${w.id}">${w.invoice.customer_name} · ${w.id.slice(0,10)} ↗</a></li>`)}</ol>
      <p id="auditEmpty" role="status" ${events.length?'hidden':''}>No matching events.</p></section>
      <section class="panel"><h2>Account activity</h2><p>${account.demo?'Simulated identity':'Verified identity'} · This worker</p>
      ${account.activity.map(([action,at])=>html`<div class="line"><strong>${action}</strong><span>${date(at)}</span></div>`)}</section></div>`
    default:return table(rows,'No workflows yet',allStatuses)
  }
}
function editor() {
  return html`<div class="columns"><form id="prepare" class="panel"><h2>Invoice details</h2>
  <label>Recipient name<input name="customer_name" maxlength="100" value="Demo Studio" ${account.recipient?'readonly':''} required></label>
  <label>Service description (internal)<input name="description" maxlength="250" placeholder="Design services"></label>
  <div class="filters"><label>Amount in USD<input name="amount" inputmode="decimal" placeholder="200.00" required></label>
  <label>Discount (%)<input name="discount_percent" inputmode="decimal" value="0" required></label></div>
  <button>Review proposal →</button></form>
  <section class="panel soft"><small>OFFLINE EXAMPLE</small><h2>Try the sample request</h2>
  <p id="example">Prepare an invoice for Demo Studio for USD 200 with a 10% discount.</p>
  <button id="sample" class="secondary">Prepare example</button>
  <p class="hint">Fixed fixture. No AI call. Both paths require a separate decision.</p><a href="#assistant">Open task assistant →</a></section></div>`
}
function assistant(){
  const live=account.planner==='live'
  return html`<div class="columns"><form class="panel" id="task">
    <small class="mode">${icon('assistant')}${live?'OpenRouter · Live AI':'Offline · Rule-based parser'}</small>
    <h2>What should we prepare?</h2>
    <p>Describe one invoice. Review the calculated terms before creating a draft.</p>
    <label>Invoice request<textarea name="task" rows="4" maxlength="240" required aria-describedby="rules">Invoice Demo Studio for USD 200 with 10% off; description: Design services</textarea></label>
    <div class="axis"><button type="button" class="plain" id="exampleTask">Restore example</button><span id="remaining"></span></div>
    <p id="rules">${live?'Only the invoice terms go to OpenRouter. The description stays internal.':'Edit or paste one request. This parser runs locally without an AI call.'} Use synthetic data only.</p>
    <button>${live?'Request AI proposal':'Preview proposal'} →</button>
    <button type="button" class="secondary" id="offline" hidden>Use offline example · Demo Studio · USD 200 less 10%</button></form>
    <section class="panel checks"><h2>Proposal checks</h2>
    <div class="estimate"><small>Request format</small><strong>Invoice [name] for USD [amount] with [rate]% off</strong><span>Optional ending</span><code>; description: Design services</code></div>
    <ol class="timeline"><li><strong>Identify the recipient</strong><p>Use a supported synthetic name.</p></li>
    <li><strong>Verify the amount</strong><p>The server checks the USD amount and discount against your request.</p></li>
    <li><strong>Approve or reject</strong><p>Only the exact proposal you review can be approved.</p></li></ol>
    <p>Use ${account.recipient?'Demo Studio':live?'Demo Studio, Sample Labs or Test Works':'a synthetic name'}, one USD amount and an explicit discount. Use 0% for no discount.</p>

    <a href="#new">Enter invoice details manually →</a></section></div>`
}

function detail(w:Detail) {
  const i=w.invoice
  const line=(title:string,value:string)=>html`<div class="line"><span>${title}</span><strong>${value}</strong></div>`
  return html`<div class="columns"><section class="panel invoice">
    <div class="axis">${badge(w.status)}<code>#${w.id.slice(0,8)}</code></div><h2>${i.customer_name}</h2><p>${account.recipient||'Mock recipient · no delivery'}</p>
    <p>${i.description}</p><small>Invoice terms</small>${line('Subtotal','USD '+i.amount)}${line('Discount',i.discount_percent+'%')}
    <div class="line net"><span>Draft total</span><strong>USD ${w.total}</strong></div>${line('Action','Create '+account.provider+' draft')}
    ${line('Expires',date(w.expires))}${w.provider_id?line('Draft reference',w.provider_id):''}
    ${w.status==='PROPOSED'?html`<p class="decision">Confirm the recipient and total above. This decision is final. No invoice will be sent.</p><div class="filters">
    <button id="approve">Create ${account.provider} draft</button><button class="secondary" id="reject">Reject</button></div>`:
    w.status==='UNKNOWN'?'Verification pending. Ask an operator to reconcile before creating another draft.':
    w.status==='EXPIRED'?html`<a href="#new">Prepare a new proposal →</a>`:''}
    </section><section class="panel"><h2>Execution history</h2>
    <ol class="timeline">${w.history.map(status=>html`<li>${badge(status)}</li>`)}</ol>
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
    const controls=[...app.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')]

    const submitting=event==='submit'||['approve','reject','sample','offline'].includes(target.id)
    if(submitting){
      controls.forEach(b=>b.disabled=true)
      target.setAttribute('aria-busy','true')
      $('#progress').textContent=target.id==='task'?'Checking invoice request…':'Processing…'
    }
    try { await callback(target) }
    catch(error) { notice.textContent=error instanceof Error?error.message:'Unable to load. Try again.' }
    finally { if(submitting){target.removeAttribute("aria-busy");$("#progress").textContent=""; controls.forEach(b=>b.disabled=false)} }
  })
}
function filters() {
  bind<HTMLInputElement>('#auditSearch','input',field=>{
    const query=field.value.toLowerCase().trim()
    for(const row of document.querySelectorAll<HTMLElement>('.timeline li')){
      row.hidden=!(row.textContent+' '+row.dataset.ref).toLowerCase().includes(query)
    }
    $('#auditEmpty').hidden=Boolean($('.timeline li:not([hidden])'))
  })
  const search=$<HTMLInputElement>('#search')
  if(!search||!$('tbody'))return
  const status=$<HTMLSelectElement>('#status')
  let page=0
  const size=10
  const update=()=>{
    const query=search.value.toLowerCase().trim()
    for(const stage of document.querySelectorAll<HTMLElement>('[data-stage]')){
      stage.setAttribute('aria-pressed',String(stage.dataset.stage===status.value))
    }
    let count=0
    for(const row of document.querySelectorAll<HTMLElement>('tbody tr')){
      const match=(row.textContent+' '+row.dataset.ref).toLowerCase().includes(query) &&
        (!status.value||row.dataset.state===status.value)
      row.dataset.match=String(match)
      row.hidden = !match || Math.floor(count / size) !== page
      if (match) count++
    }
    $('#none').hidden=count>0
    $('#matches').textContent=count?(page*size+1)+'–'+Math.min(count,(page+1)*size)+' of '+count:'0 records'
    $<HTMLButtonElement>('#prev').disabled=page===0
    $<HTMLButtonElement>('#next').disabled=(page+1)*size>=count
  }
  const reset=()=>{page=0;update()}
  bind('#search','input',reset)
  bind('#status','change',reset)
  bind('#reset','click',()=>{search.value='';status.value='';status.dispatchEvent(new Event('change'));search.focus()})
  bind('#prev','click',()=>{page--;update()})
  bind('#next','click',()=>{page++;update()})
  const sort=(field:HTMLSelectElement)=>{
    const rows=Array.from(document.querySelectorAll<HTMLElement>('tbody tr'))
    const key=field.value==='deadline'?'expiry':['high','low'].includes(field.value)?'cents':'index'
    const direction=['high','old'].includes(field.value)?-1:1
    rows.sort((a,b)=>direction*(Number(a.dataset[key])-Number(b.dataset[key]))||
      Number(a.dataset.index)-Number(b.dataset.index))
    $('tbody').append(...rows)
    reset()
  }
  bind<HTMLSelectElement>('#sort','change',sort)
  sort($<HTMLSelectElement>('#sort'))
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
  app.innerHTML='<main role="status"><div class="empty">Loading workspace…</div></main>'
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
        sessions?.postMessage('changed')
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
    else if(page==='assistant') content=assistant()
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
    const expiry=rows.reduce((min,row)=>row.status==='PROPOSED'?Math.min(min,row.expires):min,Infinity)
    if(Number.isFinite(expiry))timer=setTimeout(render,Math.max(1000,expiry*1000-Date.now()+200))
    document.title=names[page]+' · FlowPilot'
    app.innerHTML=shell(page,content).value
    $('#main').focus({preventScroll:true})
    window.scrollTo(0,0)
    bind('#logout','click',async()=>{
      await api('session',{},'DELETE')
      sessions?.postMessage('changed')
      navigate('overview')
    })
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
    const input=$<HTMLTextAreaElement>('#task textarea')
    if(input){
      const example=input.value
      const count=()=>{$('#remaining').textContent=input.value.length+' / 240'}
      input.oninput=count
      count()
      bind('#exampleTask','click',()=>{input.value=example;count();input.focus()})
    }
    bind<HTMLFormElement>('#task','submit',async form=>{
      try { await prepare({task:new FormData(form).get('task')}) }
      catch(error){
        if(account.planner==='live')$('#offline').hidden=false
        throw error
      }
    })
    bind('#offline','click',()=>prepare({text:'Prepare an invoice for Demo Studio for USD 200 with a 10% discount.'}))
    bind<HTMLSelectElement>('#range','change',field=>{
      $('#volume').innerHTML=volume(rows,Number(field.value)).value
    })
    const showLatest=()=>{
      const plot=$('.plot')
      if(plot)plot.scrollLeft=plot.scrollWidth
    }
    showLatest()
    $('#range')?.addEventListener('change',showLatest)
    for(const event of ['focusin','pointerover','click']){
      $('#volume')?.addEventListener(event,e=>{
        const bar=(e.target as Element).closest('.bar')
        if(bar){
          $('.bar[aria-pressed=true]')?.setAttribute('aria-pressed','false')
          bar.setAttribute('aria-pressed','true')
          $('#point').textContent=bar.getAttribute('aria-label')
        }
      })
    }
    bind('#sample','click',()=>prepare({text:$('#example').textContent}))
    if(w?.status==='PROPOSED') {
      timer=setTimeout(render,Math.max(1000,w.expires*1000-Date.now()+200))
      for(const decision of ['approve','reject']) bind('#'+decision,'click',async()=>{
        await api('workflows/'+id+'/decision',{decision,digest:w!.digest})
        await render()
      })
    } else if(['APPROVED','EXECUTING'].includes(w?.status??'')) timer=setTimeout(render,5000)
    filters()
    bind('#refresh','click',()=>render())
    const choose=(state:string)=>{
      const field=$<HTMLSelectElement>('#status')
      field.value=field.value===state?'':state
      field.dispatchEvent(new Event('change'))
    }
    for(const button of document.querySelectorAll<HTMLButtonElement>('[data-stage]')){
      button.onclick=()=>choose(button.dataset.stage!)
    }
    bind('#visual','click',async button=>{
      button.textContent='Loading event path…'
      button.setAttribute('disabled','')
      try {
        const {chart}=await import('./chart.js')
        if(current===generation)dispose=chart(button,rows,labels,date)
      } catch {
        button.textContent='Retry event path'
        button.removeAttribute('disabled')
      }
    })
  } catch(error) {
    if(current!==generation)return
    notice.textContent=error instanceof Error?error.message:'Unable to load. Try again.'
    app.innerHTML='<main><a href="#overview">Overview</a> <button id="retry">Reload</button></main>'
    bind('#retry','click',render)
  }
}
const sessions='BroadcastChannel' in window?new BroadcastChannel('flowpilot-session'):undefined
sessions?.addEventListener('message',()=>navigate('overview'))
$('.skip').addEventListener('click',event=>{event.preventDefault();$('#main')?.focus()})
window.addEventListener('hashchange',render)
window.addEventListener('pageshow',e=>{if(e.persisted)render()})
render()
