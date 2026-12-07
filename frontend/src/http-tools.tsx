import {useState} from 'react';
import {type Api, errorText} from './api';
import {Button, ErrorNotice, Field, Modal} from './components';
import {ActionForm, ResourceStatus, useResource} from './management';

const endpoint = 'integrations/http-tools';
const blankSchema = {type: 'object', properties: {}, required: [], additionalProperties: false};
type Scope = 'personal' | 'project';
type Grant = {scope: Scope; subject: string};
type Definition = {id: string; target: string; description: string; enabled: boolean; timeout_seconds: number;
  has_authorization: boolean; input_schema: object; output_schema: object};
type Catalog = {targets: string[]; tools: Definition[]};
type Details = Definition & {grants: Grant[]; activity: {outcome: string; duration_ms: number; created_at: number}[]};

export function HttpTools({api}: {api: Api}) {
  const catalog = useResource<Catalog>(api, endpoint);
  const [editor, setEditor] = useState<Definition | 'new'>();
  const [selected, setSelected] = useState('');
  return <section className="policy-panel" aria-label="Custom HTTP tools">
    <h2>Custom HTTP tools</h2>
    <p className="muted">Each request requires approval in a background chat task.</p>
    <ResourceStatus resource={catalog}/>
    {catalog.value && <>
      {catalog.value.targets.length ? <Button onClick={() => setEditor('new')}>Add HTTP tool</Button>
        : <p className="muted">Set ATLAS_CUSTOM_HTTP_ENDPOINTS in the controller deployment to allow HTTP tools.</p>}
      {catalog.value.tools.map(tool => <div className="note-row" key={tool.id}>
        <div><strong>{tool.id}</strong><p className="muted">{tool.description}</p></div>
        <span>{!catalog.value!.targets.includes(tool.target) ? 'Endpoint unavailable' : tool.enabled ? 'Enabled' : 'Disabled'}</span>
        <Button onClick={() => setSelected(tool.id)}>Manage {tool.id}</Button>
      </div>)}
      {editor && <Editor api={api} tool={editor === 'new' ? undefined : editor} targets={catalog.value.targets}
        close={() => setEditor(undefined)} saved={() => {setEditor(undefined); catalog.reload();}}/>}
      {selected && <Manage api={api} id={selected} close={() => setSelected('')} edit={tool => {
        setSelected(''); setEditor(tool);
      }} removed={() => {setSelected(''); catalog.reload();}}/>}
    </>}
  </section>;
}

function Editor({api, tool, targets, close, saved}: {api: Api; tool?: Definition; targets: string[];
  close: () => void; saved: () => void}) {
  return <Modal title={tool ? 'Configure HTTP tool' : 'Add HTTP tool'} close={close}>
    <ActionForm action="Save HTTP tool" onSubmit={async form => {
      let input_schema: unknown, output_schema: unknown;
      try {
        input_schema = JSON.parse(String(form.get('input')));
        output_schema = JSON.parse(String(form.get('output')));
      } catch {throw new Error('Enter valid JSON for both schemas.');}
      const authorization = String(form.get('authorization') || '');
      await api(endpoint + '/' + (tool?.id ?? String(form.get('id'))), 'PUT', {
        target: form.get('target'), description: form.get('description'), timeout_seconds: Number(form.get('timeout')),
        enabled: form.has('enabled'), input_schema, output_schema, confirm: true,
        ...(authorization ? {authorization} : form.has('clear') ? {authorization: ''} : {}),
      });
      saved();
    }}>
      {!tool && <Field name="Tool identifier"><input name="id" required maxLength={32} pattern="[a-z][a-z0-9\-]{0,31}"/></Field>}
      <Field name="POST endpoint"><select name="target" required defaultValue={targets.includes(tool?.target || '') ? tool?.target : ''}>
        <option value="">Select a deployment-approved endpoint</option>
        {targets.map(target => <option key={target}>{target}</option>)}
      </select></Field>
      <Field name="Tool description"><input name="description" defaultValue={tool?.description} maxLength={240} required/></Field>
      <Field name="HTTP timeout (seconds)"><input name="timeout" type="number" min={1} max={30} defaultValue={tool?.timeout_seconds ?? 10} required/></Field>
      <Field name="Input schema"><textarea name="input" rows={5} defaultValue={JSON.stringify(tool?.input_schema ?? blankSchema,null,2)} required/></Field>
      <Field name="Output schema"><textarea name="output" rows={5} defaultValue={JSON.stringify(tool?.output_schema ?? blankSchema,null,2)} required/></Field>
      <p className="muted">Use flat JSON objects with string, integer, number or boolean fields.</p>
      <Field name="Authorization header"><input name="authorization" type="password" autoComplete="new-password" maxLength={1024}
        placeholder={tool?.has_authorization ? 'Saved · leave blank to keep' : 'Optional Bearer or Basic value'}/></Field>
      {tool?.has_authorization && <label><input type="checkbox" name="clear"/> Remove stored authorization</label>}
      <label><input name="enabled" type="checkbox" defaultChecked={tool?.enabled}/> Enable HTTP tool</label>
      {tool && <p className="muted">Saving this definition revokes its current grants.</p>}
    </ActionForm>
  </Modal>;
}

function Manage({api,id,close,edit,removed}: {api: Api; id: string; close: () => void;
  edit: (tool: Definition) => void; removed: () => void}) {
  const path = endpoint + '/' + id;
  const details = useResource<Details>(api,path);
  const tool = details.value;
  const [scope,setScope] = useState<Scope>('personal');
  const [error,setError] = useState('');
  const [confirmDelete,setConfirmDelete] = useState(false);
  const subjects = useResource<{id: string; name: string}[]>(api,tool?.enabled ? scope === 'personal' ? 'admin/users' : 'projects' : '');
  async function grant(value: Grant, enabled: boolean) {
    setError('');
    await api(path + '/grants','PUT',{...value,enabled,confirm:true});
    details.reload();
  }
  return <Modal title={'Manage HTTP tool · ' + id} close={close}>
    <ResourceStatus resource={details}/>
    {tool && <>
      <p>{tool.description}</p>
      <Button onClick={() => edit(tool)}>Edit HTTP tool</Button>
      <ErrorNotice message={error}/>
      {tool.grants.map(value => <div className="command-row" key={value.scope + value.subject}>
        <span>{value.scope} · {value.subject}</span>
        <Button onClick={() => void grant(value,false).catch(failure => setError(errorText(failure)))}>Revoke HTTP tool access</Button>
      </div>)}
      {tool.enabled && <ActionForm action="Grant HTTP tool access" onSubmit={form => grant({scope,subject:String(form.get('subject'))},true)}>
        <Field name="HTTP tool scope"><select value={scope} onChange={event => setScope(event.target.value === 'project' ? 'project' : 'personal')}>
          <option value="personal">Personal</option><option value="project">Project</option>
        </select></Field>
        <Field name="HTTP tool recipient"><select name="subject" key={scope} defaultValue="" required>
          <option value="">Select a recipient</option>
          {scope === 'personal' && <option value="owner">Owner</option>}
          {subjects.value?.filter(item => scope !== 'personal' || item.id !== 'owner').map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></Field>
      </ActionForm>}
      <details><summary>Execution history</summary>
        {tool.activity.length ? <ul>{tool.activity.map((item,index) => <li key={index}>
          {new Date(item.created_at * 1000).toLocaleString()} · {item.outcome} · {item.duration_ms} ms
        </li>)}</ul> : <p>No HTTP requests recorded.</p>}
      </details>
      {confirmDelete ? <ActionForm action="Confirm removal" onSubmit={async () => {
        await api(path,'DELETE',{confirm:true}); removed();
      }}><p>Remove this tool and its grants?</p></ActionForm> :
        <Button onClick={() => setConfirmDelete(true)}>Remove HTTP tool</Button>}
    </>}
  </Modal>;
}
