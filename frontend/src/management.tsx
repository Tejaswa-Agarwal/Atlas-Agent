import {createPortal} from 'react-dom';
import {useContext} from 'react';
import {SettingsHost, SurfaceTitle} from './shell';
import {Disclosure} from './components';
import {DocumentPreview} from './document-preview';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { ArrowDown, ArrowRight, ArrowUp, Download, FileText, Folder, FolderPlus, Upload, Plus, Search, Server, Users } from 'lucide-react';
import { errorText, UploadError, query, type Api, type Project, type Thread, type User } from './api';
import { ActionMenu, EmptyState, Button, ErrorNotice, Field, IconButton, Modal } from './components';
import { hordeAvailability, type ModelAvailability } from './model-availability';

type Props = {api: Api; user: User};
export type Resource<T> = {value?: T; error: string; reload: () => void};
export function useResource<T>(api: Api, path: string, refresh = 0, invalidateOnReload = false): Resource<T> {
  const [result, setResult] = useState<{path: string; value?: T; error: string}>();
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    // Reopening a job after cancellation must fetch its new state before acting on it.
    if (!path) { setResult(undefined); return; }
    const controller = new AbortController();
    api<T>(path, 'GET', undefined, controller.signal).then(value => {
      if (!controller.signal.aborted) setResult({path, value, error: ''});
    }).catch(error => {
      if (!controller.signal.aborted) setResult({path, error: errorText(error)});
    });
    return () => controller.abort();
  }, [api, path, revision, refresh]);
  return {...(result?.path === path ? result : {error: ''}), reload: () => {if (invalidateOnReload) setResult(undefined); setRevision(value => value + 1);}};
}
export function Screen({title, description, action, children}: {title: string; description?: string; action?: ReactNode; children: ReactNode}) {
  return <section className="management" aria-label={title}>
    <header className="screen-heading"><div><h1>{title}</h1>{description && <p className="muted">{description}</p>}</div>{action}</header>
    {children}
  </section>;
}
export function ResourceStatus({resource, waiting = 'Loading…'}: {resource: Resource<unknown>; waiting?: string}) {
  return resource.error ? <ErrorNotice message={resource.error}/> :
    resource.value === undefined ? <p className="loading-line" role="status">{waiting}</p> : null;
}
export function ActionForm({action, onSubmit, children}: {action: string; onSubmit: (data: FormData) => Promise<void>; children: ReactNode}) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setBusy(true);
    try {await onSubmit(new FormData(event.currentTarget));}
    catch (failure) {setError(errorText(failure));}
    finally {setBusy(false);}
  }
  return <form className="stack" onSubmit={submit}>{children}<ErrorNotice message={error}/><Button type="submit" className="primary" disabled={busy}>{busy ? 'Saving…' : action}</Button></form>;
}
function MobileSearch({label, expanded, toggle}: {label:string;expanded:boolean;toggle:()=>void}) {
  return <SurfaceTitle><button className="workspace-search" aria-label={label} aria-expanded={expanded} onClick={toggle}>
    <Search size={19}/></button></SurfaceTitle>;
}

export function ProjectPicker({project, setProject, list}: {project: string; setProject: (value: string) => void; list: Project[]}) {
  return <Field name="Workspace scope"><select value={project} onChange={event => setProject(event.target.value)}><option value="">Personal</option>
    {list.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>;
}

type ProjectMember = {id: string; name: string; role: User['role']};

function ProjectAccess({api, project, actorId, close}: {api: Api; project: Project; actorId: string; close: () => void}) {
  const [offset, setOffset] = useState(0);
  const members = useResource<ProjectMember[]>(api, 'admin/projects/'+project.id+'/members'+query({offset:String(offset)}));
  const [removing, setRemoving] = useState<ProjectMember>();
  async function update(id: string, enabled: boolean) {
    await api('projects/'+project.id+'/members/'+encodeURIComponent(id),'PUT',{enabled,confirm:true});
    if (!enabled && members.value?.length === 1 && offset > 0) setOffset(offset-50);
    members.reload();
    setRemoving(undefined);
  }
  return <Modal title={removing ? 'Remove project member' : 'Project access · '+project.name} close={close}>
    {removing ? <ActionForm action="Remove access" onSubmit={() => update(removing.id,false)}>
      <p>Remove {removing.name} from {project.name}?</p>
      <Button onClick={() => setRemoving(undefined)}>Back to members</Button>
    </ActionForm> : <>
      <ResourceStatus resource={members}/>
      {members.value && <>
        <div className="data-panel">{members.value.map(member => <div className="note-row" key={member.id}>
          <div><strong>{member.name}</strong><p className="mono muted">{member.role}</p></div>
          {member.id !== actorId && <Button onClick={() => setRemoving(member)}>Remove</Button>}
        </div>)}
        {members.value.length===0 && <p className="resource-empty">No members on this page.</p>}</div>
        <div className="command-row my-3">
          <Button disabled={offset===0} onClick={() => setOffset(offset-50)}>Previous members</Button>
          <Button disabled={members.value.length<50} onClick={() => setOffset(offset+50)}>Next members</Button>
        </div>
        <ActionForm action="Add member" onSubmit={async data => {
          await update(String(data.get('member')).trim(),true);
          setOffset(0);
        }}>
          <Field name="Member ID"><input name="member" autoComplete="off" maxLength={64} required/></Field>
          <p className="muted">Find the member ID in Team &amp; Access Control.</p>
        </ActionForm>
      </>}
    </>}
  </Modal>;
}

export function Projects({api,user,openChat}: Props & {openChat: (project: string, thread?: string) => void}) {
  const resource = useResource<Project[]>(api,'projects');
  const [selected, setSelected] = useState('');
  const [search, setSearch] = useState('');
  const [showSearch, setShowSearch]=useState(false);
  const [creating, setCreating] = useState(false);
  const [access, setAccess] = useState<Project>();
  const admin = user.role==='owner' || user.role==='admin';
  const [managedOffset, setManagedOffset] = useState(0);
  const managed = useResource<Project[]>(api, admin ? 'admin/projects'+query({offset:String(managedOffset)}) : '');
  const host=useContext(SettingsHost);
  const projects = [...new Map([...(resource.value ?? []), ...(managed.value ?? [])].map(item => [item.id,item])).values()];
  const current = selected || resource.value?.[0]?.id;
  const joined = new Set(resource.value?.map(item=>item.id));
  const operated = new Set(managed.value?.map(item=>item.id));
  const matches = projects.filter(item => item.name.toLowerCase().includes(search.trim().toLowerCase()));
  const project = projects.find(item => item.id === current);
  const member = resource.value?.some(item => item.id===current);
  const manageable = managed.value?.some(item => item.id===current);
  const threads = useResource<Thread[]>(api, project && member ? 'conversations'+query({project_id:project.id,recent:'true'}) : '');
  return <Screen title="Projects"
    action={admin && <Button className="primary" onClick={() => setCreating(true)}><Plus size={16}/>New project</Button>}>
    {host && createPortal(<nav className="hy-local" aria-label="Project shortcuts">
      <button aria-pressed={current==='all'} onClick={()=>{setSearch('');setSelected('all')}}>All projects</button>
      {projects.map(item=><button key={item.id} aria-pressed={item.id===current} onClick={()=>setSelected(item.id)}><Folder size={16}/>{item.name}</button>)}
    </nav>,host)}
    <MobileSearch label="Search projects" expanded={showSearch} toggle={()=>{setShowSearch(!showSearch);setSearch('')}}/>
    <div className="split-view project-workspace" data-search={showSearch || !!search}>
      <section className="data-panel">
        <div className="project-filter"><h2>{project ? 'More projects' : 'All projects'}</h2>
          <label className="search-field"><Search size={16}/><input type="search" aria-label="Filter projects" placeholder="Filter projects" value={search} onChange={event => setSearch(event.target.value)}/></label>
        </div>
        <ResourceStatus resource={resource}/>
        {matches.map(item => <div className="project-line" key={item.id}>
          <Button className="project-name" aria-pressed={current===item.id} onClick={() => setSelected(item.id)}><Folder size={19}/><span>{item.name}</span><ArrowRight size={17}/></Button>
          {joined.has(item.id) && <a className="button" aria-label={'Files in '+item.name} href={'#files'+query({project:item.id})}><Folder size={16}/>Files</a>}
          {operated.has(item.id) && <Button aria-label={'Access for '+item.name} onClick={()=>setAccess(item)}><Users size={16}/>Access</Button>}
        </div>)}
        {!!projects.length && !matches.length && <p role="status">No matching projects.</p>}
        {resource.value && projects.length === 0 && <EmptyState title="No projects in your workspace." hint={admin ? "Create a project to share chats and files." : "Projects appear here when you join them."}/>}
        {admin && (managedOffset>0 || managed.value?.length===50) && <div className="command-row px-3 py-2">
          <Button disabled={managedOffset===0} onClick={() => setManagedOffset(managedOffset-50)}>Previous managed projects</Button>
          <Button disabled={managed.value?.length!==50} onClick={() => setManagedOffset(managedOffset+50)}>Next managed projects</Button>
        </div>}
        {managed.error && <ErrorNotice message={managed.error}/>}
      </section>
      <section hidden={!project} className="detail-panel">
        {project ? <><h2>{project.name}</h2>
          <div className="command-row">
            {member && <a className="button" aria-label="Project files" href={'#files'+query({project:project.id})}><Folder size={16}/>Files</a>}
            {manageable && <Button aria-label="Manage access" onClick={() => setAccess(project)}><Users size={15}/>Access</Button>}
            {member && <Button className="primary" onClick={() => openChat(project.id)}>{user.role==='viewer'?'Open workspace':'New chat'}</Button>}
          </div>
          {member && <div className="shared-threads"><h3>Shared conversations</h3><ResourceStatus resource={threads}/>
          {threads.value?.map(thread => <Button className="data-row" key={thread.id} onClick={() => openChat(project.id,thread.id)}>{thread.name}<ArrowRight size={17}/></Button>)}
          {threads.value?.length === 0 && <p className="resource-empty">No shared chats yet.</p>}</div>}
          {!member && <p className="muted">Workspace and conversation access require project membership.</p>}</>
          : <p className="muted">Select a project to view shared conversations.</p>}
      </section>
    </div>
    {access && operated.has(access.id) && <ProjectAccess api={api} project={access} actorId={user.id} close={() => setAccess(undefined)}/>}
    {creating && <Modal title="New project" close={() => setCreating(false)}>
      <ActionForm action="Create project" onSubmit={async data => {
        const item = await api<Project>('projects','POST',{name:data.get('name'),discord_channel:data.get('channel') || null,confirm:true});
        resource.reload();setManagedOffset(0);managed.reload();setSelected(item.id);setCreating(false);
      }}><Field name="Project name"><input name="name" required maxLength={100}/></Field>
        <Field name="Discord channel ID (optional)"><input name="channel" inputMode="numeric" pattern="[1-9][0-9]{0,19}"/></Field>
      </ActionForm>
    </Modal>}
  </Screen>;
}

const batchLabels = {move:'Move files',copy:'Copy files',delete:'Delete permanently',zip:'Create ZIP',extract:'Extract ZIP',pdf:'Assemble PDF',edit:'Save edited copy',convert:'Convert to PDF',slide:'Render slide',illustrate:'Append image',resize:'Save image copy'};
type SavedFile = {id:string;name:string;size:number;created_at:number;modified_at:number;folder_id:string|null};
function LibraryUpload({api,scope,folder,destination,close}:{api:Api;scope:string;folder:string;destination:string;close:()=>void}) {
  const transfer = useRef<AbortController|null>(null);
  const [progress,setProgress] = useState('');
  const [percent,setPercent] = useState<number>();
  const [selection,setSelection] = useState<File[]>([]);
  const [failure,setFailure] = useState<{remaining:File[];message:string;uncertain:boolean}>();
  useEffect(()=>()=>transfer.current?.abort(),[]);
  function cancel() {
    transfer.current?.abort();
    close();
  }
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (transfer.current) return;
    const pending = failure?.remaining ?? selection;
    if (!pending.length) return;
    const controller = new AbortController();
    transfer.current = controller;
    const params = new URLSearchParams(scope);
    if (folder && folder!=='all') params.set('folder_id',folder);
    try {
      for (const [index,file] of pending.entries()) {
        const label=(index+1)+' of '+pending.length+' · '+file.name;
        setPercent(undefined);
        setProgress('Uploading '+label);
        params.set('name',file.name);
        try {
          await api('library?'+params,'POST',file,controller.signal,percent=>{
            if (controller.signal.aborted) return;
            setPercent(percent);
            setProgress((percent===100?'Saving':percent+'%')+' · '+label);
          });
        } catch (error) {
          if (controller.signal.aborted) return;
          const uncertain = !(error instanceof UploadError) || error.status<400 || error.status>=500 || error.status===408;
          setSelection([]);
          setFailure({remaining:pending.slice(index), message:errorText(error), uncertain});
          setProgress('');
          return;
        }
        if (controller.signal.aborted) return;
      }
      close();
    } finally {transfer.current=null;}
  }
  return <Modal title={progress?'Upload progress':failure?'Upload failed':'Upload to library'} close={cancel}>
    <form className="stack library-transfer" onSubmit={submit}>
      <p className="upload-target"><span>Destination</span>{destination}</p>
      {progress ? <>
        <p role="status">{progress}</p>
        <progress aria-label="File transfer" value={percent} max={100}/>
        <Button onClick={cancel}>Cancel upload</Button>
      </> : <>
        {failure ? <>
          <p>Your remaining selection is still available.</p>
          <p role="alert" className="upload-warning">{failure.message}</p>
        </> : <label className="choose-local-files">Choose files <span aria-hidden="true">›</span><input type="file" multiple onChange={event=>{
          const added=Array.from(event.currentTarget.files ?? []);
          event.currentTarget.value='';
          setSelection(previous=>[...previous,...added]);
        }}/></label>}
        <ul className="upload-remaining">{(failure?.remaining ?? selection).map((file,index)=>
          <li key={index}>
            <span>{file.name}</span><span>{file.size.toLocaleString()} bytes</span>
            {!failure && <Button aria-label={'Remove '+file.name}
              onClick={()=>setSelection(items=>items.filter((_,i)=>i!==index))}>Remove</Button>}
          </li>)}</ul>
        {failure?.uncertain && <label><input type="checkbox" required/>
          The first file may already be saved. I understand retrying could create a duplicate.</label>}
        {failure && <Button onClick={cancel}>Cancel</Button>}
        <Button className="primary" type="submit" disabled={!failure && !selection.length}>{failure?'Retry upload':'Upload'}</Button>
      </>}
    </form>
  </Modal>;
}

function SavedFiles({api,scope,libraryName,filter,writable,clearFilter,actions,search,location}:{libraryName:string;actions:HTMLElement|null;search:ReactNode;location:ReactNode;api:Api;scope:string;filter:string;writable:boolean;clearFilter:()=>void}) {
  const folders = useResource<{id:string;name:string}[]>(api,'library-folders'+scope);
  const [folder,setFolder] = useState('all');
  const [checkedIds,setSelected] = useState<string[]>([]);
  const [folderDialog,setFolderDialog] = useState<'create'|'rename'|'delete'>();
  const folderName=folders.value?.find(item=>item.id===folder)?.name;
  const [batch,setBatch] = useState<{action:keyof typeof batchLabels;id:string}>();
  const host=useContext(SettingsHost);
  const [renaming,setRenaming] = useState<SavedFile>();
  const [offset,setOffset] = useState(0);
  const [removing,setRemoving] = useState<SavedFile>();
  const [showSearch,setShowSearch]=useState(false);
  const [selecting,setSelecting] = useState(false);
  const [sort,setSort] = useState('recent');
  const [upload,setUpload] = useState(false);
  useEffect(()=>setOffset(0),[filter,sort,folder]);
  useEffect(()=>setSelected([]),[filter,sort,folder,offset]);
  const options = new URLSearchParams(scope);
  if (folder!=='all') options.set('folder_id',folder);
  options.set('sort',sort);
  options.set('q',filter);
  options.set('offset',String(offset));
  // A completed job disappears from the queue. Read the listing after the
  // queue snapshot so a completion between requests is always visible.
  const pending = useResource<{id:string|null}>(api,'library-jobs'+scope,0,true);
  const files = useResource<SavedFile[]>(api,pending.value || pending.error ? 'library?'+options : '');
  const visible = files.value?.slice(0,50) ?? [];
  const emptyFolder = files.value?.length===0 && !offset && !filter;
  const selected = checkedIds.filter(id=>visible.some(file=>file.id===id));
  const template = visible.find(file=>selected.includes(file.id) && /[.](docx|pptx)$/i.test(file.name));
  const [task,setTask] = useState('');
  const [retry,setRetry] = useState('');
  useEffect(()=>{
    const id = pending.value?.id;
    if (id) setTask(active=>active || id);
  },[pending.value]);
  const [failure,setFailure] = useState('');
  const job = useResource<{status:string;progress:string;attempts:number;error?:string}>(api,task?'jobs/'+task:'');
  useEffect(()=>{
    if (!task || !job.value) return;
    if (['running','queued'].includes(job.value.status)) {
      const timer = window.setTimeout(job.reload,750);
      return ()=>window.clearTimeout(timer);
    }
    const incomplete=['failed','cancelled'].includes(job.value.status);
    setRetry(incomplete && job.value.attempts<3?task:'');
    setFailure(job.value.error ?? (incomplete?'File task cancelled.':''));
    pending.reload();
    setTask('');
  },[task,job.value]);
  return <>
    {pending.error && <div className="command-row">
      <span role="alert">Could not check for active file tasks.</span>
      <Button onClick={pending.reload}>Retry task lookup</Button>
    </div>}
    {task && <div className="command-row">
      <span role="status">{job.error || job.value?.progress || 'Queuing files…'}</span>
      {job.error ? <Button onClick={job.reload}>Check again</Button> :
        <Button onClick={async ()=>{
          try { await api('jobs/'+task+'/cancel','POST',{}); }
          catch (error) { setFailure(errorText(error)); }
          job.reload();
        }}>Cancel file task</Button>}
    </div>}
    {failure && <p role="alert">{failure}</p>}
    {retry && !task && <Button onClick={async ()=>{
      try {
        await api('library-jobs/'+retry+'/retry','POST',{confirm:true});
        setTask(retry);setFailure('');setRetry('');
      } catch (error) {setFailure(errorText(error));}
    }}>Retry file task</Button>}
    {host && createPortal(<nav className="hy-local" aria-label="Locations">
      {[{id:'all',name:'All files'},{id:'',name:'Unfiled'},...folders.value??[]].map(item=>
        <button key={item.id} aria-pressed={folder===item.id} onClick={()=>{setFolder(item.id);setOffset(0);setSelected([])}}><Folder size={16}/>{item.name}</button>)}
    </nav>,host)}
    <MobileSearch label="Search files" expanded={showSearch} toggle={()=>{setShowSearch(!showSearch);clearFilter()}}/>
    {actions && createPortal(<>{location}{writable && <>
      <Button onClick={()=>setFolderDialog('create')}><FolderPlus size={17}/>New folder</Button>
      <Button className="primary" aria-label="Upload to library" onClick={()=>setUpload(true)}><Upload size={17}/>Upload</Button>
    </>}</>,actions)}
    <ResourceStatus resource={folders}/>
    <div className="library-toolbar" data-search={showSearch || !!filter}>{search}
    <div className="library-location" data-all={folder==='all'}>
      {(!host || folder!=='all') && <select aria-label="Folder" value={folder} onChange={event=>setFolder(event.target.value)}>
        <option value="all">All files</option><option value="">Unfiled</option>
        {folders.value?.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
      </select>}
      {writable && folderName && <ActionMenu label="Folder actions">
        <Button onClick={()=>setFolderDialog('rename')}>Rename folder</Button>
        <Button onClick={()=>setFolderDialog('delete')}>Delete folder</Button>
      </ActionMenu>}
    </div>
      {!emptyFolder && <><select aria-label="File library" value={sort} onChange={event=>setSort(event.target.value)}>
        <option value="recent">Newest first</option><option value="name">Name</option><option value="size">Largest first</option>
      </select>
      {writable && <Button aria-pressed={selecting} aria-label={selecting?'Done':'Select files'} onClick={()=>{setSelected([]);setSelecting(!selecting)}}>
        {selecting ? 'Done' : <>Select<span>files</span></>}</Button>}</>}
    </div>
    {!!folders.value?.length && folder==='all' && !filter && <section className="library-folders"><h2>Folders</h2>
      <div className="folder-strip">{folders.value.map(item=>
        <Button key={item.id} onClick={()=>setFolder(item.id)}><Folder size={22}/><span>{item.name}</span></Button>)}</div></section>}
    {folderDialog && <Modal title={folderDialog==='create'?'New folder':folderDialog==='rename'?'Rename folder':'Delete empty folder'} close={()=>setFolderDialog(undefined)}>
      <ActionForm action={folderDialog==='create'?'Create folder':folderDialog==='rename'?'Save folder name':'Confirm deletion'} onSubmit={async form=>{
        if (folderDialog==='create') {
          const created=await api<{id:string}>('library-folders'+scope,'POST',{name:form.get('name'),confirm:true});
          setFolder(created.id);
        } else if (folderDialog==='rename') {
          await api('library-folders/'+folder+scope,'PUT',{name:form.get('name'),original:folderName,confirm:true});
        } else {
          await api('library-folders/'+folder+scope,'DELETE',{confirm:true});
          setFolder('all');
        }
        clearFilter();folders.reload();setFolderDialog(undefined);
      }}>
        {folderDialog!=='delete'?<Field name="Folder name"><input name="name" defaultValue={folderDialog==='rename'?folderName:''} required maxLength={80}/></Field>:
          <p>Delete {folders.value?.find(item=>item.id===folder)?.name}? Only empty folders can be removed.</p>}
      </ActionForm>
    </Modal>}
    {!task && selected.length>0 && <div className="command-row">
      <span>{selected.length} selected</span>
      {(['move','copy','delete'] as const).map(action=><Button key={action} onClick={()=>setBatch({action,id:crypto.randomUUID()})}>
        {action==='move'?'Move':action==='copy'?'Copy':'Delete selected'}</Button>)}
      {selected.length===1 && visible.some(file=>selected.includes(file.id) && /[.]zip$/i.test(file.name)) ?
        <Button onClick={()=>setBatch({action:'extract',id:crypto.randomUUID()})}>Extract ZIP</Button> :
        <Button onClick={()=>setBatch({action:'zip',id:crypto.randomUUID()})}>Create ZIP</Button>}
      {selected.length===1 && visible.some(file=>selected.includes(file.id) && /[.](docx|xlsx|pptx)$/i.test(file.name)) &&
        <><Button onClick={()=>setBatch({action:'edit',id:crypto.randomUUID()})}>Edit a copy</Button>
          <Button onClick={()=>setBatch({action:'convert',id:crypto.randomUUID()})}>Convert to PDF</Button>
          {visible.some(file=>selected.includes(file.id) && /[.]pptx$/i.test(file.name)) &&
            <Button onClick={()=>setBatch({action:'slide',id:crypto.randomUUID()})}>Render slide</Button>}</>}
      {selected.length===1 && visible.some(file=>selected.includes(file.id) && /[.](png|jpe?g)$/i.test(file.name)) &&
        <Button onClick={()=>setBatch({action:'resize',id:crypto.randomUUID()})}>Resize image</Button>}
      {selected.length===2 && template && visible.some(file=>selected.includes(file.id) && /[.](png|jpe?g)$/i.test(file.name)) &&
        <Button onClick={()=>setBatch({action:'illustrate',id:crypto.randomUUID()})}>Append image</Button>}
      {selected.length<=10 && selected.every(id=>visible.some(file=>file.id===id && /[.]pdf$/i.test(file.name))) &&
        <Button onClick={()=>setBatch({action:'pdf',id:crypto.randomUUID()})}>Assemble PDF</Button>}
      <Button onClick={()=>setSelected([])}>Clear selection</Button>
    </div>}
    {batch && <Modal title="Selected files" close={()=>setBatch(undefined)}>
      <ActionForm action={batchLabels[batch.action]} onSubmit={async form=>{
        const destination=String(form.get('destination') ?? '');
        const queued=['copy','zip','extract','pdf','edit','convert','slide','illustrate','resize'].includes(batch.action);
        const result=await api<{id?:string}>((queued?'library-jobs':'library-batch')+scope,'POST',{action:batch.action,request_id:batch.id,files:selected,edge:Number(form.get('edge')??1600),slide:Number(form.get('slide')??1),...(batch.action==='edit'?{target:form.get('target'),value:form.get('value'),sheet:form.get('sheet')??''}:{}),pages:batch.action==='pdf'?form.getAll('pages'):undefined,name:form.get('archive'),destination:destination || null,confirm:true});
        setFailure('');
        if (result.id) {setRetry('');setTask(result.id);}
        if (batch.action!=='delete') setFolder(destination);
        clearFilter();setOffset(0);files.reload();setSelected([]);setBatch(undefined);
      }}>
        {(batch.action==='convert'||batch.action==='slide') && <>
          {visible.some(file=>selected.includes(file.id) && /[.]xlsx$/i.test(file.name)) ?
            <p>Worksheet data PDF with cell addresses. Layout, charts and images are omitted. Formulas are not recalculated.</p> :
            <p>Requires the optional isolated LibreOffice worker. Check the result for font or layout changes.</p>}
          {batch.action==='slide' && <Field name="Slide number"><input name="slide" type="number" min={1} max={100} required defaultValue={1}/></Field>}
          <Field name="Output filename"><input name="archive" required maxLength={100} defaultValue={batch.action==='slide'?'Slide.png':'Converted.pdf'}/></Field>
        </>}
        {batch.action==='resize' && <>
          <p>Preserve proportions without enlarging. Use .png for transparency or .jpg for a white background. Metadata is removed.</p>
          <Field name="Maximum edge in pixels"><input name="edge" required type="number" min="32" max="3200" defaultValue="1600"/></Field>
          <Field name="Output filename"><input name="archive" required maxLength={100} defaultValue="Resized.jpg"/></Field>
        </>}
        {batch.action==='illustrate' && <>
          <p>Add the image to the end of a Word copy or as a new slide. The original files stay unchanged.</p>
          <Field name="Output filename"><input name="archive" required maxLength={100} defaultValue={'Illustrated.'+template?.name.split('.').pop()}/></Field>
        </>}
        {batch.action==='edit' && <>
          <Field name="Output filename"><input name="archive" required maxLength={100} defaultValue={'Edited.'+visible.find(file=>file.id===selected[0])?.name.split('.').pop()}/></Field>
          {visible.some(file=>file.id===selected[0] && /[.]xlsx$/i.test(file.name)) ? <>
            <Field name="Worksheet"><input name="sheet" required maxLength={64}/></Field>
            <Field name="Existing cell"><input name="target" required placeholder="B2" maxLength={12}/></Field>
            <p>Writes plain text. Formula cells are protected. Recalculate dependent formulas in your spreadsheet app.</p>
          </>:<>
            <Field name="Find text"><input name="target" required maxLength={256}/></Field>
            <p>Replaces all exact matches within individual text runs, including headers, footers or slide notes.</p>
          </>}
          <Field name="Replacement text"><input name="value" maxLength={2000}/></Field>
        </>}
        {batch.action==='pdf'?<>
          <Field name="Output filename"><input name="archive" required maxLength={100} defaultValue="Selected.pdf"/></Field>
          <p>Files follow selection order. Leave blank for all pages or enter a sequence such as 3,1-2. Up to 100 output pages and 24 MiB. Annotations and form fields are omitted.</p>
          {selected.map(id=><Field key={id} name={'Pages from '+visible.find(item=>item.id===id)?.name}>
            <input name="pages" maxLength={400} placeholder="All pages"/></Field>)}
        </>:<ul>{visible.filter(item=>selected.includes(item.id)).map(item=><li key={item.id}>{item.name}</li>)}</ul>}
        {batch.action==='zip' && <Field name="Archive name"><input name="archive" required maxLength={100} defaultValue="Documents.zip"/></Field>}
        {(batch.action==='zip'||batch.action==='extract') && <p>Up to 50 files in a flat ZIP, 4 MiB per file and 24 MiB total.</p>}
        {batch.action==='delete'?<p>These saved copies will be permanently deleted.</p>:
          <Field name="Destination"><select name="destination">
            <option value="">Unfiled</option>
            {folders.value?.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
          </select></Field>}
      </ActionForm>
    </Modal>}
    {upload && writable && <LibraryUpload api={api} scope={scope} folder={folder}
      destination={libraryName+' / '+(folderName ?? (folder && folder!=='all' ? 'Selected folder' : 'Unfiled'))}
      close={()=>{setUpload(false);files.reload();}}/>}
    {files.error ? <div className="command-row">
      <ErrorNotice message={files.error}/><Button onClick={files.reload}>Retry listing</Button>
    </div> : !files.value ? <div role="status" className="library-wait loading-line">
      Retrieving your authorized files…<progress aria-label="Loading files"/>
    </div> : emptyFolder && <div className="library-empty">
      <h2>Empty files</h2>
      <p className="muted">{folder==='all' ? 'No saved files in this library yet.' : 'This folder has no saved files yet.'}</p>
    </div>}
    {(!!files.value?.length || offset>0 || filter) && <>
      {visible.length>0 && <><h2 className="library-label">Files</h2><div className="library-head"><strong>Name</strong><span>Modified</span><span>Size</span></div></>}
      {visible.map(file=><div className="library-item" key={file.id}>
        {writable && selecting ? <input type="checkbox" aria-label={'Select '+file.name} checked={selected.includes(file.id)}
          onChange={event=>setSelected(event.target.checked?[...selected,file.id]:selected.filter(id=>id!==file.id))}/> : <FileText size={20} aria-hidden="true"/>}
        <a className="break-all" href={'/v1/library/'+file.id} aria-label={'Download '+file.name}><span>{file.name}</span><Download size={18} aria-hidden="true"/>
          <small className="block muted">{file.size.toLocaleString()} bytes · {new Date(file.modified_at*1000).toLocaleDateString()}
          <span className="sr-only">Created {new Date(file.created_at*1000).toLocaleString()}
          {file.modified_at!==file.created_at && ' · Modified '+new Date(file.modified_at*1000).toLocaleString()}
          </span>{folder==='all' && file.folder_id && ' · '+(folders.value?.find(item=>item.id===file.folder_id)?.name ?? '')}</small></a>
        <span className="library-meta">{new Date(file.modified_at*1000).toLocaleDateString()}</span>
        <span className="library-meta">{file.size.toLocaleString()} B</span>
        <DocumentPreview api={api} path={'library/'+file.id} name={file.name} size={file.size}/>
        {writable && <ActionMenu label={'Manage '+file.name}>
        <Button aria-label={'Rename '+file.name} onClick={()=>setRenaming(file)}>Rename</Button>
        <Button aria-label={'Delete '+file.name} onClick={()=>setRemoving(file)}>Delete</Button></ActionMenu>}
      </div>)}
      {files.value && !visible.length && <p>No matching saved files.</p>}
      {offset>0 && <Button onClick={()=>setOffset(offset-50)}>Previous files</Button>}
      {files.value?.length===51 && <Button onClick={()=>setOffset(offset+50)}>Next files</Button>}
    </>}
    {renaming && <Modal title="Rename saved file" close={()=>setRenaming(undefined)}>
      <ActionForm action="Rename file" onSubmit={async form=>{
        await api('library/'+renaming.id,'PUT',{confirm:true,original:renaming.name,name:form.get('name')});
        setRenaming(undefined);clearFilter();setOffset(0);files.reload();
      }}><Field name="New filename"><input name="name" required maxLength={100} defaultValue={renaming.name}/></Field></ActionForm>
    </Modal>}
    {removing && <Modal title="Delete saved file" close={()=>setRemoving(undefined)}>
      <ActionForm action="Delete permanently" onSubmit={async()=>{
        await api('library/'+removing.id,'DELETE',{confirm:true});setRemoving(undefined);setSelected([]);files.reload();
      }}><p>Delete the saved copy of {removing.name}?</p></ActionForm>
    </Modal>}
  </>;
}

type WorkspaceFile = {name: string; content: string};
export function Files({api,user,initialProject}: Props & {initialProject:string}) {
  const projects = useResource<Project[]>(api,'projects');
  const [project,setProject] = useState(initialProject);
  const [selected,setSelected] = useState('');
  const [filter,setFilter] = useState('');
  const [mode,setMode] = useState<'create'|'upload'|'edit'|'delete'>();
  const scope = query({project_id:project});
  const preview = useRef<HTMLElement>(null);
  useEffect(() => {
    if (selected) preview.current?.scrollIntoView({block:'nearest'});
  }, [selected,mode]);
  const files = useResource<string[]>(api,'workspace'+scope);
  const file = useResource<WorkspaceFile>(api,selected ? 'workspace/'+encodeURIComponent(selected)+scope : '');
  const writable = user.role !== 'viewer';
  const [actions,setActions]=useState<HTMLDivElement|null>(null);
  return <Screen title="Files" action={<div className="library-actions" ref={setActions}/>}>
    <div className="file-workbench">
      <ResourceStatus resource={projects}/>
      <section className="data-panel">
        <SavedFiles api={api} key={scope} scope={scope}
          libraryName={project ? projects.value?.find(item=>item.id===project)?.name ?? 'Project' : 'Personal'} filter={filter} writable={writable} clearFilter={()=>setFilter('')}
          actions={actions}
          location={<ProjectPicker project={project} setProject={value=>{setSelected('');setFilter('');setProject(value)}} list={projects.value ?? []}/>}
          search={<label className="search-field"><Search size={18}/><input type="search" placeholder="Find a file" aria-label="Filter files" value={filter} onChange={event=>setFilter(event.target.value)}/></label>}/>
        <ResourceStatus resource={files}/>
        {(writable || !!files.value?.length) && <div className="command-row"><h2>Editable notes</h2>
          {writable && <><Button onClick={() => setMode('create')}>New file</Button><Button onClick={() => setMode('upload')}>Import text</Button></>}</div>}
        {files.value?.filter(item => item.toLowerCase().includes(filter.toLowerCase())).map(item =>
          <Button className="data-row" key={item} aria-pressed={selected===item} onClick={() => setSelected(item)}><FileText size={16}/>{item}</Button>)}
      </section>
      <section hidden={!selected} ref={preview} className="detail-panel">
        <div className="command-row"><h2>{selected}</h2><Button onClick={()=>setSelected('')}>Close preview</Button></div>
        {selected && <ResourceStatus resource={file}/>}
        {file.value ? <><div className="command-row">
          <a href={'/v1/workspace/'+encodeURIComponent(file.value.name)+query({project_id:project,download:'true'})}>Download</a>
          {writable && <><Button onClick={() => setMode('edit')}>Edit</Button><Button onClick={() => setMode('delete')}>Delete</Button></>}
          </div><pre className="file-content mono">{file.value.content}</pre></> : !selected && <p className="muted">Select a file to see its contents.</p>}</section>
    </div>
    {mode && <Modal title={mode==='delete' ? 'Delete file' : mode==='edit' ? 'Edit file' : mode==='upload' ? 'Upload file' : 'New file'} close={() => setMode(undefined)}>
      <ActionForm action={mode === 'delete' ? 'Delete permanently' : 'Save file'} onSubmit={async data => {
        if (mode === 'delete' && file.value) {
          await api('workspace/'+encodeURIComponent(file.value.name)+scope,'DELETE',{original:file.value.content,confirm:true});setSelected('');
        } else {
          const uploaded = data.get('upload');
          const name = mode === 'edit' ? file.value?.name : uploaded instanceof File ? uploaded.name : data.get('name');
          if (uploaded instanceof File && uploaded.size > 16384) throw new Error('Workspace files are limited to 16 KiB.');
          const content = uploaded instanceof File ? new TextDecoder('utf-8',{fatal:true}).decode(await uploaded.arrayBuffer()) : data.get('content');
          await api('workspace/'+encodeURIComponent(String(name))+scope,'PUT',{content,original:mode==='edit' ? file.value?.content : null,confirm:true});
          setSelected(String(name));file.reload();
        }
        files.reload();setMode(undefined);
      }}>
        {mode === 'delete' ? <p>Permanently delete {selected}?</p> : mode === 'upload' ?
          <Field name="Text file"><input type="file" name="upload" accept=".txt,.md,.csv,.json" required/></Field> :
          <>{mode === 'create' && <Field name="Filename"><input name="name" placeholder="notes.md" required maxLength={80}/></Field>}
          <Field name="File contents"><textarea name="content" rows={10} defaultValue={mode === 'edit' ? file.value?.content : ''}/></Field></>}
      </ActionForm>
    </Modal>}
  </Screen>;
}

type Provider = {model_locked?: boolean; name:string; base_url:string; model:string; enabled:boolean; has_key:boolean; profile?: ModelProfile | null};
type Capabilities = {images: boolean | null; tools: boolean | null; streaming: boolean | null};
type TokenLimits = {context_tokens?: number; input_tokens?: number; output_tokens?: number; default_output_tokens?: number};
type ModelProfile = Partial<Capabilities> & TokenLimits & {source: string; dynamic?: boolean};
type ModelDiscovery = {models: string[]; capabilities: Record<string, Capabilities>; limits?: Record<string, TokenLimits>;
  availability?: Record<string, ModelAvailability>};
const capabilityLabels = {images: 'Image input', tools: 'Tool calling', streaming: 'Streaming'} as const;
const tokenLabels = {context_tokens: 'Context window', input_tokens: 'Model input limit', output_tokens: 'Model output limit', default_output_tokens: 'Provider default output limit'} as const;

function ModelCapabilities({model, profile, discovery, atlasLimit}: {
  model: string; profile?: ModelProfile | null; discovery?: ModelDiscovery; atlasLimit?: number;
}) {
  const catalog = discovery?.capabilities[model];
  const limits: TokenLimits = {...discovery?.limits?.[model], ...profile};
  return <section className="policy-panel" aria-label="Model capabilities"><h2>Model capabilities</h2>
    {profile?.dynamic && <p className="muted">The free router chooses a model per request. Limits and available features can vary.</p>}
    {!profile && catalog && <p className="muted">Reported by the provider catalog.</p>}
    <dl className="model-capability-values">
      {(Object.keys(tokenLabels) as (keyof TokenLimits)[]).map(key => {
        const limit = limits[key];
        if (limit === undefined && !(profile?.dynamic && (key === 'context_tokens' || key === 'output_tokens'))) return null;
        return <div key={key}><dt>{tokenLabels[key]}</dt>
          <dd>{limit === undefined ? 'Varies by model' : limit.toLocaleString() + ' tokens'}</dd></div>;
      })}
      {atlasLimit !== undefined && <div><dt>Atlas output cap</dt><dd>{atlasLimit.toLocaleString()} tokens</dd></div>}
      {(Object.keys(capabilityLabels) as (keyof Capabilities)[]).map(key => {
        const documented = profile?.[key];
        let status = 'Unknown';
        if (profile?.dynamic && key !== 'streaming') status = 'Varies by model';
        else if (typeof documented === 'boolean') status = documented ? 'Supported' : 'Unsupported';
        else if (typeof catalog?.[key] === 'boolean') status = catalog[key] ? 'Listed' : 'Not listed';
        return <div key={key}><dt>{capabilityLabels[key]}</dt><dd>{status}</dd></div>;
      })}
    </dl>
    {profile?.source && <a href={profile.source} target="_blank" rel="noreferrer">Provider documentation</a>}
  </section>;
}

type Routing = {name:string; model:string; max_tokens:number; cooldown_seconds:number; sampling_supported:boolean; temperature:number | null; top_p:number | null};
type Policy = {timeout_seconds:number; retries:number; cooldown_seconds:number};
export type Overview = {activity: {day:string; requests:number; successful:number}[]; version:string; uptime_seconds:number; db_mode:string; discord:string; worker_access:string; users:number; active_jobs:number; schedules:number; providers:Routing[]; routing_policy:Policy};
const providerName = (name: string) => ({nvidia:'NVIDIA NIM',openrouter:'OpenRouter',ollama:'Ollama',gemini:'Gemini',groq:'Groq',aihorde:'AI Horde'}[name] ?? name);

type RateLimit = {
  name: string; limited_model: string | null; observed_at: number | null;
  retry_after_seconds: number | null; cooldown_seconds: number;
};

function ProviderRateLimits({api}: {api: Api}) {
  const observations = useResource<RateLimit[]>(api, 'admin/provider-limits');
  return <section className="policy-panel" aria-label="Provider rate limits">
    <div className="command-row"><h2>Provider rate limits</h2>
      <Button onClick={observations.reload}>Refresh rate limits</Button></div>
    <ResourceStatus resource={observations}/>
    {observations.value?.length === 0 && <p className="muted">Enable a provider to view observations.</p>}
    {observations.value?.every(row=>row.observed_at===null && !row.cooldown_seconds) && !!observations.value.length && <p className="muted">No rate limit observed</p>}
    {observations.value?.filter(row=>row.observed_at!==null || row.cooldown_seconds).map(observation => <div className="note-row" key={observation.name}>
      <div><strong>{providerName(observation.name)}</strong>
        {observation.observed_at === null ? <p className="muted">No rate limit observed</p> :
          <p className="muted">Rate limited on {observation.limited_model} · {new Date(observation.observed_at * 1000).toLocaleString()}</p>}
      </div>
      <div className="mono">
        {observation.observed_at !== null && <p>{observation.retry_after_seconds === null ? 'Retry-After unavailable' :
          'Provider retry wait · ' + observation.retry_after_seconds + 's'}</p>}
        <p>{observation.cooldown_seconds ? 'Atlas cooldown · ' + observation.cooldown_seconds + 's' : 'No active cooldown'}</p>
      </div>
    </div>)}
  </section>;
}

function OpenRouterQuota({api, hasKey}: {api: Api; hasKey: boolean}) {
  const [requested, setRequested] = useState(false);
  const quota = useResource<{daily_requests: Partial<Record<'limit' | 'remaining' | 'used', number>> | null}>(
    api, requested ? 'provider-setup/openrouter/free-quota' : '',
  );
  const counts = quota.value?.daily_requests;
  return <section className="policy-panel" aria-label="OpenRouter free request quota">
    <div className="command-row"><h2>OpenRouter free request quota</h2>
      <Button disabled={!hasKey} onClick={() => requested ? quota.reload() : setRequested(true)}>
        {requested ? 'Refresh OpenRouter quota' : 'Check OpenRouter quota'}
      </Button>
    </div>
    {!hasKey && <p className="muted">Save an OpenRouter API key to check its account quota.</p>}
    <p className="muted">OpenRouter reports account-wide free requests for the current UTC day. Some accounts and requests are exempt.</p>
    {requested && <ResourceStatus resource={quota} waiting="Checking OpenRouter quota…"/>}
    {quota.value && (counts ? <dl className="agent-values mt-3">
      <dt>Daily quota</dt><dd>{counts.limit?.toLocaleString() ?? 'Unavailable'}</dd>
      <dt>Requests used</dt><dd>{counts.used?.toLocaleString() ?? 'Unavailable'}</dd>
      <dt>Requests remaining</dt><dd>{counts.remaining?.toLocaleString() ?? 'Unavailable'}</dd>
    </dl> : <p className="muted">OpenRouter did not report a daily free request quota.</p>)}
  </section>;
}

export function Providers({api}: Props) {
  const providers = useResource<Provider[]>(api,'provider-setup?include_capabilities=true',0,true);
  const overview = useResource<Overview>(api,'admin/overview');
  const [editing,setEditing] = useState<Provider>();
  const [limitRevision, setLimitRevision] = useState(0);
  const [removing, setRemoving] = useState(false);
  const [notice,setNotice] = useState('');
  const [error,setError] = useState('');
  const [order,setOrder] = useState<Routing[]>([]);
  const [sampling, setSampling] = useState<Routing>();
  const [model, setModel] = useState('');
  const [manualModel, setManualModel] = useState(false);
  const [discovery, setDiscovery] = useState<ModelDiscovery>();
  const [inspecting, setInspecting] = useState<'models' | 'test'>();
  const inspection = useRef<AbortController | undefined>(undefined);
  const needsCatalogKey = (provider: Provider) => !provider.has_key &&
    !['aihorde', 'ollama', 'openrouter'].includes(provider.name);

  function openEditor(provider: Provider) {
    setEditing(provider);
    setModel(provider.model);
    setManualModel(false);
    setDiscovery(undefined);
    setError('');
    setNotice('');
    if (!needsCatalogKey(provider)) void inspect(provider.name, 'models');
  }

  useEffect(() => () => inspection.current?.abort(), []);
  function closeEditor() {
    inspection.current?.abort();
    setInspecting(undefined);
    setEditing(undefined);
    setRemoving(false);
  }
  useEffect(() => {if (overview.value) setOrder(overview.value.providers);},[overview.value]);
  async function inspect(name: string, type: 'test'|'models') {
    const controller = new AbortController();
    inspection.current?.abort();
    inspection.current = controller;
    setInspecting(type);setNotice('');setError('');
    if (type === 'models') setDiscovery(undefined);
    try {
      if (type === 'test') {
        const result = await api<{model:string}>('provider-setup/'+name+'/test','POST',undefined,controller.signal);
        if (!controller.signal.aborted) setNotice('Provider responded using '+result.model);
      } else {
        const result = await api<ModelDiscovery>('provider-setup/'+name+'/models?include_capabilities=true','GET',undefined,controller.signal);
        if (!controller.signal.aborted) {
          setDiscovery(result);setNotice('Discovered '+result.models.length+' available models.');
        }
      }
    } catch (failure) {if (!controller.signal.aborted) setError(errorText(failure));}
    finally {if (!controller.signal.aborted) setInspecting(undefined);}
  }
  const local = editing?.name === 'ollama';
  const horde = editing?.name === 'aihorde';
  const fixedModel = editing?.name !== 'openrouter' && !(horde && !editing?.model_locked);
  const hostedOptIn = editing?.name === 'gemini' || editing?.name === 'groq';
  const custom = editing?.name.startsWith('custom-');
  const catalogModels = fixedModel ? [] : discovery?.models ?? [];
  const modelChoices = horde
    ? (fixedModel ? (discovery?.models.includes(model) ? [model] : []) : catalogModels)
    : [...new Set([editing?.model ?? '', model, ...catalogModels].filter(Boolean))];
  const unavailableHordeModel = horde && Boolean(model) && !modelChoices.includes(model);
  const selectedAvailability = horde ? discovery?.availability?.[model] : undefined;
  return <Screen title="Providers">
    <ResourceStatus resource={providers}/><ResourceStatus resource={overview}/>
    {overview.value && <section className="route-overview" aria-label="Automatic routing">
      <h2>Automatic routing</h2><p className="muted">Atlas tries each available provider in order.</p>
      <ol>{overview.value.providers.map((route,i)=><li key={route.name}>
        <small>{i?'Fallback '+i:'Primary'}</small>
        <strong>{providerName(route.name)}</strong><span>{route.model}</span>
        <small>{route.cooldown_seconds>0?'Cooldown · '+route.cooldown_seconds+'s':'Enabled'}</small>
      </li>)}</ol>
      {!overview.value.providers.length && <p>No enabled routes.</p>}
    </section>}
    <div className="data-panel">
      {providers.value?.map(provider => <div className="provider-row provider-summary" key={provider.name}><Server size={18}/>
        <div><strong>{providerName(provider.name)}</strong></div>
        <span className="mono">{provider.model}</span><span className="mono muted">{provider.enabled ? 'Enabled' : 'Disabled'}</span>
        <Button onClick={() => openEditor(provider)}>Configure</Button></div>)}
    </div>
    {providers.value && <OpenRouterQuota api={api} key={'quota-' + limitRevision}
      hasKey={providers.value.some(provider => provider.name === 'openrouter' && provider.has_key)}/>}
    <ProviderRateLimits api={api} key={limitRevision}/>
    <Disclosure title="Routing and sampling"><h2>Fallback order</h2>
    {overview.value && order.length>0 ? <ActionForm action="Save routing" onSubmit={async data => {
      await api('admin/routing','PUT',{confirm:true,
        providers:order.map(route => ({name:route.name,max_tokens:Number(data.get('limit-'+route.name))})),
        policy:Object.fromEntries(['timeout_seconds','retries','cooldown_seconds'].map(key => [key,Number(data.get(key))])),
      });overview.reload();setNotice('Routing updated.');
    }}>
      {order.map((route,index) => <div className="provider-row" key={route.name}>
        <span className="mono">{index+1}</span><div>{providerName(route.name)}<p className="mono muted">{route.model}{route.cooldown_seconds>0 && ' · Cooling down'}</p></div>
        <Field name="Output limit"><input name={'limit-'+route.name} type="number" min={1} required defaultValue={route.max_tokens}/></Field>
        <div className="command-row">{([-1,1] as const).map(direction => <IconButton key={direction} label={direction===-1 ? 'Move up' : 'Move down'}
          disabled={!order[index+direction]} onClick={() => setOrder(items => {
            const next=[...items];[next[index],next[index+direction]]=[next[index+direction],next[index]];return next;
          })}>{direction===-1 ? <ArrowUp size={15}/> : <ArrowDown size={15}/>}</IconButton>)}</div>
      </div>)}
      <div className="metric-fields">{([['timeout_seconds','Timeout (seconds)',1,120],['retries','Retries',0,2],['cooldown_seconds','Cooldown (seconds)',1,600]] as const).map(([key,label,min,max]) =>
        <Field name={label} key={key}><input type="number" name={key} min={min} max={max} required defaultValue={overview.value?.routing_policy[key]}/></Field>)}</div>
    </ActionForm> : overview.value && <p className="resource-empty">Enable a configured provider to edit the sequence.</p>}
    {overview.value && <section className="policy-panel" aria-label="Model sampling">
      <h2>Model sampling</h2>
      <p className="muted">Adjust randomness on supported routes. Blank fields use the provider defaults.</p>
      <div className="command-row mt-3">
        {overview.value.providers.filter(route => route.sampling_supported).map(route =>
          <Button key={route.name} onClick={() => {setNotice('');setSampling(route);}}>Tune {providerName(route.name)}</Button>)}
      </div>
      {!overview.value.providers.some(route => route.sampling_supported) && <p className="muted">Enable a supported route to tune sampling.</p>}
    </section>}
    </Disclosure>
    {sampling && <Modal title={'Tune '+providerName(sampling.name)} close={() => setSampling(undefined)}>
      <ActionForm action="Save sampling" onSubmit={async data => {
        const number = (key: string) => data.get(key) === '' ? null : Number(data.get(key));
        await api('admin/provider-sampling/'+sampling.name,'PUT',{
          model:sampling.model, temperature:number('temperature'), top_p:number('top_p'), confirm:true,
        });
        overview.reload();setSampling(undefined);setNotice('Sampling updated.');
      }}>
        <p className="mono muted">{sampling.model}</p>
        <Field name="Temperature"><input name="temperature" type="number" min={0} max={2} step="any"
          placeholder="Provider default" defaultValue={sampling.temperature ?? ''}/></Field>
        <Field name="Top-p"><input name="top_p" type="number" min={0} max={1} step="any"
          placeholder="Provider default" defaultValue={sampling.top_p ?? ''}/></Field>
        <p className="muted">Top-p must be greater than zero. Clear both fields and save to restore defaults.</p>
      </ActionForm>
    </Modal>}
    {!editing && notice && <p role="status">{notice}</p>}
    {editing && removing && <Modal title="Remove saved provider" close={() => setRemoving(false)}>
      <ActionForm action="Remove provider" onSubmit={async () => {
        await api('provider-setup/' + editing.name, 'DELETE', {confirm: true});
        providers.reload();overview.reload();setLimitRevision(value => value + 1);closeEditor();
        setNotice('Provider credential removed.');
      }}><p>This clears the saved key and disables the route.</p></ActionForm>
    </Modal>}
    {editing && !removing && <Modal title={'Configure '+providerName(editing.name)} close={closeEditor}>
      <ActionForm action="Save provider" onSubmit={async data => {
        await api('provider-setup/'+editing.name,'PUT',{base_url:editing.base_url,model:model.trim(),key:data.get('key') || null,enabled:data.has('enabled'),confirm:true});
        providers.reload();overview.reload();setLimitRevision(value => value + 1);closeEditor();setNotice('Provider updated.');
      }}>
        <p className="mono muted">{editing.base_url}</p>
        {horde && editing.model_locked && <p className="muted">This model is set by ATLAS_AI_HORDE_MODEL.</p>}
        <div className="provider-model-field">
          <Field name="Model">{manualModel
            ? <input name="model" value={model} onChange={event => setModel(event.target.value)} required maxLength={160}/>
            : <select name="model" value={model} onChange={event => setModel(event.target.value)} required>
              {!editing.model && <option value="" disabled>{inspecting === 'models' ? 'Loading models…' : 'Choose a model'}</option>}
              {unavailableHordeModel && <option value={model} disabled>{discovery ? 'Current selection unavailable' : 'Current selection'}</option>}
              {modelChoices.map(choice => {
                const availability = discovery?.availability?.[choice];
                const detail = availability ? ' · ' + hordeAvailability(availability)
                  : discovery && !discovery.models.includes(choice) ? ' (outside live catalog)' : '';
                return <option key={choice} value={choice}>{choice + detail}</option>;
              })}
            </select>}</Field>
          {selectedAvailability && <p className="muted">{hordeAvailability(selectedAvailability)}</p>}
          {unavailableHordeModel && discovery && <p className="muted">{model} has no active chat workers.</p>}
          <div className="command-row">
            {!needsCatalogKey(editing) && <Button disabled={Boolean(inspecting)} onClick={() => void inspect(editing.name,'models')}>
              {inspecting === 'models' ? 'Loading models…' : 'Refresh models'}
            </Button>}
            {!fixedModel && <Button onClick={() => {
              if (manualModel) setModel(value => value.trim());
              setManualModel(!manualModel);
            }}>{manualModel ? 'Choose from catalog' : 'Enter model ID'}</Button>}
          </div>
          {needsCatalogKey(editing) && <p className="muted">Save an API key to load the live catalog.</p>}
        </div>
        <ModelCapabilities model={model.trim()} discovery={discovery}
          profile={editing.model === model.trim() ? editing.profile : undefined}
          atlasLimit={overview.value?.providers.find(route => route.name === editing.name && route.model === model.trim())?.max_tokens}/>
        {local ? <p className="muted">This local route uses an installed Ollama model and needs no API key.</p> :
          <Field name={horde && !editing.has_key ? "AI Horde API key" : "Replace API key"}><input name="key" type="password" autoComplete="off" maxLength={1024}/></Field>}
        <label><input name="enabled" type="checkbox" defaultChecked={editing.enabled}/> Enabled</label>
        {hostedOptIn && <p className="muted">Use a dedicated {providerName(editing.name)} key on the free plan. Atlas cannot verify the billing plan.</p>}
        {horde && <p className="muted">AI Horde sends chat context to volunteer workers. Replies arrive after queue completion.
          Use a dedicated AI Horde key, or enter 0000000000 for anonymous access.</p>}
        {custom && <p className="muted">The deployment approves this endpoint and model. Use a dedicated key.</p>}
        <div className="command-row">
          <Button disabled={(!local && !editing.has_key) || Boolean(inspecting)} onClick={() => void inspect(editing.name,'test')}>Test connection</Button>
          {(custom || hostedOptIn || horde) && editing.has_key && <Button onClick={() => setRemoving(true)}>Remove saved provider</Button>}</div>
        <ErrorNotice message={error}/>{notice && <p role="status">{notice}</p>}
      </ActionForm>
    </Modal>}
  </Screen>;
}
