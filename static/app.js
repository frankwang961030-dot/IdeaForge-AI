import {workshop} from './studio.js'
import {art, icon} from './art.js'
const $ = s => document.querySelector(s)
const main = $('main'), modal = $('dialog')
let operator
let zh=localStorage.lang==='zh', me={}, detail, page, seq=0, busy=false, timer
const t=(en,cn)=>zh?cn:en
const names={
 Climate:'氣候',Health:'健康',Education:'教育',Technology:'科技',Community:'社區',Other:'其他',
 open:'開放中',closed:'已結束',building:'開發中',public:'公開',private:'私人',
 creator:'原創者',member:'一般會員',collaborator:'協作者',investor:'投資者',admin:'管理員',
 neutral:'中立',support:'支持',oppose:'反對',improvement:'改良提案',branch:'分支構想',
 accepted:'已採納',rejected:'已拒絕',pending:'待審',counter:'反提條件',resolved:'已處理',
 originality:'原創性',improvementScore:'實質改良',feasibility:'可行性',verification:'缺陷驗證',continuity:'持續參與',
 hot:'熱門優先',new:'最新優先',offline:'離線示範',ollama:'本機 Ollama',deepseek:'DeepSeek Flash',hide:'隱藏',dismiss:'駁回',disable:'停用',enable:'啟用'
}
function localize(text){
 if(!zh)return text
 const terms={'technical implementation':'技術實作','documented concern':'記錄的疑慮',' + proposed remedy':'、建議修正','adopted contributions on distinct dates':'不同日期的採納貢獻','Reciprocal adoption requires independent review.':'相互採納需獨立審查。','New proposal and contribution scores':'新企劃書與貢獻評分','New contribution':'新增意見','New reply':'新回覆','New simulated offer':'收到模擬資助提案','New version':'版本更新','Appeal resolved':'申覆已處理','Score appealed':'收到評分申覆','Score reviewed':'評分已確認','Contribution accepted':'意見獲採納','Contribution rejected':'意見未採納','Simulated offer accepted':'已接受模擬資助','Simulated offer rejected':'已拒絕模擬資助','Simulated offer counter':'收到反提條件',
 'No eligible evidence. Adoption and substantive work are required.':'尚無符合資格的證據。需要實質內容並經採納。','adopted change':'已採納改動',' with rationale cue':'，附理由','implementation or viability cue':'實作或可行性線索','failure or risk cue':'失敗或風險線索',' + test cue':'、測試線索',' + quantity':'、數量','first recorded author':'最早記錄作者','attributed fork':'標明出處的分支','originality':'原創性','improvement':'實質改良','feasibility':'可行性','verification':'驗證','continuity':'持續參與'}
 const first=text.split(' · ')[0]
 if(Object.hasOwn(terms,first))return terms[first]+text.slice(first.length)
 return Object.entries(terms).reduce((out,[a,b])=>out.replaceAll(a,b),text)
}
const cats=Object.keys(names).slice(0,6), states=['open','building','closed']
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const label=k=>esc(zh&&names[k]?names[k]:k==='deepseek'?'DeepSeek Flash':k==='hot'?'Most active':k==='new'?'Newest':k.charAt(0).toUpperCase()+k.slice(1))
const date=s=>new Date(s).toLocaleString(zh?'zh-TW':'en-GB',{dateStyle:'medium',timeStyle:'short'})
const options=(list,v)=>list.map(k=>`<option value="${k}" ${v===k?'selected':''}>${label(k)}</option>`).join('')
const select=(n,title,list,v)=>`<label>${title}<select name="${n}">${options(list,v)}</select></label>`
const field=(n,title,v='',min=3,max=1000,type='textarea')=>`<label>${title}${type==='textarea'?`<textarea name="${n}" rows="4" minlength="${min}" maxlength="${max}" required>${esc(v)}</textarea>`:`<input name="${n}" type="${type}" value="${esc(v)}" required ${type==='number'?`min="${min}" max="${max}" step="${n==='score'?'0.01':'1'}"`:`minlength="${min}" maxlength="${max}"`}>`}</label>`
const btn=(a,title,style='',ic='')=>`<button type="button" data-action="${a}" class="${style}" ${style.includes('square')?`aria-label="${esc(title)}" title="${esc(title)}"`:''}>${ic?icon(ic):''}${style.includes('square')?'':title}</button>`
const link=(to,title,ic='')=>`<a href="#${to}" class="${page===to?'active':''}">${ic?icon(ic):''}${title}</a>`
const chip=s=>`<span class="chip ${esc(s)}">${label(s)}</span>`
const avatar=n=>`<span class="avatar" aria-hidden="true">${esc([...n][0].toUpperCase())}</span>`
const empty=msg=>`<div class="empty">${msg}</div>`
const creator=()=>['creator','admin'].includes(me.user?.role)
const owner=()=>me.user?.id===detail?.idea.owner_id
const warn=t=>`<p class="warn">${t}</p>`
function toast(msg){
 $('#toast').textContent=msg
 clearTimeout(timer); timer=setTimeout(()=>$('#toast').textContent='',3500)
}
async function api(path,data){
 let r
 try{r=await fetch('/api/'+path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{cache:'no-store'})}
 catch{throw Error(t('Connection lost. Check the server and retry.','連線中斷，請檢查伺服器並重試。'))}
 const body=await r.json().catch(()=>({}))
 if(r.status===401&&me.user){me={};detail=null;modal.close();main.replaceChildren();await render()}
 if(!r.ok) throw Error((zh?'操作失敗 · ':'')+r.status+' · '+(typeof body.detail==='string'?body.detail:t('Check the fields and try again.','請檢查欄位後重試。')))
 return body
}
function header(){
 const u=me.user, unread=me.notifications?.filter(n=>!n.read).length
 $('.skip').textContent=t('Skip to content','跳到主內容')
 document.documentElement.lang=zh?'zh-Hant':'en'
 document.documentElement.dataset.theme=localStorage.theme||'light'
 $('#disclaimer').textContent=t('Local sandbox · Simulated funding only','本機沙盒 · 僅模擬資助')
 $('header').innerHTML=`<div class="bar wrap">
 <a class="brand" href="#discover">${icon('forge')}IdeaForge<span>AI</span></a>
 <nav>${link('discover',t('Discover','探索'))}${link('market',t('Funding','資助市場'))}${u?link('saved',t('Saved','收藏')):''}${creator()?link('mine',t('My ideas','我的創意')):''}${u?.role==='admin'?link('admin',t('Admin','管理')):''}</nav>
 <div class="row tools">${btn('lang',zh?'EN':'繁中','ghost')}${btn('theme',t('Toggle theme','切換主題'),'square ghost',localStorage.theme==='dark'?'sun':'moon')}
 ${u?btn('alerts',t('Notifications','通知'),'square ghost '+(unread?'dot':''),'bell')+btn('account',avatar(u.name)+`<span class="wide">${esc(u.name)}</span>`,'ghost account'):btn('login',t('Sign in','登入'),'ghost')+btn('register',t('Join','註冊'),'primary')}</div></div>`
 if(u)$('.account').setAttribute('aria-label',t('Account','帳號')+' · '+u.name)
}
const save=i=>btn('save:'+i.id,i.saved?t('Remove bookmark','取消收藏'):t('Bookmark','收藏'),'square bookmark '+(i.saved?'filled':''),'save')
function card(i){
 return `<article class="card">
 <div class="art art${cats.indexOf(i.category)}">${art(cats.indexOf(i.category),i.id)}${save(i)}</div>
 <div class="pad"><div class="row between"><small class="eyebrow">${label(i.category)}</small>${chip(i.visibility==='private'?'private':i.status)}</div>
 <h2>${link('idea/'+i.id+(page==='market'?'/funding':''),esc(i.title))}</h2>
 <p class="clamp">${esc(i.body)}</p>
 <div class="row meta">${avatar(i.owner)}${esc(i.owner)}<span class="space"></span>${icon('up')}${i.support} ${icon('down')}${i.oppose} ${icon('chat')}${i.count}</div></div></article>`
}
let filters={q:'',category:'',status:'',sort:'hot'}
async function gallery(id){
 const market=page==='market'
 let f={...filters}
 if(['mine','saved'].includes(page))f[page]=1
 const {ideas:all}=await api('ideas?'+new URLSearchParams(f))
 if(id!==seq)return
 const ideas=market?all.filter(i=>i.visibility==='public'):all
 const title={discover:t('Explore ideas','探索創意'),market:t('Funding market','資助市場'),mine:t('My ideas','我的創意'),saved:t('Saved ideas','已收藏創意')}[page]
 const sub=market?t('Explore public projects and propose simulated support.','探索公開專案，提出模擬資助。'):t('Find a project, challenge an assumption, or contribute a better solution.','找到感興趣的專案，提出質疑，或一起改良解決方案。')
 main.innerHTML=`<section class="intro row between"><div><div class="eyebrow"><i></i>${t('Innovation network','創新協作網絡')}</div><h1>${title}</h1><p>${sub}</p></div>
 ${creator()||!me.user?btn('new',t('New idea','發布創意'),'primary big','plus'):''}</section>
 <form id="filters" class="row"><label class="search">${icon('search')}<input type="search" name="q" aria-label="${t('Search','搜尋')}" value="${esc(f.q)}" maxlength="100" placeholder="${t('Search ideas…','搜尋創意…')}"></label>
 <select aria-label="${t('Category','分類')}" name="category"><option value="">${t('All categories','所有分類')}</option>${options(cats,f.category)}</select>
 <select aria-label="${t('Status','狀態')}" name="status"><option value="">${t('All stages','所有階段')}</option>${options(states,f.status)}</select>
 <select aria-label="${t('Sort','排序')}" name="sort">${options(['hot','new'],f.sort)}</select>
 <button class="primary">${t('Search','搜尋')}</button></form>
 <div class="results">${ideas.length} ${t(ideas.length===1?'project':'projects','個專案')} ${f.q||f.category||f.status?btn('clear',t('Clear filters','清除篩選'),'ghost'):''}</div>
 <section class="grid">${ideas.map(card).join('')||empty(t('No ideas here yet. Try another filter or save a project.','目前沒有創意。請更換篩選條件或收藏專案。'))}</section>`
 $('#filters').onchange=e=>{if(e.target.tagName==='SELECT')$('#filters').requestSubmit()}
}
const tabs=()=>({discussion:t('Discussion','討論'),versions:t('History','歷史版本'),analysis:t('Analysis','分析'),plan:t('AI proposal','AI 企劃書'),scores:t('Contributions','貢獻分配'),funding:t('Funding','資助')})
function studio(k){
 const {idea:i,collaborators:people}=detail, u=me.user
 const tab=Object.hasOwn(tabs(),k)?k:'discussion'
 const base='idea/'+i.id+'/'
 main.innerHTML=`<div class="row between crumb">${link('discover',t('All ideas','所有創意'),'back')}<div class="row">
 ${owner()?btn('edit',t('Edit idea','修改創意')):''}${creator()&&i.visibility==='public'?btn('fork',t('Fork','建立分支'),'','branch'):''}${u&&!owner()?btn('report',t('Report','檢舉'),'ghost'):''}${save(i)}</div></div>
 <div class="studio"><div><div class="row"><strong class="eyebrow">${label(i.category)}</strong>${chip(i.status)}${chip(i.visibility)}${i.parent_id?link('idea/'+i.parent_id,t('From #','源自 #')+i.parent_id):''}</div>
 <h1>${esc(i.title)}</h1><div class="row meta">${avatar(i.owner)}${esc(i.owner)} · ${date(i.created_at)}</div><p class="body">${esc(i.body)}</p></div>
 <aside><div class="row">${icon('up')} ${i.support} ${t('support','支持')} ${icon('down')} ${i.oppose} ${t('oppose','反對')}</div><hr>
 <small>${t('Collaborators','協作者')} · ${people.length}</small><div class="row people">${people.map(p=>`<span>${avatar(p.name)} ${esc(p.name)}</span>`).join('')}</div></aside></div>
 <nav class="tabs">${Object.entries(tabs()).map(([key,v])=>`<a class="${tab===key?'active':''}" href="#${base+key}">${v}</a>`).join('')}</nav>
 <section class="stack">${({discussion,versions,analysis:()=>tools.analysis(detail),plan:()=>tools.plan(detail),scores,funding})[tab]()}</section>`
}
function discussion(){
 const {idea:i,comments:c}=detail
 return `<div class="row between"><h2>${t('Community input','社群意見')} · ${c.length}</h2>${i.status!=='closed'&&i.visibility==='public'?btn('comment',t('Contribute','參與討論'),'primary','plus'):''}</div>`+
 (c.map(x=>`<article class="panel ${x.parent_id?'reply':''}" tabindex="-1" id="C${x.id}">
 <div class="row">${avatar(x.name)}<b>${esc(x.name)}</b>${chip(x.kind)}${x.status==='pending'?'':chip(x.status)}<small>C${x.id} · ${date(x.created_at)}</small></div>
 ${x.parent_id?btn('source:C'+x.parent_id,t('Reply to C','回覆 C')+x.parent_id,'ghost'):''}<p class="body">${esc(x.body)}</p>
 <div class="row">${me.user&&i.status!=='closed'&&i.visibility==='public'?btn('comment:'+x.id,t('Reply','回覆'),'ghost','chat'):''}
 ${me.user&&me.user.id!==x.user_id?btn('report:'+x.id,t('Report','檢舉'),'ghost'):''}
 ${owner()&&x.user_id!==me.user.id&&x.status==='pending'?btn('accept:'+x.id,t('Adopt','採納'),'soft')+btn('reject:'+x.id,t('Reject','拒絕')):''}</div></article>`).join('')||empty(t('No contributions yet.','尚無討論。')))
}
function versions(){
 return detail.versions.map((v,j)=>`<article class="panel" tabindex="-1" id="V${v.id}"><small>V${v.id} · ${j===0?t('First visible version','最早可見版本'):t('Revision','修訂')} · ${date(v.created_at)}</small><h3>${esc(v.title)}</h3><p class="body">${esc(v.body)}</p>${chip(v.status)} ${chip(v.visibility)}</article>`).reverse().join('')
}
function sources(list){
 return (list||[]).map(s=>`<blockquote>${btn('source:'+esc(s.ref),esc(s.ref),'soft')} <strong>${esc(s.name)}</strong> · ${esc(s.quote??s.body)}</blockquote>`).join('')
}
const tools=workshop({t,esc,btn,date,link,sources,empty,warn,owner,dialog,field,post,select})
async function runProposal(base,consent){
 const progress=$('#generation')
 progress.hidden=false
 progress.textContent=t('Preparing a new snapshot. Your previous version is safe.','正在建立快照，既有版本已保留。')
 modal.close()
 try{await post(base+'generate',{lang:zh?'zh':'en',cloud_consent:consent})}
 finally{progress.hidden=true}
}
function appeals(list,admin=false){
 return list.map(a=>`<article class="panel"><div class="row">${link('idea/'+a.idea_id+'/scores','#'+a.idea_id)} ${esc(a.name)} · ${chip(a.status)} <small>${t('Snapshot','快照')} #${a.plan_id}</small></div>
 <p>${esc(a.reason)}</p>${a.response?`<blockquote>${esc(a.response)}</blockquote>`:''}${admin&&a.status==='open'?btn('resolve:'+a.id,t('Resolve','處理申覆'),'primary'):''}</article>`).join('')||empty(t('No appeals.','暫無申覆。'))
}
function scores(){
 const {scores:s,reviews}=detail
 return warn(t('Suggested shares reflect relative contribution only. No equity, legal rights or money are allocated. A creator can review the scores. Participants can appeal.','建議比例僅呈現相對貢獻，不分配股權、法律權利或資金。原創者可確認分數，參與者可申覆。'))+
 (s?`<div class="row between"><h2>${esc(s.model)} · #${s.plan_id}</h2>${link('idea/'+detail.idea.id+'/plan',t('View proposal','查看企劃書'))}</div>
 ${s.rows.map(r=>{
 const review=reviews.find(v=>v.user_id===r.user_id)
 return `<article class="panel"><div class="row">${avatar(r.name)}<h3>${esc(r.name)}</h3><span class="space"></span>${t('Score','分數')} <b>${r.score}/100</b> · ${t('Suggested','建議')} <b>${r.share}%</b></div>
 ${tools.assessment(r)}<meter min="0" max="100" value="${r.share}" aria-label="${esc(r.name)}"></meter>
 <details><summary>${t('Evidence & calculation','證據及計算')}</summary>
 ${Object.entries(s.weights).map(([key,w])=>`<div class="line">${s.labels?tools.dim(key):label(key)} <span>${r.dimensions[key]} × ${w}% = ${+(r.dimensions[key]*w/100).toFixed(2)}</span></div>`).join('')}
 <ul>${r.evidence.map(v=>`<li>${esc(localize(v))}</li>`).join('')}</ul>${sources(r.sources)}</details>
 ${review?`<p class="ok">${t('Human review','人工確認')} · ${review.score}/100 · ${esc(review.reason)}</p>`:`<p>${t('Awaiting human review','等待人工確認')}</p>`}
 <div class="row">${owner()?btn('review:'+r.user_id,t('Review score','確認或調整'),'soft'):''}${me.user?.id===r.user_id?btn('appeal',t('Appeal','申覆')):''}</div></article>`
 }).join('')}`:empty(t('A scorecard is created with each proposal.','生成企劃書時會建立評分卡。')))+`<h2>${t('Appeals','申覆紀錄')}</h2>`+appeals(detail.appeals)+(s?tools.records(detail):"")
}
const safety=()=>warn(t('Simulation only. Accepting transfers no funds, equity or collaborator rights.','僅供模擬。接受提案不會轉移資金、股權或協作者的權利。'))
function funding(){
 const investor=me.user?.role==='investor', i=detail.idea
 return safety()+`<div class="row between"><h2>${t('Private offers','私人資助提案')}</h2>${investor&&i.visibility==='public'&&i.status!=='closed'?btn('offer',t('Make offer','提出資助'),'primary'):''}</div>`+
 (detail.offers.map(o=>`<article class="panel"><div class="row"><h2>USD ${o.amount.toLocaleString()}</h2>${chip(o.status)} · ${esc(o.name)}</div><p>${esc(o.terms)}</p>
 ${tools.negotiation(o)}
 ${o.original_amount?`<blockquote>${t('Original','原案')} USD ${o.original_amount} · ${esc(o.original_terms)}</blockquote>`:''}
 ${(o.status==='pending'&&owner()||o.status==='counter'&&investor)&&i.visibility==='public'?`<div class="row">${btn('accepted:'+o.id,t('Accept simulation','接受模擬提案'),'primary')}${owner()?btn('counter:'+o.id,t('Counter','反提條件')):''}${btn('rejected:'+o.id,t('Decline','拒絕'))}</div>`:''}</article>`).join('')||empty(t('Only investors can send offers. Terms are visible to the two parties.','限投資者送出提案。條件僅雙方可見。')))
}
function admin(a){
 operator=a
 main.innerHTML=`<section class="stack"><h1>${t('Administration','管理後台')}</h1>
 <div class="panel row between"><b>${esc(a.system)}</b> ${t('Generations','產生文件次數')} · ${a.usage} ${btn('model:'+a.model,t('Model','模型')+' · '+label(a.model))}</div>
 <p>${t('API requests since startup','啟動後 API 請求')} · ${a.api_stats.requests}　 ${t('Error responses','錯誤回應')} · ${a.api_stats.errors}</p>
 ${tools.adminPanel(a)}
 <h2>${t('Appeals','申覆')}</h2>${appeals(a.appeals,true)}
 <h2>${t('Moderation','檢舉審查')}</h2>${a.reports.map(r=>`<div class="panel row">${link('idea/'+r.idea_id,'#'+r.idea_id)} ${r.comment_id?'C'+r.comment_id:''} ${esc(r.reason)} · ${esc(r.status)} ${r.status==='open'?btn('hide:'+r.id,t('Hide content','隱藏內容'))+btn('dismiss:'+r.id,t('Dismiss','駁回')):''}</div>`).join('')||empty(t('No reports.','暫無檢舉。'))}
 <details open class="panel"><summary>${t('Accounts','帳號')} · ${a.users.length}</summary>${a.users.map(u=>`<div class="line"><span>${esc(u.name)} · ${label(u.role)}</span>${u.role==='admin'?'':btn((u.disabled?'enable:':'disable:')+u.id,u.disabled?t('Enable','啟用'):t('Disable','停用'))}</div>`).join('')}</details>
 <details class="panel"><summary>${t('Audit log','稽核紀錄')}</summary>${a.audit.map(v=>`<div class="line">${esc(v.name)} · ${esc(v.action)} ${v.target?'#'+v.target:''} <small>${date(v.created_at)}</small></div>`).join('')}</details></section>`
}
async function render(reset=true){
 const id=++seq
 const [raw,i,k]=location.hash.slice(1).split('/')
 const route=['market','mine','saved','admin'].includes(raw)||raw==='idea'&&/^\d+$/.test(i)?raw:'discover'
 if(page!==route) filters={q:'',category:'',status:'',sort:'hot'}
 page=route||'discover'
 modal.close()
 const scroll=reset?0:scrollY
 main.setAttribute('aria-busy','true')
 try{
 const account=await api('me')
 if(id!==seq)return
 me=account; detail=null; operator=null; header()
 if(page==='idea'&&/^\d+$/.test(i)){
 const d=await api('ideas/'+i)
 if(id!==seq)return
 detail=d;studio(k)
 }else if(page==='admin'){
 const a=await api('admin');if(id===seq)admin(a)
 }else await gallery(id)
 }catch(e){if(id===seq)main.innerHTML=empty(esc(e.message)+' '+btn('retry',t('Retry','重試'))+' '+link('discover',t('Home','首頁')))}
 finally{if(id===seq){main.removeAttribute('aria-busy');if(reset)main.focus({preventScroll:true});window.scrollTo(0,scroll)}}
}
function dialog(title,content,submit,action){
 modal.innerHTML=`<form><div class="row between"><h2 id="modalTitle">${title}</h2>${btn('close',t('Close','關閉'),'square ghost','close')}</div>
 ${content}<div role="alert"></div>${submit?`<button class="primary big">${submit}</button>`:''}</form>`
 if(!modal.open) modal.showModal()
 const form=$('dialog form')
 form.onsubmit=e=>{
 e.preventDefault()
 const data=Object.fromEntries(new FormData(form))
 for(const key of ['score','amount'])if(key in data)data[key]=Number(data[key])
 if(action)guard(()=>action(data))
 }
}
async function guard(fn){
 if(busy)return
 busy=true
 const b=$('dialog button:not([type])')
 if(b){b.disabled=true;b.setAttribute('aria-busy','true')}
 try{await fn()}catch(e){
 if(modal.open)$('dialog [role=alert]').textContent=e.message
 else toast(e.message)
 }finally{busy=false;if(b){b.disabled=false;b.removeAttribute('aria-busy')}}
}
async function post(path,data={},to=''){
 const out=await api(path,data)
 if(['login','logout','register'].includes(path))localStorage.setItem('sessionChange',String(Date.now()))
 modal.close()
 const dest=to==='created'?'idea/'+out.id:to
 if(dest&&location.hash!=='#'+dest)location.hash=dest
 else await render(false)
 toast(t('Done','操作完成'))
}
function auth(reg){
 const sign=t('Sign in','登入'),join=t('Create account','建立帳號')
 dialog(reg?join:sign,field('name',t('Username','使用者名稱'),'',2,32,'text')+field('password',t('Password · 10+ characters','密碼 · 至少 10 字元'),'',10,128,'password')+
 (reg?select('role',t('Role','角色'),['creator','collaborator','investor','member']):'')+
 btn(reg?'login':'register',reg?sign:join,'ghost'),reg?join:sign,d=>post(reg?'register':'login',d))
}
function action(value){
 const [a,x]=value.split(':'), id=Number(x), u=me.user, i=detail?.idea, base='ideas/'+i?.id+'/'
 const versionId=detail?.versions.at(-1)?.id, planId=detail?.scores?.plan_id
 const reason=field('reason',t('Reason and evidence','理由與證據'))
 const send=t('Submit','送出'), confirm=t('Confirm','確認')
 switch(a){
 case 'theme':localStorage.theme=localStorage.theme==='dark'?'light':'dark';return header()
 case 'lang':toast('');zh=!zh;localStorage.lang=zh?'zh':'en';return render(false)
 case 'close':return modal.close()
 case 'retry':return render()
 case 'clear':filters={q:'',category:'',status:'',sort:'hot'};return render()
 case 'login':case 'register':return auth(a==='register')
 case 'account':return dialog(esc(u.name),chip(u.role)+btn('logout',t('Sign out','登出')))
 case 'logout':return post('logout',{},'discover')
 case 'alerts':return dialog(t('Notifications','通知'),me.notifications.map(n=>`<div class="line ${n.read?'':'ok'}">${link('idea/'+n.idea_id,esc(localize(n.text)))}</div>`).join('')||empty(t('No updates.','暫無通知。')),t('Mark all read','全部已讀'),()=>post('read'))
 case 'source':{
 const target=document.getElementById(x)
 if(target){target.scrollIntoView({block:'center'});target.focus();return}
 const key=x[0]==='V'?'versions':'discussion'
 if(!/^[VC]\d+$/.test(x))return
 history.pushState(null,'','#idea/'+i.id+'/'+key)
 studio(key)
 document.getElementById(x)?.scrollIntoView({block:'center'});document.getElementById(x)?.focus({preventScroll:true})
 return
 }
 }
 if(a==='compare')return tools.compare(detail)
 if(a==='export'||a==='json')return tools.download(detail,id,a==='json'?'json':'html')
 if(!u)return auth(a==='new')
 switch(a){
 case 'save':return post('ideas/'+id+'/save')
 case 'new':case 'edit':case 'fork':{
 const edit=a==='edit', v=edit?i:{}, fork=a==='fork'
 return dialog(edit?t('Save revision','儲存新版本'):fork?t('Fork idea','建立分支'):t('New idea','新創意'),
 field('title',t('Title','標題'),v.title,3,120,'text')+field('body',t('Problem and solution','問題與解決方案'),v.body,10,5000)+
 select('category',t('Category','分類'),cats,fork?i.category:v.category)+select('visibility',t('Visibility','可見性'),['public','private'],v.visibility)+
 (edit?select('status',t('Stage','階段'),states,v.status):''),edit?t('Save revision','儲存新版本'):t('Publish','發布'),d=>post(edit?base+'edit':'ideas',fork?{...d,parent_id:i.id}:edit?{...d,version_id:versionId}:d,edit?'':'created'))
 }
 case 'comment':return dialog(id?t('Reply','回覆'):t('Contribute','參與討論'),select('kind',t('Position','意見類型'),['neutral','support','oppose','improvement','branch'])+field('body',t('Contribution','意見內容'),'',3,2000),send,d=>post(base+'comments',id?{...d,parent_id:id}:d))
 case 'accept':case 'reject':return post('comments/'+id+'/decide',{status:a==='accept'?'accepted':'rejected'})
 case 'report':return dialog(t('Report content','檢舉內容'),reason,send,d=>post(base+'report',id?{...d,comment_id:id}:d))
 case 'weights':return tools.weights(operator)
 case 'generate':{
  if(detail.provider!=='deepseek'||i.visibility!=='public')return runProposal(base,false)
  return dialog(t('Use DeepSeek Flash?','使用 DeepSeek Flash？'),
    warn(t('This request sends selected public excerpts and pseudonymous contribution evidence to DeepSeek. Remove personal details first. API use may incur charges.','本次會將篩選後的公開摘錄及以代號表示的貢獻證據送至 DeepSeek。請先移除個資。API 用量可能產生費用。'))+
    btn('localonly',t('Use offline rules instead','僅使用離線規則')),t('Send once and generate','同意本次傳送並生成'),()=>runProposal(base,true))
 }
 case 'localonly':return runProposal(base,false)
 case 'appeal':return dialog(t('Appeal your score','申覆評分'),reason,send,d=>post(base+'appeals',{...d,plan_id:planId}))
 case 'review':{
 const r=detail.scores.rows.find(v=>v.user_id===id)
 return dialog(t('Review','確認')+' · '+esc(r.name),field('score',t('Score','評分'),r.score,0,100,'number')+reason,confirm,d=>post(base+'review',{...d,user_id:id,plan_id:planId}))
 }
 case 'resolve':return dialog(t('Resolve appeal','處理申覆'),field('response',t('Response','回覆')),send,d=>post('appeals/'+id+'/resolve',d))
 case 'offer':case 'counter':return dialog(a==='offer'?t('Simulated offer','模擬資助'):t('Counteroffer','反提條件'),safety()+field('amount',t('Amount in USD','美元金額'),'',1,1000000000,'number')+field('terms',t('Terms','合作條件')),send,d=>a==='offer'?post(base+'offers',d):post('offers/'+id+'/decide',{...d,status:'counter'}))
 case 'accepted':case 'rejected':return dialog(a==='accepted'?t('Accept simulation?','確認接受模擬提案？'):t('Decline offer?','拒絕資助？'),safety(),confirm,()=>post('offers/'+id+'/decide',{status:a}))
 case 'model':return dialog(t('Model settings','模型設定'),select('model',t('Provider','提供者'),['offline','deepseek','ollama'],x),confirm,d=>post('admin/model',d))
 case 'hide':case 'dismiss':case 'enable':case 'disable':return dialog(t('Confirm action','確認操作'),`<p>${label(a)} #${id}</p>`,confirm,()=>['hide','dismiss'].includes(a)?post('admin/reports/'+id,{action:a}):post('admin/users/'+id,{disabled:a==='disable'}))
 }
}
document.addEventListener('click',e=>{
 if(e.target.closest('.skip')){e.preventDefault();main.focus();return}
 const b=e.target.closest('[data-action]')
 if(b)guard(()=>action(b.dataset.action))
 if(e.target.closest('dialog a'))modal.close()
})
document.addEventListener('submit',e=>{
 if(e.target.id==='filters'){
 e.preventDefault();filters=Object.fromEntries(new FormData(e.target));render()
 }
})
modal.addEventListener('close',()=>{if(!modal.open)modal.replaceChildren()})
window.addEventListener('storage',event=>{
 if(event.key==='sessionChange'){
  operator=null
  me={};detail=null;modal.close();main.replaceChildren();header();render()
 }
})
window.addEventListener('hashchange',()=>render())
render()

