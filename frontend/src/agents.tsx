import {Disclosure} from './components';
import {useEffect, useState} from 'react';
import {Button, ErrorNotice, Field} from './components';
import {ActionForm, ResourceStatus, Screen, useResource} from './management';
import {errorText, query, type Api, type Project} from './api';

const tones = {technical: 'Technical', concise: 'Concise', socratic: 'Socratic'};
const sources = {builtin: 'Built-in', installation: 'Installation', project: 'Project', personal: 'Personal', controller: 'Controller'};
type Tone = keyof typeof tones;
type Value<T> = {value: T | null; source: keyof typeof sources};
const limitLabels = {turns: 'Model turns', calls: 'Tool calls'} as const;
type Limit = keyof typeof limitLabels;
type Limits = {
  overrides: Record<Limit, number | null>;
  interactive: Record<Limit, Value<number>>;
  jobs: Record<Limit, Value<number>>;
};
type Preferences = {
  limits: Limits;
  overrides: {tone: Tone | null; instructions: string | null; name: string | null; purpose: string | null};
  effective: {tone: Value<Tone>; instructions: Value<string>; name: Value<string>; purpose: Value<string>};
  tools: Record<string, string[]>;
  can_edit: boolean;
};

const toolNames: Record<string, string> = {
  'clock.read': 'Current time', 'calendar.calculate': 'Calendar calculations', 'files.read': 'Read workspace files',
  'files.create': 'Create new personal files', 'files.propose': 'Propose file changes', 'github.read': 'Public repository metadata', 'web.search': 'Web search', 'web.fetch': 'Read approved public webpages',
  'system.read': 'System information', 'terminal.diagnostic': 'System diagnostics',
  'mcp.read': 'Read through MCP tools',
  'mcp.call': 'Request approval to call MCP tools',
  'skills.read': 'Read assistant skills',
  'custom_http.call': 'Request approved custom HTTP operations',
  'sandbox.run': 'Use deployment-approved executables',
};

function ToolRestrictions({api, settingsQuery, scope, policy, editable, reload}: {
  api: Api; settingsQuery: string; scope: string; policy: Preferences['tools']; editable: boolean; reload: () => void;
}) {
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  useEffect(() => setPending(''), [policy]);
  async function change(grant: string, restricted: boolean) {
    setPending(grant); setError('');
    try {
      await api('agent-settings/tools/' + encodeURIComponent(grant) + settingsQuery, 'PUT', {restricted, confirm: true});
      reload();
    } catch (failure) { setPending(''); setError(errorText(failure)); }
  }
  return <section className="policy-panel tool-restrictions"><h2>Tool restrictions</h2>
    <p className="muted">Select a tool to block it in this scope. Removing a restriction restores access only if every other policy allows it.</p>
    <ErrorNotice message={error}/>
    {Object.entries(policy).map(([grant, blockers]) => <label key={grant}>
      <input type="checkbox" aria-label={'Restrict ' + toolNames[grant]} checked={pending === grant ? !blockers.includes(scope) : blockers.includes(scope)}
        disabled={!editable || Boolean(pending)} onChange={event => void change(grant, event.target.checked)}/>
      <span>{toolNames[grant]}<small>{pending === grant ? 'Saving…' : blockers.length ? 'Blocked by ' + blockers.join(', ') : 'Available when tools are enabled'}</small></span>
    </label>)}
  </section>;
}

function ExecutionLimits({api, settingsQuery, limits, editable, reload}: {
  api: Api; settingsQuery: string; limits: Limits; editable: boolean; reload: () => void;
}) {
  const [saved, setSaved] = useState(false);
  const fields = Object.entries(limitLabels) as [Limit, string][];
  return <section className="policy-panel"><h2>Execution limits</h2>
    <p className="muted mb-3">Limits apply per chat request or agent job. Leave a field blank to inherit. Zero tool calls disables tool execution.</p>
    {editable && <ActionForm action="Save limits" onSubmit={async data => {
      const read = (key: Limit) => data.get(key) === '' ? null : Number(data.get(key));
      setSaved(false);
      await api('agent-settings/limits' + settingsQuery, 'PUT', {turns: read('turns'), calls: read('calls'), confirm: true});
      reload(); setSaved(true);
    }}>
      {fields.map(([key, label]) => <Field key={key} name={label}>
        <input type="number" step="1" min={key === 'turns' ? 1 : 0} name={key} placeholder="Inherit"
          defaultValue={limits.overrides[key] ?? ''} onChange={() => setSaved(false)}/>
      </Field>)}
    </ActionForm>}
    {saved && <p role="status">Limits saved.</p>}
    <dl className="agent-values mt-3">
      {fields.map(([key, label]) => <div key={key}><dt>{label}</dt>
        <dd>Chat {limits.interactive[key].value} ({sources[limits.interactive[key].source]})<br/>
          Jobs {limits.jobs[key].value} ({sources[limits.jobs[key].source]})</dd></div>)}
    </dl>
  </section>;
}

type Section = 'behavior' | 'tools';

const controllerFields = {
  turns: ['Interactive model turns', 1, 32], calls: ['Interactive tool calls', 0, 64],
  background_turns: ['Background model turns', 1, 32], background_calls: ['Background tool calls', 0, 64],
  interactive_timeout: ['Interactive timeout in seconds', 5, 600], background_timeout: ['Background timeout in seconds', 5, 3600],
  tool_timeout: ['Tool timeout in seconds', 1, 120], provider_timeout: ['Provider attempt timeout in seconds', 1, 120],
  input_tokens: ['Input token budget', 1024, 262144], output_tokens: ['Output token budget per attempt', 128, 32768],
  retries: ['Retry limit', 0, 4], concurrency: ['Concurrent chat executions', 1, 16],
} as const;

function ControllerLimits({api, onSaved}: {api: Api; onSaved: () => void}) {
  const endpoint = 'agent-settings/controller-limits';
  const settings = useResource<Record<string, number>>(api, endpoint);
  const [saved, setSaved] = useState(false);
  return <details className="policy-panel mt-3"><summary>Controller execution limits</summary>
    <ResourceStatus resource={settings}/>
    {settings.value && <ActionForm action="Save controller limits" onSubmit={async data => {
      setSaved(false);
      const policy = Object.fromEntries(Object.keys(controllerFields).map(key => [key, Number(data.get(key))]));
      await api(endpoint, 'PUT', {policy, confirm: true});
      settings.reload(); onSaved(); setSaved(true);
    }}>
      <p className="muted">Installation ceilings apply before narrower settings. The controller runs one background task at a time.</p>
      <div className="agent-layout">{Object.entries(controllerFields).map(([key, [label, min, max]]) =>
        <Field key={key} name={label}><input type="number" min={min} max={max} required name={key} defaultValue={settings.value?.[key]}/></Field>)}</div>
    </ActionForm>}
    {saved && <p role="status">Controller limits saved.</p>}
  </details>;
}

function PreferenceEditor({api, settingsQuery, scope, section, approvals}: {
  api: Api; settingsQuery: string; scope: string; section: Section; approvals: () => void;
}) {
  const path = 'agent-settings' + settingsQuery;
  const settings = useResource<Preferences>(api, path);
  const [notice, setNotice] = useState('');
  const value = settings.value;
  const effective = value?.effective;
  return <>
    <ResourceStatus resource={settings}/>
    {value && effective && (section === 'behavior' ? <div className="agent-layout">
      <section className="policy-panel"><h2>Identity and behavior</h2>
        {value.can_edit ? <ActionForm action="Save preferences" onSubmit={async data => {
          setNotice('');
          await api(path, 'PUT', {
            name: String(data.get('name')).trim() || null,
            purpose: String(data.get('purpose')).trim() || null,
            tone: data.get('tone') || null,
            instructions: String(data.get('instructions')).trim() || null,
            confirm: true,
          });
          settings.reload(); setNotice('Preferences saved.');
        }}>
          <Field name="Assistant name"><input name="name" maxLength={60} placeholder="Inherit name"
            defaultValue={value.overrides.name ?? ''}/></Field>
          <Field name="Purpose"><textarea aria-label="Assistant purpose" name="purpose" maxLength={400} rows={3} placeholder="Inherit purpose"
            defaultValue={value.overrides.purpose ?? ''}/></Field>
          <Field name="Reply style"><select name="tone" defaultValue={value.overrides.tone ?? ''}>
            <option value="">Inherit style</option>
            {Object.entries(tones).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select></Field>
          <Disclosure title="Advanced instructions"><Field name="System directives"><textarea name="instructions" rows={5} maxLength={2000}
            placeholder="Write persona guidance in Markdown or leave blank to inherit" defaultValue={value.overrides.instructions ?? ''}/></Field></Disclosure>
        </ActionForm> : <p className="muted">You have read-only access to these preferences.</p>}
        {notice && <p role="status">{notice}</p>}
      </section>
      <aside className="policy-panel"><Disclosure title="Effective settings">
        <dl className="agent-values">
          <dt>Assistant name <small>{sources[effective.name.source]}</small></dt>
          <dd>{effective.name.value || 'Atlas'}</dd>
          <dt>Purpose <small>{sources[effective.purpose.source]}</small></dt>
          <dd>{effective.purpose.value || 'No additional purpose'}</dd>
          <dt>Reply style <small>{sources[effective.tone.source]}</small></dt>
          <dd>{effective.tone.value ? tones[effective.tone.value] : 'Default tone'}</dd>
          <dt>System directives <small>{sources[effective.instructions.source]}</small></dt>
          <dd>{effective.instructions.value || 'No additional instructions'}</dd>
        </dl>
        <div className="command-row">
          {['IDENTITY.md', 'SOUL.md'].map(name => <a key={name}
            href={'/v1/agent-settings/documents/' + name + settingsQuery}>Download {name}</a>)}
        </div>
      </Disclosure></aside>
    </div> : <>
      <div className="agent-layout">
        <ExecutionLimits api={api} settingsQuery={settingsQuery} limits={value.limits} editable={value.can_edit} reload={settings.reload}/>
        <ToolRestrictions api={api} settingsQuery={settingsQuery} scope={scope} policy={value.tools} editable={value.can_edit} reload={settings.reload}/>
      </div>
      {scope === 'installation' && value.can_edit && <ControllerLimits api={api} onSaved={settings.reload}/>}
      <Button className="mt-3" onClick={approvals}>Review pending approvals</Button>
    </>)}
  </>;
}

export function Agents({api, initialProject, approvals}: {api: Api; initialProject: string; approvals: () => void}) {
  const projects = useResource<Project[]>(api, 'projects');
  const [section, setSection] = useState<Section>('behavior');
  const [selection, setSelection] = useState(initialProject || 'personal');
  const scope = selection === 'installation' || selection === 'personal' ? selection : 'project';
  const settingsQuery = query({scope, project_id: scope === 'project' ? selection : ''});
  return <Screen title="Assistant Settings" description="Customize how Atlas replies and what it can do.">
    <Field name="Settings scope"><select value={selection} onChange={event => setSelection(event.target.value)}>
      <option value="personal">My private chats</option><option value="installation">Installation defaults</option>
      {projects.value?.map(project => <option key={project.id} value={project.id}>Project · {project.name}</option>)}
    </select></Field>
    <ResourceStatus resource={projects}/>
    <div className="command-row assistant-sections mt-3" role="group" aria-label="Assistant settings sections">
      <Button aria-pressed={section === 'behavior'} onClick={() => setSection('behavior')}>Behavior</Button>
      <Button aria-pressed={section === 'tools'} onClick={() => setSection('tools')}>Tools &amp; limits</Button>
    </div>
    <PreferenceEditor key={settingsQuery} api={api} scope={scope} section={section} settingsQuery={settingsQuery} approvals={approvals}/>
  </Screen>;
}
