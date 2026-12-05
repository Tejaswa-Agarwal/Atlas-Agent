import {useState} from 'react';
import {type Api, errorText} from './api';
import {Button, ErrorNotice, Field, Modal} from './components';
import {ActionForm, ResourceStatus, useResource} from './management';

type Skill = {id: string; description: string; enabled: boolean; builtin: boolean; permissions: string[]};
type Scope = 'personal' | 'project';
type Grant = {scope: Scope; subject: string};
type Detail = Skill & {instructions: string; references: string[]; grants: Grant[]};

export function SkillCatalog({api}: {api: Api}) {
  const list = useResource<Skill[]>(api, 'skills/manage');
  const [editing, setEditing] = useState('');
  const [importing, setImporting] = useState(false);
  return <section className="policy-panel" aria-label="Assistant skills">
    <h2>Assistant skills</h2>
    <p className="muted">Atlas reads matching guidance on demand. Skill packages contain text and cannot run scripts.</p>
    <Button onClick={() => setImporting(true)}>Import skill ZIP</Button>
    <ResourceStatus resource={list}/>
    <div className="data-panel">
      {list.value?.map(item => <div className="note-row" key={item.id}>
        <div><strong>{item.id}</strong><p className="muted">{item.description}</p></div>
        <span>{item.enabled ? 'Enabled' : 'Disabled'}</span>
        <Button onClick={() => setEditing(item.id)}>Manage {item.id}</Button>
      </div>)}
    </div>
    {editing && <SkillEditor api={api} id={editing} close={() => setEditing('')} reload={list.reload}/>}
    {importing && <Modal title="Import skill ZIP" close={() => setImporting(false)}>
      <ActionForm action="Import disabled skill" onSubmit={async form => {
        const file = form.get('archive');
        if (!(file instanceof File) || !file.size) throw new Error('Choose a skill ZIP file.');
        await api('skills/import?confirm=true&replace=' + form.has('replace'), 'POST', file);
        setImporting(false); list.reload();
      }}>
        <Field name="Skill archive"><input name="archive" type="file" accept=".zip,application/zip" required/></Field>
        <label><input name="replace" type="checkbox"/> Replace an existing imported skill and revoke its grants</label>
      </ActionForm>
    </Modal>}
  </section>;
}

function SkillEditor({api, id, close, reload}: {api: Api; id: string; close: () => void; reload: () => void}) {
  const path = 'skills/manage/' + id;
  const details = useResource<Detail>(api, path);
  const item = details.value;
  const [scope, setScope] = useState<Scope>('personal');
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState('');
  const subjects = useResource<{id: string; name: string}[]>(api, item && !item.builtin ? scope === 'personal' ? 'admin/users' : 'projects' : '');
  async function grant(value: Grant, enabled: boolean) {
    await api(path + '/grants', 'PUT', {...value, enabled, confirm:true});
    details.reload();
  }
  return <Modal title={'Manage skill · ' + id} close={close}>
    <ResourceStatus resource={details}/>
    {item && <>
      <p>{item.description}</p>
      {!!item.permissions.length && <p>Requires {item.permissions.join(', ')}</p>}
      <details><summary>Review skill instructions</summary>
        <pre className="file-content">{item.instructions}</pre>
        {!!item.references.length && <p>References {item.references.join(', ')}</p>}
      </details>
      <ActionForm action={item.enabled ? 'Disable skill' : 'Enable skill'} onSubmit={async () => {
        await api(path, 'PUT', {enabled:!item.enabled,confirm:true}); details.reload(); reload();
      }}><p>{item.builtin ? 'Bundled guidance is available in tool-enabled chats.' : 'Imported guidance requires a user or project grant.'}</p></ActionForm>
      <ErrorNotice message={error}/>
      {item.grants.map(value => <div className="command-row" key={value.scope + value.subject}>
        <span>{value.scope} · {value.subject}</span>
        <Button onClick={() => void grant(value,false).catch(failure => setError(errorText(failure)))}>Revoke skill access</Button>
      </div>)}
      {!item.builtin && item.enabled && <ActionForm action="Grant skill access" onSubmit={form => grant({scope, subject:String(form.get('subject'))},true)}>
        <Field name="Skill scope"><select value={scope} onChange={event => setScope(event.target.value === 'project' ? 'project' : 'personal')}>
          <option value="personal">Personal</option><option value="project">Project</option></select></Field>
        <Field name="Skill recipient"><select name="subject" key={scope} defaultValue="" required>
          <option value="">Select a recipient</option>
          {scope === 'personal' && !subjects.value?.some(subject => subject.id === 'owner') && <option value="owner">Owner</option>}
          {subjects.value?.map(subject => <option key={subject.id} value={subject.id}>{subject.name}</option>)}
        </select></Field>
      </ActionForm>}
      {!item.builtin && (removing ? <ActionForm action="Confirm removal" onSubmit={async () => {
        await api(path, 'DELETE', {confirm:true}); close(); reload();
      }}><p>Remove this skill package and its grants?</p></ActionForm> : <Button onClick={() => setRemoving(true)}>Remove imported skill</Button>)}
    </>}
  </Modal>;
}
