import {useEffect, useRef, useState} from 'react';
import {Archive, ChevronRight, X, SquarePen, Search, Folder, Files, Clock} from 'lucide-react';
import {type Api, type Project, type Thread, errorText, query} from './api';
import {SurfaceTitle} from './shell';
import {Button, ErrorNotice, IconButton} from './components';
import {useResource} from './management';

export function ChatHistory({api, project, thread, earlier, revision, writable, open, mode, activePage, initialScope, restored}: {
  activePage?: string; mode?: "history"|"archive"; initialScope?:string; restored?:()=>void;
  api: Api; project: string; thread: string; earlier: boolean; revision: number; writable: boolean;
  open: (page: string) => void;
}) {
  const [searching,setSearching]=useState(false);
  const [search, setSearch] = useState('');
  const [term, setTerm] = useState('');
  const [restoring,setRestoring]=useState('');
  const [failure,setFailure]=useState('');
  async function restore(item:Thread) {
    if(restoring || !writable || scopeProject) return;
    setRestoring(item.id);setFailure('');
    try {
      const path='conversations/'+item.id;
      const current=await api<Thread & {archived:boolean}>(path);
      if(current.archived) await api(path,'PUT',{name:current.name,archived:false,confirm:true});
      restored?.();
      open(route(item.id));
    } catch (err) {setFailure(errorText(err));threads.reload();}
    finally {setRestoring('');}
  }
  const archived = mode === 'archive';
  const list = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const back = 'chat'+query({project,thread,earlier:earlier?'1':''});
  const view = (history:string) => 'chat'+query({history,project,thread,earlier:earlier?'1':'',scope:scopeProject || 'private'});
  function closeSearch() {
    setSearching(false);
    setSearch('');
    setTerm('');
    setOffset(0);
    requestAnimationFrame(()=>toggle.current?.focus());
  }
  const [offset, setOffset] = useState(0);
  const [scopeProject, setScopeProject] = useState(initialScope ?? project);
  useEffect(()=>{list.current?.scrollTo(0,0)},[offset,scopeProject,term,mode]);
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
      }}><span>{name}</span>{mode && <ChevronRight size={16} aria-hidden="true"/>}</a>;
  }
  function day(stamp?:number) {
    if(!stamp) return 'No messages';
    const d = new Date(stamp*1000), now=new Date();
    const age=Math.round((now.setHours(0,0,0,0)-d.setHours(0,0,0,0))/86400000);
    return age===0?'Today':age===1?'Yesterday':age<8?'Previous 7 days':d.toLocaleDateString(undefined,{month:'long',year:'numeric'});
  }
  const placeholder=archived ? 'Search archived chats' : 'Search chats';
  const searchBox=<input autoFocus aria-label={placeholder} placeholder={placeholder} type="search" value={search}
    onChange={e=>setSearch(e.target.value)} maxLength={100}/>;
  const archiveLink=<button className="archives" onClick={()=>open(view('archive'))}><Archive/>Archived chats</button>;
  const results=<div className="chat-history__list" ref={list}>
    {!!projects.value?.length && <select className="chat-history__scope" aria-label="Chat history scope" value={scopeProject} disabled={!!restoring}
      onChange={event => {setScopeProject(event.target.value); setOffset(0);}}>
      <option value="">Private chats</option>
      {projects.value.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
    </select>}
    <ErrorNotice message={failure || threads.error || previous.error || projects.error}/>
      {!threads.value && !threads.error && <p role="status">Loading chats…</p>}
      {searching && term && !!threads.value?.length && <p role="status">{threads.value.length} {threads.value.length===1?'result':'results'} on this page</p>}
      {threads.value?.map((item,i,all) => <div key={item.id}>
        {(!i || day(item.last_turn)!==day(all[i-1].last_turn)) && <strong className="day">{day(item.last_turn)}</strong>}
        <div className="history-entry">{link(item.name,route(item.id),item.id===thread)}
          {archived && writable && !scopeProject && <Button disabled={!!restoring} aria-label={'Restore '+item.name} onClick={()=>void restore(item)}>
            {restoring===item.id?'Restoring…':'Restore chat'}</Button>}
        </div></div>)}
      {previous.value?.available && link('Earlier chats', route('', '1'), earlier && project === scopeProject)}
      {threads.value?.length === 0 && previous.value?.available !== true && <p className="muted">{term ? 'No matching chats' : archived ? 'No archived chats' : 'No chats yet'}</p>}
      {(offset > 0 || threads.value?.length === 50) && <div className="chat-history__pages">
        <button disabled={!offset} onClick={() => setOffset(offset - 50)}>Previous</button>
        <button disabled={threads.value?.length !== 50} onClick={() => setOffset(offset + 50)}>Next</button>
      </div>}
      {!mode && <div className="drawer-archive">{archiveLink}</div>}
    </div>;
  if (mode) return <section className="history-page" aria-label="Conversation browser">
    <SurfaceTitle><div className="history-title"><strong>Chat</strong><IconButton label="Close history" onClick={()=>open(back)}><X size={19}/></IconButton></div></SurfaceTitle>
    <div className="history-column">
      <h1>{archived?'Archive':'Conversation history'}</h1>
      <p className="muted">{archived?'Archived conversations remain private to their scope.':'Search your private chats or choose a project.'}</p>
      <label>{placeholder}{searchBox}</label>
      {results}
      {!archived && archiveLink}
      <div className="command-row">
        {archived ? <Button className="primary" onClick={()=>open(view('history'))}>Back to history</Button> : <>
          {writable && <Button className="primary" onClick={()=>open(route())}>New chat</Button>}
          <Button onClick={()=>open(back)}>Back</Button>
        </>}
      </div>
    </div>
  </section>;
  return <section className="chat-history" aria-label="Chat history" data-search={searching}>
    <div className="fixed-links">
      {searching ? <>
        <button onClick={closeSearch}><X/>Back to chats</button>
        {searchBox}
        <button onClick={()=>open(view('history'))}>Conversation history<ChevronRight/></button>
      </> : <>
        {writable && <button className="start-chat" aria-current={activePage==='chat' && !thread && !earlier ? 'page' : undefined} onClick={() => open(route())}><SquarePen/>New chat</button>}
        <button ref={toggle} onClick={()=>{
          if(matchMedia('(min-width:1200px)').matches) open(view('history'));
          else setSearching(true);
        }}><Search/>Search chats</button>
        <div className="phone-routes"><button aria-current={activePage==='projects' ? 'page' : undefined} onClick={()=>open('projects')}><Folder/>Projects</button>
        <button aria-current={activePage==='files' ? 'page' : undefined} onClick={()=>open('files')}><Files/>Files</button>
        <button aria-current={activePage==='automations' ? 'page' : undefined} onClick={()=>open('automations')}><Clock/>Automations</button></div>
      </>}
    </div>
    {results}
    <div className="desktop-archive">{archiveLink}</div>
  </section>;
}
