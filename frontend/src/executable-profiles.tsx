import {useState} from 'react';
import {Button, ErrorNotice, Field} from './components';
import {type Api, errorText} from './api';
import {ActionForm, ResourceStatus, useResource} from './management';

const path = 'integrations/executables';
type Scope = 'personal' | 'project';
type Profile = {id: string; description: string; error?: string};
type Grant = {id: string; scope: Scope; subject: string; stale: boolean};
type Catalog = {profiles: Profile[]; grants: Grant[]};

export function ExecutableProfiles({api}: {api: Api}) {
  const catalog = useResource<Catalog>(api,path);
  return <section className="policy-panel" aria-label="Approved executables">
    <h2>Approved executables</h2>
    <ResourceStatus resource={catalog}/>
    {catalog.value?.profiles.length === 0 && <p className="muted">Set ATLAS_EXECUTABLE_PROFILES in the controller deployment to make fixed Python programs available.</p>}
    {catalog.value?.profiles.map(profile => <ProfileCard key={profile.id} api={api} profile={profile}
      grants={catalog.value!.grants.filter(grant => grant.id === profile.id)} reload={catalog.reload}/>)}
  </section>;
}

function ProfileCard({api,profile,grants,reload}: {api: Api; profile: Profile; grants: Grant[]; reload: () => void}) {
  const reviewed = ['python-sandbox','shell-sandbox'].includes(profile.id);
  const endpoint = path + '/' + encodeURIComponent(profile.id);
  const [scope,setScope] = useState<Scope>('personal');
  const [open,setOpen] = useState(false);
  const [busy,setBusy] = useState(false);
  const [notice,setNotice] = useState('');
  const [error,setError] = useState('');
  const subjects = useResource<{id:string; name:string}[]>(api,open ? scope === 'project' ? 'projects' : 'admin/users' : '');
  async function update(scope: Scope,subject: string,enabled: boolean) {
    await api(endpoint+'/grants','PUT',{scope,subject,enabled,confirm:true});
    reload();
  }
  async function test() {
    setBusy(true); setError(''); setNotice('');
    try {
      await api(endpoint+'/test','POST',{confirm:true});
      setNotice('Isolation check passed.');
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }
  return <article className="policy-panel mt-3">
    <strong>{profile.id}</strong>
    <p>{profile.description}</p>
    {reviewed && <p className="muted">Personal background chats request approval before running each program.</p>}
    <ErrorNotice message={profile.error || error}/>
    {!profile.error && <Button disabled={busy} onClick={() => void test()}>Test isolation</Button>}
    {notice && <p role="status">{notice}</p>}
    <details onToggle={event => setOpen(event.currentTarget.open)}>
      <summary>Executable access</summary>
      {grants.map(grant => <div className="command-row" key={grant.scope+grant.subject}>
        <span>{grant.scope} · {grant.subject}{grant.stale ? ' · Grant expired for this version' : ''}</span>
        <Button onClick={() => void update(grant.scope,grant.subject,false).catch(failure => setError(errorText(failure)))}>Revoke executable access</Button>
      </div>)}
      {open && !profile.error && <ActionForm action="Grant executable access" onSubmit={form => update(scope,String(form.get('subject')),true)}>
        <Field name="Executable scope"><select value={scope} onChange={event => setScope(event.target.value === 'project' ? 'project' : 'personal')}>
          <option value="personal">Personal chats</option>{!reviewed && <option value="project">Project chats</option>}
        </select></Field>
        <Field name="Executable recipient"><select name="subject" key={scope} required defaultValue="">
          <option value="">Select a recipient</option>
          {scope === 'personal' && <option value="owner">Owner</option>}
          {subjects.value?.filter(item => scope !== 'personal' || item.id !== 'owner').map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></Field>
      </ActionForm>}
    </details>
  </article>;
}
