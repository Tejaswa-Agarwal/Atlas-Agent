import {useState} from 'react';
import {type Api, query} from './api';
import {Field} from './components';
import {ResourceStatus, useResource} from './management';

type Capability = {
  name: string; source: string; permissions: string[]; restrictions: string[];
  approval: string; risk: string; status: string; schema: object | null;
  diagnostic: string | null; last: {outcome: string; duration_ms: number; created_at: number} | null;
};

export function CapabilityInventory({api}: {api: Api}) {
  const [open,setOpen] = useState(false);
  const [subject,setSubject] = useState('owner');
  const [project,setProject] = useState('');
  const [filter,setFilter] = useState('');
  const users = useResource<{id:string;name:string}[]>(api,open ? 'admin/users' : '');
  const projects = useResource<{id:string;name:string}[]>(api,open ? 'projects' : '');
  const inventory = useResource<{capabilities:Capability[]}>(api,open
    ? 'integrations/capabilities'+query({user_id:subject,project_id:project}) : '');
  const visible = inventory.value?.capabilities.filter(item =>
    (item.source+' '+item.name).toLowerCase().includes(filter.trim().toLowerCase()));
  return <details className="policy-panel" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Capability inventory</summary>
    <div className="command-row mt-3">
      <Field name="Inspect permissions for"><select value={subject} onChange={event => setSubject(event.target.value)}>
        <option value="owner">Owner</option>
        {users.value?.filter(item => item.id !== 'owner').map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
      </select></Field>
      <Field name="Inspect scope"><select value={project} onChange={event => setProject(event.target.value)}>
        <option value="">Personal chat</option>
        {projects.value?.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
      </select></Field>
      <Field name="Find capability"><input value={filter} onChange={event => setFilter(event.target.value)}/></Field>
    </div>
    {open && <ResourceStatus resource={inventory}/>}
    {visible?.length === 0 && <p>No matching capabilities.</p>}
    {visible?.map(item => <details className="policy-panel mt-3" key={JSON.stringify([item.source,item.name])}>
      <summary className="break-all">{item.name} · {item.source} · {item.status}</summary>
      <p>{item.risk} · {item.approval}</p>
      {!!item.permissions.length && <p>Permissions {item.permissions.join(', ')}</p>}
      {!!item.restrictions.length && <p>Access restricted by {item.restrictions.join(', ')}</p>}
      {item.diagnostic && <p role="status">{item.diagnostic}</p>}
      {item.last && <p>Latest activity {item.last.outcome} · {item.last.duration_ms} ms · {new Date(item.last.created_at*1000).toLocaleString()}</p>}
      {item.schema && <details><summary>Input schema</summary><pre className="file-content">{JSON.stringify(item.schema,null,2)}</pre></details>}
    </details>)}
  </details>;
}
