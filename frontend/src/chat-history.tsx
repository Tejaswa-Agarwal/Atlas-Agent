import {useEffect, useState} from 'react';
import {Archive, Plus, Search} from 'lucide-react';
import {type Api, type Project, type Thread, query} from './api';
import {ErrorNotice, IconButton} from './components';
import {useResource} from './management';

export function ChatHistory({api, project, thread, earlier, revision, writable, open}: {
  api: Api; project: string; thread: string; earlier: boolean; revision: number; writable: boolean;
  open: (page: string) => void;
}) {
  const [search, setSearch] = useState('');
  const [term, setTerm] = useState('');
  const [archived, setArchived] = useState(false);
  const [offset, setOffset] = useState(0);
  const [scopeProject, setScopeProject] = useState(project);
  useEffect(() => {
    const pending = setTimeout(() => {setTerm(search.trim()); setOffset(0);}, 180);
    return () => clearTimeout(pending);
  }, [search]);
  const projects = useResource<Project[]>(api, 'projects');
  const scope = {project_id: scopeProject, q: term};
  const threads = useResource<Thread[]>(api, 'conversations' + query({
    ...scope, recent: 'true', archived: String(archived), offset: String(offset),
  }), revision);
  const previous = useResource<{available: boolean}>(api, !archived && !offset ?
    'conversations/earlier-history' + query(scope) : '', revision);
  const route = (id = '', legacy = '') => 'chat' + query({project: scopeProject, thread: id, earlier: legacy});
  function link(name: string, target: string, current = false) {
    return <a key={target} className="recent-chat" href={'#' + target} aria-current={current ? 'page' : undefined}
      title={name} onClick={event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault(); open(target);
      }}>{name}</a>;
  }
  return <section className="chat-history" aria-label="Chat history">
    {writable && <button type="button" className="new-chat" onClick={() => open(route())}><Plus size={17}/>New chat</button>}
    <div className="chat-history__heading"><h2>{archived ? 'Archived chats' : scopeProject ? 'Project chats' : 'Chats'}</h2>
      <IconButton label="Archived chats" aria-pressed={archived} onClick={() => {setArchived(!archived); setOffset(0);}}><Archive size={15}/></IconButton>
    </div>
    {!!projects.value?.length && <select className="chat-history__scope" aria-label="Chat history scope" value={scopeProject}
      onChange={event => {setScopeProject(event.target.value); setOffset(0);}}>
      <option value="">Private chats</option>
      {projects.value.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
    </select>}
    <label className="chat-history__search"><Search size={14}/><input type="search" aria-label="Search chats" placeholder="Search chats" maxLength={100}
      value={search} onChange={event => setSearch(event.target.value)}/></label>
    <ErrorNotice message={threads.error || previous.error}/>
    <div className="chat-history__list">
      {threads.value?.map(item => link(item.name, route(item.id), item.id === thread))}
      {previous.value?.available && link('Earlier chats', route('', '1'), earlier && project === scopeProject)}
      {threads.value?.length === 0 && previous.value?.available !== true && <p className="muted">{term ? 'No matching chats' : archived ? 'No archived chats' : 'No chats yet'}</p>}
      {(offset > 0 || threads.value?.length === 50) && <div className="chat-history__pages">
        <button disabled={!offset} onClick={() => setOffset(offset - 50)}>Previous</button>
        <button disabled={threads.value?.length !== 50} onClick={() => setOffset(offset + 50)}>Next</button>
      </div>}
    </div>
  </section>;
}
