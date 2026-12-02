import { useState } from 'react';
import { Button, ErrorNotice, Field, Modal } from './components';
import { errorText, query, type Api, type Project, type User } from './api';
import { ActionForm, type Overview, ResourceStatus, Screen, useResource } from './management';

type Props = {api: Api; user: User};
const timestamp = (value: number) => new Date(value * 1000).toLocaleString();
const admin = (user: User) => user.role === 'admin' || user.role === 'owner';

type MemoryNote = {id:number; owner_id:string; kind:string; content:string};
export function Memory({api,user}: Props) {
  const projects = useResource<Project[]>(api,'projects');
  const [scope,setScope] = useState('personal');
  const [search,setSearch] = useState('');
  const [offset,setOffset] = useState(0);
  const [selected,setSelected] = useState<MemoryNote | 'new' | 'import'>();
  const [deleting,setDeleting] = useState(false);
  const project = !['personal','team'].includes(scope);
  const values = {scope:project ? 'project' : scope,project_id:project ? scope : ''};
  const suffix = query(values);
  const notes = useResource<MemoryNote[]>(api,'memories'+query({...values,q:search,offset:String(offset)}));
  const writable = user.role !== 'viewer' && (scope !== 'team' || admin(user));
  return <Screen title="Memory & Knowledge" description="Search and maintain memory in your current scope."
    action={writable && <Button className="primary" onClick={() => setSelected('new')}>New memory</Button>}>
    <div className="command-row"><Field name="Scope"><select value={scope} onChange={event => {setScope(event.target.value);setOffset(0);}}>
      <option value="personal">Personal</option><option value="team">Team</option>{projects.value?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>
      <Field name="Search memory"><input type="search" value={search} maxLength={512} onChange={event => {setSearch(event.target.value);setOffset(0);}}/></Field>
      <a className="button" href={'/v1/memories/export'+suffix}>Export JSON</a>{writable && <Button onClick={() => setSelected('import')}>Import JSON</Button>}</div>
    <ResourceStatus resource={notes}/>
    <div className="data-panel">{notes.value?.map(note => <article className="note-row" key={note.id}>
      <div><span className="mono muted">{note.kind}</span><p>{note.content}</p></div>
      {writable && note.owner_id===user.id && <Button onClick={() => {setDeleting(false);setSelected(note);}}>Edit</Button>}
    </article>)}{notes.value?.length===0 && <p className="resource-empty">No matching memories.</p>}</div>
    <div className="command-row"><Button disabled={!offset} onClick={() => setOffset(offset-20)}>Previous</Button>
      <Button disabled={notes.value?.length!==20} onClick={() => setOffset(offset+20)}>Next</Button></div>
    {selected && <Modal title={deleting ? 'Delete memory' : selected==='import' ? 'Import memories' : selected==='new' ? 'New memory' : 'Edit memory'} close={() => {setSelected(undefined);setDeleting(false);}}>
      <ActionForm action={deleting ? 'Confirm deletion' : selected==='import' ? 'Import' : 'Save memory'} onSubmit={async data => {
        if (selected==='import') {
          const file=data.get('file');
          if (!(file instanceof File) || file.size>12*1024*1024) throw new Error('Choose a JSON export up to 12 MiB.');
          await api('memories/import'+suffix,'POST',JSON.parse(await file.text()));
        } else if (deleting && typeof selected==='object') await api('memories/'+selected.id+'?confirm=true','DELETE');
        else if (selected==='new') await api('memories','POST',{kind:data.get('kind'),content:data.get('content'),scope:values.scope,project_id:values.project_id||null});
        else await api('memories/'+selected.id,'PUT',{kind:data.get('kind'),content:data.get('content')});
        notes.reload();setSelected(undefined);setDeleting(false);
      }}>
        {deleting ? <p>Delete this memory permanently?</p> : selected==='import' ?
          <Field name="Memory export"><input type="file" name="file" accept=".json" required/></Field> : <>
            <Field name="Kind"><select name="kind" defaultValue={typeof selected==='object' ? selected.kind : 'fact'}>
              {['fact','preference','decision','result','summary'].map(kind => <option key={kind}>{kind}</option>)}</select></Field>
            <Field name="Memory text"><textarea name="content" maxLength={2000} rows={7} required defaultValue={typeof selected==='object' ? selected.content : ''}/></Field>
            {typeof selected==='object' && <Button onClick={() => setDeleting(true)}>Delete</Button>}
          </>}
      </ActionForm>
    </Modal>}
  </Screen>;
}

type Proposal = {id:string; name:string; expires:number; content?:string; original_content?:string};
export function Approvals({api,user}: Props) {
  const proposals = useResource<Proposal[]>(api,'write-proposals');
  const [selected,setSelected] = useState('');
  const review = useResource<Proposal>(api,selected ? 'write-proposals/'+selected : '');
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  async function decide(approve: boolean) {
    setError('');setBusy(true);
    try {await api('write-proposals/'+selected+'/decision','POST',{approve,confirm:true});proposals.reload();setSelected('');}
    catch (failure) {setError(errorText(failure));}
    finally {setBusy(false);}
  }
  return <Screen title="Tools, Skills & Approvals" description="Review workspace changes proposed by Atlas.">
    <h2>Pending approvals</h2><ResourceStatus resource={proposals}/>
    <div className="data-panel">{proposals.value?.map(item => <Button className="data-row" key={item.id} onClick={() => setSelected(item.id)}>
      {item.name}<span className="mono muted">{timestamp(item.expires)}</span></Button>)}
      {proposals.value?.length===0 && <p className="resource-empty">No pending approvals.</p>}</div>
    <p className="muted">Skill administration is unavailable in this Atlas version.</p>
    {selected && <Modal title="Review workspace change" close={() => {setSelected('');setError('');}}>
      <ResourceStatus resource={review}/>
      {review.value && <><h2>{review.value.name}</h2>
        {review.value.original_content!=null && <><p>Original</p><pre className="file-content">{review.value.original_content}</pre></>}
        <p>Proposed content</p><pre className="file-content">{review.value.content}</pre>
        <ErrorNotice message={error}/><div className="command-row">
          <Button disabled={busy || user.role==='viewer'} onClick={() => void decide(false)}>Reject</Button>
          <Button className="primary" disabled={busy || user.role==='viewer'} onClick={() => void decide(true)}>Approve</Button></div></>}
    </Modal>}
  </Screen>;
}

type Job = {id:string; status:string; kind:string; progress:string; run_at:number};
type Schedule = {id:string; enabled:number; interval_seconds:number; next_run:number};
type JobDetail = Job & {error?:string; result?:unknown};
export function Automations({api,user}: Props) {
  const jobs=useResource<Job[]>(api,'jobs');
  const schedules=useResource<Schedule[]>(api,'job-schedules');
  const [mode,setMode]=useState<'job'|'schedule'>();
  const [selected,setSelected]=useState('');
  const [action,setAction]=useState<{path:string;label:string}>();
  const detail=useResource<JobDetail>(api,selected ? 'jobs/'+selected : '');
  const writable=user.role!=='viewer';
  return <Screen title="Automations & Scheduled Tasks" description="Queue runs and manage recurring tasks."
    action={writable && <div className="command-row"><Button onClick={() => setMode('job')}>Queue task</Button><Button className="primary" onClick={() => setMode('schedule')}>New schedule</Button></div>}>
    <h2>Schedules</h2><ResourceStatus resource={schedules}/>
    <div className="data-panel">{schedules.value?.map(item => <div className="note-row" key={item.id}>
      <span><strong>Every {item.interval_seconds} seconds</strong><br/><small className="mono muted">{item.enabled ? timestamp(item.next_run) : 'Stopped'}</small></span>
      {writable && !!item.enabled && <Button onClick={() => setAction({path:'job-schedules/'+item.id+'/stop',label:'Stop schedule'})}>Stop</Button>}</div>)}
      {schedules.value?.length===0 && <p className="resource-empty">No schedules.</p>}</div>
    <h2>Job queue</h2><ResourceStatus resource={jobs}/><div className="data-panel">{jobs.value?.map(job =>
      <Button className="data-row" key={job.id} onClick={() => setSelected(job.id)}>{job.kind} · {job.status}<span className="mono muted">{job.progress}</span></Button>)}
      {jobs.value?.length===0 && <p className="resource-empty">No jobs.</p>}</div>
    {mode && <Modal title={mode==='job' ? 'Queue task' : 'New schedule'} close={() => setMode(undefined)}>
      <ActionForm action={mode==='job' ? 'Queue' : 'Create schedule'} onSubmit={async data => {
        const start = data.get('start');
        const payload={prompt:data.get('prompt'),kind:'agent',use_tools:data.has('tools'),
          run_at:start ? Math.floor(new Date(String(start)).getTime()/1000) : 0};
        if (mode==='job') await api('jobs','POST',payload);
        else await api('job-schedules','POST',{...payload,interval_seconds:Number(data.get('seconds'))});
        jobs.reload();schedules.reload();setMode(undefined);
      }}><Field name="Task"><textarea name="prompt" required maxLength={16000}/></Field>
        {mode==='schedule' && <Field name="Interval in seconds"><input name="seconds" type="number" min={60} max={31536000} required/></Field>}
        <Field name="First run (optional)"><input type="datetime-local" name="start"/></Field>
        <label><input type="checkbox" name="tools"/> Use tools</label>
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

type Member = User & {name:string; discord_id?:string};
export function Team({api,user}: Props) {
  const [offset,setOffset] = useState(0);
  const members=useResource<Member[]>(api,'admin/users'+query({offset:String(offset)}));
  const [mode,setMode]=useState<'invite'|Member>();
  const [invitation,setInvitation]=useState('');
  const roles=user.role==='owner' ? ['member','viewer','admin'] : ['member','viewer'];
  return <Screen title="Team & Access Control" description="Invite operators and manage member roles."
    action={<Button className="primary" onClick={() => {setInvitation('');setMode('invite');}}>Invite teammate</Button>}>
    <ResourceStatus resource={members}/>
    <div className="data-panel">{members.value?.map(member => <div className="note-row" key={member.id}>
      <div><strong>{member.name}</strong><p className="mono muted">{member.role}</p><code title="Member ID">{member.id}</code></div>
      {user.role==='owner' && member.role!=='owner' && <Button onClick={() => setMode(member)}>Change role</Button>}</div>)}</div>
    <div className="command-row"><Button disabled={!offset} onClick={() => setOffset(offset-50)}>Previous</Button>
      <Button disabled={members.value?.length!==50} onClick={() => setOffset(offset+50)}>Next</Button></div>
    {mode && <Modal title={mode==='invite' ? 'Invite teammate' : 'Change role'} close={() => {setMode(undefined);setInvitation('');}}>
      {invitation ? <><p>Share this single-use invitation privately.</p><input aria-label="Invitation link" value={invitation} readOnly onFocus={event => event.currentTarget.select()}/></> :
        <ActionForm action={mode==='invite' ? 'Create invitation' : 'Save role'} onSubmit={async data => {
          if (mode==='invite') {
            const {code}=await api<{code:string}>('browser/invitations','POST',{name:data.get('name'),role:data.get('role'),confirm:true});
            const url=new URL('/dashboard/next/',location.origin);url.hash=new URLSearchParams({invite:code}).toString();setInvitation(url.href);
          } else {await api('users/'+mode.id+'/role','PUT',{role:data.get('role'),confirm:true});setMode(undefined);}
          members.reload();
        }}>
          {mode==='invite' && <Field name="Name"><input name="name" required maxLength={100}/></Field>}
          <Field name="Role"><select name="role" defaultValue={mode==='invite' ? 'member' : mode.role}>{roles.map(role => <option key={role}>{role}</option>)}</select></Field>
        </ActionForm>}
    </Modal>}
  </Screen>;
}

type RequestLog = {id:string; created_at:string; outcome:string; model:string | null; provider:string | null; duration_ms:number};
type JobLog = {id:string; kind:string; status:string; run_at:number; finished_at:number | null; attempts:number; turns:number; calls:number};

function RuntimeRecords({api}: {api: Api}) {
  const [tab,setTab] = useState<'requests'|'jobs'>('requests');
  const [offset,setOffset] = useState(0);
  const suffix = query({offset:String(offset)});
  const requests = useResource<RequestLog[]>(api, tab==='requests' ? 'admin/requests'+suffix : '');
  const jobs = useResource<JobLog[]>(api, tab==='jobs' ? 'admin/jobs'+suffix : '');
  const resource = tab==='requests' ? requests : jobs;

  return <section className="runtime-records">
    <header className="record-heading">
      <h2>Runtime records</h2><Button onClick={resource.reload}>Refresh records</Button>
    </header>
    <div className="command-row" aria-label="Record type">
      {(['requests','jobs'] as const).map(kind => <Button key={kind} aria-pressed={tab===kind}
        onClick={() => {setTab(kind);setOffset(0);}}>{kind==='requests' ? 'Requests' : 'Jobs'}</Button>)}
    </div>
    <ResourceStatus resource={resource}/>
    {resource.value?.length===0 && <p className="resource-empty">No {tab} on this page.</p>}
    <div className="data-panel">
      {tab==='requests' ? requests.value?.map(row => <div className="record-row" key={row.id}>
        <div><strong>{row.model ?? 'Unassigned model'}</strong>{row.provider && <p className="mono muted">{row.provider}</p>}</div>
        <span>{row.outcome}</span><span className="mono muted">{row.duration_ms} ms</span><span className="mono muted">{row.created_at}</span>
      </div>) : jobs.value?.map(row => <div className="record-row" key={row.id}>
        <div><strong>{row.kind}</strong><p className="mono muted">{row.id}</p></div>
        <span>{row.status}</span><span className="mono muted">{row.attempts} attempts</span><span className="mono muted">{timestamp(row.run_at)}</span>
      </div>)}
    </div>
    <div className="command-row"><Button disabled={offset===0} onClick={() => setOffset(offset-50)}>Previous records</Button>
      <Button disabled={resource.value?.length!==50} onClick={() => setOffset(offset+50)}>Next records</Button></div>
  </section>;
}

export function Infrastructure({api}: Props) {
  const health=useResource<Overview>(api,'admin/overview');
  return <Screen title="Infrastructure" description="Controller state and local runtime inventory."
    action={<Button onClick={health.reload}>Refresh</Button>}>
    <ResourceStatus resource={health}/>
    {health.value && <div className="status-grid">{Object.entries({
      Version:health.value.version,Uptime:health.value.uptime_seconds+' seconds',Database:health.value.db_mode,
      'Worker access':health.value.worker_access,'Active jobs':health.value.active_jobs,Schedules:health.value.schedules,
    }).map(([label,value]) => <div className="detail-panel" key={label}><p className="mono muted">{label}</p><strong>{value}</strong></div>)}</div>}
    <RuntimeRecords api={api}/>
    <p className="muted">Host resource telemetry is unavailable.</p>
  </Screen>;
}

export function Integrations({api,user}: Props) {
  const health=useResource<Overview>(api,admin(user)?'admin/overview':'');
  return <Screen title="Integrations & Connectors" description="Inspect connections available to this workspace.">
    {admin(user) && <><ResourceStatus resource={health}/>{health.value && <div className="note-row"><strong>Discord</strong><span className="mono">{health.value.discord}</span></div>}</>}
    <p className="muted">Connector setup and credential management are unavailable in the browser.</p>
  </Screen>;
}
