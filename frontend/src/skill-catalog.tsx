import {useState} from 'react';
import {type Api, errorText, query} from './api';
import {Button, ErrorNotice, Field, Modal} from './components';
import {ActionForm, ResourceStatus, useResource} from './management';

type Skill = {id: string; description: string; enabled: boolean; builtin: boolean; permissions: string[]};
type Scope = 'personal' | 'project';
type Grant = {scope: Scope; subject: string};
type Source = {id: string; commit: string; directory: string};
type Detail = Skill & {instructions: string; references: string[]; scripts: string[]; assets: string[]; grants: Grant[]; source?: Source | null;
  package_info?: {license?: string; compatibility?: string; metadata?: Record<string,string>; "allowed-tools"?: string}};

export function SkillCatalog({api}: {api: Api}) {
  const [filter,setFilter] = useState('');
  const list = useResource<Skill[]>(api, 'skills/manage');
  const [editing, setEditing] = useState('');
  const [importing, setImporting] = useState(false);
  const [importingGit, setImportingGit] = useState(false);
  const git = useResource<{available: boolean; sources: (Source | {id: string; error: string})[]}>(api, 'skills/git-sources');
  const sources = git.value?.sources.filter((source): source is Source => 'commit' in source) ?? [];
  const [selectedSource, setSelectedSource] = useState('');
  const selected = sources.find(source => source.id === selectedSource);
  return <section className="policy-panel" aria-label="Assistant skills">
    <h2>Assistant skills</h2>
    <p className="muted">Atlas reads matching guidance on demand. Imported scripts stay inert until explicitly selected and approved in a sandbox.</p>
    <div className="command-row">
      <Button onClick={() => setImporting(true)}>Import skill ZIP</Button>
      {Boolean(sources.length) && <Button disabled={!git.value?.available} onClick={() => {setSelectedSource(''); setImportingGit(true);}}>Import pinned Git skill</Button>}
    </div>
    {git.value && !git.value.available && Boolean(sources.length) && <p className="muted">Install system Git to import from approved mirrors.</p>}
    {git.value?.sources.map(source => 'error' in source ? <ErrorNotice key={source.id} message={source.id + ' · ' + source.error}/> : null)}
    <input type="search" aria-label="Search skills" placeholder="Search skills…" value={filter} onChange={e=>setFilter(e.target.value)}/>
    <ResourceStatus resource={list}/>
    <div className="data-panel">
      {list.value?.filter(item=>(item.id+" "+item.description).toLowerCase().includes(filter.trim().toLowerCase())).map(item => <div className="note-row" key={item.id}>
        <div><strong>{item.id}</strong><p className="muted">{item.description}</p></div>
        <span className="state-label">{item.enabled ? 'Enabled' : 'Disabled'}</span>
        <Button aria-label={'Manage '+item.id} onClick={() => setEditing(item.id)}>Manage</Button>
      </div>)}
    </div>
    {editing && <SkillEditor api={api} id={editing} close={() => setEditing('')} reload={list.reload}/>}
    {importingGit && <Modal title="Import pinned Git skill" close={() => setImportingGit(false)}>
      <ActionForm action="Import disabled Git skill" onSubmit={async form => {
        await api('skills/import-git', 'POST', {source: selectedSource, replace: form.has('replace'), confirm: true});
        setImportingGit(false); list.reload();
      }}>
        <Field name="Approved Git source"><select value={selectedSource} onChange={event => setSelectedSource(event.target.value)} required>
          <option value="">Select a source</option>{sources.map(source => <option key={source.id}>{source.id}</option>)}
        </select></Field>
        {selected && <p className="break-all">Commit <code>{selected.commit}</code> · {selected.directory || 'Repository root'}</p>}
        <label><input name="replace" type="checkbox"/> Replace an existing imported skill and revoke its grants</label>
      </ActionForm>
    </Modal>}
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
  const [reference, setReference] = useState('');
  const contents = useResource<{text: string}>(api, reference ? path + '/reference' + query({path:reference}) : '');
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
      {item.source && <p className="break-all">Git source {item.source.id} · <code>{item.source.commit}</code> · {item.source.directory || 'Repository root'}</p>}
      {item.package_info && Object.keys(item.package_info).length>0 && <details>
        <summary>Review package metadata</summary>
        <dl className="break-all">
          {item.package_info.license && <><dt>License</dt><dd>{item.package_info.license}</dd></>}
          {item.package_info.compatibility && <><dt>Compatibility</dt><dd>{item.package_info.compatibility}</dd></>}
          {item.package_info['allowed-tools'] && <><dt>Declared tools</dt><dd>{item.package_info['allowed-tools']}</dd></>}
          {Object.entries(item.package_info.metadata ?? {}).map(([key,value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}
        </dl>
        <p className="muted">These declarations do not grant tool permissions or install dependencies.</p>
      </details>}
      {!!item.permissions.length && <p>Requires {item.permissions.join(', ')}</p>}
      <details><summary>Review skill instructions</summary>
        <pre className="file-content">{item.instructions}</pre>
        {(item.references.length > 0 || item.scripts.length > 0) && <>
          <Field name="Skill file"><select value={reference} onChange={event => setReference(event.target.value)}>
            <option value="">Select a file to review</option>
            {[...item.references,...item.scripts].map(file => <option key={file}>{file}</option>)}
          </select></Field>
          <ResourceStatus resource={contents}/>
          {reference && contents.value && <pre className="file-content">{contents.value.text}</pre>}
        </>}
      </details>
      {item.assets.length > 0 && <details><summary>Review skill assets</summary>
        <ul>{item.assets.map(file => <li key={file}>
          <a href={'/v1/' + path + '/asset' + query({path:file})}>Download {file}</a>
        </li>)}</ul>
      </details>}
      {!item.builtin && <SkillVersions api={api} path={path} refreshed={() => {
        setReference(''); details.reload(); reload();
      }}/>}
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
          {subjects.value?.map(subject => <option key={subject.id} value={subject.id}>{subject.name}</option>)}
        </select></Field>
      </ActionForm>}
      {!item.builtin && (removing ? <ActionForm action="Confirm removal" onSubmit={async () => {
        await api(path, 'DELETE', {confirm:true}); close(); reload();
      }}><p>Remove this skill package and its grants?</p></ActionForm> : <Button onClick={() => setRemoving(true)}>Remove imported skill</Button>)}
    </>}
  </Modal>;
}


type ArchivedSkill = {id: number; archived_at: number; description: string; commit?: string; package_version?: string};

function SkillVersions({api,path,refreshed}: {api: Api; path: string; refreshed: () => void}) {
  const [open,setOpen] = useState(false);
  const [selected,setSelected] = useState('');
  const endpoint = path + '/versions';
  const history = useResource<ArchivedSkill[]>(api,open ? endpoint : '');
  const version = useResource<{instructions:string;references:string[];scripts:string[]}>(api,selected ? endpoint+'/'+selected : '');
  return <details onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Version history</summary>
    {open && <ResourceStatus resource={history}/>}
    {history.value?.length === 0 && <p>No archived versions.</p>}
    {!!history.value?.length && <Field name="Archived skill version">
      <select value={selected} onChange={event => setSelected(event.target.value)}>
        <option value="">Select a version</option>
        {history.value.map(item => <option value={item.id} key={item.id}>
          {[item.package_version,item.commit?.slice(0,12),new Date(item.archived_at*1000).toLocaleString()].filter(Boolean).join(' · ')}
        </option>)}
      </select>
    </Field>}
    {selected && <ResourceStatus resource={version}/>}
    {selected && version.value && <ActionForm action="Restore as disabled" onSubmit={async () => {
      await api(endpoint+'/'+selected+'/restore','POST',{confirm:true});
      setSelected(''); history.reload(); refreshed();
    }}>
      <pre className="file-content">{version.value.instructions}</pre>
      <p className="muted">Restoring replaces the current package and revokes its grants. Review the restored version before enabling it again.</p>
    </ActionForm>}
  </details>;
}
