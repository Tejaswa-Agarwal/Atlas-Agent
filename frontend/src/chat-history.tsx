import {useEffect, useState} from 'react';
import {Archive, SquarePen, Search, Folder, Files, Clock} from 'lucide-react';
import {type Api, type Project, type Thread, query} from './api';
import {ErrorNotice} from './components';
import {useResource} from './management';

export function ChatHistory({api, project, thread, earlier, revision, writable, open}: {
  api: Api; project: string; thread: string; earlier: boolean; revision: number; writable: boolean;
  open: (page: string) => void;
}) {
  const [searching,setSearching]=useState(false);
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
  const threads = useResource<(Thread & {last_turn?:number})[]>(api, 'conversations' + query({
    ...scope, recent: 'true', activity:'true', archived: String(archived), offset: String(offset),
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
  function day(stamp?:number) {
    if(!stamp) return 'No messages';
    const d = new Date(stamp*1000), now=new Date();
    const age=Math.round((now.setHours(0,0,0,0)-d.setHours(0,0,0,0))/86400000);
    return age===0?'Today':age===1?'Yesterday':age<8?'Previous 7 days':d.toLocaleDateString(undefined,{month:'long',year:'numeric'});
  }
  return <section className="chat-history" aria-label="Chat history">
    <div className="fixed-links">
      {writable && <button className="start-chat" onClick={() => open(route())}><SquarePen/>New chat</button>}
      <button aria-expanded={searching} onClick={()=>{setSearching(!searching);setSearch('')}}><Search/>Search chats</button>
      {searching && <input autoFocus aria-label="Search chats" type="search" value={search} onChange={e=>setSearch(e.target.value)} maxLength={100}/>}
      <div className="phone-routes"><button onClick={()=>open('projects')}><Folder/>Projects</button>
      <button onClick={()=>open('files')}><Files/>Files</button>
      <button onClick={()=>open('automations')}><Clock/>Automations</button></div>
    </div>
    <div className="chat-history__list">
    {!!projects.value?.length && <select className="chat-history__scope" aria-label="Chat history scope" value={scopeProject}
      onChange={event => {setScopeProject(event.target.value); setOffset(0);}}>
      <option value="">Private chats</option>
      {projects.value.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
    </select>}
    <ErrorNotice message={threads.error || previous.error}/>
      {threads.value?.map((item,i,all) => <div key={item.id}>
        {(!i || day(item.last_turn)!==day(all[i-1].last_turn)) && <strong className="day">{day(item.last_turn)}</strong>}
        {link(item.name,route(item.id),item.id===thread)}</div>)}
      {previous.value?.available && link('Earlier chats', route('', '1'), earlier && project === scopeProject)}
      {threads.value?.length === 0 && previous.value?.available !== true && <p className="muted">{term ? 'No matching chats' : archived ? 'No archived chats' : 'No chats yet'}</p>}
      {(offset > 0 || threads.value?.length === 50) && <div className="chat-history__pages">
        <button disabled={!offset} onClick={() => setOffset(offset - 50)}>Previous</button>
        <button disabled={threads.value?.length !== 50} onClick={() => setOffset(offset + 50)}>Next</button>
      </div>}
    </div>
    <button className="archives" aria-pressed={archived} onClick={()=>{setArchived(!archived);setOffset(0)}}><Archive/>{archived?'Recent chats':'Archived chats'}</button>
  </section>;
}
