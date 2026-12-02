import { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Bot, Folder, FolderOpen, List, Menu, MessageSquare, Network, Search, Settings, Server, Brain, Cable, Shield, Users, Activity, User as UserIcon } from 'lucide-react';
import { Access } from './access';
import { Chat } from './chat';
import { Files, Projects, Providers, Screen } from './management';
import { Approvals, Automations, Infrastructure, Integrations, Memory, Team } from './operations';
import { Brand, Button, ErrorNotice, IconButton, Modal } from './components';
import { client, errorText, query, type Session } from './api';
import '@fontsource-variable/geist/wght.css';
import '@fontsource-variable/jetbrains-mono/wght.css';
import './styles.css';

const pages = [
  ['chat', 'Chat', MessageSquare], ['projects', 'Projects', Folder], ['files', 'Files', FolderOpen],
  ['agents', 'Agents', Bot], ['automations', 'Automations', Network], ['providers', 'Model Providers', Server], ['memory', 'Memory', Brain],
  ['tools', 'Tools & Approvals', Shield], ['integrations', 'Integrations', Cable], ['team', 'Team', Users],
  ['infrastructure', 'Infrastructure', Activity], ['account', 'Settings', Settings],
] as const;

function App() {
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState('');
  const [theme, setTheme] = useState(() => localStorage.getItem('atlas.appearance') || 'system');
  const [page, setPage] = useState(() => location.hash.slice(1).split('?')[0] || 'chat');
  const [drawer, setDrawer] = useState(false);
  const [search, setSearch] = useState(false);
  const [command, setCommand] = useState('');
  const [status, setStatus] = useState('');
  const [invite] = useState(() => new URLSearchParams(location.hash.slice(1)).get('invite') ?? '');
  const api = useMemo(() => client(session?.csrf), [session?.csrf]);
  useEffect(() => {
    client()<Session>('browser/state').then(setSession).catch(failure => setError(errorText(failure)));
    if (invite) history.replaceState(null, '', location.pathname);
  }, [invite]);
  useEffect(() => {
    const preference = matchMedia('(prefers-color-scheme: light)');
    function update() { document.documentElement.dataset.theme = theme === 'system' ? (preference.matches ? 'light' : 'dark') : theme; }
    update(); preference.addEventListener('change', update);
    localStorage.setItem('atlas.appearance', theme);
    return () => preference.removeEventListener('change', update);
  }, [theme]);
  useEffect(() => {
    const change = () => setPage(location.hash.slice(1) || 'chat');
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  useEffect(() => {
    if (!session?.user) return;
    const controller = new AbortController();
    Promise.all([fetch('/health', {signal: controller.signal}), fetch('/openapi.json', {signal: controller.signal})])
      .then(async ([health, schema]) => {
        const version = schema.ok ? (await schema.json()).info?.version : '';
        setStatus(health.ok ? `Runtime Atlas${version ? ' Core ' + version : ''}` : 'Controller unavailable');
      }).catch(() => { if (!controller.signal.aborted) setStatus('Controller unavailable'); });
    return () => controller.abort();
  }, [session?.user]);
  useEffect(() => {
    const command = (event: KeyboardEvent) => {
      if (session?.user && (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault(); setSearch(true);
      }
    };
    window.addEventListener('keydown', command);
    return () => window.removeEventListener('keydown', command);
  }, [session?.user]);
  if (!session) return <div className="boot"><Brand/><ErrorNotice message={error}/>{!error && <span role="status">Loading workspace…</span>}</div>;
  if (!session.user) return <Access setup={session.setup} invite={invite} signedIn={state => {location.hash = 'chat'; setSession(state);}}/>;
  const user = session.user;
  function navigate(target: string) {location.hash = target; setPage(target); setDrawer(false); setSearch(false);}
  const admin=['admin','owner'].includes(user.role);
  const visiblePages=pages.filter(([id])=>admin||!['providers','team','infrastructure'].includes(id));
  const params=new URLSearchParams(page.split('?')[1]);
  const screen=page.split('?')[0];
  const settingsPages = visiblePages.filter(([id])=>['account','providers','memory','tools','integrations','team','infrastructure'].includes(id));
  const inSettings = settingsPages.some(([id]) => id===screen);
  const label = visiblePages.find(([id]) => screen === id)?.[1] ?? 'Workspace';
  return <div className="shell">
    <aside className={drawer ? 'rail open' : 'rail'}>
      <div className="rail-brand"><Brand/></div>
      <nav aria-label="Workspace"><small>Workspace</small>{visiblePages.filter(([id]) => ['chat','projects','files','agents','automations'].includes(id)).map(([id, name, Icon]) =>
        <Button key={id} title={name} aria-current={id === screen ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={16}/><span>{name}</span></Button>)}</nav>
      <Button className="rail-settings" title="Settings" onClick={() => navigate('account')}><Settings size={16}/><span>Settings</span></Button>
    </aside>
    {drawer && <button className="scrim" aria-label="Close navigation" onClick={() => setDrawer(false)}/>}
    <main className="workspace">
      <header className="topbar">
        <div className="breadcrumbs"><IconButton className="mobile-only" label="Menu" onClick={() => setDrawer(!drawer)}><Menu size={18}/></IconButton>
        <span>Atlas</span><span>/</span><span>{label}</span></div>
        <div className="toolbar"><Button className="search" onClick={() => setSearch(true)}><Search size={14}/><span>Search or command…</span><kbd>⌘K</kbd></Button>
        <IconButton className="profile" label="Account settings" onClick={() => navigate('account')}><UserIcon size={16}/></IconButton></div>
      </header>
      <div className={inSettings ? 'view settings-view' : 'view'}>
      {inSettings && <nav className="settings-rail" aria-label="Configuration">
        <span className="mono muted">Configuration</span>
        {settingsPages.map(([id,name,Icon]) => <Button key={id} aria-current={screen===id ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={15}/>{name}</Button>)}
      </nav>}
      {screen === 'chat' ? <Chat key={page} api={api} user={user} status={status} initialProject={params.get('project') ?? ''} initialThread={params.get('thread') ?? ''}/> :
       screen === 'projects' ? <Projects api={api} user={user} openChat={(project,thread) => navigate('chat?'+new URLSearchParams({project,thread:thread ?? ''}))}/> :
       screen === 'files' ? <Files api={api} user={user}/> :
       screen === 'providers' && admin ? <Providers api={api} user={user}/> :
       screen === 'memory' ? <Memory api={api} user={user}/> :
       screen === 'tools' ? <Approvals key={page} api={api} user={user} requestId={params.get('run') ?? undefined} returnTo={'#chat'+query({project:params.get('project') ?? '',thread:params.get('thread') ?? ''})}/> :
       screen === 'automations' ? <Automations api={api} user={user}/> :
       screen === 'integrations' ? <Integrations api={api} user={user}/> :
       screen === 'team' && admin ? <Team api={api} user={user}/> :
       screen === 'infrastructure' && admin ? <Infrastructure api={api} user={user}/> :
       screen === 'agents' ? <Screen title="Agent Configuration" description="Agent identity and behavior.">
         <div className="split-view"><section className="detail-panel"><h2>Identity & Persona</h2><p className="muted">Persistent personality and instructions are unavailable.</p></section>
         <section className="detail-panel"><h2>Tool access</h2><p className="muted">Tool use can be enabled per message in Chat.</p><Button onClick={() => navigate('tools')}>Review approvals</Button></section></div>
       </Screen> : screen === 'account' ?
        <Screen title="Account Settings" description="Manage your Atlas session and appearance.">
          <div className="account-layout">
            <section className="account-primary">
              <div className="account-identity"><span className="account-avatar"><UserIcon size={21}/></span>
                <div><strong>Current operator</strong><p className="mono muted">{user.id}</p></div>
                <span className="mono account-role">{user.role}</span>
              </div>
              <section className="policy-panel"><h2>CLI &amp; Personal Access Tokens</h2>
                <p className="muted">Personal token management is unavailable.</p></section>
              <section className="policy-panel"><h2>Hardware Security Keys &amp; WebAuthn</h2>
                <p className="muted">Security key registration is unavailable.</p></section>
            </section>
            <section className="account-options">
              <div className="policy-panel"><h2>Appearance</h2><p className="muted">Choose a theme for this browser.</p>
                <div className="segments">{['system','light','dark'].map(mode => <Button key={mode} aria-pressed={theme === mode} onClick={() => setTheme(mode)}>{mode}</Button>)}</div>
              </div>
              <div className="policy-panel"><h2>Browser Session</h2><ErrorNotice message={error}/>
                <Button onClick={() => api('browser/logout','POST').then(() => setSession({setup: false,user: null})).catch(failure => setError(errorText(failure)))}>Sign out</Button>
                <a className="button" href="/dashboard/">Open current console</a>
              </div>
            </section>
          </div>
        </Screen> : <section className="settings-page"><h1>{label}</h1><p className="muted">This screen is pending migration.</p><a href="/dashboard/">Open current console</a></section>}
      </div>
    </main>
    <nav className="bottom-nav" aria-label="Mobile workspace">{pages.filter(([id]) => ['chat','projects','agents','account'].includes(id)).map(([id, name, Icon]) =>
      <Button key={id} aria-current={id === screen ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={18}/>{name}</Button>)}</nav>
    {search && <Modal title="Search workspace" close={() => {setSearch(false);setCommand('');}}>
      <label className="search-field"><Search size={15}/><input autoFocus aria-label="Find a page" placeholder="Find a page…" value={command}
        onChange={event => setCommand(event.target.value)}/></label>
      {visiblePages.filter(([,name])=>name.toLowerCase().includes(command.trim().toLowerCase())).map(([id,name,Icon]) =>
      <Button key={id} onClick={() => {navigate(id);setCommand('');}}><Icon size={16}/>{name}</Button>)}
      <a className="button" href="/dashboard/"><List size={16}/>Current console</a>
    </Modal>}
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
