import {createPortal} from 'react-dom';
import {useContext} from 'react';
import {SettingsHost} from './shell';
import { lazy, Suspense, useEffect, useState } from 'react';
import { Disclosure, EmptyState, ActionMenu, SectionPicker, Button, ErrorNotice, Field, Modal } from './components';
import { errorText, query, type Api, type Project, type User } from './api';
import { ActionForm, type Overview, ResourceStatus, Screen, useResource } from './management';
import { visibleIntegrationSections } from './navigation';

const McpConnections = lazy(() => import('./mcp-connections').then(module => ({default:module.McpConnections})));
const HttpTools = lazy(() => import('./http-tools').then(module => ({default:module.HttpTools})));
const ExecutableProfiles = lazy(() => import('./executable-profiles').then(module => ({default:module.ExecutableProfiles})));
const CapabilityInventory = lazy(() => import('./capability-inventory').then(module => ({default:module.CapabilityInventory})));
const SkillCatalog = lazy(() => import('./skill-catalog').then(module => ({default:module.SkillCatalog})));

const integrationPanels = {mcp:McpConnections,http:HttpTools,sandbox:ExecutableProfiles,capabilities:CapabilityInventory,skills:SkillCatalog};

type Props = {api: Api; user: User};
const timestamp = (value: number) => new Date(value * 1000).toLocaleString();
const admin = (user: User) => user.role === 'admin' || user.role === 'owner';

type MemoryNote = {id:number; owner_id:string; kind:string; content:string;
  category?:string; source_turn?:number | null; source_conversation?:string | null;
  project_id?:string | null; active?:boolean; updated_at?:number; expires_at?:number};
type MemoryPolicy = {enabled:boolean; frequency:number; context_tokens:number; max_memories:number; retention_days:number};

function MemorySettings({api, close}: {api: Api; close: () => void}) {
  const settings = useResource<MemoryPolicy>(api, 'memories/settings');
  const fields = [
    ['frequency', 'Process every N completed turns', 1, 20],
    ['context_tokens', 'Context budget (estimated tokens)', 2048, 64000],
    ['max_memories', 'Maximum recalled memories', 0, 20],
    ['retention_days', 'Automatic memory retention (days)', 1, 365],
  ] as const;
  const value = settings.value;
  return <Modal title="Memory settings" close={close}>
    <ResourceStatus resource={settings}/>
    {value && <ActionForm action="Save memory settings" onSubmit={async data => {
      await api('memories/settings', 'PUT', {confirm:true, enabled:data.has('enabled'),
        ...Object.fromEntries(fields.map(([name]) => [name, Number(data.get(name))]))});
      close();
    }}>
      <label><input type="checkbox" name="enabled" defaultChecked={value.enabled}/> Capture durable statements automatically</label>
      <p className="muted">Project statements can become visible to project members. Capture runs locally.</p>
      {fields.map(([name, label, min, max]) => <Field key={name} name={label}>
        <input type="number" name={name} min={min} max={max} defaultValue={value[name]} required/>
      </Field>)}
    </ActionForm>}
  </Modal>;
}
export function Memory({api,user}: Props) {
  const projects = useResource<Project[]>(api,'projects');
  const [scope,setScope] = useState('personal');
  const [search,setSearch] = useState('');
  const [offset,setOffset] = useState(0);
  const [selected,setSelected] = useState<MemoryNote | 'new' | 'import'>();
  const [deleting,setDeleting] = useState(false);
  const [memoryError,setMemoryError] = useState('');
  const [showSettings,setShowSettings] = useState(false);
  const project = !['personal','team'].includes(scope);
  const values = {scope:project ? 'project' : scope,project_id:project ? scope : ''};
  const suffix = query(values);
  const notes = useResource<MemoryNote[]>(api,'memories'+query({...values,q:search,offset:String(offset)}));
  const writable = user.role !== 'viewer' && (scope !== 'team' || admin(user));
  return <Screen title="Memory" description={project ? 'Review what Atlas can recall in this project.' :
    scope==='team' ? 'Review shared team knowledge.' : 'Review what Atlas can recall in your private chats.'}>
    {showSettings && <MemorySettings api={api} close={() => setShowSettings(false)}/>}
      <Field name="Search memory"><input placeholder="Search notes" type="search" value={search} maxLength={512} onChange={event => {setSearch(event.target.value);setOffset(0);}}/></Field>
    <div className="memory-scope"><Field name="Scope"><select value={scope} onChange={event => {setScope(event.target.value);setOffset(0);}}>
      <option value="personal">Personal</option><option value="team">Team</option>{projects.value?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>
    </div>
    <ResourceStatus resource={notes}/>
    <div className="data-panel">{notes.value?.map(note => <article className="note-row" key={note.id}>
      <div><span className="mono muted">{note.category ? note.category + ' · automatic' : note.kind}</span>
        <p>{note.content}</p>
        {note.updated_at && <small className="muted">{note.active ? 'Active' : 'Paused'} · {timestamp(note.updated_at)}
          {note.source_turn && <> · <a href={'#chat' + query({project: note.project_id || '', thread: note.source_conversation || ''})}>
            Source turn {note.source_turn}</a></>}
          {note.expires_at ? ' · Expires ' + timestamp(note.expires_at) : ''}
        </small>}
      </div>
      {writable && note.owner_id===user.id && <Button onClick={() => {setMemoryError('');setDeleting(false);setSelected(note);}}>Edit</Button>}
    </article>)}{notes.value?.length===0 && <EmptyState title={search ? 'No matching memories.' : 'No memories yet'} hint={search ? 'Try another search.' : 'Saved preferences and facts appear here.'}/>}</div>
    {(offset>0 || notes.value?.length===20) && <div className="command-row"><Button disabled={!offset} onClick={() => setOffset(offset-20)}>Previous</Button>
      <Button disabled={notes.value?.length!==20} onClick={() => setOffset(offset+20)}>Next</Button></div>}
    <div className="hy-list-actions">
      <details><summary>Import or export</summary><a className="button" href={'/v1/memories/export'+suffix}>Export JSON</a>
        {writable && <Button onClick={() => setSelected('import')}>Import JSON</Button>}</details>
      {user.role !== 'viewer' && <Button onClick={() => setShowSettings(true)}>Memory settings</Button>}
    </div>
    {writable && <Button className="primary hy-create" onClick={() => setSelected('new')}>Add memory</Button>}
    {selected && <Modal editor={selected==='import' ? undefined : 'Settings'} title={selected==='import' ? 'Import memories' : selected==='new' ? 'Add memory' : 'Edit memory'} close={() => {setSelected(undefined);setDeleting(false);}}>
      <ErrorNotice message={memoryError}/>
      <ActionForm action={selected==='import' ? 'Import' : 'Save memory'} onSubmit={async data => {
        if (selected==='import') {
          const file=data.get('file');
          if (!(file instanceof File) || file.size>12*1024*1024) throw new Error('Choose a JSON export up to 12 MiB.');
          await api('memories/import'+suffix,'POST',JSON.parse(await file.text()));
        } else if (selected==='new') await api('memories','POST',{kind:data.get('kind'),content:data.get('content'),scope:values.scope,project_id:values.project_id||null});
        else await api('memories/'+selected.id,'PUT',{kind:data.get('kind'),content:data.get('content')});
        notes.reload();setSelected(undefined);setDeleting(false);
      }}>
        {selected==='import' ?
          <Field name="Memory export"><input type="file" name="file" accept=".json" required/></Field> : <>
            <p className="muted">{project ? 'Project note · shared with project members' :
              scope==='team' ? 'Team note · shared across the workspace' : 'Personal note · visible only to you'}</p>
            <Field name="Kind"><select name="kind" defaultValue={typeof selected==='object' ? selected.kind : 'fact'}>
              {['fact','preference','decision','result','summary'].map(kind => <option key={kind}>{kind}</option>)}</select></Field>
            <Field name="Memory text"><textarea name="content" maxLength={2000} rows={4} required defaultValue={typeof selected==='object' ? selected.content : ''}/></Field>
            {typeof selected==='object' && <div className="command-row">
              {selected.category && <Button onClick={() => void (async () => {
                await api('memories/'+selected.id+'/activity', 'PUT', {active: !selected.active, confirm:true});
                notes.reload();setSelected(undefined);
              })().catch(failure => setMemoryError(errorText(failure)))}>{selected.active ? 'Pause recall' : 'Enable recall'}</Button>}
              <Button className="hy-delete" onClick={() => setDeleting(true)}>Delete this note</Button>
            </div>}
          </>}
      </ActionForm>
    </Modal>}
    {deleting && typeof selected==='object' && <Modal title="Delete memory" close={()=>setDeleting(false)}>
      <ActionForm action="Delete note" onSubmit={async()=>{
        await api('memories/'+selected.id+'?confirm=true','DELETE');
        setDeleting(false);setSelected(undefined);notes.reload();
      }}>
        <p className="muted">Remove this saved note from {project ? 'project' : scope} memory.</p>
        <p className="hy-caution">This note will be permanently deleted.</p>
        <Button className="cancel-note" onClick={()=>setDeleting(false)}>Cancel <span aria-hidden="true">›</span></Button>
      </ActionForm>
    </Modal>}
  </Screen>;
}

type Proposal = {id:string; name:string; expires:number; request_id:string; project_id:string | null; kind?: 'file' | 'tool'};
type ProposalDetail = Omit<Proposal, 'request_id'> & {content:string; original_content:string | null; status:string};

function ReusableApprovals({api}: {api: Api}) {
  const [open,setOpen] = useState(false);
  const reviews = useResource<{id:string; user:string; label:string; expires:number}[]>(api,open ? 'write-proposals/reusable' : '');
  return <details className="policy-panel" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Saved approvals</summary>
    {open && <ResourceStatus resource={reviews}/>}
    {reviews.value?.length === 0 && <p>No saved approvals.</p>}
    {reviews.value?.map(item => <div key={item.id} className="note-row">
      <span>{item.label} · {item.user} · Expires {timestamp(item.expires)}</span>
      <ActionForm action="Revoke saved approval" onSubmit={async () => {
        await api('write-proposals/reusable/'+item.id,'DELETE',{confirm:true});
        reviews.reload();
      }} children={null}/>
    </div>)}
  </details>;
}

export function Approvals({api,user,requestId,returnTo}: Props & {requestId?: string; returnTo: string}) {
  const proposals = useResource<Proposal[]>(api,'write-proposals');
  const [selected,setSelected] = useState('');
  const review = useResource<ProposalDetail>(api,selected ? 'write-proposals/'+selected : '');
  const [error,setError] = useState('');
  const [notice,setNotice] = useState('');
  const [busy,setBusy] = useState(false);
  const [confirmation,setConfirmation] = useState<boolean>();
  const visible = proposals.value?.filter(item => !requestId || item.request_id===requestId);

  async function decide(approve: boolean) {
    setError('');setBusy(true);
    try {
      const result = await api<{status:string}>('write-proposals/'+selected+'/decision','POST',{approve,confirm:true});
      setNotice(result.status==='applied' ? review.value?.kind === 'tool' ? 'Operation approved.' : 'Workspace change applied.' : 'Proposal rejected.');
      proposals.reload();setSelected('');setConfirmation(undefined);
    } catch (failure) {
      setError(errorText(failure));setConfirmation(undefined);review.reload();
    } finally {setBusy(false);}
  }
  function open(id: string) {
    setSelected(id);setError('');setNotice('');setConfirmation(undefined);
  }

  return <Screen title="Pending actions" description="Review a request here or return to the original conversation.">
    {requestId && <p className="mono muted">Showing approvals for the selected run. <a href={returnTo}>Back to conversation</a> · <a href="#tools">Show all</a></p>}
    {notice && <p role="status" className="notice">{notice}</p>}
    <section className="hy-queue">
        <h2>Needs your review</h2>
        <ResourceStatus resource={proposals}/>
        <div className="data-panel">{visible?.map(item => <Button className="data-row proposal-row" key={item.id}
          aria-pressed={item.id===selected} onClick={() => open(item.id)}>
          <span><strong>{item.name}</strong><small className="mono muted">{item.project_id ? 'Project workspace' : 'Personal workspace'}</small></span>
          <span className="mono muted">{timestamp(item.expires)}</span>
        </Button>)}
        {visible?.length===0 && <EmptyState title="No pending approvals." hint="You can also review actions directly in chat."/>}</div>
    </section>
    {selected && <Modal editor="Pending actions" title="Review request" close={()=>{if (!busy) open('');}}>
        <div className="stack">
          <ResourceStatus resource={review}/>
          {review.value && <>
            <div className="review-summary"><strong>{review.value.name}</strong><span className="mono muted">{review.value.status}</span></div>
            <div className="review-comparison">
              {review.value.kind !== 'tool' && <section><h3>Original content</h3>{review.value.original_content===null
                ? <p className="muted">New file</p>
                : <pre className="file-content">{review.value.original_content}</pre>}</section>}
              <section><h3>{review.value.kind === 'tool' ? 'Requested operation' : 'Proposed content'}</h3><pre className="file-content">{review.value.content}</pre></section>
            </div>
            <ErrorNotice message={error}/>
            {review.value.status==='pending' && <div className="command-row">
              <Button disabled={busy || user.role==='viewer'} onClick={() => setConfirmation(false)}>Reject</Button>
              <Button className="primary" disabled={busy || user.role==='viewer'} onClick={() => setConfirmation(true)}>Approve</Button>
            </div>}
          </>}
        </div>
    </Modal>}
    {user.role !== 'viewer' && <ReusableApprovals api={api}/>}
    <div className="hy-queue-actions">
      <a className="button primary" href={returnTo}>Back to chat</a>
      <Button onClick={proposals.reload}>Refresh queue</Button>
    </div>
    {confirmation!==undefined && review.value && <Modal title={review.value.kind === 'tool' ? 'Review tool operation' : confirmation ? 'Approve workspace change' : 'Reject workspace change'}
      close={() => {if (!busy) setConfirmation(undefined);}}>
      <p>{review.value.kind === 'tool' ? `${confirmation ? 'Approve' : 'Reject'} ${review.value.name}?` : confirmation ? `Apply the proposed change to ${review.value.name}?` : `Reject the proposed change to ${review.value.name}?`}</p>
      <div className="command-row mt-3">
        <Button disabled={busy} onClick={() => setConfirmation(undefined)}>Cancel</Button>
        <Button className="primary" disabled={busy} onClick={() => void decide(confirmation)}>{confirmation ? review.value.kind === 'tool' ? 'Approve once' : 'Apply change' : 'Reject proposal'}</Button>
      </div>
    </Modal>}
  </Screen>;
}

type Job = {id:string; status:string; kind:string; progress:string; run_at:number};
type Schedule = {id:string; enabled:number; interval_seconds:number; next_run:number};
type JobDetail = Job & {error?:string; result?:unknown};
export function Automations({api,user}: Props) {
  const jobs=useResource<Job[]>(api,'jobs');
  const schedules=useResource<Schedule[]>(api,'job-schedules');
  const host=useContext(SettingsHost);
  const [mode,setMode]=useState<'job'|'schedule'>();
  const [selected,setSelected]=useState('');
  const [action,setAction]=useState<{path:string;label:string}>();
  const detail=useResource<JobDetail>(api,selected ? 'jobs/'+selected : '');
  const writable=user.role!=='viewer';
  const scheduleButton = writable && <Button className="primary hy-create" onClick={() => setMode('schedule')}>New schedule</Button>;
  return <Screen title="Automations" description="Run tasks in the background or on a schedule."
    action={scheduleButton}>
    {host && createPortal(<nav className="hy-local" aria-label="Automation shortcuts">
      <button onClick={()=>document.getElementById('schedule-list')?.scrollIntoView()}>Overview</button>
      {writable && <><button onClick={()=>setMode('schedule')}>New schedule</button><button onClick={()=>setMode('job')}>Queue task</button></>}
      <button onClick={()=>document.getElementById('run-list')?.scrollIntoView()}>Run history</button>
    </nav>,host)}
    <h2 id="schedule-list">Schedules</h2><ResourceStatus resource={schedules}/>
    <div className="data-panel">{schedules.value?.map(item => <div className="note-row" key={item.id}>
      <span><strong>Every {item.interval_seconds} seconds</strong><br/><small className="mono muted">{item.enabled ? timestamp(item.next_run) : 'Stopped'}</small></span>
      {writable && !!item.enabled && <Button onClick={() => setAction({path:'job-schedules/'+item.id+'/stop',label:'Stop schedule'})}>Stop</Button>}</div>)}
      {schedules.value?.length===0 && <EmptyState title="No schedules." hint="Recurring tasks will appear here."/>}</div>
    <h2 id="run-list">Job queue</h2><ResourceStatus resource={jobs}/><div className="data-panel">{jobs.value?.map(job =>
      <Button className="data-row" key={job.id} onClick={() => setSelected(job.id)}><strong>{job.kind.replaceAll("_"," ")}</strong><span className="state-label">{job.status.replaceAll("_"," ")}</span><span className="muted">{job.progress}</span></Button>)}
      {jobs.value?.length===0 && <p className="resource-empty">No jobs.</p>}</div>
    {writable && <Button className="hy-task" onClick={() => setMode('job')}>Run a task now <span aria-hidden="true">›</span></Button>}
    {mode && <Modal editor="Automations" title={mode==='job' ? 'Queue task' : 'Create schedule'} close={() => setMode(undefined)}>
      <ActionForm action={mode==='job' ? 'Queue' : 'Save schedule'} onSubmit={async data => {
        const start = data.get('start');
        const payload={prompt:data.get('prompt'),kind:'agent',use_tools:data.has('tools'),
          run_at:start ? Math.floor(new Date(String(start)).getTime()/1000) : 0};
        if (mode==='job') await api('jobs','POST',payload);
        else await api('job-schedules','POST',{...payload,interval_seconds:Number(data.get('seconds'))});
        jobs.reload();schedules.reload();setMode(undefined);
      }}>
        <p className="muted">Choose a first run in your local time or leave it blank to start now.</p>
        <Field name="Task"><textarea name="prompt" required maxLength={16000}/></Field>
        {mode==='schedule' && <Field name="Interval in seconds"><input name="seconds" type="number" min={60} max={31536000} required/></Field>}
        <Field name="First run (optional)"><input type="datetime-local" name="start"/></Field>
        <label><input type="checkbox" name="tools"/> Use tools</label>
        <p className="hy-caution">Protected actions pause for approval.</p>
      </ActionForm></Modal>}
    {selected && !action && <Modal title="Job detail" close={() => setSelected('')}><ResourceStatus resource={detail}/>
      {detail.value && <><p>{detail.value.status} · {detail.value.progress}</p><ErrorNotice message={detail.value.error ?? ''}/>
        {detail.value.result != null && <pre className="file-content">{JSON.stringify(detail.value.result,null,2)}</pre>}
        {writable && ['queued','running','waiting_approval'].includes(detail.value.status) &&
          <Button onClick={() => setAction({path:'jobs/'+selected+'/cancel',label:'Cancel job'})}>Cancel job</Button>}</>}</Modal>}
    {action && <Modal title={action.label} close={() => setAction(undefined)}>
      <ActionForm action="Confirm" onSubmit={async () => {await api(action.path,'POST');jobs.reload();schedules.reload();detail.reload();setAction(undefined);}}>
        <p>{action.label}?</p></ActionForm></Modal>}
  </Screen>;
}

type DiscordLinkStatus = {discord_id: string | null; expires_at: number | null};

export function DiscordAccountLink({api, user}: Props) {
  const link = useResource<DiscordLinkStatus>(api, 'me/discord');
  const [code, setCode] = useState('');
  const [disconnect, setDisconnect] = useState(false);
  const linked = link.value?.discord_id;
  const pending = !!link.value?.expires_at;
  return <section className="policy-panel" aria-label="Discord account">
    <h2>Discord account</h2>
    <ResourceStatus resource={link}/>
    {linked && <p>Linked to Discord user <code>{linked}</code>.</p>}
    {!linked && link.value && user.role !== 'viewer' && <>
      <p className="muted">In Discord, enable Developer Mode in Settings → Advanced. Open your profile and choose Copy User ID.</p>
      <ActionForm action={pending ? 'Replace link code' : 'Generate Discord link code'} onSubmit={async data => {
        const result = await api<{code: string}>('me/discord','POST',{discord_id: data.get('discord_id'), confirm:true});
        setCode(result.code);
        link.reload();
      }}>
        <Field name="Your Discord user ID"><input name="discord_id" inputMode="numeric" pattern="[1-9][0-9]{0,19}" required/></Field>
      </ActionForm>
      {code && <div className="stack">
        <p>Run <code>/atlas_link</code> with this code in a direct message to your Atlas bot within 10 minutes.</p>
        <input aria-label="Discord link code" readOnly value={code} onFocus={event => event.currentTarget.select()}/>
      </div>}
    </>}
    <div className="command-row mt-3">
      <Button onClick={() => {setCode(''); link.reload();}}>Refresh Discord link</Button>
      {(linked || pending) && <Button onClick={() => setDisconnect(true)}>{linked ? 'Disconnect Discord' : 'Cancel link code'}</Button>}
    </div>
    {disconnect && <Modal title="Remove Discord access" close={() => setDisconnect(false)}>
      <ActionForm action="Remove Discord access" onSubmit={async () => {
        await api('me/discord', 'DELETE', {confirm: true});
        setCode('');
        setDisconnect(false);
        link.reload();
      }}><p>This clears the Discord link and any outstanding link code for your Atlas account.</p></ActionForm>
    </Modal>}
  </section>;
}

type Member = User & {name:string; discord_id?:string; suspended_at?:number;deleted_at?:number;cleanup_completed_at?:number;has_password:boolean;has_token:boolean};
const userActions = {
  suspend:'Suspend account',reactivate:'Reactivate account',
  'revoke-sessions':'Revoke browser sessions','revoke-token':'Revoke bearer token',recover:'Create recovery link',delete:'Delete account permanently',
} as const;
type MemberAction = keyof typeof userActions;
export function Team({api,user,invite}: Props & {invite:boolean}) {
  const [offset,setOffset] = useState(0);
  const [search,setSearch] = useState('');
  const [roleFilter,setRoleFilter] = useState('');
  const [showMail,setShowMail] = useState(false);
  const [showRegistration,setShowRegistration] = useState(false);
  const [statusFilter,setStatusFilter] = useState('');
  const [management,setManagement] = useState<Member>();
  const [adminAction,setAdminAction] = useState('');
  const [recovery,setRecovery] = useState('');
  const members=useResource<Member[]>(api,'admin/users'+query({offset:String(offset),q:search,role:roleFilter,status:statusFilter}));
  const [mode,setMode]=useState<'invite'|'token'|Member|undefined>(invite?'invite':undefined);
  const [invitation,setInvitation]=useState('');
  const [invitationDelivery,setInvitationDelivery]=useState('');
  const [token,setToken]=useState('');
  const [revokeDiscord, setRevokeDiscord] = useState<Member>();
  const roles=user.role==='owner' ? ['member','viewer','admin'] : ['member','viewer'];
  return <Screen title="Team" description="Filter people by role or account status."
    action={<div className="command-row">
      <Button className="primary" onClick={() => {setInvitation('');setInvitationDelivery('');setMode('invite');}}>Invite teammate</Button>
      <ActionMenu label="Team options">
        {user.role==='owner' && <>
          <Button onClick={()=>setShowMail(true)}>Account email</Button>
          <Button onClick={()=>setShowRegistration(true)}>Registration policy</Button>
        </>}
        <Button onClick={() => {setToken('');setMode('token');}}>Add bearer member</Button>
      </ActionMenu>
    </div>}>
    <div className="team-filters">
      <Field name="Search members"><input placeholder="Name or email" type="search" value={search} maxLength={100}
        onChange={event=>{setSearch(event.target.value);setOffset(0);}}/></Field>
      <Field name="Role"><select value={roleFilter} onChange={event=>{setRoleFilter(event.target.value);setOffset(0);}}>
        <option value="">All roles</option>{['owner','admin','member','viewer'].map(item=><option key={item}>{item}</option>)}
      </select></Field>
      <Field name="Account status"><select aria-label="Account status" value={statusFilter} onChange={event=>{setStatusFilter(event.target.value);setOffset(0);}}>
        <option value="">All statuses</option><option value="active">Active</option><option value="suspended">Suspended</option><option value="deleted">Deleted</option>
      </select></Field>
    </div>
    <ResourceStatus resource={members}/>
    <div className="data-panel">{members.value?.map(member => <div className="note-row" key={member.id}>
      <div><strong>{member.name}</strong><p className="mono muted">{member.role}{member.deleted_at ? (member.cleanup_completed_at ? ' · Deleted' : ' · Deletion pending') : member.suspended_at ? ' · Suspended' : ''}</p><details><summary>Member ID</summary><code>{member.id}</code></details></div>
      <div className="command-row">
        {!member.deleted_at && member.role!=='owner' && (user.role==='owner' || member.role!=='admin') &&
          <Button aria-label={'Manage '+member.name} onClick={()=>{setManagement(member);setRecovery('');setAdminAction('');}}>Manage</Button>}
        {!member.deleted_at && user.role==='owner' && member.role!=='owner' && <Button onClick={() => setMode(member)}>Change role</Button>}
        {member.discord_id && (user.role==='owner' || ['member','viewer'].includes(member.role)) &&
          <Button aria-label={'Revoke Discord access for ' + member.name} onClick={() => setRevokeDiscord(member)}>Revoke Discord access</Button>}
      </div></div>)}</div>
    {(offset>0 || members.value?.length===50) && <div className="command-row"><Button disabled={!offset} onClick={() => setOffset(offset-50)}>Previous</Button>
      <Button disabled={members.value?.length!==50} onClick={() => setOffset(offset+50)}>Next</Button></div>}
    {showRegistration && <RegistrationSettings api={api} close={()=>setShowRegistration(false)}/>}
    {showMail && <MailSettings api={api} close={()=>setShowMail(false)}/>}
    {management && <Modal title={'Manage '+management.name} close={()=>{setManagement(undefined);setRecovery('');}}>
      {recovery ? <div className="stack"><p>Share this single-use link privately. It expires in 15 minutes.</p>
        <Field name="Recovery link"><input readOnly value={recovery} onFocus={event=>event.currentTarget.select()}/></Field></div> :
        <ActionForm action="Apply account action" onSubmit={async form=>{
          const action=form.get('action') as MemberAction;
          const result=await api<{code?:string}>('admin/users/'+management.id+'/'+action,'POST',{confirm:true});
          if (result.code) {
            const url=new URL('/dashboard/',location.origin);
            url.hash=new URLSearchParams({reset:result.code}).toString();setRecovery(url.href);
          } else setManagement(undefined);
          members.reload();
        }}>
          <Field name="Action"><select name="action" required value={adminAction} onChange={event=>setAdminAction(event.target.value)}>
            <option value="" disabled>Choose an action</option>
            {management.suspended_at ? <option value="reactivate">{userActions.reactivate}</option> : <>
              <option value="suspend">{userActions.suspend}</option>
              <option value="revoke-sessions">{userActions['revoke-sessions']}</option>
              {Boolean(management.has_token) && <option value="revoke-token">{userActions['revoke-token']}</option>}
              {user.role==='owner' && Boolean(management.has_password) && <option value="recover">{userActions.recover}</option>}
            </>}
            <option value="delete">{userActions.delete}</option>
          </select></Field>
          {adminAction==='delete' && <><p className="muted">Deletion permanently removes private account data. Shared project content remains.</p>
            <Field name="Type DELETE to confirm"><input required pattern="DELETE"/></Field></>}
          <p className="muted">Suspension ends sessions, revokes bearer and Discord access, and stops scheduled and active tasks.</p>
        </ActionForm>}
    </Modal>}
    {revokeDiscord && <Modal title="Revoke Discord access" close={() => setRevokeDiscord(undefined)}>
      <ActionForm action="Revoke Discord access" onSubmit={async () => {
        await api('users/' + revokeDiscord.id + '/discord', 'DELETE', {confirm: true});
        setRevokeDiscord(undefined);
        members.reload();
      }}><p>Disconnect Discord for {revokeDiscord.name}?</p></ActionForm>
    </Modal>}
    {mode && <Modal editor={mode==='invite' ? 'Team' : undefined} title={mode==='invite' ? 'Invite teammate' : mode==='token' ? 'Add bearer member' : 'Change role'} close={() => {setMode(undefined);setInvitation('');setToken('');}}>
      {invitation ? <><p>Share this single-use invitation privately.</p>{invitationDelivery && <p role="status">{invitationDelivery}</p>}<input aria-label="Invitation link" value={invitation} readOnly onFocus={event => event.currentTarget.select()}/></> :
        token ? <><p>Share this bearer token privately. Atlas displays it once.</p>
          <input aria-label="Generated bearer token" value={token} readOnly onFocus={event => event.currentTarget.select()}/></> :
        <ActionForm action={mode==='invite' ? 'Create invitation' : mode==='token' ? 'Create bearer member' : 'Save role'} onSubmit={async data => {
          if (mode==='invite') {
            const {code,email_status}=await api<{code:string;email_status?:string}>('browser/invitations','POST',{name:data.get('name'),role:data.get('role'),email:data.get('email') || null,confirm:true});
            setInvitationDelivery(email_status ?? '');
            const url=new URL('/dashboard/',location.origin);url.hash=new URLSearchParams({invite:code}).toString();setInvitation(url.href);
          } else if (mode==='token') {
            const result = await api<{token:string}>('users','POST',{
              name:data.get('name'),role:data.get('role'),confirm:true,
            });
            setToken(result.token);
          } else {await api('users/'+mode.id+'/role','PUT',{role:data.get('role'),confirm:true});setMode(undefined);}
          members.reload();
        }}>
          {mode==='invite' && <p className="muted">Share a single-use invitation privately.</p>}
          {typeof mode==='string' && <Field name="Name"><input name="name" required maxLength={100}/></Field>}
          {mode==='invite' && <Field name="Send to email (optional)"><input name="email" type="email" maxLength={254}/></Field>}
          <Field name="Role"><select name="role" defaultValue={typeof mode==='string' ? 'member' : mode.role}>{roles.map(role => <option key={role}>{role}</option>)}</select></Field>
          {mode==='invite' && <>
            <div className="hy-validity">Validity <span>24 hours</span></div>
            {user.role==='owner' && <p className="hy-caution">Only grant administrator rights when needed.</p>}
          </>}
        </ActionForm>}
    </Modal>}
  </Screen>;
}

function RegistrationSettings({api,close}:{api:Api;close:()=>void}) {
  const policy=useResource<{enabled:boolean;account_limit:number;mail_ready:boolean}>(api,'admin/registration');
  return <Modal title="Registration policy" close={close}>
    <ResourceStatus resource={policy}/>
    {policy.value && <ActionForm action="Save registration policy" onSubmit={async form=>{
      await api('admin/registration','PUT',{enabled:form.has('enabled'),account_limit:Number(form.get('limit')),confirm:true});
      close();
    }}>
      <p className="muted">Invitation-only is the default. Public registration links require a working email relay.</p>
      <label className="account-checkbox"><input name="enabled" type="checkbox" defaultChecked={policy.value.enabled}
        disabled={!policy.value.mail_ready}/> Allow verified public registration</label>
      <Field name="Maximum accounts for public registration"><input name="limit" type="number" min={2} max={10000}
        required defaultValue={policy.value.account_limit}/></Field>
    </ActionForm>}
  </Modal>;
}

type Relay = {host:string;mode:'tls'|'starttls';sender:string;username:string;public_origin:string};
function MailSettings({api,close}:{api:Api;close:()=>void}) {
  const config=useResource<{hosts:string[];relay:Relay | null}>(api,'admin/account-mail');
  const [sent,setSent]=useState(false);
  const [removing,setRemoving]=useState(false);
  const relay=config.value?.relay;
  return <Modal title="Account email" close={close}>
    <ResourceStatus resource={config}/>
    {config.value && <>
      {!config.value.hosts.length ? <p className="muted">Configure approved SMTP relay hosts in the controller.</p> :
        <ActionForm key={JSON.stringify(relay)} action="Save email relay" onSubmit={async form=>{
          await api('admin/account-mail','PUT',{...Object.fromEntries(form),confirm:true});setSent(false);config.reload();
        }}>
          <Field name="SMTP relay"><select name="host" defaultValue={relay?.host} required>
            {config.value.hosts.map(host=><option key={host}>{host}</option>)}</select></Field>
          <Field name="Transport"><select name="mode" defaultValue={relay?.mode}><option value="tls">TLS · port 465</option>
            <option value="starttls">STARTTLS · port 587</option></select></Field>
          <Field name="Sender address"><input type="email" name="sender" required defaultValue={relay?.sender}/></Field>
          <Field name="Relay username"><input name="username" required defaultValue={relay?.username} autoComplete="off"/></Field>
          <Field name="App password"><input type="password" name="password" autoComplete="new-password"
            required={!relay} placeholder={relay ? 'Leave blank to retain' : undefined}/></Field>
          <Field name="Atlas public origin"><input type="url" name="public_origin" required defaultValue={relay?.public_origin ?? location.origin}/></Field>
        </ActionForm>}
      {relay && <ActionForm action="Send test email" onSubmit={async form=>{
        setSent(false);await api('admin/account-mail/test','POST',{recipient:form.get('recipient'),confirm:true});setSent(true);
      }}>
        <Field name="Test recipient"><input name="recipient" type="email" required/></Field>
        {sent && <p role="status">The relay accepted the test message.</p>}
      </ActionForm>}
      {relay && (removing ? <ActionForm action="Confirm remove relay" onSubmit={async ()=>{
        await api('admin/account-mail','DELETE',{confirm:true});setRemoving(false);config.reload();
      }}><p>Email verification and email recovery will be unavailable.</p></ActionForm> :
        <Button onClick={()=>setRemoving(true)}>Remove email relay</Button>)}
    </>}
  </Modal>;
}

type RequestLog = {id:string; created_at:string; outcome:string; model:string | null; provider:string | null; duration_ms:number};
type JobLog = {id:string; kind:string; status:string; run_at:number; finished_at:number | null; attempts:number; turns:number; calls:number};

type AuditLog = {actor:string;action:string;subject:string;time:string};

function RuntimeRecords({api,owner}: {api: Api; owner: boolean}) {
  const [tab,setTab] = useState<'requests'|'jobs'|'audit'>('requests');
  const [offset,setOffset] = useState(0);
  const suffix = query({offset:String(offset)});
  const requests = useResource<RequestLog[]>(api, tab==='requests' ? 'admin/requests'+suffix : '');
  const jobs = useResource<JobLog[]>(api, tab==='jobs' ? 'admin/jobs'+suffix : '');
  const audit = useResource<AuditLog[]>(api, owner && tab==='audit' ? 'team/audit' : '');
  const resource = tab==='requests' ? requests : tab==='jobs' ? jobs : audit;

  return <section className="runtime-records">
    <header className="record-heading">
      <h2>Runtime records</h2><Button onClick={resource.reload}>Refresh records</Button>
    </header>
    <div className="command-row" aria-label="Record type">
      {(['requests','jobs','audit'] as const).filter(kind => kind!=='audit'||owner).map(kind => <Button key={kind} aria-pressed={tab===kind}
        onClick={() => {setTab(kind);setOffset(0);}}>{kind==='requests' ? 'Requests' : kind==='jobs' ? 'Jobs' : 'Audit trail'}</Button>)}
    </div>
    <ResourceStatus resource={resource}/>
    {resource.value?.length===0 && <p className="resource-empty">No {tab} on this page.</p>}
    <div className="data-panel">
      {tab==='requests' ? requests.value?.map(row => <div className="record-row" key={row.id}>
        <div><strong>{row.model ?? 'No model attempted'}</strong>{row.provider && <p className="mono muted">{row.provider}</p>}</div>
        <span>{row.outcome}</span><span className="mono muted">{row.duration_ms} ms</span><span className="mono muted">{row.created_at}</span>
      </div>) : tab==='jobs' ? jobs.value?.map(row => <div className="record-row" key={row.id}>
        <div><strong>{row.kind}</strong><p className="mono muted">{row.id}</p></div>
        <span>{row.status}</span><span className="mono muted">{row.attempts} attempts</span><span className="mono muted">{timestamp(row.run_at)}</span>
      </div>) : audit.value?.map((row,index) => <div className="record-row" key={index}>
        <strong>{row.action}</strong><span className="mono">{row.actor}</span>
        <span className="mono muted">{row.subject}</span><span className="mono muted">{row.time}</span>
      </div>)}
    </div>
    {tab!=='audit' && (offset>0 || resource.value?.length===50) && <div className="command-row"><Button disabled={offset===0} onClick={() => setOffset(offset-50)}>Previous records</Button>
      <Button disabled={resource.value?.length!==50} onClick={() => setOffset(offset+50)}>Next records</Button></div>}
  </section>;
}

function RequestActivity({overview}: {overview: Overview}) {
  const total = overview.activity.reduce((sum, day) => sum + day.requests, 0);
  const successful = overview.activity.reduce((sum, day) => sum + day.successful, 0);
  const cooling = overview.providers.filter(route => route.cooldown_seconds > 0).length;
  return <section className="policy-panel activity-summary">
    <header><h2>Request activity</h2><span className="mono muted">Last 7 UTC days</span></header>
    {total>0 && <div className="request-bars" aria-hidden="true">
      {overview.activity.map(day=><span key={day.day} title={day.day+' · '+day.requests}
        style={{height:(day.requests/Math.max(...overview.activity.map(d=>d.requests))*100)+'%'}}/>)}
    </div>}
    <dl>
      <div><dt>Total requests</dt><dd>{total}</dd></div>
      <div><dt>Success rate</dt><dd>{total ? Math.round(100 * successful / total) + '%' : '—'}</dd></div>
      <div><dt>Enabled routes</dt><dd>{overview.providers.length}</dd></div>
      <div><dt>Cooling down</dt><dd>{cooling}</dd></div>
    </dl>
    <details><summary>Daily counts</summary>
      <table aria-label="Daily request activity"><thead><tr><th scope="col">UTC date</th><th scope="col">Requests</th>
        <th scope="col">Successful</th></tr></thead><tbody>{overview.activity.map(day =>
          <tr key={day.day}><th scope="row">{day.day}</th><td>{day.requests}</td><td>{day.successful}</td></tr>
        )}</tbody></table>
    </details>
  </section>;
}

export function Administration({api,user}: Props) {
  const health=useResource<Overview>(api,'admin/overview');
  const team=useResource<Member[]>(api,'admin/users?offset=0');
  const current=health.value;
  return <Screen title="Administration" action={<a className="button primary" href="#team?invite=1">Invite teammate</a>}>
    <ResourceStatus resource={health}/>
    {current && <a className="controller-summary" href="#infrastructure">
      <strong>Controller online</strong><span>Uptime {Math.floor(current.uptime_seconds/60)} min</span>
      <span>Version {current.version}</span><span>Database {current.db_mode}</span>
    </a>}
    <div className="admin-columns">
      <section><h2>Team access</h2><ResourceStatus resource={team}/>
        {team.value?.filter(member=>!member.deleted_at).slice(0,3).map(member=>
          <div className="note-row" key={member.id}><strong>{member.name}</strong>
            <span>{member.suspended_at?'Suspended':member.role}</span></div>)}
        <div className="command-row"><a className="button" href="#team">Manage team</a>
        <a className="button" href="#automations">Automations</a></div>
      </section>
      <section><h2>Workspace configuration</h2>
        {user.role==='owner' && <a className="setting-link" href="#manage-agents">Assistants</a>}
        <a className="setting-link" href="#providers">Providers</a>
        <a className="setting-link" href="#integrations">Connections</a>
        {user.role==='owner' && <a className="setting-link" href="#integrations?section=capabilities">Tools and access</a>}
        <a className="setting-link" href="#infrastructure">System</a>
      </section>
    </div>
    {current && <RequestActivity overview={current}/>}
  </Screen>;
}

export function Infrastructure({api,user}: Props) {
  const health=useResource<Overview>(api,'admin/overview');
  const [records,setRecords] = useState(false);
  return <Screen title="System" description="Controller status and recent activity">
    <ResourceStatus resource={health}/>
    {health.value && <>
      <dl className="hy-health">
        <dt>Controller</dt><dd>Online</dd>
        <dt>Database</dt><dd>{health.value.db_mode}</dd>
        <dt>Uptime</dt><dd>{health.value.uptime_seconds} seconds</dd>
      </dl>
      <Disclosure title="Diagnostics">
        <dl className="agent-values"><dt>Version</dt><dd>{health.value.version}</dd>
          <dt>Active jobs</dt><dd>{health.value.active_jobs}</dd>
          <dt>Schedules</dt><dd>{health.value.schedules}</dd>
          <dt>Worker access</dt><dd>{health.value.worker_access}</dd>
        </dl>
      </Disclosure>
      <Disclosure title="Request activity"><RequestActivity overview={health.value}/></Disclosure>
    </>}
    <details className="disclosure" onToggle={event=>setRecords(event.currentTarget.open)}>
      <summary>Runtime records</summary>
      {records && <RuntimeRecords api={api} owner={user.role==='owner'}/>}
    </details>
    <div className="hy-operator-actions">
      <Button className="primary" onClick={health.reload}>Refresh status</Button>
      <a className="button" href="#administration">Back</a>
    </div>
  </Screen>;
}

type DiscordStatus = {
  enabled: boolean; has_token: boolean; overridden: boolean; source: 'environment' | 'saved' | 'none';
  status: 'not_configured' | 'disabled' | 'authenticating' | 'synchronizing' | 'connecting' | 'ready' | 'reconnecting' | 'failed' | 'dependency_missing';
  error: string | null; install_command: string | null; message_mode: 'slash' | 'dm' | 'mentions';
};
const discordMessageModes = {slash: 'Slash commands only', dm: 'Slash commands and direct messages',
  mentions: 'Direct messages and linked-channel mentions'} as const;
const discordStatusLabels: Record<DiscordStatus['status'], string> = {
  not_configured: 'Not configured', disabled: 'Disabled', connecting: 'Connecting', ready: 'Connected',
  authenticating: 'Authenticating', synchronizing: 'Synchronizing commands', reconnecting: 'Reconnecting',
  failed: 'Connection failed', dependency_missing: 'Discord dependency missing',
};

type InstallationPolicy = {tools: Record<string, string[]>; can_edit: boolean};
const toolConnectors = [
  {name: 'GitHub', endpoint: 'github', permission: 'github.read',
    description: 'Read public repository metadata. No GitHub credentials are required.',
    success: 'GitHub public metadata lookup succeeded.'},
  {name: 'SearXNG', endpoint: 'searxng', permission: 'web.search',
    description: 'Search the web using the controller’s configured SearXNG endpoints.',
    success: 'SearXNG search succeeded.'},
];

function ToolIntegration({api, canTest, policy, connector}: {
  api: Api; canTest: boolean; policy: ReturnType<typeof useResource<InstallationPolicy>>; connector: typeof toolConnectors[number];
}) {
  const {name, endpoint, permission, description, success} = connector;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState('');
  const reasons = policy.value?.tools[permission];
  const restricted = reasons?.includes('installation');
  const enabled = reasons?.length === 0;
  const needsEndpoint = reasons?.includes('search configuration');
  const serverBlocked = reasons?.includes('server');

  async function change(restrict?: boolean) {
    setBusy(true); setError(''); setResult('');
    try {
      if (restrict === undefined) {
        const check = await api<{fallback?: boolean; primary_issue?: string}>('integrations/' + endpoint + '/test', 'POST', {confirm: true});
        setResult(check.fallback ? 'SearXNG fallback succeeded. Primary search: ' + check.primary_issue : success);
      } else {
        await api('agent-settings/tools/' + permission + '?scope=installation', 'PUT', {restricted: restrict, confirm: true});
        policy.reload();
      }
    } catch (failure) {setError(errorText(failure));}
    finally {setBusy(false);}
  }

  return <section className="policy-panel" aria-label={name}>
    <h2>{name}</h2>
    <p className="muted">{description}</p>
    {canTest ? <ResourceStatus resource={policy}/> : <p className="muted">The installation owner manages access.</p>}
    {reasons && <>
      <p className="state-label" role="status">{enabled ? 'Enabled' : needsEndpoint ? 'Configure ATLAS_SEARCH_URL on the controller' : serverBlocked ? 'Blocked by server configuration' : 'Disabled'}</p>
      <div className="command-row mt-3">
        {policy.value?.can_edit && !needsEndpoint && !serverBlocked &&
          <Button disabled={busy} onClick={() => void change(!restricted)}>{restricted ? 'Enable ' + name : 'Disable ' + name}</Button>}
        <Button disabled={busy || !enabled} onClick={() => void change()}>Test {name} connection</Button>
      </div>
      {result && <p role="status">{result}</p>}
      <ErrorNotice message={error}/>
    </>}
  </section>;
}

export function Integrations({api,user,section}: Props & {section: string}) {
  const sections = visibleIntegrationSections(user.role);
  const current = sections.find(item => item.id === section) ?? sections[0];
  const Panel = integrationPanels[current.id as keyof typeof integrationPanels];
  const [mail,setMail] = useState(false);
  if (!section) return <Screen title="Integrations" description="Workspace services and delivery settings.">
    <nav className="hy-services" aria-label="Workspace services">
      <a href="#integrations?section=connections">Discord, GitHub and SearXNG</a>
      {user.role==='owner' && <Button onClick={()=>setMail(true)}>Email relay</Button>}
      {sections.filter(item=>!['connections','capabilities'].includes(item.id)).map(item=>
        <a key={item.id} href={'#integrations'+query({section:item.id})}>{item.id==='http' ? 'Custom HTTP tools' : item.label}</a>)}
    </nav>
    <div className="hy-operator-actions">
      {sections.some(item=>item.id==='capabilities') && <a className="button primary" href="#integrations?section=capabilities">Review access</a>}
      <a className="button" href="#administration">Back</a>
    </div>
    {mail && user.role==='owner' && <MailSettings api={api} close={()=>setMail(false)}/>}
  </Screen>;
  return <Screen title="Integrations" action={<a className="button" href="#integrations">All services</a>}>
    {sections.length > 1 && <SectionPicker label="Integration sections" page="integrations" active={current.id} items={sections}/>}
    {sections.length > 1 && <nav className="integration-navigation" aria-label="Integration sections">
      {sections.map(({id,label,Icon}) => <a key={id} href={'#integrations'+query({section:id})}
        aria-current={current.id === id ? 'page' : undefined}>
        <Icon size={16} aria-hidden="true"/>{label}
      </a>)}
    </nav>}
    <div data-section={current.id} className="integration-content" key={current.id}>
      <Suspense fallback={<p className="resource-empty" role="status">Loading {current.label.toLowerCase()}…</p>}>
        {Panel ? <Panel api={api}/> : <WorkspaceConnections api={api} user={user}/>}
      </Suspense>
    </div>
  </Screen>;
}

function WorkspaceConnections({api,user}: Props) {
  const canManage = admin(user);
  const policy = useResource<InstallationPolicy>(api, canManage ? 'agent-settings?scope=installation' : '');
  const config = useResource<DiscordStatus>(api, canManage ? 'integrations/discord' : '');
  const [mode, setMode] = useState<'configure' | 'reset'>();
  const [reconnecting, setReconnecting] = useState(false);
  const [error, setError] = useState('');
  const discord = config.value;
  useEffect(() => {
    if (!discord || !['authenticating', 'synchronizing', 'connecting', 'reconnecting'].includes(discord.status)) return;
    const timer = window.setTimeout(config.reload, 2000);
    return () => window.clearTimeout(timer);
  }, [discord, config.reload]);
  async function reconnect() {
    setError(''); setReconnecting(true);
    try { await api('integrations/discord/reconnect', 'POST', {confirm: true}); config.reload(); }
    catch (failure) { setError(errorText(failure)); }
    finally { setReconnecting(false); }
  }
  return <>
    {toolConnectors.map(connector => <ToolIntegration key={connector.endpoint} api={api} canTest={canManage} policy={policy} connector={connector}/>)}
    <section className="policy-panel" aria-label="Discord">
      <h2>Discord</h2>
      {canManage ? <ResourceStatus resource={config}/> : <p className="muted">An administrator manages this connection.</p>}
      {discord && <>
        <p className="state-label" role="status">{discordStatusLabels[discord.status]}</p>
        <p className="muted">{discord.source === 'saved' ? 'Using a saved bot token.' :
          discord.source === 'environment' ? 'Using the deployment bot token.' : 'No bot token configured.'}</p>
        <p className="muted">{discordMessageModes[discord.message_mode]}</p>
        {discord.error && <p>{discord.error}</p>}
        {discord.install_command && <p><code className="break-all">{discord.install_command}</code></p>}
        <div className="command-row mt-3">
          <Button onClick={() => setMode('configure')}>Configure Discord</Button>
          <Button onClick={config.reload}>Refresh status</Button>
          {discord.enabled && <Button disabled={reconnecting} onClick={() => void reconnect()}>
            {reconnecting ? 'Requesting reconnect…' : 'Reconnect Discord'}
          </Button>}
          {discord.overridden && <Button onClick={() => setMode('reset')}>Restore deployment settings</Button>}
        </div>
        <ErrorNotice message={error}/>
      </>}
    </section>
    {discord && mode === 'configure' && <Modal title="Configure Discord" close={() => setMode(undefined)}>
      <ActionForm action="Save Discord settings" onSubmit={async data => {
        await api('integrations/discord', 'PUT', {enabled: data.has('enabled'), token: data.get('token') || null, message_mode: data.get('message_mode'), confirm: true});
        config.reload(); setError(''); setMode(undefined);
      }}>
        <Field name="Discord bot token"><input name="token" type="password" autoComplete="off" maxLength={1024}
          placeholder={discord.has_token ? 'Leave blank to retain current token' : undefined}/></Field>
        <Field name="Message mode"><select name="message_mode" defaultValue={discord.message_mode}>
          {Object.entries(discordMessageModes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></Field>
        <p className="muted">Guild mentions work in linked project channels. Atlas sends the answer by direct message.</p>
        <label><input name="enabled" type="checkbox" defaultChecked={discord.enabled}/> Enable Discord</label>
      </ActionForm>
    </Modal>}
    {mode === 'reset' && <Modal title="Restore deployment settings" close={() => setMode(undefined)}>
      <ActionForm action="Restore settings" onSubmit={async () => {
        await api('integrations/discord', 'DELETE', {confirm: true});
        config.reload(); setError(''); setMode(undefined);
      }}><p>Clear the saved bot token and restore slash-command mode.</p></ActionForm>
    </Modal>}
  </>;
}
