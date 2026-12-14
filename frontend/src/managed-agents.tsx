import {Disclosure} from './components';
import {useState} from 'react';
import {type Api, type User, query} from './api';
import {Button, Field, Modal} from './components';
import {ActionForm, ResourceStatus, Screen, useResource} from './management';

export type AgentProfile = {
  id: string; name: string; avatar: string; description: string; purpose: string;
  mode: 'on-demand' | 'scheduled'; capabilities: string[]; paused: boolean; available?: boolean; memory_enabled?: boolean;
};
export type Directory = {default: string; agents: AgentProfile[]};
type Managed = AgentProfile & {
  schedule: {prompt: string; interval_seconds: number; next_run: number; enabled: boolean} | null;
  jobs: {id: string; status: string; run_at: number}[];
  identity_md: string; soul_md: string; knowledge_md: string; routes: string[][];
  grants: string[]; experimental: boolean; visibility: 'private' | 'restricted' | 'public';
  paused: boolean; published: boolean; archived: boolean; concurrency: number;
  context_tokens: number; turns: number; calls: number; max_tokens: number; daily_tokens: number;
  active: number; completed: number; reserved_today: number; attempts_today: number;
  users: {id: string; name: string}[];
};
type Management = {agents: Managed[]; default: string; routes: string[][]};
const base = 'agents/manage';

export function AgentDirectory({api, user, open}: {api: Api; user: User; open: (thread: string) => void}) {
  const directory = useResource<Directory>(api, 'agents');
  const [memoryAgent, setMemoryAgent] = useState<AgentProfile>();
  return <Screen title="Agent Directory" description="Choose an assistant for a private conversation.">
    <ResourceStatus resource={directory}/>
    <div className="data-panel">
      {directory.value?.agents.map(agent => <article className="note-row" key={agent.id}>
        <div><strong><span aria-hidden="true">{agent.avatar}</span> {agent.name}</strong>
          <p>{agent.description || agent.purpose}</p>
          <small className="muted">{agent.paused ? 'Paused' : agent.available === false ? 'Route unavailable' : 'Available'}{directory.value?.default === agent.id ? ' · Default' : ''}</small>
          <details><summary>Capabilities</summary>{agent.mode === 'scheduled' ? 'Owner-scheduled' : 'On demand'}
            {agent.capabilities.length > 0 && ' · ' + agent.capabilities.join(', ')}</details>
        </div>
        <div className="command-row">
        {agent.id !== 'atlas' && <Button onClick={() => setMemoryAgent(agent)}>Private memory</Button>}
        {user.role !== 'viewer' && !agent.paused && agent.available !== false && <ActionForm action="Start chat" onSubmit={async () => {
          const created = await api<{id: string}>('conversations', 'POST', {
            name: ('Chat with ' + agent.name).slice(0, 100), agent_id: agent.id,
          });
          open(created.id);
        }} children={null}/>}
        </div>
      </article>)}
    </div>
    {memoryAgent && <PrivateMemory key={memoryAgent.id} api={api} agent={memoryAgent}
      editable={user.role !== 'viewer'} close={() => setMemoryAgent(undefined)}/>}
  </Screen>;
}

function PrivateMemory({api, agent, close, editable}: {
  api: Api; agent: AgentProfile; close: () => void; editable: boolean;
}) {
  const path = 'agents/' + agent.id + '/memories';
  const resource = useResource<{id: number; kind: string; content: string}[]>(api, path);
  return <Modal title={agent.name + ' private memory'} close={close}>
    <p className="muted">{agent.memory_enabled
      ? 'Start a message with Remember: to save a note for your chats with this agent.'
      : 'Memory recall and capture are disabled for this agent.'}</p>
    <ResourceStatus resource={resource}/>
    {resource.value?.length === 0 && <p>No saved notes.</p>}
    {resource.value?.map(note => <article key={note.id} className="note-row">
      <div><small>{note.kind}</small><p>{note.content}</p></div>
      {editable && <ActionForm action="Forget" onSubmit={async () => {
        await api(path + '/' + note.id, 'DELETE', {confirm:true});
        resource.reload();
      }} children={null}/>}
    </article>)}
  </Modal>;
}

const numericFields = [
  ['context_tokens', 'Context budget', 2048, 32000, 8192],
  ['concurrency', 'Concurrent runs', 1, 8, 2], ['max_tokens', 'Output tokens per attempt', 1, 8192, 1024],
  ['daily_tokens', 'Daily output-token ceiling', 1, 10000000, 100000],
  ['turns', 'Model turns per run', 1, 8, 4], ['calls', 'Tool calls per run', 0, 10, 4],
] as const;

function SettingsForm({api, item, routes, done}: {
  api: Api; item?: Managed; routes: string[][]; done: () => void;
}) {
  const [ordered, setOrdered] = useState(item?.routes ?? []);
  const [choice, setChoice] = useState('');
  const selectable = routes.filter(route => !ordered.some(pair => JSON.stringify(pair) === JSON.stringify(route)));
  return <ActionForm action={item ? 'Save agent' : 'Create agent'} onSubmit={async data => {
    const values = Object.fromEntries(['name', 'avatar', 'description', 'purpose', 'identity_md', 'soul_md', 'knowledge_md']
      .map(field => [field, String(data.get(field) ?? '').trim()]));
    const limits = Object.fromEntries(numericFields.map(([field]) => [field, Number(data.get(field))]));
    await api(item ? base + '/' + item.id : base, item ? 'PUT' : 'POST', {
      ...values, ...limits, routes: ordered, grants: data.getAll('grants'),
      memory_enabled: data.has('memory_enabled'), experimental: data.has('experimental'), confirm: true,
    });
    done();
  }}>
    <Field name="Agent name"><input name="name" maxLength={100} defaultValue={item?.name} required/></Field>
    <Field name="Avatar symbol"><input name="avatar" maxLength={12} defaultValue={item?.avatar || '✦'} required/></Field>
    <Field name="Description"><textarea name="description" maxLength={400} rows={2} defaultValue={item?.description}/></Field>
    <Field name="Purpose"><textarea name="purpose" maxLength={500} rows={2} defaultValue={item?.purpose}/></Field>
    <details><summary>Identity and shared knowledge</summary>
      <div className="stack mt-3">
        <Field name="IDENTITY.md"><textarea name="identity_md" maxLength={2000} rows={3} defaultValue={item?.identity_md}/></Field>
        <Field name="SOUL.md"><textarea name="soul_md" maxLength={4000} rows={4} defaultValue={item?.soul_md}/></Field>
        <Field name="Shared knowledge"><textarea name="knowledge_md" maxLength={4000} rows={4} defaultValue={item?.knowledge_md}/></Field>
        <p className="muted">Shared knowledge is included in this agent’s chats. Keep credentials and personal data out of it.</p>
      </div>
    </details>
    <details><summary>Model and fallback chain</summary>
      <div className="stack mt-3">
        {ordered.length === 0 && <p className="muted">With no fixed chain, Atlas uses the enabled installation routes in their usual order.</p>}
        {ordered.map((pair, index) => <div className="note-row" key={JSON.stringify(pair)}>
          <div>{index === 0 ? 'Primary' : 'Fallback'}<p className="mono">{pair.join(' / ')}</p></div>
          <div className="command-row">
            <Button aria-label={'Move ' + pair.join(' / ') + ' up'} disabled={index === 0} onClick={() => {
              const next = ordered.slice();
              [next[index - 1], next[index]] = [next[index], next[index - 1]];
              setOrdered(next);
            }}>Up</Button>
            <Button onClick={() => setOrdered(ordered.filter((_, i) => i !== index))}>Remove</Button>
          </div>
        </div>)}
        <Field name="Enabled model"><select value={choice} onChange={event => setChoice(event.target.value)}>
          <option value="">Choose a route</option>
          {selectable.map(pair => <option key={JSON.stringify(pair)} value={JSON.stringify(pair)}>{pair.join(' / ')}</option>)}
        </select></Field>
        <Button disabled={!choice || ordered.length >= 6} onClick={() => {
          setOrdered([...ordered, JSON.parse(choice)]); setChoice('');
        }}>Add route</Button>
      </div>
    </details>
    <details><summary>Tools and limits</summary>
      <div className="stack mt-3">
        {([['clock.read','Current time'],['calendar.calculate','Calendar calculations'],['files.read','Read authorized agent attachments'],['web.search','Search the web through SearXNG'],['web.fetch','Read approved public webpages'],['mcp.read','Allow individually granted read-only MCP tools'],['mcp.call','Allow MCP actions with approval'],['skills.read','Allow individually granted skills'],['custom_http.call','Allow individually granted HTTP tools'],['sandbox.run','Allow approved executables']] as const).map(([grant, label]) => <label key={grant}>
          <input type="checkbox" name="grants" value={grant} defaultChecked={item?.grants.includes(grant)}/>
          {' ' + label}
        </label>)}
        {numericFields.map(([name, label, min, max, fallback]) => <Field key={name} name={label}>
          <input type="number" name={name} min={min} max={max} defaultValue={item?.[name] ?? fallback} required/>
        </Field>)}
      </div>
    </details>
    <label><input type="checkbox" name="memory_enabled" defaultChecked={item?.memory_enabled}/> Allow users to save private notes for this agent</label>
    <label><input type="checkbox" name="experimental" defaultChecked={item?.experimental}/> Private experiment</label>
  </ActionForm>;
}

export function ManageAgents({api}: {api: Api}) {
  const resource = useResource<Management>(api, base);
  const [dialog, setDialog] = useState<{type: 'create' | 'edit' | 'publish' | 'delete'; item?: Managed}>();
  const [selected, setSelected] = useState('');
  const item = resource.value?.agents.find(agent => agent.id === selected);
  function done() {resource.reload(); setDialog(undefined);}
  function mutation(path: string, action: string, body = {}, method = 'PUT') {
    return <ActionForm action={action} onSubmit={async () => {await api(path, method, {...body, confirm: true}); done();}} children={null}/>;
  }
  return <Screen title="Manage Agents" description="Configure and publish assistants and manage their scheduled runs."
    action={<Button className="primary" onClick={() => setDialog({type:'create'})}>New agent</Button>}>
    <ResourceStatus resource={resource}/>
    {resource.value && <>
      <div className="command-row">
        <Field name="Manage agent"><select aria-label="Manage agent" value={selected} onChange={event => setSelected(event.target.value)}>
          <option value="">Original Atlas assistant</option>
          {resource.value.agents.map(agent => <option value={agent.id} key={agent.id}>{agent.name}</option>)}
        </select></Field>
        {item && <Button onClick={resource.reload}>Refresh activity</Button>}
      </div>
      {!selected && <nav aria-label="Assistants" className="assistant-index">
        {resource.value.agents.map(agent=><Button className="data-row" key={agent.id} onClick={()=>setSelected(agent.id)}>
          <strong>{agent.name}</strong>
          <span>{agent.archived?'Archived':agent.paused?'Paused':resource.value?.default===agent.id?'Default':agent.published?agent.visibility:'Draft'}</span>
        </Button>)}
        <a className="setting-link" href="#agents?scope=installation">Installation defaults</a>
        <a className="setting-link" href="#agent-documents">Identity documents</a>
      </nav>}
      {item ? <div className="agent-layout">
        <section className="policy-panel">
          <h2>{item.avatar} {item.name}</h2>
          <p>{item.archived ? 'Archived' : item.paused ? 'Paused' : item.published ? 'Published' : 'Draft'}
            {' · ' + item.visibility}{item.experimental ? ' · Experiment' : ''}</p>
          <p className="muted">{item.description || item.purpose}</p>
          <div className="command-row mt-3">
            <Button onClick={() => setDialog({type:'edit', item})}>Edit agent</Button>
            <Button onClick={() => setDialog({type:'publish', item})}>Visibility and publishing</Button>
            {mutation(base + '/' + item.id + '/state', item.paused ? 'Resume agent' : 'Pause and stop runs',
              {action: item.paused ? 'resume' : 'pause'})}
          </div>
          <Disclosure title="Lifecycle and defaults"><div className="command-row">
            <Button onClick={() => setDialog({type:'delete', item})}>Delete agent</Button>
            {mutation(base + '/' + item.id + '/duplicate', 'Duplicate privately', {}, 'POST')}
            {mutation(base + '/' + item.id + '/state', item.archived ? 'Restore agent' : 'Archive agent',
              {action: item.archived ? 'restore' : 'archive'})}
            {!item.archived && !item.paused && item.published && item.visibility === 'public' && resource.value.default !== item.id &&
              mutation(base + '/' + item.id + '/default', 'Set as default')}
          </div></Disclosure>
        </section>
        <section className="policy-panel">
          <h2>Activity</h2>
          <dl className="agent-values">
            <dt>Running now</dt><dd>{item.active}</dd>
            <dt>Completed runs</dt><dd>{item.completed}</dd>
            <dt>Provider attempts today (UTC)</dt><dd>{item.attempts_today}</dd>
            <dt>Output tokens reserved today (UTC)</dt><dd>{item.reserved_today.toLocaleString()} / {item.daily_tokens.toLocaleString()}</dd>
          </dl>
        </section>
        <section className="policy-panel">
          <Disclosure title="Scheduled runs">
          <p className="muted">Runs send the schedule prompt and shared agent documents to the configured model. Results are visible to the owner in Jobs. Schedules have no tools or access to conversations.</p>
          {item.schedule?.enabled
            ? <p>{item.paused ? 'Schedule paused' : 'Next run ' + new Date(item.schedule.next_run * 1000).toLocaleString()}</p> : null}
          {!item.archived && <ActionForm key={item.id} action="Save schedule" onSubmit={async data => {
            await api(base + '/' + item.id + '/schedule', 'PUT', {
              prompt: String(data.get('prompt')), interval_seconds: Number(data.get('interval')),
              enabled: data.has('enabled'), confirm:true,
            });
            done();
          }}>
            <Field name="Scheduled prompt"><textarea name="prompt" defaultValue={item.schedule?.prompt} rows={3} maxLength={4000} required/></Field>
            <Field name="Interval in seconds"><input name="interval" type="number" min={60} max={31536000} defaultValue={item.schedule?.interval_seconds ?? 3600} required/></Field>
            <label><input type="checkbox" name="enabled" defaultChecked={item.schedule?.enabled}/> Enable recurring run</label>
          </ActionForm>}
          {item.jobs.map(job => <div className="note-row" key={job.id}>
            <span>{new Date(job.run_at * 1000).toLocaleString()}</span><span>{job.status}</span>
          </div>)}
        </Disclosure></section>
        <AgentCapabilities key={item.id} api={api} item={item}/>
        <section className="policy-panel">
          <Disclosure title="Restricted access">
          <ActionForm action="Grant access" onSubmit={async data => {
            await api(base + '/' + item.id + '/access/' + encodeURIComponent(String(data.get('uid')).trim()), 'PUT',
              {enabled: true, confirm: true});
            done();
          }}><Field name="User ID"><input name="uid" required maxLength={64}/></Field></ActionForm>
          {item.users.map(user => <div className="note-row" key={user.id}><span>{user.name}</span>
            {mutation(base + '/' + item.id + '/access/' + user.id, 'Revoke ' + user.name, {enabled:false})}
          </div>)}
        </Disclosure></section>
      </div> : <section className="policy-panel">
        <h2>Original Atlas assistant</h2>
        <p className="muted">{resource.value.default === 'atlas' ? 'Platform default' : 'Available to existing users'}</p>
        <div className="command-row"><a className="button" href={'#agents' + query({scope:'installation'})}>Assistant settings</a>
          {resource.value.default !== 'atlas' && mutation(base + '/atlas/default', 'Restore as default')}</div>
      </section>}
    </>}
    {dialog && <Modal title={({create:'New agent', edit:'Edit agent', publish:'Visibility and publishing', delete:'Delete agent'})[dialog.type]}
      close={() => setDialog(undefined)}>
      {(dialog.type === 'create' || dialog.type === 'edit') &&
        <SettingsForm api={api} item={dialog.item} routes={resource.value?.routes ?? []} done={done}/>}
      {dialog.type === 'publish' && dialog.item && <ActionForm action="Save publication" onSubmit={async data => {
        await api(base + '/' + dialog.item!.id + '/publication', 'PUT',
          {visibility:data.get('visibility'),published:data.has('published'),confirm:true});
        done();
      }}>
        <Field name="Visibility"><select name="visibility" defaultValue={dialog.item.visibility}>
          <option value="private">Private · owner only</option><option value="restricted">Restricted · granted users</option>
          <option value="public">Public · signed-in users</option>
        </select></Field>
        <label><input name="published" type="checkbox" defaultChecked={dialog.item.published}
          disabled={dialog.item.experimental || dialog.item.archived}/> Published</label>
      </ActionForm>}
      {dialog.type === 'delete' && dialog.item && <>
        <p>Remove {dialog.item.name} from the directory and stop its runs. Existing private transcripts are retained.</p>
        {mutation(base + '/' + dialog.item.id, 'Confirm delete', {}, 'DELETE')}
      </>}
    </Modal>}
  </Screen>;
}


type Capability = {kind: 'mcp' | 'skill' | 'http' | 'executable'; mode: 'read' | 'review'; server: string; name: string; grant: boolean; eligible: boolean; current: boolean};

function AgentCapabilities({api,item}: {api: Api; item: Managed}) {
  const endpoint = base + '/' + item.id + '/capabilities';
  const [open,setOpen] = useState(false);
  const [revision,setRevision] = useState(0);
  const capabilities = useResource<Capability[]>(api,open ? endpoint : '',revision);
  const identity = (capability: Capability) => JSON.stringify([capability.kind,capability.server,capability.name,capability.mode]);
  const label = (capability: Capability) => capability.kind === 'mcp'
    ? 'MCP · ' + capability.server + '/' + capability.name + (capability.mode === 'review' ? ' · Ask every time' : '') : ({skill:'Skill',http:'HTTP tool',executable:'Executable'}[capability.kind]) + ' · ' + capability.name
      + (capability.kind === 'executable' && ['python-sandbox','shell-sandbox'].includes(capability.name) ? ' · Ask every time' : '');
  async function update(capability: Capability, enabled: boolean) {
    const {kind,server,name,mode} = capability;
    await api(endpoint,'PUT',{kind,server,name,mode,enabled,confirm:true});
    setRevision(value => value+1);
  }
  const choices = capabilities.value?.filter(capability => capability.eligible && !capability.current) ?? [];
  return <section className="policy-panel">
    <h2>Granted tools and skills</h2>
    <details onToggle={event => setOpen(event.currentTarget.open)}>
      <summary>Manage capability grants</summary>
      <p className="muted">Enable the capability type in the agent's Tools and limits settings first. Chat users also need access to each capability.</p>
      {open && <ResourceStatus resource={capabilities}/>}
      {capabilities.value?.filter(capability => capability.grant).map(capability =>
        <div className="note-row" key={identity(capability)}>
          <span className="break-all">{label(capability)}{!capability.current && ' · Needs review'}</span>
          <ActionForm action={'Revoke ' + capability.name} onSubmit={() => update(capability,false)} children={null}/>
        </div>)}
      {open && choices.length>0 && <ActionForm action="Grant capability" onSubmit={async form => {
        const selected = choices.find(capability => identity(capability) === form.get('capability'));
        if (!selected) throw new Error('Choose a capability.');
        await update(selected,true);
      }}>
        <Field name="Agent capability"><select name="capability" required defaultValue="">
          <option value="">Select a capability</option>
          {choices.map(capability => <option value={identity(capability)} key={identity(capability)}>{label(capability)}</option>)}
        </select></Field>
      </ActionForm>}
    </details>
  </section>;
}
