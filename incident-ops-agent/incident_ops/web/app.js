"use strict";
const $ = id => document.getElementById(id);
const labels = {
  database_pressure: "Database connection pressure",
  deployment_regression: "Deployment regression",
  upstream_failure: "Upstream dependency failure",
  queue_backlog: "Queue backlog",
  resource_saturation: "Compute resource saturation",
  multiple_signals: "Multiple competing signals",
  inconclusive: "Insufficient evidence",
  healthy: "No actionable incident"
};
const pretty = v => String(v).replaceAll("_", " ");
const toolLabels = {metrics:"Service metrics",events:"Validated event codes",changes:"Deployment history",runbooks:"Runbook catalog"};
let scenarios = [], busy = false;
const node = (tag, content, className) => {
  const n = document.createElement(tag);
  if (content !== undefined && content !== null) n.textContent = String(content);
  if (className) n.className = className;
  return n;
};
async function api(path, body) {
  const options = body === undefined ? {} : {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
  const response = await fetch(path, options);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail : "Request failed (" + response.status + ")");
  }
  return response.json();
}
function notice(message="", error=false) {
  const n=$("notice"); n.hidden=!message; n.textContent=message; n.className=error?"notice error":"notice";
}
function stat(label,value) {
  const item=node("div",null,"stat"); item.append(node("label",label),node("strong",value)); return item;
}
function fields(container, data) {
  const dl=node("dl");
  for (const [k,v] of Object.entries(data)) {
    const row=node("div"); row.append(node("dt",pretty(k)),node("dd",Array.isArray(v)?v.join(", ")||"None":v===null?"None":v));dl.append(row);
  }
  container.append(dl);
}
function render(run) {
  $("result").hidden=false;
  $("run-id").textContent="Run "+run.id.slice(0,8);
  const metrics=run.evidence.find(e=>e.id==="metrics").data;
  $("stats").replaceChildren(stat("Error rate",metrics.error_pct+"%"),stat("P95 latency",metrics.p95_ms+" ms"),stat("DB pool",metrics.db_pool_pct+"%"),stat("Queue lag",metrics.queue_lag_min+" min"));
  $("diagnosis").textContent=labels[run.diagnosis]||pretty(run.diagnosis);
  $("explanation").textContent=run.explanation;
  $("severity").textContent=run.severity;
  $("severity").className="badge "+run.severity;
  $("citations").replaceChildren(...run.citations.map(c=>node("span",toolLabels[c]||c,"chip")));
  const p=$("proposal");p.replaceChildren();
  if (run.proposal) {
    p.append(node("h3",run.proposal.label),node("p",run.proposal.guidance));
    if (run.state==="awaiting_approval") {
      p.append(node("p","No changes have been made. Approve only a local dry-run."));
      const actions=node("div",null,"actions");
      const yes=node("button","Approve simulation","approve"), no=node("button","Reject proposal","reject");
      yes.addEventListener("click",()=>decide(run.id,"approve",yes,no));
      no.addEventListener("click",()=>decide(run.id,"reject",yes,no));
      actions.append(yes,no);p.append(actions);
    } else p.append(node("p",run.simulation?.message||"Proposal rejected; no action taken."));
  } else p.append(node("h3",run.state==="needs_review"?"Needs human review":"No action required"),node("p","No remediation proposal was generated."));
  $("trace").replaceChildren(...run.trace.map(t=>{const li=node("li");li.append(node("span","✓","check"),node("span",toolLabels[t.tool]||t.tool),node("span",t.duration_ms+" ms","mono muted"));return li;}));
  $("trace-foot").textContent=run.duration_ms+" ms total · "+run.model_tokens+" model tokens · "+run.planner_fallbacks+" fallback steps";
  $("evidence").replaceChildren(...run.evidence.map(e=>{
    const card=node("article",null,"panel "+e.id);card.append(node("h3",toolLabels[e.id]||e.id));
    if(e.id==="runbooks"){
      for(const [key,rb] of Object.entries(e.data)){
        const block=node("div",null,"runbook-item");block.append(node("strong",labels[key]||pretty(key)),node("p",rb.guidance));card.append(block);
      }
    }else fields(card,e.data);return card;
  }));
  $("audit").replaceChildren(...run.audit.map(a=>{const li=node("li");li.append(node("strong",pretty(a.event)),node("span",new Date(a.at).toLocaleString(),"muted"));return li;}));
}
async function decide(id,decision,...buttons){
  buttons.forEach(b=>b.disabled=true);
  try{render(await api("/api/runs/"+encodeURIComponent(id)+"/decision",{decision}));notice(decision==="approve"?"Dry-run recorded. No external changes were made.":"Proposal rejected.");await refresh();}
  catch(e){notice(e.message,true);buttons.forEach(b=>b.disabled=false);}
}
async function refresh(){
  try{
    const history=await api("/api/runs");
    $("history-list").replaceChildren(...history.map(run=>{
      const row=node("button",null,"row");row.append(node("strong",run.title),node("span",pretty(run.state),"badge"),node("span",new Date(run.created_at).toLocaleString(),"muted"));
      row.addEventListener("click",async()=>{try{render(await api("/api/runs/"+encodeURIComponent(run.id)));$("investigation").scrollIntoView();}catch(e){notice(e.message,true);}});return row;
    }));
    if(!history.length)$("history-list").append(node("p","No investigations yet. Select a scenario to begin.","muted"));
  }catch(e){notice(e.message,true);}
}
function showScenario(){const s=scenarios.find(x=>x.id===$("scenario").value);$("scenario-description").textContent=s?.description||"";}
$("scenario").addEventListener("change",showScenario);
$("refresh").addEventListener("click",refresh);
$("analyze").addEventListener("click",async()=>{
  if(busy)return;busy=true;$("analyze").disabled=true;$("scenario").disabled=true;notice("Collecting evidence…");
  try{render(await api("/api/analyze",{case_id:$("scenario").value}));notice("Investigation complete. Review the evidence and decision.");await refresh();}
  catch(e){notice(e.message,true);}
  finally{busy=false;$("analyze").disabled=false;$("scenario").disabled=false;}
});
(async()=>{
  try{
    const [health,rows]=await Promise.all([api("/health"),api("/api/scenarios")]);scenarios=rows;
    $("mode").textContent=health.mode==="model-assisted"?"Model-assisted • simulation":"Offline • simulation";
    $("scenario").replaceChildren(...rows.map(s=>{const opt=node("option",s.title+" · "+s.service);opt.value=s.id;return opt;}));
    $("scenario").disabled=false;$("analyze").disabled=false;showScenario();await refresh();
  }catch(e){notice(e.message,true);}
})();
