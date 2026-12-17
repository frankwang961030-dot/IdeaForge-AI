// Helpers are injected so every view uses the same language and escaping rules.
export function workshop({t,esc,btn,date,link,sources,empty,warn,owner,dialog,field,post,select}) {
 const dim=k=>({
  originality:t('Originality','原創性'),improvement:t('Actual impact','實際影響'),
  feasibility:t('Technical feasibility','技術可行性'),verification:t('Constructive criticism','建設性批判'),
  continuity:t('Collaborative participation','協作參與')})[k]
 const money=n=>n==null?t('Unknown','未知'):'$'+Number(n).toFixed(8)
 const model=m=>({offline:t('Offline rules','離線規則'),ollama:t('Local Ollama','本機 Ollama'),deepseek:'DeepSeek Flash'})[m]
 function reason(p){
  const why={
    private:t('Private projects stay local.','私人專案只在本機處理。'),
    consent_required:t('No external processing was requested.','未同意本次外部推論。'),
    not_configured:t('Ask the operator to configure DeepSeek.','請由管理者設定 DeepSeek。'),
    daily_limit:t('The UTC daily limit has been reached.','已達 UTC 每日上限。'),
    context_limit:t('There is too little usable evidence or too much input.','可用證據不足或內容過長。'),
    authentication:t('The operator should verify the provider credential.','請管理者確認供應商認證。'),
    balance:t('Provider balance unavailable.','供應商帳戶餘額不足。'),
    rate_limit:t('The provider is busy. Try again later.','服務忙碌，請稍後再試。'),
    network:t('The service did not respond.','服務未回應。'),
    invalid_response:t('The response failed validation.','模型輸出未通過驗證。')
  }
  return p.fallback?warn(t('Offline fallback. ','已回退至離線規則。')+(why[p.fallback_reason]||t('Model unavailable.','模型無法使用。'))):''
 }
 const sections=p=>[...p.sections,...Object.values(p.analysis||{})]
 const caption=p=>`#${p.id} · ${esc(p.model)} · ${date(p.created_at)}`
 function body(s,n){
  return `<section class="${n?'section':'insight'}"><small>${n?'0'+n+' / ':''}${esc(s.label)}</small>
    <h3>${esc(s.title)}</h3>${s.gap?`<span class="chip improvement">${t('Evidence gap','資料缺口')}</span>`:''}
    <p class="body">${esc(s.text)}</p>${sources(s.sources)}</section>`
 }
 function plan(d){
  const list=d.plans
  return `<div class="row between"><h2>${t('Proposal snapshots','企劃書快照')}</h2>
   <div class="row">${list.length>1?btn('compare',t('Compare versions','比較版本')):''}
   ${owner()?btn('generate',list.length?t('Regenerate','重新生成'):t('Generate proposal','生成企劃書'),'primary','spark'):''}</div></div>
   <div class="provider"><b>${model(d.idea.visibility==='private'&&d.provider==='deepseek'?'offline':d.provider)}</b>
   <p>${t('Each run saves a new proposal and scorecard. Follow a source ID to check the original wording.','生成後會新增企劃書與評分卡。點選來源編號可核對原文。')}</p></div>
   ${list.map((p,j)=>`<details class="panel snapshot" ${j===list.length-1?'open':''}><summary>${caption(p)}</summary>
   ${reason(p)}<div class="row between"><span>${p.analysis?link('idea/'+d.idea.id+'/analysis',t('Conflict analysis','觀點衝突分析')):t('Legacy snapshot','歷史版本')}</span>
   <div class="row">${btn('export:'+p.id,t('Export HTML','匯出 HTML'))}${btn('json:'+p.id,t('Export JSON','匯出 JSON'))}</div></div>
   ${p.usage?`<small>${p.usage.input_tokens??'—'} in · ${p.usage.output_tokens??'—'} out · ${money(p.usage.cost_usd)} USD ${t('estimated','估算')}</small>`:''}
   ${p.sections.map((s,n)=>body(s,n+1)).join('')}</details>`).reverse().join('')||empty(t('Waiting for the creator to generate a proposal.','等待原創者生成企劃書。'))}`
 }
 function analysis(d){
  const history=d.plans.filter(p=>p.analysis).reverse()
  return `<div class="row between"><h2>${t('Where views diverge','觀點分歧')}</h2>${link('idea/'+d.idea.id+'/plan',t('Open proposal','開啟企劃書'))}</div>`+
   (history.map((p,i)=>`<details class="panel" ${i?'':'open'}><summary>${caption(p)}</summary>${reason(p)}
   ${Object.values(p.analysis).map(s=>body(s)).join('')}</details>`).join('')||empty(t('Generate a proposal to review conflicts and unresolved questions.','建立企劃書後可查看衝突與未決問題。')))
 }
 function compare(d){
  const list=d.plans
  const pick=(key,v)=>`<label>${key==='from'?t('Earlier snapshot','基準版本'):t('Compare with','比較版本')}<select name="${key}">${list.map(p=>`<option value="${p.id}" ${p===v?'selected':''}>${caption(p)}</option>`).join('')}</select></label>`
  dialog(t('Compare proposals','比較企劃書'),`<div class="compare">${pick('from',list.at(-2))}${pick('to',list.at(-1))}</div><div id="differences"></div>`)
  const diff=document.querySelector('#differences')
  const show=()=>{
   const get=k=>list.find(p=>p.id===Number(document.querySelector('dialog [name="'+k+'"]').value))
   const a=get('from'), b=get('to')
   const map=p=>new Map(sections(p).map((s,i)=>[s.key||'legacy'+i,s]))
   const left=map(a),right=map(b)
   const cell=s=>s?`<div><b>${esc(s.title)}</b><p>${esc(s.text)}</p><small>${s.sources.map(x=>esc(x.ref)).join(' · ')}</small></div>`:'<div>—</div>'
   let changes=0
   const rows=Array.from(new Set([...left.keys(),...right.keys()])).map(k=>{
    const x=left.get(k),y=right.get(k),changed=JSON.stringify(x)!==JSON.stringify(y)
    if(changed)changes++
    return `<details ${changed?'open':''}><summary>${esc((x||y).title)} · ${changed?t('Changed','有修改'):t('Unchanged','未改動')}</summary><div class="compare">${cell(x)}${cell(y)}</div></details>`
   }).join('')
   diff.innerHTML=`<p>${changes} ${t('changed sections','個段落有修改')} · #${a.id} → #${b.id}</p>`+rows
  }
  document.querySelectorAll('dialog select').forEach(s=>s.onchange=show)
  show()
 }
 function download(d,id,format){
  const p=d.plans.find(x=>x.id===id)
  const title=d.versions.find(v=>'V'+v.id===p.version)?.title||d.idea.title
  const content=format==='json'?JSON.stringify({title,idea_id:d.idea.id,proposal:p},null,2):
   `<!doctype html><html lang="${p.lang==='zh'?'zh-Hant':'en'}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
   <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'"><title>${esc(title)}</title>
   <style>body{max-width:800px;margin:5% auto;padding:20px;font:17px/1.65 system-ui;color:#153934;overflow-wrap:anywhere}h1,h2{line-height:1.2}section{border-top:1px solid #abc;margin:28px auto}blockquote{border-left:3px solid #196;padding-left:18px;margin-inline:0}small{display:block;color:#466}blockquote,h2{break-inside:avoid}</style>
   <strong>IdeaForge AI · ${caption(p)}</strong><h1>${esc(title)}</h1>${reason(p)}
   ${sections(p).map(s=>`<section><h2>${esc(s.title)}</h2><small>${esc(s.label)} ${s.gap?t('· Context only','· 僅供背景參考'):''}</small>
   <p>${esc(s.text)}</p>${s.sources.map(z=>`<blockquote><b>${esc(z.ref)} · ${esc(z.name)} · ${esc(z.kind)}</b><br>${esc(z.quote)}<small>SHA-256 · ${esc(z.sha256)}</small></blockquote>`).join('')}</section>`).join('')}</html>`
  const url=URL.createObjectURL(new Blob([content],{type:format==='json'?'application/json':'text/html;charset=utf-8'}))
  const a=document.createElement('a')
  a.href=url;a.download='IdeaForge-'+d.idea.id+'-v'+id+'.'+format
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),3000)
 }
 function assessment(r){
  return (r.review_required?warn(r.flags.includes('reciprocal_adoption')?t('Reciprocal adoption detected. Review independently before assigning credit.','偵測到相互採納，請另行審核貢獻。'):t('Check the original source before assigning credit.','請先核查原始內容。')):'')+
   (r.ai_review?`<div class="provider"><b>DeepSeek · ${t('Advisory only','僅供參考')} · ${r.ai_share}%</b><p>${r.score} × ${r.ai_review.factor}% = ${r.ai_review.score} · ${esc(r.ai_review.reason)}</p></div>`:'')
 }
 function records(d){
  return `<h2>${t('Assessment history','歷次評分')}</h2>${d.scorecards.slice().reverse().map(s=>`<details class="panel"><summary>#${s.plan_id} · ${date(s.created_at)} · ${esc(s.model)}</summary>
   <p>${Object.entries(s.weights).map(([k,w])=>dim(k)+' '+w+'%').join(' · ')}</p>
   ${s.rows.map(r=>`<div class="line"><b>${esc(r.name)}</b>${r.score}/100 · ${r.share}%</div>${assessment(r)}`).join('')}
   ${d.review_history.filter(r=>r.plan_id===s.plan_id).map(r=>`<blockquote>${t('Human review','人工確認')} · ${date(r.created_at)} · ${esc(r.name)} · ${r.score}/100<br>${esc(r.reason)}</blockquote>`).join('')}</details>`).join('')||empty(t('No assessments recorded.','尚無紀錄。'))}`
 }
 function negotiation(o){
  return `<details class="timeline"><summary>${t('Negotiation history','協商紀錄')} · ${o.history.length}</summary>${o.history.map(x=>`<blockquote><b>${esc(x.name)} · ${esc(x.status)} · USD ${x.amount.toLocaleString()}</b><small> · ${date(x.created_at)}</small><p>${esc(x.terms)}</p></blockquote>`).join('')}</details>`
 }
 function adminPanel(a){
  const c=a.cloud
  return `<section class="panel"><div class="row between"><h2>DeepSeek Flash</h2><span class="chip ${c.configured?'open':'pending'}">${c.configured?t('Credential configured','已設定認證'):t('Credential required','待設定認證')}</span></div>
  <div class="measure">${[[t('Attempts · today UTC','今日次數 · UTC'),c.today_requests+' / '+c.today_limit],[t('Successful · all time','累計成功'),c.successes+' / '+c.requests],[t('Input / output tokens','輸入 / 輸出 Token'),c.input_tokens+' / '+c.output_tokens],[t('Estimated USD · all time','累計估計美元'),money(c.cost_usd)]].map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join('')}</div>
  <p>${t('Today including reservations','今日含預留')} · ${money(c.today_reserved_usd)} / $${c.budget_usd} USD · ${c.cached_tokens} ${t('cached tokens','快取 Token')} · ${c.unknown_usage} ${t('attempts with unknown usage','筆用量未知')}</p><small>${t('Estimated from response tokens. Provider invoices may differ.','按回傳 Token 估計，實際依供應商帳單為準。')}</small></section>
  <div class="panel"><div class="row between"><h2>${t('Contribution weights','貢獻權重')}</h2>${btn('weights',t('Edit weights','修改權重'))}</div>
  ${Object.entries(a.weights).map(([key,w])=>`<div class="line">${dim(key)} <b>${w}%</b></div>`).join('')}</div>`
 }
 function weights(a){
  dialog(t('Edit weights','修改權重'),Object.entries(a.weights).map(([k,v])=>field(k,dim(k)+' %',v,0,100,'number')).join('')+`<output id="total"></output><p>${t('Applies to future snapshots only.','僅套用於新評分卡。')}</p>`,t('Save weights','儲存權重'),data=>{
    const weights=Object.fromEntries(Object.entries(data).map(([k,v])=>[k,Number(v)]))
    if(Object.values(weights).reduce((a,b)=>a+b,0)!==100)throw Error(t('Total must equal 100%.','合計必須為 100%。'))
    return post('admin/weights',{weights})
  })
  const sync=()=>document.querySelector('#total').textContent=t('Total','合計')+' · '+[...document.querySelectorAll('dialog input')].reduce((n,v)=>n+Number(v.value),0)+'%'
  document.querySelectorAll('dialog input').forEach(i=>i.oninput=sync);sync()
 }
 return {dim,plan,analysis,compare,download,assessment,records,negotiation,adminPanel,weights}
}
