import {useState} from 'react';
import {type Api, errorText} from './api';
import {Button, ErrorNotice, Field, Modal} from './components';
import {ActionForm, ResourceStatus, Screen, useResource} from './management';

type DocumentInfo = {name: string; required: boolean; structured: boolean; active: boolean};
type AgentDocument = DocumentInfo & {content: string};
const path = (name: string) => 'agent-documents/' + encodeURIComponent(name);

function DocumentEditor({api, selected, done}: {api: Api; selected?: AgentDocument; done: () => void}) {
  const [text, setText] = useState(selected?.content ?? '');
  const [error, setError] = useState('');
  if (selected?.structured) return <>
    <pre className="file-content">{selected.content}</pre>
    <a className="button" href="#agents?scope=installation">Edit {selected.name}</a>
  </>;
  return <ActionForm action="Save document" onSubmit={async data => {
    await api(path(selected?.name ?? String(data.get('name')).trim()), 'PUT', {
      content: text, active: data.has('active'), original: selected?.content ?? null, confirm: true,
    });
    done();
  }}>
    {!selected && <Field name="Markdown filename"><input name="name" placeholder="project-guide.md" maxLength={67} required/></Field>}
    <Field name="Load Markdown file">
      <input type="file" accept=".md,text/markdown" onChange={async event => {
        const file = event.currentTarget.files?.[0];
        if (!file) return;
        setError('');
        try {
          if (file.size > 16000) throw new Error('Choose a Markdown file of at most 4,000 characters.');
          const content = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
          if (content.length > 4000) throw new Error('Choose a Markdown file of at most 4,000 characters.');
          setText(content);
        } catch (failure) {setError(errorText(failure));}
      }}/>
    </Field>
    <ErrorNotice message={error}/>
    <Field name="Markdown content"><textarea rows={10} maxLength={4000} value={text}
      onChange={event => setText(event.target.value)}/></Field>
    {!selected?.required && <label><input name="active" type="checkbox" defaultChecked={selected?.active}/> Include in agent context</label>}
  </ActionForm>;
}

function DocumentDialog({api, selection, close, finish}: {
  api: Api; selection: string; close: () => void; finish: (message: string) => void;
}) {
  const [removing, setRemoving] = useState(false);
  const current = useResource<AgentDocument>(api, selection ? path(selection) : '');
  const document = current.value;
  return <Modal title={removing ? 'Delete Markdown file' : selection || 'Add Markdown file'} close={close}>
    {selection && <ResourceStatus resource={current}/>}
    {removing && document ? <ActionForm action="Delete document" onSubmit={async () => {
        await api(path(document.name), 'DELETE', {original: document.content, confirm: true});
        finish('Document deleted.');
      }}><p>Delete {document.name} from this installation?</p><Button onClick={() => setRemoving(false)}>Back</Button></ActionForm> :
      (!selection || document) && <>
        <DocumentEditor api={api} selected={document} done={() => finish('Document saved.')}/>
        {document && !document.required && <Button className="mt-3" onClick={() => setRemoving(true)}>Delete file</Button>}
      </>}
  </Modal>;
}

export function AgentDocuments({api}: {api: Api}) {
  const list = useResource<DocumentInfo[]>(api, 'agent-documents');
  const [filter,setFilter] = useState('');
  const [selection, select] = useState<string>();
  const [notice, setNotice] = useState('');
  function open(name: string) {setNotice('');select(name);}
  function finish(message: string) {select(undefined);list.reload();setNotice(message);}
  return <Screen title="Agent Documents" description="Manage the Markdown files that guide Atlas across the installation."
    action={<Button onClick={() => open('')}>Add Markdown file</Button>}>
    <p className="muted">Active files are sent to inference providers in scoped chats and jobs. Keep private or secret information out of them.</p>
    <ResourceStatus resource={list}/>
    {notice && <p role="status">{notice}</p>}
    <input type="search" aria-label="Find document" placeholder="Find a document…" value={filter} onChange={e=>setFilter(e.target.value)}/>
    <div className="data-panel">
      {list.value?.filter(item=>item.name.toLowerCase().includes(filter.trim().toLowerCase())).map(item => <div className="note-row" key={item.name}>
        <div><strong >{item.name}</strong> <p className="state-label">
          {item.required ? 'Required' : item.active ? 'Active in agent context' : 'Stored'}
        </p></div>
        <Button aria-label={'Open ' + item.name} onClick={() => open(item.name)}>Open</Button>
      </div>)}
    </div>
    {selection !== undefined &&
      <DocumentDialog api={api} selection={selection} close={() => select(undefined)} finish={finish}/>}
  </Screen>;
}
