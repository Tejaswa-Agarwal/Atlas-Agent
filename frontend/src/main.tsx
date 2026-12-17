import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Search } from 'lucide-react';
import { Access } from './access';
import { Chat } from './chat';
import { ChatHistory } from './chat-history';
import { Files, Projects, Providers, useResource } from './management';
import { Brand, Button, ErrorNotice, Modal } from './components';
import { client, errorText, query, type Session } from './api';
import '@fontsource/instrument-sans/latin-400.css';
import '@fontsource/instrument-sans/latin-600.css';
import '@fontsource-variable/jetbrains-mono/wght.css';
import { Shell } from './shell';
import { palettes, parseThemeSelection, resolveTheme, themeModes, type ThemeName, type ThemeMode } from './clawui/theme';
import { availableDestinations, findDestinations, isKnownDestination } from './navigation';
import './styles.css';
import './surfaces.css';
import './hybrid.css';

const AgentDocuments = lazy(() => import('./agent-documents').then(module => ({default: module.AgentDocuments})));
const AgentDirectory = lazy(() => import('./managed-agents').then(module => ({default: module.AgentDirectory})));
const Cognition = lazy(() => import('./cognition'));
const ManageAgents = lazy(() => import('./managed-agents').then(module => ({default: module.ManageAgents})));
const Agents = lazy(() => import('./agents').then(module => ({default: module.Agents})));
const Approvals = lazy(() => import('./operations').then(module => ({default: module.Approvals})));
const Automations = lazy(() => import('./operations').then(module => ({default: module.Automations})));
const Infrastructure = lazy(() => import('./operations').then(module => ({default: module.Infrastructure})));
const AccountSettings = lazy(() => import('./account').then(module => ({default: module.AccountSettings})));
const Integrations = lazy(() => import('./operations').then(module => ({default: module.Integrations})));
const Memory = lazy(() => import('./operations').then(module => ({default: module.Memory})));
const Administration = lazy(() => import('./operations').then(module => ({default: module.Administration})));
const Team = lazy(() => import('./operations').then(module => ({default: module.Team})));

function App() {
  const [drafts] = useState(()=>new Map<string,import('./chat').ChatDraft>());
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState('');
  const [theme, setTheme] = useState<ThemeMode>(() => parseThemeSelection(null, localStorage.getItem('atlas.appearance')).mode);
  const [palette, setPalette] = useState<ThemeName>(() => parseThemeSelection(localStorage.getItem('atlas.palette'), null).name);
  const [page, setPage] = useState(() => location.hash.slice(1) || 'chat');
  const [search, setSearch] = useState(false);
  const [command, setCommand] = useState('');
  const [selection, setSelection] = useState(0);
  const [historyRevision, setHistoryRevision] = useState(0);
  const refreshHistory = useCallback(() => setHistoryRevision(value => value + 1), []);
  const [invite,setInvite] = useState(() => new URLSearchParams(location.hash.slice(1)).get('invite') ?? '');
  const [recovery,setRecovery] = useState(() => new URLSearchParams(location.hash.slice(1)).get('reset') ?? '');
  const [enrollment,setEnrollment] = useState(() => new URLSearchParams(location.hash.slice(1)).get('register') ?? '');
  const [verification,setVerification] = useState(() => new URLSearchParams(location.hash.slice(1)).get('verify') ?? '');
  const api = useMemo(() => client(session?.csrf), [session?.csrf]);
  const profile=useResource<{name:string}>(api,session?.user?'account':'',page.startsWith('account')?1:0);
  useEffect(() => {
    client()<Session>('browser/state').then(setSession).catch(failure => setError(errorText(failure)));
  }, []);
  useEffect(() => {
    if (invite || recovery || verification || enrollment) { history.replaceState(null, '', location.pathname); setPage('chat'); }
  }, [invite,recovery,verification,enrollment]);
  useEffect(() => {
    const preference = matchMedia('(prefers-color-scheme: light)');
    function update() {
      const resolved = resolveTheme(palette, theme);
      document.documentElement.dataset.theme = resolved.palette;
      document.documentElement.dataset.themeMode = resolved.appearance;
    }
    update(); preference.addEventListener('change', update);
    localStorage.setItem('atlas.appearance', theme);
    localStorage.setItem('atlas.palette', palette);
    return () => preference.removeEventListener('change', update);
  }, [theme, palette]);
  useEffect(() => {
    const change = () => {
      const hash = location.hash.slice(1);
      const intent = new URLSearchParams(hash);
      const reset = intent.get('reset');
      const verify = intent.get('verify');
      if (reset) setRecovery(reset);
      else if (verify) setVerification(verify);
      else if (intent.get('register')) setEnrollment(intent.get('register')!);
      else setPage(hash || 'chat');
    };
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  useEffect(() => {
    const command = (event: KeyboardEvent) => {
      if (session?.user && (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k' && !document.querySelector('.shell--nav-drawer-open')) {
        event.preventDefault(); setSearch(true);
      }
    };
    window.addEventListener('keydown', command);
    return () => window.removeEventListener('keydown', command);
  }, [session?.user]);
  if (!session) return <div className="boot"><Brand/><ErrorNotice message={error}/>{!error && <span role="status">Loading workspace…</span>}</div>;
  function signedOut() {
    drafts.clear();
    setSession({setup:false,user:null});
    client()<Session>('browser/state').then(setSession).catch(failure=>setError(errorText(failure)));
  }
  if (!session.user || recovery || verification || enrollment) return <Access setup={session.setup} invite={invite} recovery={recovery}
    verification={verification} enrollment={enrollment} publicRegistration={Boolean(session.registration)}
    verified={() => setVerification('')}
    recovered={() => {setRecovery('');signedOut();}} signedIn={value => {setSession(value);setInvite('');setRecovery('');setEnrollment('');}}/>;
  const user = session.user;
  function closeSearch() {setSearch(false);setCommand('');setSelection(0);}
  function navigate(target: string) {location.hash = target;setPage(target);closeSearch();}
  const visiblePages = availableDestinations(user.role);
  const params = new URLSearchParams(page.split('?')[1]);
  const historyMode = params.get('history');
  const screen = visiblePages.find(item => item.id === page.split('?')[0])?.id;
  const matches = findDestinations(visiblePages,command,user.role);
  const label = visiblePages.find(item => item.id === screen)?.label ?? 'Workspace';
  const groups = [...new Set(visiblePages.map(item => item.group))].map(group => ({
    label:group, items:visiblePages.filter(item => item.group === group && !['cognition','tools','agent-directory'].includes(item.id)),
  }));
  return <>
    <Shell key={user.id} displayName={profile.value?.name} role={user.role} active={screen ?? ''} title={label} groups={groups} version={session.version}
      navigate={navigate} search={() => setSearch(true)}
      history={open => <ChatHistory activePage={historyMode ? '' : screen} key={params.get('project') ?? ''} api={api} project={params.get('project') ?? ''}
        thread={params.get('thread') ?? ''} earlier={params.get('earlier') === '1'} writable={user.role !== 'viewer'} revision={historyRevision} open={open}/> }>
      <div className="view" data-screen={screen}>
      <Suspense fallback={<div className="loading-feed" role="status">Loading {label}…</div>}>
      {screen === 'chat' && (historyMode==='history'||historyMode==='archive') ?
        <ChatHistory key={page} mode={historyMode} api={api} project={params.get('project') ?? ''}
          restored={refreshHistory} initialScope={params.get('scope')==='private'?'':params.get('scope') ?? undefined}
          thread={params.get('thread') ?? ''} earlier={params.get('earlier')==='1'}
          writable={user.role!=='viewer'} revision={historyRevision} open={navigate}/> :
       screen === 'chat' ? <Chat drafts={drafts} key={page} api={api} user={user} initialProject={params.get('project') ?? ''} initialThread={params.get('thread') ?? ''}
        earlierHistory={params.get('earlier') === '1'} historyChanged={refreshHistory}/> :
       screen === 'projects' ? <Projects api={api} user={user} openChat={(project,thread) => navigate('chat?'+new URLSearchParams({project,thread:thread ?? ''}))}/> :
       screen === 'files' ? <Files key={page} api={api} user={user} initialProject={params.get("project") ?? ""}/> :
       screen === 'providers' ? <Providers api={api} user={user}/> :
       screen === 'memory' ? <Memory api={api} user={user}/> :
       screen === 'tools' ? <Approvals key={page} api={api} user={user} requestId={params.get('run') ?? undefined} returnTo={'#chat'+query({project:params.get('project') ?? '',thread:params.get('thread') ?? '',earlier:params.get('earlier')==='1'?'1':''})}/> :
       screen === 'automations' ? <Automations api={api} user={user}/> :
       screen === 'integrations' ? <Integrations api={api} user={user} section={params.get('section') ?? ''}/> :
       screen === 'administration' ? <Administration api={api} user={user}/> :
       screen === 'team' ? <Team key={page} api={api} user={user} invite={params.get('invite')==='1'}/> :
       screen === 'infrastructure' ? <Infrastructure api={api} user={user}/> :
       screen === 'agent-directory' ? <AgentDirectory api={api} user={user} open={thread => navigate('chat'+query({thread}))}/> :
       screen === 'cognition' ? <Cognition api={api}/> :
       screen === 'manage-agents' ? <ManageAgents api={api}/> :
       screen === 'agent-documents' ? <AgentDocuments api={api}/> :
       screen === 'agents' ? <Agents key={page} api={api} initialProject={params.get('scope') === 'installation' ? 'installation' : params.get('project') ?? ''} approvals={() => navigate('tools')}/> : screen === 'account' ?
        <AccountSettings api={api} user={user} section={params.get('section') ?? ''}
          signedOut={signedOut} preferences={
            <section className="policy-panel"><h2>Appearance</h2>
              <div className="appearance-choices">{themeModes.map(mode => <Button data-mode={mode} key={mode} aria-pressed={theme === mode} onClick={() => setTheme(mode)}><span className="theme-sample" aria-hidden="true"/>{mode}</Button>)}</div>
              <h3>Palette</h3>
              <div className="palette-choices" role="group" aria-label="Palette">
                {Object.entries(palettes).map(([value,name])=><Button key={value} aria-pressed={palette===value}
                  onClick={()=>setPalette(parseThemeSelection(value,null).name)}>{name}</Button>)}
              </div>
            </section>
          }/> : isKnownDestination(page.split('?')[0]) ?
          <section className="hy-denied" aria-labelledby="denied-title">
            <a href="#chat">‹ Chat</a>
            <h1 id="denied-title">Access denied</h1>
            <p role="alert">You don’t have access. No protected data is shown.</p>
            <div>Return to the workspace or ask an owner about access.</div>
            <Button className="primary" onClick={() => navigate('chat')}>Back to chat</Button>
          </section> : <section className="settings-page"><h1>Page unavailable</h1><Button onClick={() => navigate('chat')}>Return to chat</Button></section>}
      </Suspense>
      </div>
    </Shell>
    {search && <Modal title="Search workspace" close={closeSearch}>
      <label className="search-field"><Search size={16} aria-hidden="true"/><input autoFocus role="combobox" aria-label="Find a page"
        aria-expanded={Boolean(matches.length)} aria-controls="workspace-search-results" aria-autocomplete="list"
        aria-activedescendant={matches[selection] ? 'workspace-result-' + matches[selection].id : undefined}
        placeholder="Find a page or feature…" value={command} onChange={event => {setCommand(event.target.value);setSelection(0);}}
        onKeyDown={event => {
          if (!matches.length || event.nativeEvent.isComposing) return;
          if (event.key === 'Enter') {event.preventDefault();navigate(matches[selection].target);}
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            const offset = event.key === 'ArrowDown' ? 1 : -1;
            const next = (selection + offset + matches.length) % matches.length;
            setSelection(next);
            document.getElementById('workspace-result-' + matches[next].id)?.scrollIntoView({block:'nearest'});
          }
        }}/></label>
      {!matches.length && <p className="muted" role="status">No matching pages.</p>}
      <div id="workspace-search-results" className="workspace-search-results" role="listbox" aria-label="Matching pages" hidden={!matches.length}>
        {matches.map(({id,label,description,Icon,target},index) =>
          <div key={id} id={'workspace-result-' + id} role="option" aria-selected={index === selection}
            className="workspace-search-option" onClick={() => navigate(target)}>
            <Icon size={18} aria-hidden="true"/><div><strong>{label}</strong><small>{description}</small></div>
          </div>)}
      </div>
    </Modal>}
  </>;
}

createRoot(document.getElementById('root')!).render(<App/>);
