import {useEffect, useState} from 'react';
import {ErrorNotice, Field} from './components';
import {ActionForm, ResourceStatus, Screen, useResource} from './management';
import {errorText, query, type Api, type Project} from './api';

const tones = {technical: 'Precise & Technical', concise: 'Concise Collaborator', socratic: 'Socratic'};
const toneDescriptions = {technical: 'Detailed, code-focused replies', concise: 'Brief, direct answers', socratic: 'Focused follow-up questions'};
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
  'files.propose': 'Propose file changes', 'github.read': 'Public repository metadata', 'web.search': 'Web search',
  'system.read': 'System information', 'terminal.diagnostic': 'System diagnostics',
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

function PreferenceEditor({api, settingsQuery, scope, approvals}: {api: Api; settingsQuery: string; scope: string; approvals: () => void}) {
  const path = 'agent-settings' + settingsQuery;
  const settings = useResource<Preferences>(api, path);
  const [notice, setNotice] = useState('');
  const value = settings.value;
  const effective = value?.effective;
  return <>
    <ResourceStatus resource={settings}/>
    {value && effective && <div className="agent-layout">
      <section className="policy-panel"><h2>Identity &amp; Persona</h2>
        <p className="muted">Atlas uses these settings to introduce the assistant and guide its replies.</p>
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
          <h3 className="mono">IDENTITY.md</h3>
          <Field name="Assistant name"><input name="name" maxLength={60} placeholder="Inherit name"
            defaultValue={value.overrides.name ?? ''}/></Field>
          <Field name="Purpose"><textarea aria-label="Assistant purpose" name="purpose" maxLength={400} rows={3} placeholder="Inherit purpose"
            defaultValue={value.overrides.purpose ?? ''}/></Field>
          <h3 className="mono">SOUL.md</h3>
          <fieldset className="tone-options"><legend>Personality tone &amp; cadence</legend>
            <label className="inherit-tone"><input type="radio" name="tone" value="" defaultChecked={!value.overrides.tone}/> Inherit tone</label>
            <div>{(Object.keys(tones) as Tone[]).map(id => <label className="tone-option" key={id}>
              <input type="radio" name="tone" value={id} defaultChecked={value.overrides.tone === id}/>
              <span>{tones[id]}</span><small>{toneDescriptions[id]}</small>
            </label>)}</div>
          </fieldset>
          <Field name="System directives"><textarea name="instructions" rows={7} maxLength={2000}
            placeholder="Write persona guidance in Markdown or leave blank to inherit" defaultValue={value.overrides.instructions ?? ''}/></Field>
        </ActionForm> : <p className="muted">You have read-only access to these preferences.</p>}
        {notice && <p role="status">{notice}</p>}
      </section>
      <aside className="policy-panel"><h2>Effective settings</h2>
        <dl className="agent-values">
          <dt>Assistant name <small>{sources[effective.name.source]}</small></dt>
          <dd>{effective.name.value || 'Atlas'}</dd>
          <dt>Purpose <small>{sources[effective.purpose.source]}</small></dt>
          <dd>{effective.purpose.value || 'No additional purpose'}</dd>
          <dt>Personality tone <small>{sources[effective.tone.source]}</small></dt>
          <dd>{effective.tone.value ? tones[effective.tone.value] : 'Default tone'}</dd>
          <dt>System directives <small>{sources[effective.instructions.source]}</small></dt>
          <dd>{effective.instructions.value || 'No additional instructions'}</dd>
        </dl>
        <div className="command-row">
          {['IDENTITY.md', 'SOUL.md'].map(name => <a key={name}
            href={'/v1/agent-settings/documents/' + name + settingsQuery}>Download {name}</a>)}
        </div>
        <button className="button mt-3" onClick={approvals}>Review approvals</button>
      </aside>
      <ExecutionLimits api={api} settingsQuery={settingsQuery} limits={value.limits} editable={value.can_edit} reload={settings.reload}/>
      <ToolRestrictions api={api} settingsQuery={settingsQuery} scope={scope} policy={value.tools} editable={value.can_edit} reload={settings.reload}/>
    </div>}
  </>;
}

export function Agents({api, initialProject, approvals}: {api: Api; initialProject: string; approvals: () => void}) {
  const projects = useResource<Project[]>(api, 'projects');
  const [selection, setSelection] = useState(initialProject || 'personal');
  const scope = selection === 'installation' || selection === 'personal' ? selection : 'project';
  const settingsQuery = query({scope, project_id: scope === 'project' ? selection : ''});
  return <Screen title="Agent Configuration" description="Set the assistant identity and instructions for chat and agent jobs.">
    <Field name="Settings scope"><select value={selection} onChange={event => setSelection(event.target.value)}>
      <option value="personal">My private chats</option><option value="installation">Installation defaults</option>
      {projects.value?.map(project => <option key={project.id} value={project.id}>Project · {project.name}</option>)}
    </select></Field>
    <ResourceStatus resource={projects}/>
    <PreferenceEditor key={settingsQuery} api={api} scope={scope} settingsQuery={settingsQuery} approvals={approvals}/>
  </Screen>;
}
