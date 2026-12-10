import {useState} from 'react';
import {type Api, errorText} from './api';
import {Button, ErrorNotice, Field, Modal} from './components';
import {ActionForm, ResourceStatus, useResource} from './management';

const endpoint = 'integrations/mcp';
type Capability = {name: string; description: string; read_only: boolean; input_schema: object | null};
type PromptField = {name: string; required: boolean; description: string};
type Server = {id: string; transport: 'http' | 'stdio'; target: string; auth_kind: "static" | "oauth"; http_mode: "streamable" | "sse"; enabled: boolean; has_credentials: boolean;
  connect_seconds: number; execution_seconds: number; checked_at: number | null; last_error: string | null;
  catalog: {tools: Capability[]; resources: {name: string; uri: string}[]; prompts: string[]; prompt_arguments?: Record<string,PromptField[]>; protocol?: string; version?: string; more?: boolean}};
type Status = {available: boolean; servers: Server[]; http_targets: string[]; local_targets: string[]; oauth_targets: string[]; sse_targets: string[]};
type Grant = {scope: 'personal' | 'project'; subject: string; tool: string; mode: 'read' | 'review'; allow_reuse: boolean};
type Subject = {id: string; name: string};
type Activity = {action: string; outcome: string; duration_ms: number; created_at: number};

export function McpConnections({api}: {api: Api}) {
  const status = useResource<Status>(api, endpoint);
  const [editing, setEditing] = useState<Server | 'new'>();
  const [importing, setImporting] = useState(false);
  return <section className="policy-panel" aria-label="MCP connections">
    <h2>MCP connections</h2>
    <ResourceStatus resource={status}/>
    {status.value && <>
      {!status.value.available && <p className="muted">Install the optional MCP requirements to test connections.</p>}
      {!status.value.http_targets.length && !status.value.local_targets.length &&
        <p className="muted">Add an endpoint or local profile to the deployment allowlist first.</p>}
      <div className="command-row">
        <Button disabled={!status.value.http_targets.length && !status.value.local_targets.length} onClick={() => setEditing('new')}>Add MCP server</Button>
        <Button onClick={() => setImporting(true)}>Import MCP configuration</Button>
      </div>
      {status.value.servers.map(server => <McpServer key={server.id} api={api} server={server}
        available={status.value!.available} edit={() => setEditing(server)} reload={status.reload}/>)}
      {editing && <Editor api={api} status={status.value} server={editing === 'new' ? undefined : editing}
        close={() => setEditing(undefined)} saved={() => {setEditing(undefined); status.reload();}}/>}
    </>}
    {importing && <Modal title="Import MCP configuration" close={() => setImporting(false)}>
      <ActionForm action="Import as disabled" onSubmit={async form => {
        await api(endpoint + '/import', 'POST', {confirm: true, configuration: form.get('configuration')});
        setImporting(false); status.reload();
      }}>
        <Field name="MCP configuration JSON"><textarea name="configuration" rows={7} required maxLength={16000}/></Field>
        <p className="muted">Imports must match approved deployment profiles. Atlas saves imported servers disabled.</p>
      </ActionForm>
    </Modal>}
  </section>;
}

function Editor({api, status, server, close, saved}: {api: Api; status: Status; server?: Server; close: () => void; saved: () => void}) {
  const [transport, setTransport] = useState<'http' | 'stdio'>(server?.transport ?? (status.http_targets.length ? 'http' : 'stdio'));
  const [auth,setAuth] = useState(server?.auth_kind ?? 'static');
  const [remoteMode,setRemoteMode] = useState(server?.http_mode ?? 'streamable');
  const httpMode = transport === 'http' ? remoteMode : 'streamable';
  const selectedAuth = transport === 'http' ? auth : 'static';
  const choices = (selectedAuth === 'oauth' ? status.oauth_targets : transport === 'http' ? status.http_targets : status.local_targets)
    .filter(target => httpMode !== 'sse' || status.sse_targets.includes(target));
  return <Modal title={server ? 'Configure MCP server' : 'Add MCP server'} close={close}>
    <ActionForm action="Save MCP server" onSubmit={async form => {
      const identifier = server?.id ?? String(form.get('id')).trim();
      const secret = String(form.get('credentials') || '');
      let credentials: unknown;
      try {if (secret) credentials = JSON.parse(secret);}
      catch {throw new Error('Enter credentials as a one-line JSON object.');}
      await api(endpoint + '/' + encodeURIComponent(identifier), 'PUT', {
        confirm: true, transport, auth_kind:selectedAuth, http_mode:httpMode, target: form.get('target'), enabled: form.has('enabled'),
        connect_seconds: Number(form.get('connect_seconds')), execution_seconds: Number(form.get('execution_seconds')),
        ...(secret ? {credentials} : {}),
      });
      saved();
    }}>
      {!server && <Field name="Server identifier"><input name="id" required maxLength={32} pattern="[a-z0-9][a-z0-9_-]{0,31}" autoFocus/></Field>}
      <Field name="Transport"><select value={transport} onChange={event => setTransport(event.target.value === 'stdio' ? 'stdio' : 'http')}>
        <option value="http" disabled={!status.http_targets.length}>Remote HTTP</option>
        <option value="stdio" disabled={!status.local_targets.length}>Sandboxed local profile</option>
      </select></Field>
      {transport === 'http' && status.sse_targets.length>0 && <Field name="Remote protocol">
        <select value={httpMode} onChange={event => setRemoteMode(event.target.value === 'sse' ? 'sse' : 'streamable')}>
          <option value="streamable">Streamable HTTP</option><option value="sse">Legacy SSE</option>
        </select>
      </Field>}
      {transport === 'http' && status.oauth_targets.length>0 && <Field name="Authentication">
        <select value={selectedAuth} onChange={event => setAuth(event.target.value === 'oauth' ? 'oauth' : 'static')}>
          <option value="static">Static headers</option><option value="oauth">OAuth client credentials</option>
        </select>
      </Field>}
      <Field name="Approved target"><select name="target" key={transport + selectedAuth + httpMode} required defaultValue={server?.target ?? ''}>
        <option value="">Select a target</option>
        {choices.map(target => <option key={target} value={target}>{target}</option>)}
      </select></Field>
      <Field name="Connect timeout in seconds"><input name="connect_seconds" type="number" required min={1} max={20} defaultValue={server?.connect_seconds ?? 8}/></Field>
      <Field name="Operation timeout in seconds"><input name="execution_seconds" type="number" required min={1} max={60} defaultValue={server?.execution_seconds ?? 15}/></Field>
      <Field name="Credentials JSON"><input name="credentials" type="password" autoComplete="off"
        placeholder={server?.has_credentials ? 'Leave blank to keep existing credentials' : 'Optional one-line JSON'}/></Field>
      <p className="muted">{selectedAuth === 'oauth' ? 'Supply client_id, client_secret and optional scope as JSON.' : transport === 'http' ? 'Enter dedicated authorization headers.' : 'Enter environment variables approved for this profile.'} {selectedAuth === 'static' && 'Enter an empty JSON object to clear saved credentials.'}</p>
      <label><input type="checkbox" name="enabled" defaultChecked={server?.enabled}/> Enable server</label>
    </ActionForm>
  </Modal>;
}

function McpServer({api, server, available, edit, reload}: {api: Api; server: Server; available: boolean; edit: () => void; reload: () => void}) {
  const base = endpoint + '/' + server.id;
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [showGrants, setShowGrants] = useState(false);
  const [showActivity, setShowActivity] = useState(false);
  const [promptForm, setPromptForm] = useState<{name: string; index: number; fields: PromptField[]}>();
  const [inspection, setInspection] = useState<{name: string; value: string}>();
  const grants = useResource<Grant[]>(api, showGrants ? base + '/grants' : '');
  const activity = useResource<Activity[]>(api, showActivity ? base + '/activity' : '');
  async function connect() {
    setError(''); setBusy(true);
    try {await api(base + '/refresh', 'POST', {confirm:true}); reload(); grants.reload();}
    catch (failure) {setError(errorText(failure)); reload();}
    finally {setBusy(false); activity.reload();}
  }
  async function inspect(kind: 'resources' | 'prompts', index: number, name: string, arguments_: Record<string,string> = {}) {
    setError(''); setBusy(true);
    try {
      const result = await api<{text: string}>(base + '/inspect/' + kind + '/' + index, 'POST', {confirm: true, ...(kind === 'prompts' ? {prompt_name:name, arguments:arguments_} : {})});
      setPromptForm(undefined); setInspection({name, value: result.text});
    } catch (failure) {setError(errorText(failure));}
    finally {setBusy(false); activity.reload();}
  }
  return <article className="policy-panel mt-3">
    <div className="command-row"><strong>{server.id}</strong><span className="muted">{server.enabled ? 'Enabled' : 'Disabled'}{server.auth_kind === 'oauth' && ' · OAuth'}{server.http_mode === 'sse' && ' · Legacy SSE'}</span></div>
    <p className="break-all muted">{server.target}{server.catalog.protocol ? ' · ' + server.catalog.protocol : ''}</p>
    <ErrorNotice message={error || server.last_error || ''}/>
    <div className="command-row">
      <Button onClick={edit}>Configure</Button>
      <Button disabled={busy || !available} onClick={() => void connect()}>{busy ? 'Connecting…' : 'Test and refresh'}</Button>
      <Button onClick={() => setRemoving(true)}>Remove</Button>
    </div>
    {!!server.checked_at && <details className="mt-3">
      <summary>Discovered capabilities</summary>
      {server.catalog.tools.map(item => <p key={item.name}><strong>{item.name}</strong> · {item.input_schema === null ? 'Unsupported schema' : item.read_only ? 'Read access or approval' : 'Approval required'}<br/>{item.description}</p>)}
      {server.catalog.resources.map((item,index) => <Button key={item.uri} disabled={busy} onClick={() => void inspect('resources',index,item.name)}>Read {item.name}</Button>)}
      {server.catalog.prompts.map((item,index) => <Button key={item} disabled={busy} onClick={() => {
        const fields = server.catalog.prompt_arguments?.[item] ?? [];
        if (fields.length) setPromptForm({name:item,index,fields});
        else void inspect('prompts',index,item);
      }}>Inspect {item}</Button>)}
      {server.catalog.more && <p className="muted">Discovery reached the page or entry limit.</p>}
    </details>}
    <details className="mt-3" onToggle={event => setShowGrants(event.currentTarget.open)}>
      <summary>Tool access</summary>
      {showGrants && <Grants api={api} server={server} grants={grants.value ?? []} reload={grants.reload}/>}
    </details>
    <details className="mt-3" onToggle={event => setShowActivity(event.currentTarget.open)}>
      <summary>Recent activity</summary>
      {showActivity && <>
        <ResourceStatus resource={activity}/>
        {activity.value?.length === 0 && <p className="muted">No recent operations.</p>}
        {activity.value?.map((item,index) => <p key={index}>{item.action} · {item.outcome} · {item.duration_ms} ms</p>)}
      </>}
    </details>
    {removing && <Modal title="Remove MCP server" close={() => setRemoving(false)}>
      <ActionForm action="Remove server" onSubmit={async () => {await api(base,'DELETE',{confirm:true}); reload();}}>
        <p>Remove {server.id} and revoke its tool grants?</p>
      </ActionForm>
    </Modal>}
    {promptForm && <Modal title={'Inspect ' + promptForm.name} close={() => setPromptForm(undefined)}>
      <ErrorNotice message={error}/>
      <ActionForm action="Preview prompt" onSubmit={form => inspect('prompts',promptForm.index,promptForm.name,
        Object.fromEntries(promptForm.fields.flatMap(field => {
          const value = String(form.get(field.name) ?? '');
          return value || field.required ? [[field.name,value]] : [];
        })))}>
        {promptForm.fields.map(field => <Field key={field.name} name={field.name}>
          <input name={field.name} required={field.required} maxLength={400} placeholder={field.description}/>
        </Field>)}
      </ActionForm>
    </Modal>}
    {inspection && <Modal title={inspection.name} close={() => setInspection(undefined)}><pre className="file-content">{inspection.value}</pre></Modal>}
  </article>;
}

function Grants({api, server, grants, reload}: {api: Api; server: Server; grants: Grant[]; reload: () => void}) {
  const path = endpoint + '/' + server.id + '/grants';
  const [scope, setScope] = useState<'personal' | 'project'>('personal');
  const [error, setError] = useState('');
  const subjects = useResource<Subject[]>(api, scope === 'project' ? 'projects' : 'admin/users');
  const [mode, setMode] = useState<'read' | 'review'>('read');
  const usable = server.catalog.tools.filter(tool => tool.input_schema !== null);
  const options = mode === 'review' ? usable : usable.filter(tool => tool.read_only);
  async function revoke(grant: Grant) {
    setError('');
    try {await api(path,'PUT',{...grant, enabled:false, confirm:true}); reload();}
    catch (failure) {setError(errorText(failure));}
  }
  return <>
    <ErrorNotice message={error}/>
    {grants.map(grant => <div className="command-row" key={grant.scope + grant.subject + grant.tool}>
      <span className="break-all">{grant.tool} · {grant.scope} · {grant.subject} · {grant.allow_reuse ? 'Eligible for reuse' : grant.mode === 'review' ? 'Ask every time' : 'Read access'}</span>
      <Button onClick={() => void revoke(grant)}>Revoke</Button>
    </div>)}
    {server.enabled && usable.length > 0 && <ActionForm action={mode === 'review' ? 'Grant with approval' : 'Grant read access'} onSubmit={async data => {
      await api(path,'PUT',{scope,subject:data.get('subject'),tool:data.get('tool'),mode,allow_reuse:data.has('reuse'),enabled:true,confirm:true}); reload();
    }}>
      <Field name="Approval policy"><select value={mode} onChange={event => setMode(event.target.value === 'review' ? 'review' : 'read')}>
        <option value="read">Owner-verified read-only</option><option value="review">Ask every time</option></select></Field>
      <Field name="MCP tool"><select name="tool" key={mode} required>
        <option value="">Select a tool</option>{options.map(tool => <option key={tool.name}>{tool.name}</option>)}</select></Field>
      <Field name="Grant scope"><select value={scope} onChange={event => setScope(event.target.value === 'project' ? 'project' : 'personal')}>
        <option value="personal">Personal chats</option><option value="project">Project chats</option></select></Field>
      <Field name="Grant recipient"><select name="subject" key={scope} required defaultValue="">
        <option value="">Select a recipient</option>
        {scope === 'personal' && <option value="owner">Owner</option>}
        {subjects.value?.filter(item => scope !== 'personal' || item.id !== 'owner').map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
      </select></Field>
      {mode === 'review' && scope === 'personal' && <label>
        <input type="checkbox" name="reuse"/> Allow 24-hour reuse of approved exact arguments for this verified read-only tool
      </label>}
      <p className="muted">{mode === 'review' ? 'Background tasks ask for approval before calling this tool.' : 'Verify this tool has no side effects before granting read access.'}</p>
    </ActionForm>}
  </>;
}
