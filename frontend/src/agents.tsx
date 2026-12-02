import {useState} from 'react';
import {Field} from './components';
import {ActionForm, ResourceStatus, Screen, useResource} from './management';
import {query, type Api, type Project} from './api';

const tones = {technical: 'Precise & Technical', concise: 'Concise Collaborator', socratic: 'Socratic'};
const toneDescriptions = {technical: 'Detailed, code-focused replies', concise: 'Brief, direct answers', socratic: 'Focused follow-up questions'};
const sources = {builtin: 'Built-in', installation: 'Installation', project: 'Project', personal: 'Personal'};
type Tone = keyof typeof tones;
type Value<T> = {value: T | null; source: keyof typeof sources};
type Preferences = {
  overrides: {tone: Tone | null; instructions: string | null};
  effective: {tone: Value<Tone>; instructions: Value<string>};
  can_edit: boolean;
};

function PreferenceEditor({api, path, approvals}: {api: Api; path: string; approvals: () => void}) {
  const settings = useResource<Preferences>(api, path);
  const [notice, setNotice] = useState('');
  const value = settings.value;
  const effective = value?.effective;
  return <>
    <ResourceStatus resource={settings}/>
    {value && effective && <div className="agent-layout">
      <section className="policy-panel"><h2>Identity &amp; Persona</h2>
        {value.can_edit ? <ActionForm action="Save preferences" onSubmit={async data => {
          setNotice('');
          await api(path, 'PUT', {tone: data.get('tone') || null, instructions: String(data.get('instructions')).trim() || null, confirm: true});
          settings.reload(); setNotice('Preferences saved.');
        }}>
          <fieldset className="tone-options"><legend>Personality tone &amp; cadence</legend>
            <label className="inherit-tone"><input type="radio" name="tone" value="" defaultChecked={!value.overrides.tone}/> Inherit tone</label>
            <div>{(Object.keys(tones) as Tone[]).map(id => <label className="tone-option" key={id}>
              <input type="radio" name="tone" value={id} defaultChecked={value.overrides.tone === id}/>
              <span>{tones[id]}</span><small>{toneDescriptions[id]}</small>
            </label>)}</div>
          </fieldset>
          <Field name="System directives"><textarea name="instructions" rows={7} maxLength={2000}
            placeholder="Leave blank to inherit instructions" defaultValue={value.overrides.instructions ?? ''}/></Field>
        </ActionForm> : <p className="muted">You have read-only access to these preferences.</p>}
        {notice && <p role="status">{notice}</p>}
      </section>
      <aside className="policy-panel"><h2>Effective settings</h2>
        <dl className="agent-values">
          <dt>Personality tone <small>{sources[effective.tone.source]}</small></dt>
          <dd>{effective.tone.value ? tones[effective.tone.value] : 'Default tone'}</dd>
          <dt>System directives <small>{sources[effective.instructions.source]}</small></dt>
          <dd>{effective.instructions.value || 'No additional instructions'}</dd>
        </dl>
        <button className="button" onClick={approvals}>Review approvals</button>
      </aside>
    </div>}
  </>;
}

export function Agents({api, initialProject, approvals}: {api: Api; initialProject: string; approvals: () => void}) {
  const projects = useResource<Project[]>(api, 'projects');
  const [selection, setSelection] = useState(initialProject || 'personal');
  const scope = selection === 'installation' || selection === 'personal' ? selection : 'project';
  const path = 'agent-settings' + query({scope, project_id: scope === 'project' ? selection : ''});
  return <Screen title="Agent Configuration" description="Set the tone and instructions Atlas uses for new conversation turns.">
    <Field name="Settings scope"><select value={selection} onChange={event => setSelection(event.target.value)}>
      <option value="personal">My private chats</option><option value="installation">Installation defaults</option>
      {projects.value?.map(project => <option key={project.id} value={project.id}>Project · {project.name}</option>)}
    </select></Field>
    <ResourceStatus resource={projects}/>
    <PreferenceEditor key={path} api={api} path={path} approvals={approvals}/>
  </Screen>;
}
