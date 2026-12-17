import {useEffect, useRef, useState} from 'react';
import {type Api, query} from './api';
import {Button, ErrorNotice, Field} from './components';
import {ResourceStatus, useResource} from './management';

type Entry = {id:string; name:string; size:number};

export function ChatLibrary({api, project, limit, attach}: {
  api:Api; project:string; limit:number; attach:(file:File)=>void;
}) {
  const [open,setOpen] = useState(false);
  const [search,setSearch] = useState('');
  const [term,setTerm] = useState('');
  const [offset,setOffset] = useState(0);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState('');
  const active = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => active.current?.abort(), []);
  useEffect(() => {
    const delay = setTimeout(() => {setTerm(search.trim());setOffset(0);},250);
    return () => clearTimeout(delay);
  },[search]);
  const files = useResource<Entry[]>(api, open ? 'library'+query({project_id:project,q:term,offset:String(offset)}) : '');
  async function choose(entry:Entry) {
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError('');
    try {
      // The normal library download rechecks authorization as each part is streamed.
      const response = await fetch('/v1/library/'+encodeURIComponent(entry.id), {
        signal:controller.signal, redirect:'error', cache:'no-store', credentials:'same-origin',
      });
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (blob.size !== entry.size || blob.size > limit) throw new Error();
      if (!controller.signal.aborted) attach(new File([blob],entry.name));
    } catch {
      if (!controller.signal.aborted) setError('File unavailable or incomplete. Check access and try again.');
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return <div>
    <Button className="chat-model-choice" aria-expanded={open} disabled={busy} onClick={()=>setOpen(!open)}>
      Browse {project ? 'project' : 'personal'} files <span aria-hidden="true">{open?'−':'›'}</span>
    </Button>
    {open && <div className="stack">
      <Field name="Find a file"><input type="search" maxLength={100} value={search} disabled={busy}
        onChange={event=>setSearch(event.target.value)}/></Field>
      <ResourceStatus resource={files} waiting="Loading files…"/>
      <ErrorNotice message={error}/>
      {busy && <p role="status">Preparing attachment…</p>}
      {files.value?.length===0 && <p>No matching files.</p>}
      {files.value?.slice(0,50).map(entry=>
        <Button className="chat-model-choice" disabled={busy || entry.size>limit || term!==search.trim()}
          key={entry.id} onClick={()=>choose(entry)}>
          {entry.name}<small>{entry.size>limit?'Too large':entry.size.toLocaleString()+' bytes'}</small>
        </Button>)}
      {offset>0 && <Button disabled={busy} onClick={()=>setOffset(offset-50)}>Previous files</Button>}
      {files.value && files.value.length>50 && <Button disabled={busy} onClick={()=>setOffset(offset+50)}>More files</Button>}
    </div>}
  </div>;
}
