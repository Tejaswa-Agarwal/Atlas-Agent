"use strict";
const $ = id => document.getElementById(id);
let csrf = "", actor = null, page = "Overview", generation = 0, offset = 0, teamTab = "Members", logTab = "Requests";
let runStream = null;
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
  runStream?.close();runStream=null;
  generation++; csrf="";actor=null;
  memoryScope="personal";memoryQuery="";memoryOffset=0;fileScope="personal";chatControlsOpen=null;$("token").value="";$("password").value="";
  $("connection").hidden=true;
  $("session-toolbar").replaceChildren();$("content").replaceChildren();$("conversation-nav").replaceChildren();$("modal").close();$("dialog-body").replaceChildren();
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
  document.querySelector("[data-admin]").hidden=!admin;
  navigate(next || "Chat");
  checkConnection();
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
function pageSwitcher(){
  if(!actor||$("modal").open)return;
  const search=input("search");
  search.placeholder="Find a page…";
  const results=group("switch-results");
  function draw(){
    const buttons=[...$("navigation").querySelectorAll("[data-page]")].filter(item=>
      !item.closest("[hidden].nav-group") && item.textContent.toLowerCase().includes(search.value.trim().toLowerCase()));
    results.replaceChildren(...buttons.map(item=>button(item.textContent.slice(1).trim(),()=>{
      $("modal").close();navigate(item.dataset.page);
    })));
    if(!buttons.length)results.append(el("p","No matching pages.","empty"));
  }
  draw();
  search.oninput=draw;
  search.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();results.querySelector("button")?.click();}};
  dialog("Go to page",field("Search pages",search),results);
  search.focus();
}
$("find-page").onclick=pageSwitcher;
document.addEventListener("keydown",e=>{
  if(actor&&(e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==="k"){e.preventDefault();pageSwitcher();}
});

function navigate(next) {
  page = next; offset = 0;
  if (compactNavigation.matches) {
    $("navigation").hidden = true;
    appearance();
    $("menu").focus();
  }
  load();
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => navigate(b.dataset.page));
$("refresh").onclick = () => { checkConnection(); load(); };
async function checkConnection(){
  if(!actor||document.hidden)return;
  const indicator=$("connection");
  let online=false;
  try {
    const response=await fetch("/health",{cache:"no-store",signal:AbortSignal.timeout(4000)});
    online=response.ok&&(await response.json()).status==="ok";
  } catch {}
  if(!actor)return;
  indicator.textContent=online?"Controller online":"Controller unavailable";
  indicator.dataset.online=String(online);
  indicator.hidden=false;
}
setInterval(checkConnection,30000);
document.addEventListener("visibilitychange",checkConnection);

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
      ctx.fillStyle=getComputedStyle(c).getPropertyValue("--muted");ctx.fillText(String(mark),left-8,y+3);
      ctx.strokeStyle=getComputedStyle(c).getPropertyValue("--line");ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(w,y);ctx.stroke();
    }
    days.forEach((d,i)=>{
      const x=left+(i+.5)*slot, bw=Math.min(37,slot*.57), height=(bottom-top)*d.requests/max;
      ctx.fillStyle=getComputedStyle(c).getPropertyValue("--chart-other");ctx.fillRect(x-bw/2,bottom-height,bw,height);
      const good=(bottom-top)*d.successful/max;
      ctx.fillStyle=getComputedStyle(c).getPropertyValue("--chart-success");ctx.fillRect(x-bw/2,bottom-good,bw,good);
      ctx.textAlign="center";ctx.fillStyle=getComputedStyle(c).getPropertyValue("--muted");ctx.fillText(d.day.slice(5),x,h-8);
    });
  };
  chartObserver = new ResizeObserver(draw);chartObserver.observe(c);return c;
}
async function overview() {
  const [v,recent] = await Promise.all([api("admin/overview"),api("admin/requests")]);
  const total=v.activity.reduce((a,d)=>a+d.requests,0), success=v.activity.reduce((a,d)=>a+d.successful,0);
  const metrics=group("metrics",metric("Requests",total,"Last 7 UTC days"),metric("Success rate",total?Math.round(100*success/total)+"%":"—","Interactive requests"),metric("Active jobs",v.active_jobs,v.schedules+" enabled schedules"),metric("Enabled routes",v.providers.length,v.providers.filter(p=>p.cooldown_seconds>0).length+" cooling down"));
  const activity=panel("Request activity",el("small","7 days · UTC"));
  activity.append(activityChart(v.activity),group("legend",el("small","Successful","good"),el("small","Rejected or unavailable","bad")));
  const health=panel("System health",badge("Online"));
  health.append(line("Controller","v"+v.version),line("Uptime",Math.floor(v.uptime_seconds/60)+" min"),
    line("SQLite",v.db_mode.toUpperCase()),line("Discord",v.discord),line("Worker access",v.worker_access));
  const logs=panel("Recent requests",button("View logs",()=>navigate("Logs"))); logs.append(logTable(recent.slice(0,5)));
  activity.classList.add("activity-panel");
  health.classList.add("health-panel");
  const quick=group("actions overview-actions",button("Open chat",()=>navigate("Chat"),"primary"),
    button("Manage providers",()=>navigate("Providers")));
  return [quick,metrics,group("split",activity,health),logs];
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
  const connections = group("provider-grid");
  const runtime = new Map(v.providers.map(route => [route.name, route]));
  for (const cfg of configs) {
    const route = runtime.get(cfg.name);
    const state = route ? (route.cooldown_seconds ? "Cooldown · "+route.cooldown_seconds+"s" : "Available") :
      (cfg.has_key ? "Disabled" : "Set up required");
    const card = panel(providerName(cfg.name),badge(state,!!route?.cooldown_seconds));
    card.classList.add("provider-card");
    card.append(el("p",cfg.model,"provider-model"),button("Configure "+providerName(cfg.name),()=>configureProvider(cfg)));
    connections.append(card);
  }
  if (!v.providers.length) {
    return [connections, el("p","Configure a free provider to start chatting.","muted")];
  }
  const routing = panel("Routing policy");
  const editor = el("form",undefined,"stack");
  const first = select(v.providers.map(route => [route.name,providerName(route.name)]),v.providers[0].name);
  const policyFields = [
    ["timeout_seconds","Attempt timeout (seconds)",1,120],
    ["retries","Retries before fallback",0,2],
    ["cooldown_seconds","Cooldown (seconds)",1,600]
  ];
  function numeric(value,min,max) {
    const control = input("number",value);
    control.min = min; control.max = max; control.required = true;
    return control;
  }
  const settings = policyFields.map(([key,label,min,max]) => ({
    key, label, input:numeric(v.routing_policy[key],min,max)
  }));
  const limits = v.providers.map(route => ({name:route.name,input:numeric(route.max_tokens,1,2147483647)}));
  const review = el("button","Review routing changes","primary");
  review.type = "submit";
  editor.append(
    group("routing-fields",field("First provider",first),...settings.map(item => field(item.label,item.input))),
    group("routing-fields",...limits.map(item => field(providerName(item.name)+" output tokens",item.input))),
    group("actions",review)
  );
  editor.onsubmit = event => {
    event.preventDefault();
    const order = [...limits.filter(item => item.name === first.value), ...limits.filter(item => item.name !== first.value)]
      .map(item => ({name:item.name,max_tokens:Number(item.input.value)}));
    const policy = Object.fromEntries(settings.map(item => [item.key,Number(item.input.value)]));
    const summary = [
      ...order.map((item,index) => line(index===0?"First provider":"Fallback",providerName(item.name))),
      ...settings.map(item => line(item.label,policy[item.key]))
    ];
    form("Apply provider routing",summary,"Confirm routing",async () => {
      await api("admin/routing","PUT",{providers:order,policy,confirm:true});
      $("modal").close();
      load();
    });
  };
  routing.append(editor);
  return [connections,routing];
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
const noteKinds = ["fact","preference","decision","result","summary"];
let memoryScope = "personal", memoryQuery = "", memoryOffset = 0, fileScope = "personal";

async function memory(){
  const projects = await api("projects");
  const options = [["personal","Personal"],["team","Team"],...projects.map(p=>[p.id,p.name])];
  if (!options.some(([key])=>key===memoryScope)) memoryScope="personal";
  const scope = select(options,memoryScope);
  scope.onchange=()=>{memoryScope=scope.value;memoryOffset=0;load();};
  const project = projects.find(p=>p.id===memoryScope);
  const params = new URLSearchParams({scope:project?"project":memoryScope});
  if(project)params.set("project_id",project.id);
  const query = new URLSearchParams(params);
  query.set("offset",memoryOffset);
  if(memoryQuery)query.set("q",memoryQuery);
  const notes = await api("memories?"+query);
  const canWrite = actor.role!=="viewer" && (memoryScope!=="team" || ["owner","admin"].includes(actor.role));

  function edit(note){
    const content=el("textarea");content.required=true;content.maxLength=2000;content.rows=7;
    content.value=note?.content||"";
    const kind=select(noteKinds.map(value=>[value,value]),note?.kind||"fact");
    form(note?"Edit memory":"New memory",[field("Kind",kind),field("Memory text",content)],"Save memory",async()=>{
      const body={kind:kind.value,content:content.value};
      if(note)await api("memories/"+note.id,"PUT",body);
      else await api("memories","POST",{...body,scope:params.get("scope"),project_id:project?.id||null});
      $("modal").close();memoryQuery="";memoryOffset=0;load();
    });
  }
  function remove(note){
    form("Delete memory",[el("p","Permanently remove this memory?")],"Delete memory",async()=>{
      await api("memories/"+note.id+"?confirm=true","DELETE");$("modal").close();memoryOffset=0;load();
    });
  }
  function importNotes(){
    const file=el("input");file.type="file";file.accept=".json,application/json";file.required=true;
    form("Import memories",[field("Atlas memory archive",file)],"Import into "+options.find(([key])=>key===memoryScope)[1],async()=>{
      const selected=file.files[0];
      if(selected.size>12*1024*1024)throw new Error("Memory import exceeds 12 MiB");
      let archive;
      try{archive=JSON.parse(await selected.text());}catch{throw new Error("Choose a valid Atlas JSON archive");}
      await api("memories/import?"+params,"POST",archive);
      $("modal").close();memoryQuery="";memoryOffset=0;load();
    });
  }

  const tools=el("form",undefined,"library-controls");
  const lookup=input("search",memoryQuery);lookup.maxLength=512;lookup.placeholder="Search memory";
  const find=el("button","Search","secondary");find.type="submit";
  tools.append(field("Scope",scope),field("Search memory",lookup),find);
  tools.onsubmit=event=>{event.preventDefault();memoryQuery=lookup.value.trim();memoryOffset=0;load();};

  const actions=group("actions");
  if(canWrite)actions.append(button("Import",importNotes),button("New memory",()=>edit(),"primary"));
  const download=el("a","Export","button-link");download.href="/v1/memories/export?"+params;
  actions.prepend(download);
  const library=panel("Saved memories",actions);
  library.append(tools);
  const cards=group("library-list");
  for(const note of notes){
    const entry=el("article",undefined,"library-item");
    const meta=group("library-meta",badge(note.kind),el("small",clock(note.created_at)));
    if(canWrite&&note.owner_id===actor.id)meta.append(group("actions",button("Edit",()=>edit(note)),button("Delete",()=>remove(note))));
    entry.append(meta,el("p",note.content));cards.append(entry);
  }
  if(!notes.length)cards.append(el("p",memoryQuery?"No matching memories.":"No memories in this scope.","empty"));
  library.append(cards);
  if(memoryOffset||notes.length===20){
    const previous=button("Previous",()=>{memoryOffset-=20;load();});previous.disabled=!memoryOffset;
    const next=button("Next",()=>{memoryOffset+=20;load();});next.disabled=notes.length<20;
    library.append(group("pager",previous,next));
  }
  return [library];
}

async function files(){
  const projects=await api("projects");
  if(fileScope!=="personal"&&!projects.some(p=>p.id===fileScope))fileScope="personal";
  const scope=select([["personal","Personal"],...projects.map(p=>[p.id,p.name])],fileScope);
  scope.onchange=()=>{fileScope=scope.value;load();};
  const params=new URLSearchParams(fileScope==="personal"?{}:{project_id:fileScope});
  const entries=await api("workspace?"+params);
  const writable=actor.role!=="viewer";

  function path(name, download=false){
    const query=new URLSearchParams(params);
    if(download)query.set("download","true");
    return "workspace/"+encodeURIComponent(name)+"?"+query;
  }
  async function open(name){
    try{
      const record=await api(path(name));
      if(writable)editor(record);
      else dialog(name,el("pre",record.content,"library-file"));
    }catch(error){dialog("File unavailable",el("p",error.message));}
  }
  function editor(record){
    const filename=input("text",record?.name||"");
    filename.required=true;filename.readOnly=Boolean(record);
    filename.pattern="[A-Za-z0-9][A-Za-z0-9_\\-]{0,70}\\.(txt|md|csv|json)";
    const content=el("textarea");content.value=record?.content||"";content.rows=10;content.maxLength=16384;
    form(record?"Edit file":"New file",[field("Filename",filename),field("File contents",content)],"Save file",async()=>{
      await api(path(filename.value),"PUT",{content:content.value,original:record?.content??null,confirm:true});
      $("modal").close();load();
    });
    if(record)$("dialog-body").append(button("Delete file",()=>{
      form("Delete file",[el("p","Permanently delete "+record.name+"?")],"Delete permanently",async()=>{
        await api(path(record.name),"DELETE",{original:record.content,confirm:true});
        $("modal").close();load();
      });
    }));
  }

  function upload(){
    const file=el("input");file.type="file";file.accept=".txt,.md,.csv,.json";file.required=true;
    form("Upload workspace file",[field("Text file (up to 16 KiB)",file)],"Upload file",async()=>{
      const selected=file.files[0];
      if(selected.size>16384)throw new Error("Maximum workspace file size is 16 KiB");
      const decoder=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true});
      const content=decoder.decode(await selected.arrayBuffer());
      await api(path(selected.name),"PUT",{content,confirm:true});
      $("modal").close();load();
    });
  }
  const controls=writable?[button("Upload",upload),button("New file",()=>editor(),"primary")]:[];
  const shelf=panel("Workspace files",...controls);
  shelf.append(group("library-controls",field("Scope",scope)));
  const list=group("library-list");
  for(const name of entries){
    const download=el("a","Download","button-link");
    download.href="/v1/"+path(name,true);download.setAttribute("aria-label","Download "+name);
    list.append(group("library-item file-row",button(name,()=>open(name),"file-name"),download));
  }
  if(!entries.length)list.append(el("p","No files in this workspace.","empty"));
  shelf.append(list);
  return [shelf];
}

async function load(){
  runStream?.close();runStream=null;
  const seq=++generation;
  $("shell").dataset.page=page;
  $("breadcrumb-page").textContent=page==="Team"?"Team & projects":page;
  $("section-name").textContent=["Chat","Memory","Files"].includes(page)?"Workspace":"Administration";
  $("refresh").disabled=true;$("error").hidden=true;$("title").textContent=page==="Team"?"Team & projects":page;
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-current",b.dataset.page===page?"page":"false"));
  $("conversation-nav").replaceChildren();
  chartObserver?.disconnect();
  try{
    const nodes=await ({Chat:chat,Memory:memory,Files:files,Overview:overview,Team:team,Providers:providers,Jobs:jobs,Logs:logs}[page])();
    if(seq!==generation)return;
    $("session-toolbar").replaceChildren();
    $("content").replaceChildren(...nodes);syncSessionToolbar();$("updated").textContent="Updated "+new Date().toLocaleTimeString(undefined,{hour:"2-digit",minute:"2-digit"});
  }catch(err){if(seq===generation){$("session-toolbar").replaceChildren();$("content").replaceChildren();$("error").textContent=err.message;$("error").hidden=false;}}
  finally{if(seq===generation)$("refresh").disabled=false;}
}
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
  search.append(field("Search names and messages",query),field("Status",status),submit);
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
function markdown(text) {
  const body=el("div",undefined,"markdown");
  function inline(node,value) {
    for(const part of value.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g)){
      if(part.startsWith("**")&&part.endsWith("**"))node.append(el("b",part.slice(2,-2)));
      else if(part.startsWith("`")&&part.endsWith("`"))node.append(el("code",part.slice(1,-1)));
      else node.append(document.createTextNode(part));
    }
  }
  const blocks=text.split(/^\s*```[^\n]*$/gm);
  blocks.forEach((block,index)=>{
    if(index%2){
      const pre=el("pre"), code=el("code");
      for(const token of block.trimEnd().split(/(\b(?:def|class|return|const|function|let|if|else|for|await|async|import|from|true|false|null|None)\b)/g))
        code.append(el("span",token));
      pre.append(code);body.append(pre,button("Copy code",async e=>{
        try{await navigator.clipboard.writeText(code.textContent);e.target.textContent="Copied";}
        catch{e.target.textContent="Copy unavailable";}
      }));return;
    }
    for(const line of block.trim().split("\n")){
      const heading=line.match(/^(#{1,3})\s+(.*)$/);
      const n=el(heading?"h"+(heading[1].length+2):"p");
      inline(n,heading?heading[2]:line.replace(/^[-*] /,"• "));body.append(n);
    }
  });
  return body;
}

function appearance(){
  const dark=document.documentElement.dataset.theme==="dark";
  $("theme").textContent=dark?"Light theme":"Dark theme";
  $("menu").setAttribute("aria-expanded",String(!$("navigation").hidden));
  $("nav-scrim").hidden=!compactNavigation.matches||$("navigation").hidden;
}
document.documentElement.dataset.theme=localStorage.getItem("atlas.theme")||
  "dark";
let chatControlsOpen = null;
const compactNavigation = matchMedia("(max-width: 720px)");
function syncSessionToolbar(){
  const thread=document.querySelector(".chat-thread");
  if(!thread)return;
  const bar=document.querySelector(".thread-bar");
  if(!bar)return;
  if(compactNavigation.matches)$("session-toolbar").append(bar);
  else thread.prepend(bar);
}
function syncNavigation(){
  const utilityHost=compactNavigation.matches?$("drawer-tools"):document.querySelector(".toolbar-actions");
  utilityHost.append($("theme"),$("refresh"));
  syncSessionToolbar();
  chatControlsOpen=null;
  const controls=document.querySelector(".chat-inspector");
  if(controls)controls.open=false;
  $("navigation").hidden = compactNavigation.matches || localStorage.getItem("atlas.nav")==="closed";
  appearance();
}
compactNavigation.addEventListener("change",syncNavigation);
syncNavigation();
$("theme").onclick=()=>{
  document.documentElement.dataset.theme=document.documentElement.dataset.theme==="dark"?"light":"dark";
  localStorage.setItem("atlas.theme",document.documentElement.dataset.theme);appearance();
  if(actor&&page==="Overview")load();
};
$("menu").onclick=()=>{
  $("navigation").hidden=!$("navigation").hidden;
  if (!compactNavigation.matches) localStorage.setItem("atlas.nav",$("navigation").hidden?"closed":"open");
  appearance();
  if(compactNavigation.matches&&!$("navigation").hidden){
    const current=$("navigation").querySelector("nav button[aria-current=page]");
    current?.focus();
  }
};
$("drawer-close").onclick=()=>$("nav-scrim").click();
$("nav-scrim").onclick=()=>{
  $("navigation").hidden=true;appearance();$("menu").focus();
};
document.addEventListener("keydown",event=>{
  if($("nav-scrim").hidden || document.querySelector("dialog[open]"))return;
  if(event.key==="Escape"){
    event.preventDefault();
    $("nav-scrim").click();
  }
  if(event.key==="Tab"){
    const buttons=[...$("navigation").querySelectorAll("button")].filter(button=>button.getClientRects().length);
    const first=buttons[0],last=buttons.at(-1);
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
    if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
  }
});
appearance();

function runActivity(id,label) {
  const log=el("details"),summary=el("summary",label),entries=el("div");
  log.append(summary,entries);
  let cursor=0, timer, busy=false;
  async function update(){
    if(!log.open||!log.isConnected||busy)return;
    busy=true;
    try{
      let page;
      do {
        page=await api("runs/"+id+"?after="+cursor);
        for(const e of page.events){
          cursor=e.id;
          if(e.kind!=="text")entries.append(el("p",e.kind+" · "+e.value));
        }
      }while(page.events.length===128&&log.open);
    }catch(err){entries.textContent=err.message;}
    finally{busy=false;if(log.open&&log.isConnected)timer=setTimeout(update,2000);}
  }
  log.ontoggle=()=>{clearTimeout(timer);if(log.open)update();};
  return log;
}

let attachmentPanelKey = "", attachmentPanelOpen = false;
async function chat(){
  const view=generation;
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
  params.set("include_ids","true");
  const recent=(await api("runs?"+params))[0];
  const history=await api("session?"+params);
  const scope=select([["","Private chat"],...projects.map(p=>[p.id,p.name])],pid);
  scope.onchange=()=>selectChat(scope.value);
  const title=current?.name || (pid?"Project conversation":"Private conversation");
  const subject=group("thread-title",el("h2",title));
  if(current?.archived)subject.append(badge("Archived"));
  const browse=button("History",()=>browseConversations(pid));
  browse.title="Browse conversations";browse.classList.add("history-action");
  browse.setAttribute("aria-label","Browse conversations");
  const actions=group("actions thread-actions",browse);
  if(actor.role!=="viewer"){
    const create=button("+ New",()=>editConversation(pid,null));
    create.title="New conversation";create.classList.add("new-action");
    create.setAttribute("aria-label","New conversation");
    actions.append(create);
  }
  const thread=group("chat-thread",group("thread-bar",subject,actions));
  const inspector=el("details",undefined,"chat-inspector");
  inspector.open=chatControlsOpen??false;
  inspector.ontoggle=()=>{if(view===generation)chatControlsOpen=inspector.open;};
  const controls=group("inspector-body",field("Scope",scope));
  if(actor.role!=="viewer"&&current?.creator===user)
    controls.append(button("Conversation settings",()=>editConversation(pid,current)));
  const summary=el("summary","Controls");
  summary.title="Conversation controls";
  summary.setAttribute("aria-label","Conversation controls");
  inspector.append(summary,controls);
  actions.append(inspector);
  const pane=group("chat-panel",thread);
  inspector.addEventListener("keydown",event=>{
    if(event.key==="Escape"){
      inspector.open=false;
      inspector.querySelector("summary").focus();
    }
  });
  inspector.addEventListener("focusout",event=>{
    if(event.relatedTarget && !inspector.contains(event.relatedTarget))inspector.open=false;
  });
  const feed=el("div",undefined,"feed");
  function message(who,text,target=feed){const entry=el("article",undefined,"message");entry.append(el("strong",who),who==="Atlas"?markdown(text):el("p",text));target.append(entry);return entry;}
  if(!history.length){
    const writable=actor.role!=="viewer"&&!current?.archived;
    const mark=el("span",undefined,"atlas-bearing");mark.setAttribute("aria-hidden","true");
    const empty=group("chat-empty",mark,el("h3",writable?"What are we working on?":"No messages yet"));
    if(writable){
      const examples=group("prompt-options");
      for(const [label,prompt] of [
        ["Plan a task","Help me plan the following task: "],
        ["Review a draft","Review this draft and suggest improvements:\n"],
        ["Explore an idea","Help me explore this idea: "]
      ]){
        examples.append(button(label,()=>{text.value=prompt;text.focus();}));
      }
      empty.append(examples);
    }
    feed.append(empty);
  }
  let selectedFile=null, sourceTurn=null, picker=null;
  function renderTurn(turn,target=feed){
    const entry=message(turn.author===user?"You":"Team member",turn.prompt,target);
    const answer=message("Atlas",turn.reply,target);
    if(turn.run_id)answer.append(runActivity(turn.run_id,"Generation details"));
    if(turn.file_id){
      const link=el("a","Download attachment");link.href="/v1/conversations/"+cid+"/files/"+turn.file_id+"?"+params;
      entry.append(link);
    }
    if(turn.author===user && actor.role!=="viewer" && !current?.archived){
      function revise(submit){
        if(send.disabled)return;
        sourceTurn=turn.id;selectedFile=turn.file_id||null;
        if(picker)picker.value=selectedFile||"";
        text.value=turn.prompt;text.focus();
        if(submit)text.form.requestSubmit();
      }
      entry.append(button("Edit and resend",()=>revise(false)),button("Regenerate",()=>revise(true)));
    }
  }
  for(const turn of history)renderTurn(turn);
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
          renderTurn(turn,fragment);
        }
        const height=feed.scrollHeight;feed.prepend(fragment);feed.scrollTop+=feed.scrollHeight-height;
        if(turns.length<15)earlier.remove();else before=turns[0].id;
      }catch(err){error.textContent=err.message;}finally{earlier.disabled=false;}
    });
    thread.append(group("actions thread-history",earlier,error));
  }
  thread.append(feed);
  const route="conversations/"+encodeURIComponent(cid), suffix="?"+params;
  const status=el("small");status.setAttribute("role","status");
  if(cid){
    const links=group("actions"), filePath=route+"/files";
    const attachments=await api(filePath+suffix);
    for(const file of attachments){
      const link=el("a",file.name);link.href="/v1/"+filePath+"/"+file.id+suffix;links.append(link);
    }
    if(actor.role!=="viewer"&&!current.archived){
      const file=el("input");file.type="file";file.accept=".txt,.md,.png,.jpeg,.jpg";
      file.onchange=async()=>{
        if(!file.files.length)return;
        const item=file.files[0],query=new URLSearchParams(params);query.set("name",item.name);
        try{
          const res=await fetch("/v1/"+filePath+"?"+query,{method:"POST",headers:{"X-Atlas-CSRF":csrf},body:item});
          if(!res.ok)throw new Error((await res.json()).detail);
          if(view===generation)load();
        }catch(err){status.textContent=err.message;}
      };
      links.append(field("Attach to conversation",file));
      if(attachments.length){
        picker=select([["","None"],...attachments.map(f=>[f.id,f.name])],"");
        picker.onchange=()=>{selectedFile=picker.value||null;};
        links.append(field("Send attachment with message",picker));
      }
      if(current.creator===user){
        const routes=await api(route+"/routes"+suffix);
        const options=routes.choices.map(pair=>[JSON.stringify(pair),pair.join(" / ")]);
        if(routes.preferred[0]&&!options.some(([v])=>v===JSON.stringify(routes.preferred)))
          options.push([JSON.stringify(routes.preferred),routes.preferred.join(" / ")]);
        const hasOpenRouter=routes.choices.some(([name])=>name==="openrouter");
        if(hasOpenRouter)options.push(["custom","Choose another free OpenRouter model…"]);
        const choice=select([["","Automatic fallback"],...options],routes.preferred[0]?JSON.stringify(routes.preferred):"");
        choice.onchange=async()=>{
          if(choice.value==="custom"){
            const model=input("text","");model.required=true;model.maxLength=160;
            form("OpenRouter model",[field("Free model ID",model)],"Save model",async()=>{
              await api(route+"/routes"+suffix,"PUT",{provider:"openrouter",model:model.value});
              $("modal").close();load();
            });
            choice.value=routes.preferred[0]?JSON.stringify(routes.preferred):"";return;
          }
          const [provider,model]=JSON.parse(choice.value||'["",""]');
          try{await api(route+"/routes"+suffix,"PUT",{provider,model});}
          catch(err){status.textContent=err.message;}
        };
        links.append(field("Inference route",choice));
      }
    }
    const settings=el("details");
    const panelKey=JSON.stringify([user,cid]);
    settings.open=attachmentPanelKey===panelKey&&attachmentPanelOpen;
    settings.ontoggle=()=>{if(view===generation){attachmentPanelKey=panelKey;attachmentPanelOpen=settings.open;}};
    settings.append(el("summary","Attachments and model"),links);controls.append(settings);
  }
  const live=el("div",undefined,"live"), output=el("p"), activity=el("small");
  live.hidden=recent?.status!=="running";
  const stop=button("Stop generation",async()=>{
    try{await api("runs/"+run,"DELETE");}catch(err){status.textContent=err.message;}
  });
  const jobs=el("details"), jobSummary=el("summary","My job activity");
  jobs.append(jobSummary);controls.append(jobs);
  let jobCursor=0;
  async function watchJobs(){
    if(view!==generation || !jobs.open)return;
    try{
      for(const item of await api("job-events?after="+jobCursor)){
        jobCursor=item.id;jobs.append(el("p",item.job.slice(0,8)+" · "+item.description));
        if(jobs.children.length>51)jobs.children[1].remove();
      }
    }catch(err){status.textContent=err.message;}
    if(jobs.open && view===generation)jobTimer=setTimeout(watchJobs,1500);
  }
  let jobTimer;
  jobs.ontoggle=()=>{clearTimeout(jobTimer);if(jobs.open)watchJobs();};
  let run="",cursor=0, sending=false;
  const send=el("button","Send message","primary"),text=el("textarea");
  if(recent?.status==="running"){run=recent.id;feed.querySelector(".chat-empty")?.remove();message("Prompt",recent.prompt);}
  stop.hidden=true;live.append(activity,output,stop);feed.append(live);thread.append(status);
  async function watch(){
    if(view!==generation)return;
    try{
      if(!run){
        const latest=(await api("runs?"+params))[0];
        if(latest && latest.id!==recent?.id && !sending){load();return;}
      }else{
        const state=await api("runs/"+run+"?after="+cursor);
        if(view!==generation)return;
        send.disabled=true;stop.hidden=!state.can_stop||state.status!=="running";
        function display(e){
          if(e.id<=cursor)return;
          cursor=e.id;
          if(e.kind==="attempt"){output.replaceChildren();activity.append(document.createTextNode(e.value+" "));}
          if(e.kind==="text"){
            const follow=feed.scrollHeight-feed.scrollTop-feed.clientHeight<96;
            output.append(document.createTextNode(e.value));
            if(follow)feed.scrollTop=feed.scrollHeight;
          }
          if(e.kind==="attempt_failed")activity.append(document.createTextNode("("+e.value+") "));
          if(["tool","approval"].includes(e.kind))activity.append(document.createTextNode(e.value+" "));
        }
        for(const item of state.events)display(item);
        if(state.status!=="running"&&state.events.length<128){load();return;}
        const stream=new EventSource("/v1/runs/"+run+"/stream?after="+cursor);
        runStream=stream;
        stream.addEventListener("update",e=>{if(view===generation)display(JSON.parse(e.data));});
        for(const kind of ["terminal","revoked"])stream.addEventListener(kind,()=>{
          stream.close();if(view===generation)load();
        });
        stream.onerror=()=>{
          stream.close();
          if(view===generation){status.textContent="Reconnecting…";setTimeout(watch,700);}
        };
        stream.onopen=()=>{status.textContent="";};
        return;
      }
    }catch(err){
      if(["Session not found","Conversation not found","Run not found"].includes(err.message)){load();return;}
      status.textContent=err.message;
    }
    if(view===generation)setTimeout(watch,run?200:2000);
  }
  if(actor.role!=="viewer"&&!current?.archived){
    const f=el("form",undefined,"compose");text.required=true;text.maxLength=16000;text.rows=2;
    text.placeholder="Message Atlas…";
    send.type="submit";send.disabled=Boolean(run);send.setAttribute("aria-label","Send message");send.title="Send message";send.textContent="↑";
    const tools=el("input");tools.type="checkbox";
    f.append(field("Message",text),group("actions",field("Use tools",tools),send));
    text.onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();f.requestSubmit();}};
    f.onsubmit=async e=>{
      e.preventDefault();const prompt=text.value.trim();if(!prompt||send.disabled)return;
      send.disabled=true;sending=true;
      try{
        const reply=await api("runs","POST",{prompt,use_tools:tools.checked,file_id:selectedFile,source_turn:sourceTurn,project_id:pid||null,conversation_id:cid||null});
        if(view!==generation)return;
        run=reply.id;cursor=0;output.replaceChildren();activity.replaceChildren();text.value="";
        feed.querySelector(".chat-empty")?.remove();message("You",prompt);
        load();
      }catch(err){status.textContent=err.message;send.disabled=false;}finally{sending=false;}
    };
    thread.append(f);
  }
  if(recent && !["running","completed"].includes(recent.status)){
    status.textContent="Generation "+recent.status;
    controls.append(runActivity(recent.id,"Last generation · "+recent.status));
  }
  const threads=await api("conversations?"+new URLSearchParams(pid?{project_id:pid}:{}));
  if(view===generation && threads.length){
    const list=$("conversation-nav");list.replaceChildren(el("h2","Conversations"));
    for(const thread of threads){
      const item=button(thread.name,()=>selectChat(pid,thread.id));item.setAttribute("aria-current",thread.id===cid?"page":"false");list.append(item);
    }
  }
  setTimeout(watch,0);
  requestAnimationFrame(()=>{feed.scrollTop=feed.scrollHeight;});
  return [pane];
}
boot();
