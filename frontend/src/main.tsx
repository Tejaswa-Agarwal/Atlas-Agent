import { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Bot, Folder, FolderOpen, List, Menu, MessageSquare, Network, Search, Settings, User as UserIcon } from 'lucide-react';
import { Access } from './access';
import { Chat } from './chat';
import { Brand, Button, ErrorNotice, IconButton, Modal } from './components';
import { client, errorText, type Session } from './api';
import '@fontsource-variable/geist/wght.css';
import '@fontsource-variable/jetbrains-mono/wght.css';
import './styles.css';

const pages = [
  ['chat', 'Chat', MessageSquare], ['projects', 'Projects', Folder], ['files', 'Files', FolderOpen],
  ['agents', 'Agents', Bot], ['automations', 'Automations', Network], ['account', 'Settings', Settings],
] as const;

function App() {
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState('');
  const [theme, setTheme] = useState(() => localStorage.getItem('atlas.appearance') || 'system');
  const [page, setPage] = useState(() => location.hash.slice(1).split('?')[0] || 'chat');
  const [drawer, setDrawer] = useState(false);
  const [search, setSearch] = useState(false);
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
  const label = pages.find(([id]) => page === id)?.[1] ?? 'Workspace';
  return <div className="shell">
    <aside className={drawer ? 'rail open' : 'rail'}>
      <div className="rail-brand"><Brand/></div>
      <nav aria-label="Workspace"><small>Workspace</small>{pages.filter(([id]) => id !== 'account').map(([id, name, Icon]) =>
        <Button key={id} title={name} aria-current={id === page ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={16}/><span>{name}</span></Button>)}</nav>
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
      {page === 'chat' ? <Chat api={api} user={user} status={status}/> : page === 'account' ?
        <section className="settings-page"><h1>Account Settings</h1><p className="muted">Signed in as {user.role}</p>
          <h2>Appearance</h2><div className="segments">{['system','light','dark'].map(mode => <Button key={mode} aria-pressed={theme === mode} onClick={() => setTheme(mode)}>{mode}</Button>)}</div>
          <ErrorNotice message={error}/><Button onClick={() => api('browser/logout','POST').then(() => setSession({setup: false,user: null})).catch(failure => setError(errorText(failure)))}>Sign out</Button>
          <a href="/dashboard/">Open current console</a>
        </section> : <section className="settings-page"><h1>{label}</h1><p className="muted">This screen is pending migration.</p><a href="/dashboard/">Open current console</a></section>}
    </main>
    <nav className="bottom-nav" aria-label="Mobile workspace">{pages.filter(([id]) => ['chat','projects','agents','account'].includes(id)).map(([id, name, Icon]) =>
      <Button key={id} aria-current={id === page ? 'page' : undefined} onClick={() => navigate(id)}><Icon size={18}/>{name}</Button>)}</nav>
    {search && <Modal title="Search workspace" close={() => setSearch(false)}>{pages.map(([id,name,Icon]) =>
      <Button key={id} onClick={() => navigate(id)}><Icon size={16}/>{name}</Button>)}<a href="/dashboard/"><List size={16}/>Current console</a></Modal>}
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
