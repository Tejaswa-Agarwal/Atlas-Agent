"use strict";
const $ = id => document.getElementById(id);
let csrf = "", actor = null, page = "Overview", generation = 0, offset = 0, teamTab = "Members", logTab = "Requests";
let chartObserver = null, fieldId = 0;
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function button(text, action, cls) {
  const b = el("button", text, cls);
  b.type = "button"; b.addEventListener("click", action); return b;
}
function group(cls, ...children) {
  const n = el("div", undefined, cls); n.append(...children); return n;
}
function panel(title, ...actions) {
  const n = el("section", undefined, "panel");
  n.append(group("panel-top", el("h2", title), group("actions", ...actions))); return n;
}
const duration = ms => ms < 1000 ? Math.round(ms) + " ms" : (ms / 1000).toFixed(1) + " s";
function clock(value) {
  const d = typeof value === "number" ? new Date(value * 1000) : new Date(value.replace(" ", "T") + "Z");
  return d.toLocaleString(undefined, {month:"short", day:"numeric", hour:"2-digit", minute:"2-digit"});
}
function badge(text, warm = false) { return el("span", text, warm ? "badge warm" : "badge"); }
const providerName = name => ({nvidia:"NVIDIA NIM",openrouter:"OpenRouter"}[name] || name);
async function api(path, method = "GET", body) {
  const key = csrf;
  const res = await fetch("/v1/" + path, {method, headers:{"X-Atlas-CSRF":key, "Content-Type":"application/json"},
    body:body === undefined ? undefined : JSON.stringify(body), cache:"no-store", credentials:"same-origin", redirect:"error"});
  if (key !== csrf) throw new Error("Session ended.");
  if (!res.ok) {
    const info = await res.json().catch(() => ({}));
    if (res.status === 401 && actor) clearSession();
    throw new Error(typeof info.detail === "string" ? info.detail :
      (Array.isArray(info.detail) ? info.detail.map(e => e.loc.slice(1).join(".") + " " + e.msg).join(". ") : "Request failed (" + res.status + ")"));
  }
  return res.json();
}
function clearSession() {
  generation++; csrf="";actor=null;$("token").value="";$("password").value="";
  $("content").replaceChildren();$("modal").close();$("dialog-body").replaceChildren();
  $("access-mode").value="login";$("proof").value="";$("shell").hidden=true;$("login").hidden=false;chartObserver?.disconnect();accessMode();
}
$("logout").onclick=async()=>{
  try{await api("browser/logout","POST");clearSession();}catch(err){$("error").hidden=false;$("error").textContent=err.message;}
};
let setup=false;
function accessMode(){
  const mode=setup?"claim":$("access-mode").value, account=mode!=="token", activation=["claim","accept"].includes(mode);
  $("access-mode").disabled=setup;$("proof-fields").hidden=!activation;$("proof").required=activation;
  $("token-fields").hidden=account;$("token").required=!account;$("account-fields").hidden=!account;
  $("username").required=account;$("password").required=account;$("password").minLength=activation?12:1;
  $("password").autocomplete=activation?"new-password":"current-password";
  $("access-title").textContent=setup?"Claim this installation":mode==="accept"?"Join your team":"Sign in to Atlas";
  $("access-help").textContent=activation?(setup?"Enter your installer’s setup code and choose an owner login.":"Enter your invitation code and choose your login.")+" Use at least 12 characters for the password.":"";
  $("access-submit").textContent=activation?"Create account":"Sign in";
}
$("access-mode").onchange=accessMode;
async function enter(who, next){
  actor=who;$("identity").textContent=who.role;$("token").value="";$("password").value="";$("proof").value="";
  $("login").hidden=true;$("shell").hidden=false;teamTab="Members";logTab="Requests";
  const admin=["owner","admin"].includes(who.role);
  document.querySelectorAll("nav button").forEach(b=>b.hidden=!admin&&b.dataset.page!=="Chat");
  navigate(next || (admin?"Overview":"Chat"));
}
$("signin").onsubmit=async event=>{
  event.preventDefault();const mode=setup?"claim":$("access-mode").value, b=$("access-submit");
  b.disabled=true;$("login-error").textContent="";
  try{
    const body=mode==="token"?{token:$("token").value.trim()}:{login:$("username").value.trim(),password:$("password").value};
    if(["accept","claim"].includes(mode))body.code=$("proof").value.trim();
    const who=await api("browser/"+(mode==="token"?"login":mode),"POST",body);
    csrf=who.csrf;setup=false;await enter(who,mode==="claim"?"Providers":null);
  }catch(err){$("login-error").textContent=err.message;}finally{b.disabled=false;}
};
async function boot(){
  try{
    const invite=new URLSearchParams(location.hash.slice(1)).get("invite");
    if(invite)history.replaceState(null,"",location.pathname+location.search);
    const state=await api("browser/state");setup=state.setup;
    if(state.user){
      csrf=state.csrf;
      if(!invite){await enter(state.user);return;}
    }
    if(invite){$("access-mode").value="accept";$("proof").value=invite;}
    accessMode();
  }catch(err){$("login-error").textContent=err.message;}
}
function navigate(next) {
  page = next; offset = 0; load();
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => navigate(b.dataset.page));
$("refresh").onclick = () => load();
$("close").onclick = () => $("modal").close();
$("modal").addEventListener("close", () => { if (!$("modal").open) { $("dialog-body").replaceChildren(); $("modal-error").textContent = ""; } });
function dialog(title, ...nodes) {
  $("modal-title").textContent = title; $("modal-error").textContent = "";
  $("dialog-body").replaceChildren(...nodes);
  if (!$("modal").open) $("modal").showModal();
}
function table(headings, rows, empty) {
  if (!rows.length) return el("p", empty, "empty");
  const t = el("table"), head = t.createTHead().insertRow();
  headings.forEach(h => head.append(el("th",h)));
  const body = t.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of row) {
      const td = tr.insertCell();
      if (value instanceof Node) td.append(value); else td.textContent = value ?? "—";
    }
  }
  return group("scroll", t);
}
function pager(n, at, change) {
  const prev = button("Previous", () => change(at - 50));
  const next = button("Next", () => change(at + 50));
  prev.disabled = at === 0; next.disabled = n < 50;
  return group("pager", prev, next);
}
function paginate(n) { return pager(n, offset, pos => { offset = pos; load(); }); }
function metric(label, value, foot) {
  return group("metric", el("label",label),el("b",value),el("small",foot));
}
function line(key, value) { return group("line",el("span",key),value instanceof Node ? value : el("b",value)); }
function logTable(data) {
  return table(["Time","Request","Provider","Outcome","Duration"], data.map(r => [
    clock(r.created_at), el("code",r.id.slice(0,8)),r.provider ? providerName(r.provider) : "—",
    badge(r.outcome,r.outcome !== "success"),duration(r.duration_ms)]),"No interactive requests recorded.");
}
function canvasSize(c) {
  const w = c.clientWidth, h = c.clientHeight, scale = Math.min(window.devicePixelRatio || 1,2);
  c.width = Math.round(w*scale); c.height = Math.round(h*scale);
  const ctx = c.getContext("2d"); ctx.scale(scale,scale); return {ctx,w,h};
}
function activityChart(days) {
  const c = el("canvas",undefined,"chart");
  c.setAttribute("role","img"); c.setAttribute("aria-label", days.map(d => d.day + ": " + d.requests + " requests").join(", "));
  const draw = () => {
    const {ctx,w,h} = canvasSize(c);
    if (!w) return;
    const max = Math.max(2,...days.map(d=>d.requests)), bottom=h-28, top=14, left=31, slot=(w-left-3)/7;
    ctx.font="11px sans-serif"; ctx.textAlign="right";
    for (const fraction of [0,.5,1]) {
      const mark=Math.round(max*fraction), y=bottom-(bottom-top)*mark/max;
      ctx.fillStyle="#536969";ctx.fillText(String(mark),left-8,y+3);
      ctx.strokeStyle="#dbe3df";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(w,y);ctx.stroke();
    }
    days.forEach((d,i)=>{
      const x=left+(i+.5)*slot, bw=Math.min(37,slot*.57), height=(bottom-top)*d.requests/max;
      ctx.fillStyle="#aa5132";ctx.fillRect(x-bw/2,bottom-height,bw,height);
      const good=(bottom-top)*d.successful/max;
      ctx.fillStyle="#2a5b60";ctx.fillRect(x-bw/2,bottom-good,bw,good);
      ctx.textAlign="center";ctx.fillStyle="#536969";ctx.fillText(d.day.slice(5),x,h-8);
    });
  };
  chartObserver = new ResizeObserver(draw);chartObserver.observe(c);return c;
}
async function overview() {
  const [v,recent] = await Promise.all([api("admin/overview"),api("admin/requests")]);
  const total=v.activity.reduce((a,d)=>a+d.requests,0), success=v.activity.reduce((a,d)=>a+d.successful,0);
  const metrics=group("metrics",metric("Requests",total,"Last 7 UTC days"),metric("Success rate",total?Math.round(100*success/total)+"%":"—","Interactive requests"),metric("Active jobs",v.active_jobs,v.schedules+" enabled schedules"));
  const activity=panel("Request activity",el("small","7 days · UTC"));
  activity.append(activityChart(v.activity),group("legend",el("small","Successful","good"),el("small","Rejected or unavailable","bad")));
  const health=panel("System health",badge("Online"));
  health.append(line("Controller","v"+v.version),line("Uptime",Math.floor(v.uptime_seconds/60)+" min"),
    line("SQLite",v.db_mode.toUpperCase()),line("Discord",v.discord),line("Worker access",v.worker_access));
  const logs=panel("Recent requests",button("View logs",()=>navigate("Logs"))); logs.append(logTable(recent.slice(0,5)));
  return [metrics,group("split",activity,health),logs];
}
function input(type="text", value="") { const n=el("input");n.type=type;n.value=value;return n; }
function select(values, current) {
  const n=el("select");for (const [v,t] of values){const o=el("option",t);o.value=v;n.append(o);}n.value=current;return n;
}
function field(text, control) {
  const label=el("label",text);
  control.id="field-"+(++fieldId);label.htmlFor=control.id;
  return group("field",label,control);
}
function form(title, fields, action, onSubmit) {
  const f=el("form",undefined,"stack");const submit=el("button",action,"primary");submit.type="submit";
  f.append(...fields,submit);
  f.onsubmit=async e=>{
    e.preventDefault();submit.disabled=true;$("modal-error").textContent="";
    try{await onSubmit();}catch(err){$("modal-error").textContent=err.message;}finally{submit.disabled=false;}
  };
  dialog(title,f);
}
function roleSelect(role="member"){return select((actor.role==="owner"?["admin","member","viewer"]:["member","viewer"]).map(r=>[r,r]),role);}
function newUser(){
  const name=input(),role=roleSelect(),discord=input();name.required=true;name.maxLength=100;discord.pattern="[1-9][0-9]{0,19}";
  form("Add team member",[field("Name",name),field("Role",role),field("Discord user ID (optional)",discord)],"Create member",async()=>{
    const u=await api("users","POST",{name:name.value,role:role.value,discord_id:discord.value||null,confirm:true});
    dialog("Member created",el("p","Give this token privately to "+u.name+". It is shown once."),el("code",u.token,"secret"));
    load();
  });
}
function changeRole(u){
  const role=roleSelect(u.role);
  form("Change role for "+u.name,[field("Role",role)],"Confirm role change",async()=>{
    await api("users/"+u.id+"/role","PUT",{role:role.value,confirm:true});$("modal").close();load();
  });
}
function newProject(){
  const name=input(),channel=input();name.required=true;channel.pattern="[1-9][0-9]{0,19}";name.maxLength=100;
  form("New project",[field("Project name",name),field("Discord channel ID (optional)",channel)],"Create project",async()=>{
    await api("projects","POST",{name:name.value,discord_channel:channel.value||null,confirm:true});$("modal").close();load();
  });
}
async function projectMembers(project,at=0){
  try{
    const members=await api("admin/projects/"+project.id+"/members?offset="+at);
    const uid=input();uid.required=true;const f=el("form",undefined,"stack");
    f.append(field("Member ID to add",uid),el("button","Add to project","primary"));
    f.onsubmit=async e=>{e.preventDefault();try{await api("projects/"+project.id+"/members/"+encodeURIComponent(uid.value.trim()),"PUT",{enabled:true,confirm:true});await projectMembers(project);}catch(err){$("modal-error").textContent=err.message;}};
    dialog(project.name,table(["Member","Role",""],members.map(u=>[u.name,u.role,button("Remove",()=>{
      form("Remove "+u.name,[el("p","Remove membership from "+project.name+"?")],"Confirm removal",async()=>{
        await api("projects/"+project.id+"/members/"+u.id,"PUT",{enabled:false,confirm:true});await projectMembers(project);});
    })]),"No project members."),pager(members.length,at,pos=>projectMembers(project,pos)),f);
  }catch(err){dialog("Project membership",el("p",err.message));}
}
function switchTab(value, fn){return button(value,()=>{fn(value);offset=0;load();});}
async function team(){
  const members=teamTab==="Members", data=await api("admin/"+(members?"users":"projects")+"?offset="+offset);
  const tabs=group("actions",...["Members","Projects"].map(t=>switchTab(t,v=>teamTab=v)));
  const p=panel(teamTab,members?button("Add member",newUser,"primary"):button("New project",newProject,"primary"));
  if(members)p.querySelector(".panel-top .actions").prepend(button("Invite member",inviteUser));
  p.append(members?table(["Name","Member ID","Role",""],data.map(u=>[u.name,el("code",u.id),badge(u.role),
    actor.role==="owner"&&u.role!=="owner"?button("Change role",()=>changeRole(u)):""]),"No members on this page."):
    table(["Project","Discord channel",""],data.map(v=>[v.name,v.discord_channel||"Unlinked",button("Manage members",()=>projectMembers(v))]),"No manageable projects on this page."),paginate(data.length));
  return [tabs,p];
}
async function providers(){
  const [v,configs]=await Promise.all([api("admin/overview"),api("provider-setup")]);
  const setupPanel=panel("Provider connections");
  for(const cfg of configs)setupPanel.append(line(providerName(cfg.name)+" · "+(cfg.enabled?"enabled":cfg.has_key?"disabled":"unconfigured"),button("Configure "+providerName(cfg.name),()=>configureProvider(cfg))));
  if(!v.providers.length)return [setupPanel,el("p","Configure a free provider to start chatting.")];
  const p=panel("Routing priority",badge("Free models"));
  const editors=[];
  v.providers.forEach((item,i)=>{
    const n=input("number",item.max_tokens);n.min="1";n.max="2147483647";n.required=true;
    editors.push({name:item.name,input:n});
    const info=el("div"); info.append(el("h3",(i+1)+". "+providerName(item.name)),el("small",item.model),badge(item.cooldown_seconds?"Cooldown · "+item.cooldown_seconds+"s":"Eligible",!!item.cooldown_seconds));
    p.append(group("provider-row",info,field("Output token limit",n)));
  });
  const first=select(v.providers.map(x=>[x.name,providerName(x.name)]),v.providers[0].name);
  p.append(field("First provider",first));
  p.append(group("actions",button("Review routing changes",()=>{
    if(editors.some(e=>!e.input.reportValidity()))return;
    const order=[...editors.filter(e=>e.name===first.value),...editors.filter(e=>e.name!==first.value)].map(e=>({name:e.name,max_tokens:Number(e.input.value)}));
    form("Apply provider routing",order.map((e,i)=>line((i+1)+". "+providerName(e.name),e.max_tokens+" output tokens")),"Confirm routing",async()=>{
      await api("admin/routing","PUT",{providers:order,confirm:true});$("modal").close();load();
    });
  },"primary")));
  return [setupPanel,p];
}
async function jobs(){
  const data=await api("admin/jobs?offset="+offset),p=panel("Background jobs");
  p.append(table(["Job","Kind","State","Run time","Attempts","Turns / calls"],data.map(j=>[el("code",j.id.slice(0,12)),j.kind,badge(j.status,["failed","waiting_approval"].includes(j.status)),clock(j.run_at),j.attempts,j.turns+" / "+j.calls]),"No background jobs on this page."),paginate(data.length));return [p];
}
async function logs(){
  const audit=logTab==="Audit",data=await api(audit?"team/audit":"admin/requests?offset="+offset);
  const p=panel(audit?"Administrative audit":"Request log");
  p.append(audit?table(["Time","Actor","Action","Subject"],data.map(r=>[clock(r.time),el("code",r.actor),r.action,el("code",r.subject)]),"No administrative changes recorded."):logTable(data));
  if(!audit)p.append(paginate(data.length));
  return actor.role==="owner"?[group("actions",...["Requests","Audit"].map(t=>switchTab(t,v=>logTab=v))),p]:[p];
}
async function load(){
  const seq=++generation;
  $("section-name").textContent=page==="Chat"?"Workspace":"Administration";
  $("refresh").disabled=true;$("error").hidden=true;$("title").textContent=page==="Team"?"Team & projects":page;
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-current",b.dataset.page===page?"page":"false"));
  chartObserver?.disconnect();
  try{
    const nodes=await ({Chat:chat,Overview:overview,Team:team,Providers:providers,Jobs:jobs,Logs:logs}[page])();
    if(seq!==generation)return;
    $("content").replaceChildren(...nodes);$("updated").textContent="Updated "+new Date().toLocaleTimeString(undefined,{hour:"2-digit",minute:"2-digit"});
  }catch(err){if(seq===generation){$("content").replaceChildren();$("error").textContent=err.message;$("error").hidden=false;}}
  finally{if(seq===generation)$("refresh").disabled=false;}
}
// Contour lines on the login panel are computed locally; no external asset or request.
function terrain(){
  const c=$("contours"); if(!c.clientWidth)return;
  const {ctx,w,h}=canvasSize(c);
  const z=(x,y)=>Math.sin(x*.011+y*.004)+.62*Math.cos(y*.01-x*.006)+.35*Math.sin(x*.018+y*.013);
  ctx.strokeStyle="#43626a";ctx.lineWidth=.85;
  for(let v=-1.92;v<1.95;v+=.115){
    ctx.beginPath();
    for(let y=0;y<h;y+=12)for(let x=0;x<w;x+=12){
      const p=[[x,y],[x+12,y],[x+12,y+12],[x,y+12]],pts=[];
      for(let i=0;i<4;i++){const a=p[i],b=p[(i+1)%4],za=z(...a),zb=z(...b);
        if((za<v)!==(zb<v)){const t=(v-za)/(zb-za);pts.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]);}}
      for(let j=1;j<pts.length;j+=2){ctx.moveTo(...pts[j-1]);ctx.lineTo(...pts[j]);}
    }
    ctx.stroke();
  }
}
new ResizeObserver(terrain).observe($("contours"));

function inviteUser(){
  const name=input(),role=roleSelect();name.required=true;name.maxLength=100;
  form("Invite a teammate",[field("Display name",name),field("Role",role)],"Create invitation",async()=>{
    const r=await api("browser/invitations","POST",{name:name.value,role:role.value,confirm:true});
    const link=new URL("/dashboard/",location.origin);link.hash=new URLSearchParams({invite:r.code});
    dialog("Invitation ready",el("p","Share this one-time link privately. It expires in 24 hours."),el("code",link.href,"secret"));load();
  });
}
function configureProvider(cfg){
  const base=input("url",cfg.base_url), model=input("text",cfg.model), key=input("password");
  base.required=true;model.required=true;key.autocomplete="new-password";
  const enabled=select([["on","Enabled"],["off","Disabled"]],cfg.enabled||!cfg.has_key?"on":"off");
  const msg=el("p","","muted"), actions=group("actions"), list=el("datalist");list.id="available-models";model.setAttribute("list",list.id);
  actions.append(button("Discover models",async()=>{
    try{const r=await api("provider-setup/"+cfg.name+"/models");list.replaceChildren(...r.models.map(m=>{const o=el("option");o.value=m;return o;}));
      msg.textContent=r.models.length+" eligible models. Choose one in the model field.";}catch(err){msg.textContent=err.message;}
  }));
  if(cfg.has_key)actions.append(button("Test saved connection",async()=>{
    msg.textContent="Testing saved connection…";try{const r=await api("provider-setup/"+cfg.name+"/test","POST");msg.textContent="Connected to "+r.model;}catch(err){msg.textContent=err.message;}
  }));
  form("Configure "+providerName(cfg.name),[field("Official API base URL",base),field("Free model ID",model),list,
    field(cfg.has_key?"Replace API key (optional)":"API key",key),field("Routing",enabled),actions,msg],"Save provider",async()=>{
      const body={base_url:base.value,model:model.value,enabled:enabled.value==="on",confirm:true};
      if(key.value) body.key=key.value;
      await api("provider-setup/"+cfg.name,"PUT",body);key.value="";$("modal").close();load();
  });
}
function selectChat(pid, cid=""){
  sessionStorage.setItem("atlas.chat."+actor.id, JSON.stringify([pid,cid]));
  load();
}
function editConversation(pid, current){
  const name=input("text",current?.name || "");name.required=true;name.maxLength=100;
  const fields=[field("Conversation name",name)];
  const mode=select([["active","Active"],["archived","Archived"]],current?.archived?"archived":"active");
  if(current)fields.push(field("Status",mode));
  form(current?"Conversation settings":"New conversation",fields,"Save conversation",async()=>{
    const saved=current
      ? await api("conversations/"+current.id,"PUT",{name:name.value,archived:mode.value==="archived",confirm:true})
      : await api("conversations","POST",{name:name.value,project_id:pid||null});
    $("modal").close();selectChat(pid,current?.id || saved.id);
  });
  if(current)$("dialog-body").append(button("Delete conversation",()=>{
    form("Delete conversation",[el("p","Permanently delete "+current.name+" and its chat history?")],"Delete permanently",async()=>{
      await api("conversations/"+current.id,"DELETE",{confirm:true});
      $("modal").close();selectChat(pid);
    });
  }));
}
function browseConversations(pid){
  const query=input("search"), status=select([["active","Active"],["archived","Archived"]],"active");
  const results=el("div",undefined,"stack"), search=el("form",undefined,"stack"), submit=el("button","Search");submit.type="submit";
  search.append(field("Search names",query),field("Status",status),submit);
  let latest=0;
  async function show(start){
    const seq=++latest,params=new URLSearchParams({q:query.value,archived:String(status.value==="archived"),offset:start});
    if(pid)params.set("project_id",pid);
    try{
      const items=await api("conversations?"+params);
      if(seq!==latest)return;
      results.replaceChildren(...items.map(item=>button(item.name,()=>{$("modal").close();selectChat(pid,item.id);})));
      if(!items.length)results.append(el("p","No matching conversations."));
      if(start||items.length===50)results.append(pager(items.length,start,show));
    }catch(err){if(seq===latest)results.textContent=err.message;}
  }
  search.onsubmit=e=>{e.preventDefault();show(0);};status.onchange=()=>show(0);
  dialog("Conversations",button("Open default chat",()=>{$("modal").close();selectChat(pid);}),search,results);show(0);
}
async function chat(){
  const user=actor.id, projects=await api("projects");
  let [pid,cid]=JSON.parse(sessionStorage.getItem("atlas.chat."+user)||'["",""]');
  if(pid&&!projects.some(p=>p.id===pid)){pid="";cid="";}
  const params=new URLSearchParams();
  if(pid)params.set("project_id",pid);
  let current=null;
  if(cid){
    try{current=await api("conversations/"+encodeURIComponent(cid)+"?"+params);}
    catch(err){if(err.message!=="Conversation not found")throw err;cid="";}
  }
  if(cid)params.set("conversation_id",cid);
  const history=await api("session?"+params);
  const scope=select([["","Private chat"],...projects.map(p=>[p.id,p.name])],pid);
  scope.onchange=()=>selectChat(scope.value);
  const pane=panel(current?.name || (pid?"Project conversation":"Private conversation"),field("Scope",scope));
  const actions=group("actions",button("Browse conversations",()=>browseConversations(pid)));
  if(actor.role!=="viewer"){
    actions.append(button("New conversation",()=>editConversation(pid,null)));
    if(current?.creator===user)actions.append(button("Conversation settings",()=>editConversation(pid,current)));
  }
  pane.append(actions);
  if(current?.archived)pane.append(el("p","Archived conversation"));
  const feed=el("div",undefined,"feed");
  function message(who,text,target=feed){const entry=el("article",undefined,"message");entry.append(el("strong",who),el("p",text));target.append(entry);}
  if(!history.length)feed.append(el("p","Your conversation will appear here.","empty"));
  for(const turn of history){message(turn.author===actor.id?"You":"Team member",turn.prompt);message("Atlas",turn.reply);}
  if(cid && history.length===15){
    let before=history[0].id;
    const error=el("small");error.setAttribute("role","status");
    const earlier=button("Load earlier messages",async()=>{
      earlier.disabled=true;error.textContent="";
      try{
        params.set("before",before);
        const turns=await api("session?"+params);
        const fragment=document.createDocumentFragment();
        for(const turn of turns){
          message(turn.author===user?"You":"Team member",turn.prompt,fragment);message("Atlas",turn.reply,fragment);
        }
        const height=feed.scrollHeight;feed.prepend(fragment);feed.scrollTop+=feed.scrollHeight-height;
        if(turns.length<15)earlier.remove();else before=turns[0].id;
      }catch(err){error.textContent=err.message;}finally{earlier.disabled=false;}
    });
    pane.append(group("actions",earlier,error));
  }
  pane.append(feed);
  if(actor.role!=="viewer"&&!current?.archived){
    const f=el("form",undefined,"compose"), text=el("textarea");text.required=true;text.maxLength=16000;text.rows=3;
    const send=el("button","Send message","primary");send.type="submit";
    const status=el("small");status.setAttribute("role","status");f.append(field("Message",text),group("actions",send,status));
    f.onsubmit=async e=>{
      e.preventDefault();const prompt=text.value.trim();if(!prompt||send.disabled)return;
      send.disabled=true;text.readOnly=true;status.textContent="Atlas is responding…";
      try{
        const reply=await api("session","POST",{prompt,project_id:pid||null,conversation_id:cid||null});
        feed.querySelector(".empty")?.remove();message("You",prompt);message("Atlas",reply.reply);text.value="";status.textContent="";
        feed.scrollTop=feed.scrollHeight;
      }catch(err){status.textContent=err.message;}finally{send.disabled=false;text.readOnly=false;text.focus();}
    };
    pane.append(f);
  }
  requestAnimationFrame(()=>{feed.scrollTop=feed.scrollHeight;});
  return [pane];
}
boot();
