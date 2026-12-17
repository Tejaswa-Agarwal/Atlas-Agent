import {ChatLibrary} from './chat-library';
import {SurfaceTitle} from './shell';
import {DocumentPreview} from './document-preview';
import { useEffect, useRef, useState } from 'react';
import { Terminal, ShieldCheck, Pencil, RefreshCw, ArrowDown, ArrowUp, Ellipsis, Download, FileText, Paperclip, SlidersHorizontal, Clock, Search, Settings2, Square, Workflow } from 'lucide-react';
import { CopyText, MessageMarkdown } from './markdown';
import { errorText, query, type Api, type Project, type Thread, type Run, type RunEvent, type Turn, type User } from './api';
import { Button, ErrorNotice, Field, IconButton, Modal } from './components';
import { ActionForm, ResourceStatus, useResource } from './management';
import type {AgentProfile, Directory} from './managed-agents';
import { ChatModelBrowser, type ChatModel } from './chat-models';

type RouteOptions = {managed?: boolean; preferred: [string | null, string | null]; choices: [string, string][]; image_support?: [string, string, boolean | null][]};
type Attachment = {id: string; name: string; size: number; processing_state?: string};
const MAX_ATTACHMENT_BYTES = 50_000_000;
const MODEL_IMAGE_BYTES = 1024 * 1024;
const FOLLOW_DISTANCE = 100;
const isImage = (name: string) => /\.(png|jpe?g)$/i.test(name);
const fileActivity: Record<string, string> = {
  index_chat_document: 'Indexing document…',
  search_chat_document: 'Searching indexed document…',
  search_chat_attachment: 'Searching attachment…',
  read_chat_attachment: 'Reading attachment…',
  read_chat_document: 'Reading document section…',
  create_chat_file: 'Generating a file…',
  append_chat_file: 'Writing a file…',
  copy_chat_text: 'Copying authorized text…',
  zip_chat_files: 'Packaging files…',
  web_search: 'Searching the web…',
  web_fetch: 'Reading a public webpage…',
  file_read: 'Reading a workspace file…',
  file_create: 'Saving a personal file…',
  file_write: 'Preparing a change for review…',
};
type JobEvent = {id:number; job:string; description:string};
type Detail = Thread & {creator: string; archived: boolean; agent?: AgentProfile};
type Task = {status: string; progress: string; paused: number; error?: string; can_control: boolean; can_retry: boolean;
  turns: number; calls: number; retries: number; turn_limit: number; call_limit: number; sections: number; timeout: number;
  model?: string; partial: number};
function titleFrom(prompt: string) {
  const first = prompt.trim().split(/\n+/)[0].replace(/^[#>* -]+/, '').replace(/\s+/g, ' ').trim();
  const text = Array.from(first || 'New chat');
  if (text.length <= 72) return text.join('');
  const prefix = text.slice(0, 71).join('');
  return (prefix.replace(/\s+\S*$/, '') || prefix) + '…';
}

export type ChatDraft = {draft:string;file?:File;agent?:string;submitted?:{runId:string;fileId:string}};

export function Chat({drafts,api, user, initialProject, initialThread, earlierHistory, historyChanged}: {
  drafts: Map<string,ChatDraft>; api: Api; user: User; initialProject: string; initialThread: string; earlierHistory: boolean; historyChanged: () => void;
}) {
  const project = initialProject;
  const thread = initialThread;
  const savedChat = Boolean(thread || earlierHistory);
  const [projects, setProjects] = useState<Project[]>([]);
  const [detail, setDetail] = useState<Detail>();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [run, setRun] = useState<Run>();
  const [output, setOutput] = useState('');
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [canStop, setCanStop] = useState(false);
  const draftKey=JSON.stringify([user.id,project,thread,earlierHistory]);
  // Only the most recent local submission is recoverable. Never persist prompts to browser storage.
  const submittedKey = JSON.stringify(['submitted',user.id]);
  const [draft,setDraft]=useState(drafts.get(draftKey)?.draft ?? '');
  const [agent,setAgent]=useState(drafts.get(draftKey)?.agent);
  const [source, setSource] = useState<number>();
  const [toolMode, setToolMode] = useState<'auto'|'on'|'off'>('auto');
  const [skill, setSkill] = useState('');
  const [background, setBackground] = useState(false);
  const [task, setTask] = useState<Task>();
  const [file, setFile] = useState<File|undefined>(drafts.get(draftKey)?.file);
  useEffect(()=>{
    drafts.delete(draftKey);
    if(draft || file) drafts.set(draftKey,{draft,file,agent});
  },[draftKey,drafts,draft,file,agent]);
  const [stored, setStored] = useState('');
  const [files, setFiles] = useState<Attachment[]>([]);
  const [savedRoutes, setRoutes] = useState<RouteOptions>();
  const [localRoute, setLocalRoute] = useState<[string, string]>();
  const [catalogModel, setCatalogModel] = useState<{provider: string; model: ChatModel}>();
  const [savingRoute, setSavingRoute] = useState(false);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [attachmentNotice, setAttachmentNotice] = useState('');
  const [settingsDirty, setSettingsDirty] = useState(false);
  const [dialog, setDialog] = useState<'settings' | 'clear' | 'delete' | 'attachments' | 'model' | 'catalog' | 'skill' | 'options'>();
  const [inspector, setInspector] = useState(false);
  const [older, setOlder] = useState(true);
  const [showLatest, setShowLatest] = useState(false);
  const [fetchingHistory, setFetchingHistory] = useState(false);
  const feed = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const uploadThread = useRef('');
  const transfer = useRef<AbortController|null>(null);
  const [percent,setPercent] = useState<number>();
  useEffect(()=>()=>transfer.current?.abort(),[]);
  const follow = useRef(true);
  const loadedScope = useRef<string | undefined>(undefined);
  const scope = {project_id: project, conversation_id: thread};
  const suffix = query(scope);
  const managementQuery = query({project_id: project});
  const approvalScope = {project, thread};
  const identity = useResource<{name: string}>(api, 'agent-settings/identity' + managementQuery);
  const directory = useResource<Directory>(api, !project && !savedChat ? 'agents' : '');
  const platformAgent = agent ?? directory.value?.default ?? 'atlas';
  const landingAgent = !project && !savedChat && !turns.length
    ? directory.value?.agents.find(agent => agent.id === platformAgent && agent.id !== 'atlas') : undefined;
  const skillAgent = detail?.agent ?? landingAgent;
  const permitted = !skillAgent || skillAgent.capabilities.includes('tools');
  const canChooseSkill = permitted && toolMode !== 'off' && !(thread && !detail);
  const skills = useResource<{id: string; description: string}[]>(api,
    canChooseSkill && (dialog==='options' || dialog==='skill' || skill) ? 'skills' + query({project_id: project, agent_id: skillAgent?.id ?? ''}) : '');
  const effectiveSkill = canChooseSkill && skills.value?.some(item => item.id === skill) ? skill : '';
  const assistantName = detail?.agent?.name ?? landingAgent?.name ?? identity.value?.name ?? 'Atlas';
  const capabilities = useResource<{image_resize: boolean; upload_limit_bytes: number}>(api, 'conversations/attachment-capabilities');
  const canResizeImages = capabilities.value?.image_resize === true;
  const uploadLimit = capabilities.value?.upload_limit_bytes ?? MAX_ATTACHMENT_BYTES;
  const displayLimit = uploadLimit % 1_000_000 === 0 ? (uploadLimit / 1_000_000) + ' MB' :
    uploadLimit.toLocaleString() + ' bytes';
  const writable = user.role !== 'viewer' && !detail?.archived;
  const defaultRoutes = useResource<RouteOptions>(api, !thread && (earlierHistory || project || directory.value || directory.error)
    ? 'conversations/route-options' + query({project_id: project, agent_id: !project && platformAgent !== 'atlas' ? platformAgent : ''}) : '');
  const routes = thread ? savedRoutes : defaultRoutes.value;
  const canSaveRoute = Boolean(thread && detail?.creator === user.id && !routes?.managed);
  const selectedRoute = localRoute ?? (routes?.preferred[0] ? routes.preferred : ['', '']);
  const active = run?.status === 'running';
  const durableRun = Boolean(run?.background || events.some(event => event.kind === 'background'));
  const latestEvents = [...events].reverse();
  const lastAttempt = latestEvents.find(event => event.kind === 'attempt');
  const runningMessage = lastAttempt?.value.startsWith('aihorde / ') ? 'Waiting for AI Horde…' : 'Running…';
  const lastTool = latestEvents.find(event => event.kind === 'tool');
  const [toolName, toolStatus] = lastTool?.value.split(' · ') ?? [];
  const toolProgress = toolName?.startsWith('skill_') ? 'Loading skill guidance…' : fileActivity[toolName] || 'Using tools…';
  const fileProgress = toolStatus === 'started' ? toolProgress : undefined;

  useEffect(() => {
    const controller = new AbortController();
    api<Project[]>('projects','GET',undefined,controller.signal)
      .then(setProjects).catch(failure => {if (!controller.signal.aborted) setError(errorText(failure));});
    return () => controller.abort();
  }, [api]);
  useEffect(() => {
    const controller = new AbortController();
    const scopeChanged = loadedScope.current !== suffix;
    setError('');
    if (scopeChanged) {
      setLoading(true); setOlder(true); setOutput(''); setEvents([]); setCanStop(false); setRun(undefined);
      setTurns([]); setDetail(undefined); setRoutes(undefined);setFiles([]);setStored('');
      follow.current = true;setShowLatest(false);
    }
    const signal = controller.signal;
    Promise.all([
      savedChat ? api<Turn[]>('session' + query({project_id: project, conversation_id: thread, include_ids: 'true'}),'GET',undefined,signal) : [],
      savedChat ? api<Run[]>('runs' + suffix,'GET',undefined,signal) : [],
      thread ? api<Detail>('conversations/' + thread + managementQuery,'GET',undefined,signal) : undefined,
      thread ? api<RouteOptions>('conversations/' + thread + '/routes' + query({project_id: project, include_capabilities: 'true'}),'GET',undefined,signal) : undefined,
      thread ? api<Attachment[]>('conversations/' + thread + '/files' + managementQuery,'GET',undefined,signal) : [],
    ]).then(([history, runs, meta, options, attachments]) => {
      if (signal.aborted) return;
      loadedScope.current = suffix;
      setTurns(current => {
        if (scopeChanged || !history.length) return history;
        return [...current.filter(turn => turn.id < history[0].id), ...history];
      });
      if (runs[0]?.status==='completed' && drafts.get(submittedKey)?.submitted?.runId===runs[0].id) drafts.delete(submittedKey);
      setRun(runs[0]); setDetail(meta); setRoutes(options);setFiles(attachments);
    }).catch(failure => {
      if (signal.aborted) return;
      loadedScope.current = undefined;
      setTurns([]); setRun(undefined); setDetail(undefined); setRoutes(undefined);setFiles([]);setStored('');
      setError(errorText(failure));
    })
      .finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [api, managementQuery, project, revision, savedChat, suffix, thread]);
  useEffect(() => {
    if (!active || !run) return;
    const controller = new AbortController();
    api<{can_stop: boolean}>('runs/' + run.id,'GET',undefined,controller.signal)
      .then(response => {if (!controller.signal.aborted) setCanStop(response.can_stop);})
      .catch(failure => {if (!controller.signal.aborted) setError(errorText(failure));});
    const stream = new EventSource('/v1/runs/' + run.id + '/stream');
    stream.addEventListener('update', ({data}: MessageEvent<string>) => {
      const event: RunEvent = JSON.parse(data);
      if (event.kind === 'attempt') setOutput('');
      if (event.kind === 'text') setOutput(value => value + event.value);
      else setEvents(value => [...value, event]);
    });
    stream.addEventListener('terminal', () => {stream.close(); setRevision(value => value + 1); historyChanged();});
    stream.addEventListener('revoked', () => {stream.close(); setRevision(value => value + 1);});
    stream.onerror = () => { if (stream.readyState === EventSource.CLOSED) setError('Disconnected from generation. Reload to reconnect.'); };
    return () => {controller.abort(); stream.close();};
  }, [active, api, historyChanged, run]);
  useEffect(() => {
    if (!run || !durableRun) {setTask(undefined); return;}
    const controller = new AbortController();
    const id = run.id;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const result = await api<{task: Task}>('runs/' + id + '/task', 'GET', undefined, controller.signal);
        if (controller.signal.aborted) return;
        setTask(result.task);
        if (active) timer = setTimeout(refresh, 1200);
      } catch (failure) {if (!controller.signal.aborted) setError(errorText(failure));}
    }
    void refresh();
    return () => {controller.abort(); clearTimeout(timer);};
  }, [active, api, durableRun, run?.id]);
  useEffect(() => {
    const viewport = feed.current;
    if (!viewport) return;
    if (follow.current) viewport.scrollTop = viewport.scrollHeight;
    else setShowLatest(viewport.scrollHeight - viewport.clientHeight - viewport.scrollTop >= FOLLOW_DISTANCE);
  }, [turns, output, run]);

  function followTranscript(viewport: HTMLDivElement) {
    follow.current = viewport.scrollHeight - viewport.clientHeight - viewport.scrollTop < FOLLOW_DISTANCE;
    setShowLatest(!follow.current);
  }

  function jumpToLatest() {
    const viewport = feed.current;
    if (!viewport) return;
    follow.current = true;
    viewport.scrollTop = viewport.scrollHeight;
    viewport.focus({preventScroll:true});
    setShowLatest(false);
  }
  function select(id: string, pid = project) {
    location.hash = 'chat' + query({project: pid, thread: id});
  }
  async function startThread(title: string) {
    const created = await api<Thread>('conversations', 'POST', {
      name: titleFrom(title),
      project_id: project || null, agent_id: project ? null : platformAgent,
    });
    uploadThread.current = created.id;
    historyChanged();
    if (localRoute?.[0] && (project || platformAgent === 'atlas')) {
      await api('conversations/' + created.id + '/routes' + managementQuery, 'PUT', {provider: localRoute[0], model: localRoute[1]});
    }
    return created.id;
  }
  async function uploadFile(upload: File, title: string) {
    let target = thread || uploadThread.current;
    if (!target) target = await startThread(title);
    const controller = new AbortController();
    transfer.current = controller;
    setPercent(0);
    try {
      const saved = await api<Attachment>('conversations/' + target + '/files' +
        query({project_id: project, name: upload.name}), 'POST', upload,controller.signal,setPercent);
      setFiles(current => [...current, saved]);
      setFile(undefined);
      return {saved, target};
    } finally {
      transfer.current=null;
      setPercent(undefined);
    }
  }
  async function saveAttachment() {
    if (!file || sending) return;
    setSending(true); setError(''); setAttachmentNotice('');
    try {
      const {saved, target} = await uploadFile(file, file.name);
      setAttachmentNotice(saved.name + ' saved to this conversation.');
      if (target !== thread && !draft.trim()) select(target);
    } catch (failure) {setError(errorText(failure));}
    finally {setSending(false);}
  }
  async function send(prompt = draft, sourceTurn = source, existing = stored, upload: File | null | undefined = file) {
    if (!prompt.trim() || sending || active || loading || savingRoute || (!project && !savedChat && !directory.value && !directory.error)) return;
    const attachment = upload ?? files.find(item => item.id === existing);
    if (attachment && isImage(attachment.name) && attachment.size > MODEL_IMAGE_BYTES && !canResizeImages) return;
    setSending(true); setError(''); setAttachmentNotice('');
    try {
      let fileId = existing;
      let target = thread || (sourceTurn === undefined ? uploadThread.current : '');
      if (upload) {
        const result = await uploadFile(upload, prompt);
        target = result.target;
        fileId = result.saved.id;
        setStored(fileId);
      } else if (!target && !earlierHistory) {
        target = await startThread(prompt);
      }
      const started = await api<{id: string; background?: boolean}>('runs','POST',{
        prompt: prompt.trim(), project_id: project || null, conversation_id: target || null,
        ...(effectiveSkill ? {skill_id: effectiveSkill} : {}),
        use_tools: permitted && toolMode !== 'off' && (toolMode === 'on' || Boolean(effectiveSkill || fileId) ||
          /\b(search|research|look up|browse|read|fetch|calculate|compute|analy[sz]e|convert|generate|create|save|export|index|edit|update|summari[sz]e|workspace|spreadsheet|document|pdf|file|chart|csv|download)\b/i.test(prompt)), wait_for_approval: true, execution: earlierHistory ? 'interactive' : background ? 'background' : 'auto',
        file_id: fileId || null, source_turn: target === thread ? sourceTurn ?? null : null,
        ...(localRoute ? {route: {provider: localRoute[0], model: localRoute[1]}} : {}),
      });
      setSkill('');
      drafts.set(submittedKey,{draft:prompt,submitted:{runId:started.id,fileId}});
      if (target !== thread) {select(target); return;}
      follow.current = true; setOutput(''); setEvents([]); setCanStop(false);
      drafts.delete(draftKey); setRun({...started, status: 'running', prompt}); setDraft(''); setSource(undefined); setFile(undefined);setStored('');setBackground(false);
    } catch (failure) { setError(errorText(failure)); }
    finally { setSending(false); }
  }
  async function control(action: 'pause' | 'resume' | 'retry') {
    if (!run) return;
    try {
      await api('runs/' + run.id + '/task/' + action, 'POST');
      if (action === 'retry') {setOutput(''); setEvents([]); setRevision(value => value + 1);}
      else setTask((await api<{task: Task}>('runs/' + run.id + '/task')).task);
      setError('');
    } catch (failure) {setError(errorText(failure));}
  }
  async function earlier() {
    if (!turns.length || fetchingHistory) return;
    const first = turns[0].id;
    const viewport = feed.current;
    const fromBottom = viewport ? viewport.scrollHeight - viewport.scrollTop : 0;
    setFetchingHistory(true);setError('');
    try {
      const history = await api<Turn[]>('session'+query({...scope,before:String(first),include_ids:'true'}));
      follow.current = false;
      setTurns(current => current[0]?.id === first ? [...history,...current] : current);
      setOlder(history.length>=15);
      requestAnimationFrame(() => {if (viewport?.isConnected) viewport.scrollTop=viewport.scrollHeight-fromBottom;});
    } catch (failure) {setError(errorText(failure));}
    finally {setFetchingHistory(false);}
  }
  async function applyRoute(provider: string, model: string) {
    if (!canSaveRoute) {
      setLocalRoute(routes?.preferred[0] === provider && routes.preferred[1] === model ? undefined : [provider, model]);
      setError('');
      return;
    }
    setSavingRoute(true);
    try {
      await api('conversations/' + thread + '/routes' + managementQuery,'PUT',{provider,model});
      setRoutes(current => current && {...current,preferred: [provider,model]});
      setError('');
    } finally {setSavingRoute(false);}
  }
  function routeChange(value: string) {
    if (value === 'custom') {setDialog('model'); return;}
    const [provider, model] = JSON.parse(value) as [string, string];
    void applyRoute(provider, model).catch(failure => setError(errorText(failure)));
  }
  const approvals = useResource<{id:string}[]>(api,user.role==='viewer'?'':'write-proposals',
    events.filter(event=>event.kind==='approval').length+(active?0:1));
  const title = detail?.name ?? (project ? projects.find(item => item.id === project)?.name ?? 'Project chat' : earlierHistory ? 'Earlier chats' : 'Chat');
  const selectedAttachment = file ?? files.find(item => item.id === stored);
  const attachmentName = selectedAttachment?.name;
  const imageAttached = Boolean(attachmentName && isImage(attachmentName));
  const largeAttachment = (selectedAttachment?.size ?? 0) > MODEL_IMAGE_BYTES;
  const oversizedImage = imageAttached && largeAttachment && !canResizeImages;
  const staticImageSupport = routes?.image_support?.find(
    ([name, model]) => name === selectedRoute[0] && model === selectedRoute[1],
  )?.[2];
  const selectedImageSupport = staticImageSupport ?? (catalogModel?.provider === selectedRoute[0]
    && catalogModel.model.id === selectedRoute[1] ? catalogModel.model.images : undefined);
  const extraRoutes = [routes?.preferred, selectedRoute].filter((pair, index, all) =>
    pair?.[0] && pair[1] && !routes?.choices.some(choice => choice[0] === pair[0] && choice[1] === pair[1])
    && !all.slice(0, index).some(other => other?.[0] === pair[0] && other?.[1] === pair[1]));
  const routeBusy = active || sending || loading || savingRoute;
  const interrupted = run && !active && run.status!=='completed';
  const previous = drafts.get(submittedKey);
  const recover = interrupted && previous?.submitted?.runId===run.id ? previous : undefined;
  const recoverFile = recover?.submitted?.fileId;
  const canRestore = writable && recover && !durableRun && !draft && !file && !stored && !routeBusy &&
    (!recoverFile || files.some(item=>item.id===recoverFile));
  const composer = writable && <form className="composer chat-compose" onSubmit={event => {event.preventDefault(); void send();}}>
    <div className="chat-compose__field"><textarea aria-label="Message" placeholder={`Message ${assistantName}…`} ref={input} value={draft}
      onChange={event => setDraft(event.target.value)} maxLength={16000}
      onKeyDown={event => {if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {event.preventDefault(); event.currentTarget.form?.requestSubmit();}}}/></div>
    <div className="composer-actions chat-compose__actions">
      <IconButton label="Attachments" disabled={loading || sending || (!project && !savedChat && !directory.value && !directory.error)} onClick={() => setDialog('attachments')}><Paperclip size={17}/></IconButton>
      {(permitted || !earlierHistory) && <Button className="tool-toggle" aria-label="Chat options" aria-pressed={background || !!effectiveSkill || toolMode!=='auto'} title="Chat options" aria-haspopup="dialog"
        onClick={() => setDialog('options')}><SlidersHorizontal size={19}/><span>{background ? 'Background' : effectiveSkill || (toolMode==='off' ? 'Tools off' : 'Options')}</span></Button>}
      {!project && !savedChat && directory.value ?
        <select className="agent-picker" aria-label="Choose assistant" value={platformAgent}
          disabled={routeBusy || !!uploadThread.current} onChange={event=>{
            setAgent(event.target.value);setSkill('');setLocalRoute(undefined);setToolMode('auto');
          }}>
          {directory.value.agents.map(item=><option key={item.id} value={item.id} disabled={item.paused || item.available===false}>{item.name}</option>)}
        </select> :
        <a className="agent-picker" href="#agent-directory" title="Assistant details">{assistantName}</a>}
      {routes ? <select aria-label="Inference route" title={canSaveRoute ? 'Conversation route' : 'Route for your messages in this chat'}
        disabled={routeBusy} value={JSON.stringify(selectedRoute)} onChange={event => routeChange(event.target.value)}>
        <option value={'["",""]'}>{routes.managed ? 'Default' : 'Auto'}</option>
        {extraRoutes.map(pair => <option key={JSON.stringify(pair)} value={JSON.stringify(pair)}>{pair?.[1]}</option>)}
        {routes.choices.map(pair => <option key={JSON.stringify(pair)} value={JSON.stringify(pair)}>
          {routes.choices.some(other => other[0] !== pair[0] && other[1] === pair[1]) ? pair[1] + ' · ' + pair[0] : pair[1]}
        </option>)}
        {canSaveRoute && routes.choices.some(([provider])=>provider==='openrouter') && <option value="custom">Custom free OpenRouter model…</option>}
      </select>
        : <span className="route-label">Automatic route</span>}
      {Boolean(routes?.choices.length) && <IconButton label="Browse models" disabled={routeBusy}
        aria-haspopup="dialog" onClick={() => setDialog('catalog')}><Search size={16}/></IconButton>}
      {active ? <IconButton label="Stop generation" className="primary ml-auto chat-send-btn" disabled={!canStop}
        onClick={() => api('runs/' + run.id,'DELETE').catch(failure => setError(errorText(failure)))}><Square size={14}/></IconButton>
        : <IconButton label="Send message" type="submit" className="primary ml-auto chat-send-btn" disabled={sending || loading || savingRoute || !draft.trim() || oversizedImage || detail?.agent?.paused || (!project && !savedChat && !directory.value && !directory.error)}><ArrowUp size={17}/></IconButton>}
    </div>
    {oversizedImage && <p className="muted" role="status">Save this image for download. Model analysis accepts images up to 1 MiB.</p>}
    {imageAttached && largeAttachment && canResizeImages &&
      <p className="muted" role="status">Atlas prepares a smaller image for the model and keeps the original.</p>}
    {attachmentName && /\.(docx|xlsx|pptx|zip|pdf)$/i.test(attachmentName) &&
      <p className="muted" role="status">{(detail?.agent ?? landingAgent) && !(detail?.agent ?? landingAgent)?.capabilities.includes('tools') ? 'This agent stores the original for download.' :
        'The original is retained. Ask Atlas to index and read the document.'}</p>}
    {!imageAttached && largeAttachment && attachmentName && !/\.(docx|xlsx|pptx|zip|pdf)$/i.test(attachmentName) && <p className="muted" role="status">The initial model input includes the first 64 KiB. Ask Atlas to search or read more from the file.</p>}
    {percent!==undefined && <div className="command-row">
      <span className="muted" role="status">{percent===100?'Saving attachment…':'Uploading attachment · '+percent+'%'}</span>
      {percent<100 && <Button type="button" onClick={()=>transfer.current?.abort()}>Cancel upload</Button>}
    </div>}
    {attachmentNotice && <p className="muted" role="status">{attachmentNotice}</p>}
    {imageAttached && !oversizedImage && selectedImageSupport === false && !error &&
      <p className="error" role="status">The selected model cannot accept images.</p>}
    {(file || stored) && <div className="mono attachment-name">{attachmentName}
      {file && <Button disabled={sending} onClick={() => void saveAttachment()}>Save to chat</Button>}
      <Button disabled={sending} onClick={() => {setFile(undefined);setStored('');}}>Remove attachment</Button></div>}
  </form>;

  return <div className="chat">
    <SurfaceTitle><div className="session-bar chat-header">
      <div className="session-identification">
        {turns.length || active ? <h1 className="session-name">{title}</h1> : <span className="session-name">{title}</span>}
        {detail?.archived && <span className="session-archive">Archived</span>}
      </div>
      <div><a href={'#tools'+query({...approvalScope,earlier:earlierHistory?'1':''})} aria-label="Pending actions" title="Pending actions" className="pending-link" data-pending={!!approvals.value?.length}><Clock size={19}/></a>
      {((detail?.creator===user.id && user.role!=='viewer') || (earlierHistory && !project && writable)) &&
        <IconButton label={detail ? "Conversation settings" : "Clear history"} disabled={!detail && active} onClick={() => {setSettingsDirty(false);setDialog(detail ? 'settings' : 'clear');}}><Settings2 size={16}/></IconButton>}
      {savedChat && <IconButton label="Execution inspector" aria-pressed={inspector} onClick={() => setInspector(!inspector)}><Workflow size={16}/></IconButton>}</div>
    </div></SurfaceTitle>
    <div className={inspector ? 'chat-body with-inspector' : 'chat-body'}>
      <section className="chat-center">
        <ErrorNotice message={error}/>
        {loading ? <div className="loading-feed" role="status">Loading conversation…</div> :
          turns.length || active || interrupted ? <>
            <div className="feed chat-thread" ref={feed} role="region" aria-label="Conversation transcript" tabIndex={-1}
              onScroll={event => followTranscript(event.currentTarget)}>
              {older && turns.length>=15 && <Button onClick={() => void earlier()} disabled={fetchingHistory}>Load earlier messages</Button>}
              {turns.flatMap(turn => [
                <div className="chat-group user" key={turn.id + 'user'}><div className="chat-group-messages"><div className="chat-bubble user-message">{turn.prompt}
                  {turn.file_id && <a href={'/v1/conversations/' + thread + '/files/' + turn.file_id + managementQuery}>Download attachment</a>}
                </div>{writable && turn.author === user.id && <div className="message-actions"><IconButton label="Edit and resend" onClick={() => {setSource(turn.id);setFile(undefined);setStored(turn.file_id ?? '');setDraft(turn.prompt);input.current?.focus();}}><Pencil size={15}/></IconButton>
                    <IconButton label="Regenerate" disabled={active || sending} onClick={() => void send(turn.prompt,turn.id,turn.file_id ?? '',null)}><RefreshCw size={15}/></IconButton></div>}
                </div></div>,
                <div className="assistant-message chat-group assistant" key={turn.id + 'assistant'}><div className="chat-group-messages"><span className="speaker"><Terminal aria-hidden="true" size={16}/>{assistantName}</span><div className="chat-bubble"><MessageMarkdown>{turn.reply}</MessageMarkdown></div>
                  {turn.run_id && turn.artifacts?.map(item =>
                    <Artifact key={item.id} run={turn.run_id!} item={item} api={api} project={Boolean(project)}
                      writable={writable} revise={thread && !routeBusy && !stored && !file && source===undefined &&
                        (!detail?.agent || detail.agent.capabilities.includes('tools')) ? attachment=>{
                          setFiles(previous=>[...previous.filter(value=>value.id!==attachment.id),attachment]);
                          setStored(attachment.id);
                          setToolMode('on');
                          setDraft(previous=>previous || 'Revise the attached file and return a new version. Changes: ');
                          input.current?.focus();
                        } : undefined}/>)}
                  {run && run.id === turn.run_id && !active && <><InlineApprovals onChange={approvals.reload} api={api} runId={run.id} revision={events.length} writable={user.role !== 'viewer'}/>
                    {(run.warning || task?.progress === 'Completed with warnings') && <p role="status">Completed with warnings. See execution details.</p>}</>}
                  <div className="message-actions"><CopyText compact label="Copy response" text={turn.reply}/></div>
                  {turn.run_id && <RunDetails api={api} id={turn.run_id} scope={approvalScope}/>}</div></div>,
              ])}
              {active && <>
                <div className="chat-group user"><div className="chat-group-messages"><div className="chat-bubble user-message">{run.prompt}</div></div></div>
                <div className="assistant-message chat-group assistant">
                  <div className="chat-group-messages"><span className="speaker"><Terminal aria-hidden="true" size={16}/>{assistantName}</span><div className="chat-bubble streaming" aria-busy="true">{output ? <MessageMarkdown>{output}</MessageMarkdown> : <span role="status">{durableRun ? task?.progress ?? 'Queued' : fileProgress || runningMessage}</span>}</div>
                    {output && fileProgress && <p className="muted" role="status">{fileProgress}</p>}
                    {task && <TaskProgress task={task} runId={run.id} control={control} active/>}
                    {events.some(event => event.kind === 'approval') && <InlineApprovals onChange={approvals.reload} api={api} runId={run.id} revision={events.length} writable={user.role !== 'viewer'}/>}</div>
                </div></>}
              {interrupted && <>
                {recover && <div className="chat-group user"><div className="chat-group-messages">
                  <div className="chat-bubble user-message">{recover.draft}</div>
                </div></div>}
                <div className="chat-group assistant"><div className="chat-group-messages interrupted-response">
                  <span className="speaker">{assistantName}</span>
                  <p role="status" className={run.status==='cancelled' ? 'stopped-response' : 'failed-response'}>
                    {run.error || 'Generation ' + run.status}
                  </p>
                  {task && <TaskProgress task={task} runId={run.id} control={control} active={false}/>}
                  <RunDetails key={run.id} api={api} id={run.id} scope={approvalScope} showPartial/>
                  {canRestore && run.status==='failed' && Boolean(routes?.choices.length) &&
                    <Button onClick={()=>setDialog('catalog')}>Choose model</Button>}
                </div></div>
              </>}
            </div>
            {showLatest && <div className="chat-latest-control"><Button onClick={jumpToLatest}>
              <ArrowDown size={15} aria-hidden="true"/>Jump to latest
            </Button></div>}
            <div className="pinned-composer">
              {canRestore && <Button className="primary restore-draft" onClick={()=>{
                setSource(undefined);setStored(recoverFile || '');setDraft(recover.draft);input.current?.focus();
              }}>Restore draft</Button>}
              {composer}
            </div>
          </> : <div className="empty-chat"><div className="welcome"><h1>{writable ? 'What can I help with?' : 'No messages yet'}</h1>
            {writable && <p className="muted">{project ? title : 'Private chat'}　·　{assistantName}</p>}
            {writable && !draft && !file && !stored && <div className="suggestions">
              {['Summarize a document','Plan a project'].map(text =>
                <Button key={text} onClick={() => {setDraft(text + ': ');input.current?.focus();}}>{text}</Button>)}
            </div>}</div>
            {composer}
          </div>}
      </section>
      {inspector && <aside className="inspector"><div><h2>Execution inspector</h2><Button onClick={() => setInspector(false)}>Close</Button></div>
        <a className="button" href={'#agents' + query({project})}>Assistant settings</a>
        {run ? <><p className="mono muted">{run.status}</p>{events.map(event => <p key={event.id} className="mono">{event.kind} · {event.value}</p>)}{events.some(event => event.kind==='approval') && <a className="button" href={'#tools'+query({run:run.id,...approvalScope})}>Review workspace approvals</a>}{!active && <RunDetails api={api} id={run.id} scope={approvalScope}/>}</>
          : <p className="muted">Run activity will appear here.</p>}<JobActivity api={api}/></aside>}
    </div>
    {dialog==='options' && <Modal editor="Chat" title={permitted ? "Tool preferences" : "Chat options"} close={() => setDialog(undefined)}>
      <div className="stack">
        {permitted && <>
          <p className="muted">Automatic matching respects your permissions.</p>
          <div role="group" aria-label="Tool selection">
            {([['auto','Automatic'], ['on','Always offer permitted tools'], ['off','Disable tools for this chat']] as const).map(([value, label]) =>
              <Button className="chat-model-choice" key={value} disabled={active || sending}
                aria-pressed={toolMode===value} onClick={()=>{setToolMode(value);setSkill('');}}>
                {label}{toolMode===value ? <small className="muted">Selected</small> : '›'}
              </Button>)}
          </div>
          <ErrorNotice message={skills.error}/>
          {canChooseSkill && Boolean(skills.value?.length) && <Button className="chat-model-choice" disabled={active || sending}
            onClick={() => setDialog('skill')}>Choose a skill <span>{effectiveSkill || '›'}</span></Button>}
          {toolMode!=='off' && <div className="hy-caution">Protected operations still need approval.</div>}
        </>}
        {!earlierHistory && <label className="account-checkbox"><input type="checkbox" checked={background}
          disabled={active || sending} onChange={event => setBackground(event.target.checked)}/> Run in background</label>}
        <Button className="primary" onClick={() => setDialog(undefined)}>Done</Button>
      </div>
    </Modal>}
    {dialog==='attachments' && <Modal editor="Chat" title="Attachments" close={() => setDialog(undefined)}>
      <div className="stack">
        <p className="muted">Add a file from your device or reuse a saved attachment.</p>
        <label className="hy-file-source">Upload from device <span aria-hidden="true">›</span>
          <input aria-label="Attach file" type="file" accept=".txt,.md,.csv,.tsv,.xml,.json,.py,.js,.ts,.jsx,.tsx,.go,.rs,.java,.sql,.yaml,.yml,.toml,.html,.css,.sh,.c,.cpp,.h,.docx,.xlsx,.pptx,.zip,.pdf,.png,.jpeg,.jpg" onChange={event=>{
          const upload=event.target.files?.[0];
          if (!upload) return;
          if (upload.size > uploadLimit) {
            setError('Maximum attachment size is ' + displayLimit + '.');
            setDialog(undefined);
            return;
          }
          setError('');setAttachmentNotice('');setFile(upload);setStored('');
          setDialog(undefined);
        }}/></label>
        <small className="muted">Documents, ZIP, PNG or JPEG up to {displayLimit}</small>
        <ChatLibrary key={project+':'+thread} api={api} project={project} limit={uploadLimit} attach={upload=>{
          setFile(upload);setStored('');setError('');setAttachmentNotice('');setDialog(undefined);
        }}/>
        <strong>This conversation</strong>
        {!files.length && <p className="muted">No saved attachments in this conversation.</p>}
        {files.map(item=><div className="command-row" key={item.id}>
          <div><a href={'/v1/conversations/'+(thread || uploadThread.current)+'/files/'+item.id+managementQuery}>{item.name}</a>
            {item.processing_state && <p className="muted">{item.processing_state}</p>}</div>
          {isImage(item.name) && item.size > MODEL_IMAGE_BYTES && !canResizeImages ?
            <span className="muted">Download only</span> :
            <Button aria-label={'Use '+item.name} onClick={()=>{setFile(undefined);setStored(item.id);setDialog(undefined);}}>Use</Button>}
        </div>)}
        {selectedAttachment && <Button className="chat-model-choice" disabled={sending} onClick={()=>{
          setFile(undefined);setStored('');setDialog(undefined);
        }}>Remove attachment <span>›</span></Button>}
      </div>
    </Modal>}
    {dialog==='skill' && <Modal editor="Chat" title="Choose skill" close={()=>setDialog(undefined)}>
      <div className="stack">
        <p className="muted">Use a granted skill or let Atlas choose.</p>
        <ErrorNotice message={skills.error}/>
        <div>
          {[{id:'', description:''}, ...(canChooseSkill ? skills.value ?? [] : [])].map(item =>
            <Button className="chat-model-choice" key={item.id} disabled={active || sending || !canChooseSkill}
              title={item.description} aria-pressed={effectiveSkill===item.id} onClick={()=>setSkill(item.id)}>
              <span>{item.id || 'Match automatically'}</span>
              {effectiveSkill===item.id ? <small className="muted">Selected</small> : '›'}
            </Button>)}
        </div>
        <Button className="primary" onClick={()=>setDialog(undefined)}>Done</Button>
      </div>
    </Modal>}
    {dialog==='catalog' && <ChatModelBrowser api={api} selected={selectedRoute} close={() => setDialog(undefined)}
      path={'conversations/model-catalog' + query({...scope, agent_id: !thread && !project && platformAgent !== 'atlas' ? platformAgent : ''})}
      reset={async () => {
        await applyRoute('', '');
        setCatalogModel(undefined);
        setDialog(undefined);
      }}
      managed={Boolean(routes?.managed)}
      onSelect={async (provider, model) => {
        await applyRoute(provider, model.id);
        setCatalogModel({provider, model});
        setDialog(undefined);
      }}/>}
    {dialog==='model' && <Modal editor="Chat" title="Custom model" close={()=>setDialog(undefined)}>
      <p className="muted">Choose a supported free OpenRouter model.</p>
      <ActionForm action="Use model" onSubmit={async data=>{
        const model=String(data.get('model')).trim();
        await api('conversations/'+thread+'/routes'+managementQuery,'PUT',{provider:'openrouter',model});
        setRoutes(current=>current&&({...current,preferred:['openrouter',model]}));setDialog(undefined);
      }}>
        <Field name="Model identifier"><input name="model" placeholder="provider/model:free" maxLength={160} required/></Field>
        <div className="hy-caution">Provider availability and quotas apply.</div>
      </ActionForm>
    </Modal>}
    {dialog === 'settings' && detail && <Modal key="settings" editor="Chat" title="Conversation settings" close={() => setDialog(undefined)}>
      <p className="muted">{detail.name} · {project ? projects.find(item=>item.id===project)?.name || 'Project' : 'Private'}</p>
      <ActionForm action="Save changes" onSubmit={async data => {
        await api('conversations/'+thread,'PUT',{name:data.get('name'),archived:data.has('archive'),confirm:true});
        setDialog(undefined);setRevision(value=>value+1);historyChanged();
      }}>
        <Field name="Title"><input required maxLength={100} name="name" defaultValue={detail.name}
          onChange={()=>setSettingsDirty(true)}/></Field>
        <div className="hy-chat-settings">
          {!settingsDirty && <>
            <a className="button chat-model-choice" href="#agent-directory">Assistant · {assistantName} <span>›</span></a>
            {writable && Boolean(routes?.choices.length) && <Button className="chat-model-choice" disabled={routeBusy}
              onClick={()=>setDialog('catalog')}>Model <span>›</span></Button>}
            {writable && permitted && <Button className="chat-model-choice" onClick={()=>setDialog('options')}>Tool preferences <span>›</span></Button>}
            <Button className="chat-model-choice" onClick={()=>{setDialog(undefined);setInspector(true);}}>Execution history <span>›</span></Button>
          </>}
          <label className="account-checkbox">Archive conversation<input type="checkbox" name="archive"
            defaultChecked={detail.archived} onChange={()=>setSettingsDirty(true)}/></label>
          {settingsDirty ? <p className="muted">Save changes before opening other settings.</p> :
            <Button className="chat-model-choice" disabled={active} onClick={()=>setDialog('delete')}>
              {project ? 'Delete conversation' : 'Clear or delete'} <span>›</span>
            </Button>}
        </div>
      </ActionForm></Modal>}
    {dialog === 'delete' && detail && <Modal key="delete" editor="Chat" title="Delete conversation" close={() => setDialog(undefined)}>
      <p className="muted">Review the conversation before deleting it.</p>
      <ActionForm action="Delete chat" onSubmit={async () => {
        await api('conversations/'+thread,'DELETE',{confirm:true});historyChanged();select('');
      }}>
        <div className="hy-caution">Deleting {detail.name} cannot be undone.</div>
        <div>
          <p className="hy-scope">Scope <span className="muted">{project ? projects.find(item=>item.id===project)?.name || 'Shared project' : 'Private'}</span></p>
          {!project && <Button className="chat-model-choice" disabled={active} onClick={()=>setDialog('clear')}>Clear messages only <span>›</span></Button>}
          <Button className="chat-model-choice" onClick={()=>setDialog(undefined)}>Cancel <span>›</span></Button>
        </div>
      </ActionForm></Modal>}
    {dialog === 'clear' && <Modal title="Clear history" close={() => setDialog(undefined)}>
      <ActionForm action="Clear permanently" onSubmit={async () => {
        await api('conversations/clear-history' + query({conversation_id:thread}), 'POST', {confirm:true});
        historyChanged(); setDialog(undefined); setRevision(value => value + 1);
        if (!thread) select('');
      }}><p>{thread ? 'Remove all messages and attachments from this chat?' :
        'Remove your earlier private chat history, including messages from connected clients?'}</p><p>Saved memories remain in Memory.</p></ActionForm>
    </Modal>}
  </div>;
}

function TaskProgress({task, runId, control, active}: {task: Task; runId: string; control: (action: 'pause' | 'resume' | 'retry') => Promise<void>; active: boolean}) {
  return <section className="task-progress" aria-label="Background task">
    {active && <>
      <span>Background task{task.sections > 0 && ' · ' + task.sections + ' saved sections'}</span>
      {task.can_control && (task.status === 'queued' || task.status === 'running') &&
        <Button onClick={() => void control(task.paused ? 'resume' : 'pause')}>{task.paused ? 'Resume task' : 'Pause task'}</Button>}
    </>}
    {!active && task.status === 'failed' && (task.sections > 0 || task.partial !== 0) && <p>Partial progress was saved.</p>}
    {task.can_retry && <Button onClick={() => void control('retry')}>Retry from checkpoint</Button>}
    <details><summary>Task limits and progress</summary>
      <p>{task.turns} of {task.turn_limit} model turns · {task.calls} of {task.call_limit} tool calls</p>
      <p>{task.timeout}s active time limit · {task.retries} retries{task.model && ' · ' + task.model}</p>
      {task.sections > 0 && <a href={'/v1/runs/' + runId + '/task/draft'}>Download saved draft</a>}
    </details>
  </section>;
}

type Review = {id: string; name: string; content: string; original_content: string | null; status: string; kind?: 'file' | 'tool'; reusable?: boolean};

function InlineApprovals({api, runId, revision, writable, onChange}: {onChange:()=>void; api: Api; runId: string; revision: number; writable: boolean}) {
  const pending = useResource<(Pick<Review, 'id' | 'name' | 'kind'> & {project_id:string|null;expires:number})[]>(api, 'write-proposals' + query({request_id: runId}), revision);
  const [selected, setSelected] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const review = useResource<Review>(api, selected ? 'write-proposals/' + selected : '');
  const expires = pending.value?.reduce((earliest,item)=>Math.min(earliest,item.expires),Infinity);
  useEffect(()=>{
    if (!expires || !Number.isFinite(expires)) return;
    const timer = window.setTimeout(()=>{
      pending.reload();
      onChange();
    },Math.min(2147483647,Math.max(30000,expires*1000-Date.now()+250)));
    return ()=>window.clearTimeout(timer);
  },[expires,pending.value]);
  async function decide(id:string, approve: boolean, remember = false) {
    if (busy || !writable) return;
    const proposal=pending.value?.find(item=>item.id===id);
    if (!proposal) return;
    if (approve && (id!==selected || review.value?.status!=='pending')) return;
    setBusy(true); setError('');
    try {
      await api('write-proposals/' + id + '/decision', 'POST', {approve, remember, confirm: true});
      const subject = proposal.kind === 'tool' ? 'Operation' : 'Change';
      setNotice(remember ? 'Exact operation approved for 24 hours.' : subject + (approve ? ' approved.' : ' denied.'));
      setSelected('');
    } catch (failure) {setError(errorText(failure));setSelected('');}
    finally {setBusy(false);pending.reload();onChange();}
  }
  if (!pending.value?.length && !notice && !pending.error && !error) return null;
  return <section className="chat-approval" aria-label="Task approval">
    <ErrorNotice message={pending.error || error}/>
    {pending.error && <Button onClick={pending.reload}>Refresh requests</Button>}
    {notice && <p role="status">{notice}</p>}
    {pending.value?.map(item => {
      const expanded=selected===item.id;
      const tool=item.kind==='tool';
      const ready=expanded && review.value?.status==='pending';
      function inspect() {setSelected(item.id);setError('');setNotice('');}
      return <div className="decision-card" key={item.id}>
        <strong><ShieldCheck size={20} aria-hidden="true"/>{tool ? 'Allow this operation?' : item.project_id ? 'Save to the shared project?' : 'Save to your workspace?'}</strong>
        <p className="muted">{item.name} · {item.project_id ? 'Project scope' : 'Personal scope'}</p>
        {expanded && <div className="chat-approval__review">
          <ResourceStatus resource={review}/>
          {review.error && <Button onClick={review.reload}>Retry details</Button>}
          {review.value && <>
            {review.value.original_content !== null && <><h3>Original</h3><pre>{review.value.original_content}</pre></>}
            <h3>{tool ? 'Requested operation' : review.value.original_content === null ? 'New file' : 'Proposed change'}</h3><pre>{review.value.content}</pre>
            {!ready && <p role="status">This request is no longer pending.</p>}
            {writable && ready && review.value.reusable && <Button disabled={busy} onClick={() => void decide(item.id,true,true)}>Approve exact call for 24 hours</Button>}
          </>}
        </div>}
        <div className="decision-actions">
          <Button aria-expanded={expanded} disabled={busy} onClick={()=>expanded ? setSelected('') : inspect()}>{expanded?'Hide details':'Details'}</Button>
          {writable && <>
            <Button disabled={busy || (expanded && !!review.value && !ready)} onClick={()=>void decide(item.id,false)}>Deny</Button>
            <Button className="primary" disabled={busy || (expanded && !ready)} onClick={()=>ready ? void decide(item.id,true) : inspect()}>{expanded?'Approve once':'Review & approve'}</Button>
          </>}
        </div>
      </div>;
    })}
  </section>;
}

function RunDetails({api,id,scope,showPartial}: {api: Api; id: string; scope: {project:string;thread:string}; showPartial?: boolean}) {
  const [events,setEvents] = useState<RunEvent[]>([]);
  const [error,setError] = useState('');
  const [partial,setPartial] = useState('');
  async function load() {
    try {
      let after = 0;
      const collected: RunEvent[] = [];
      let output = '';
      let previousOutput = '';
      for (;;) {
        const result = await api<{events: RunEvent[]}>('runs/'+id+query({after:String(after)}));
        collected.push(...result.events.filter(event => event.kind !== 'text'));
        if (showPartial) for (const event of result.events) {
          if (event.kind === 'attempt') {previousOutput = output || previousOutput; output = '';}
          if (event.kind === 'text') output += event.value;
        }
        if (result.events.length < 128) break;
        after = result.events[result.events.length-1].id;
      }
      setEvents(collected);
      setPartial(output || previousOutput);
    } catch (failure) {setError(errorText(failure));}
  }
  return <details onToggle={event => {if (event.currentTarget.open) void load();}}><summary>Execution details</summary>
    <ErrorNotice message={error}/>{events.map(event => <p key={event.id} className="mono">{event.kind} · {event.value}</p>)}
    {partial && <><h3>Partial response</h3><MessageMarkdown>{partial}</MessageMarkdown></>}
    {events.some(event => event.kind==='approval') && <a className="button" href={'#tools'+query({run:id,...scope})}>Review workspace approvals</a>}
  </details>;
}


function JobActivity({api}: {api: Api}) {
  const [open,setOpen]=useState(false);
  const [items,setItems]=useState<JobEvent[]>([]);
  const [error,setError]=useState('');
  const cursor=useRef(0);
  useEffect(() => {
    if(!open)return;
    const controller=new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const batch=await api<JobEvent[]>('job-events'+query({after:String(cursor.current)}),'GET',undefined,controller.signal);
        if(controller.signal.aborted)return;
        if(batch.length){
          cursor.current=batch[batch.length-1].id;
          setItems(current=>[...current,...batch].slice(-50));
        }
        setError('');
      } catch(failure) {
        if(!controller.signal.aborted)setError(errorText(failure));
      }
      if(!controller.signal.aborted)timer=setTimeout(poll,1500);
    }
    void poll();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[api,open]);
  return <details onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>My job activity</summary>
    <ErrorNotice message={error}/>
    {!items.length&&!error&&<p className="muted">No job activity yet.</p>}
    {items.map(item=><p className="mono" key={item.id}>{item.job.slice(0,8)} · {item.description}</p>)}
  </details>;
}

function Artifact({run,item,api,writable,project,revise}:{
  run:string;item:NonNullable<Turn['artifacts']>[number];api:Api;writable:boolean;project:boolean;
  revise?: (attachment:Attachment)=>void;
}) {
  const [actions,setActions] = useState(false);
  const [busy,setBusy] = useState(false);
  const [saved,setSaved] = useState(false);
  const [failure,setFailure] = useState('');
  async function copy(action:'save'|'revise') {
    setBusy(true);setFailure('');
    try {
      const result=await api<Attachment>('runs/'+run+'/artifacts/'+item.id+'/'+action,'POST',{confirm:true});
      if (action==='save') setSaved(true);
      else {setActions(false);revise?.(result);}
    } catch (reason) {setFailure(errorText(reason));}
    finally {setBusy(false);}
  }
  const href = '/v1/runs/'+run+'/artifacts/'+item.id;
  const format = item.name.split('.').pop()?.toUpperCase() ?? 'FILE';
  const [open,setOpen] = useState(false);
  const [preview,setPreview] = useState('');
  const [error,setError] = useState('');
  const readable = item.size<=262144 && ['TXT','MD','CSV','TSV','JSON','YAML','YML','XML','HTML'].includes(format);
  useEffect(()=>{
    if (!open || !readable) return;
    const controller = new AbortController();
    setError('');
    setPreview('');
    fetch(href,{signal:controller.signal,cache:'no-store'}).then(async response=>{
      if (!response.ok || Number(response.headers.get('Content-Length'))!==item.size)
        throw new Error('Preview unavailable. Reopen the conversation and try again.');
      const value = await response.text();
      if (!controller.signal.aborted) setPreview(value || 'Empty file');
    }).catch(reason=>{if (!controller.signal.aborted) setError(errorText(reason));});
    return ()=>controller.abort();
  },[open,readable,href,item.size]);
  return <div className="chat-artifact">
    <span className="file-glyph"><FileText size={21} aria-hidden="true"/></span>
    <span>{item.name}<small>{format} · {item.size.toLocaleString()} bytes{item.version>1 && ' · v'+item.version}</small></span>
    {writable && <IconButton label={'File actions for '+item.name} onClick={()=>setActions(true)}><Ellipsis size={18}/></IconButton>}
    {actions && <Modal title={item.name} close={()=>setActions(false)}>
      <ErrorNotice message={failure}/>
      <p>{project?'Project members can access this copy.':'Only you can access this copy.'} Saved copies survive chat deletion.</p>
      <div className="command-row">
        <Button disabled={busy} onClick={()=>void copy('save')}>{project?'Save to project files':'Save to personal files'}</Button>
        {revise && <Button disabled={busy} onClick={()=>void copy('revise')}>Revise in chat</Button>}
      </div>
      {saved && <p role="status">Saved to Files</p>}
    </Modal>}
    <DocumentPreview api={api} path={href.slice(4)} name={item.name} size={item.size}/>
    {readable && <Button onClick={()=>setOpen(true)}>Preview</Button>}
    <a href={href} aria-label={'Download '+item.name} title="Download"><Download size={19}/></a>
    {open && <Modal preview title={item.name} close={()=>setOpen(false)}>
      {error ? <ErrorNotice message={error}/> : preview ? <pre className="artifact-preview">{preview}</pre> : <p role="status">Loading…</p>}
    </Modal>}
  </div>;
}
