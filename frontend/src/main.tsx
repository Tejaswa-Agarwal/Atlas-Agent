import { lazy, Suspense, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Bot, Folder, FolderOpen, MessageSquare, Network, Search, Settings, Server, Brain, Cable, Shield, Users, Activity, User as UserIcon } from 'lucide-react';
import { Access } from './access';
import { Chat } from './chat';
import { Files, Projects, Providers, Screen } from './management';
import { Brand, Button, ErrorNotice, Modal } from './components';
import { client, errorText, query, type Session } from './api';
import '@fontsource-variable/geist/wght.css';
import '@fontsource-variable/jetbrains-mono/wght.css';
import { Shell } from './shell';
import { palettes, parseThemeSelection, resolveTheme, themeModes, type ThemeName, type ThemeMode } from './clawui/theme';
import type { NavigationItem } from './clawui/shell';
import './styles.css';

const AgentDocuments = lazy(() => import('./agent-documents').then(module => ({default: module.AgentDocuments})));
const AgentDirectory = lazy(() => import('./managed-agents').then(module => ({default: module.AgentDirectory})));
const Cognition = lazy(() => import('./cognition'));
const ManageAgents = lazy(() => import('./managed-agents').then(module => ({default: module.ManageAgents})));
const Agents = lazy(() => import('./agents').then(module => ({default: module.Agents})));
const Approvals = lazy(() => import('./operations').then(module => ({default: module.Approvals})));
const Automations = lazy(() => import('./operations').then(module => ({default: module.Automations})));
const Infrastructure = lazy(() => import('./operations').then(module => ({default: module.Infrastructure})));
const DiscordAccountLink = lazy(() => import('./operations').then(module => ({default: module.DiscordAccountLink})));
const Integrations = lazy(() => import('./operations').then(module => ({default: module.Integrations})));
const Memory = lazy(() => import('./operations').then(module => ({default: module.Memory})));
const Team = lazy(() => import('./operations').then(module => ({default: module.Team})));

const pages = [
  ['chat', 'Chat', MessageSquare], ['projects', 'Projects', Folder], ['files', 'Files', FolderOpen],
  ['agent-directory', 'Agent Directory', Bot], ['manage-agents', 'Manage Agents', Bot], ['cognition', 'Cognition', Brain], ['agents', 'Assistant Settings', Bot], ['agent-documents', 'Agent Documents', FolderOpen], ['automations', 'Automations', Network], ['providers', 'Model Providers', Server], ['memory', 'Memory', Brain],
  ['tools', 'Approvals', Shield], ['integrations', 'Integrations', Cable], ['team', 'Team', Users],
  ['infrastructure', 'Infrastructure', Activity], ['account', 'Settings', Settings],
] as const;

const navigation: Record<string, Record<string, NavigationItem['icon']>> = {
  Workspace: {chat: 'messageSquare', projects: 'folder', files: 'fileText', memory: 'brain'},
  Assistant: {'agent-directory': 'terminal', 'manage-agents': 'wrench', cognition: 'brain', agents: 'settings', 'agent-documents': 'fileText'},
  Workflows: {automations: 'zap', tools: 'wrench'},
  Settings: {providers: 'radio', integrations: 'link', team: 'globe', infrastructure: 'barChart', account: 'settings'},
};

function App() {
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState('');
  const [theme, setTheme] = useState<ThemeMode>(() => parseThemeSelection(null, localStorage.getItem('atlas.appearance')).mode);
  const [palette, setPalette] = useState<ThemeName>(() => parseThemeSelection(localStorage.getItem('atlas.palette'), null).name);
  const [page, setPage] = useState(() => location.hash.slice(1) || 'chat');
  const [search, setSearch] = useState(false);
  const [command, setCommand] = useState('');
  const [healthy, setHealthy] = useState<boolean | null>(null);
  const [invite] = useState(() => new URLSearchParams(location.hash.slice(1)).get('invite') ?? '');
  const api = useMemo(() => client(session?.csrf), [session?.csrf]);
  useEffect(() => {
    client()<Session>('browser/state').then(setSession).catch(failure => setError(errorText(failure)));
    if (invite) { history.replaceState(null, '', location.pathname); setPage('chat'); }
  }, [invite]);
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
    const change = () => setPage(location.hash.slice(1) || 'chat');
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  useEffect(() => {
    if (!session?.user) return;
    const controller = new AbortController();
    setHealthy(null);
    fetch('/health', {signal: controller.signal})
      .then(response => setHealthy(response.ok))
      .catch(() => {if (!controller.signal.aborted) setHealthy(false);});
    return () => controller.abort();
  }, [session?.user]);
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
  if (!session.user) return <Access setup={session.setup} invite={invite} signedIn={setSession}/>;
  const user = session.user;
  function navigate(target: string) {location.hash = target; setPage(target); setSearch(false); setCommand('');}
  const admin=['admin','owner'].includes(user.role);
  const visiblePages=pages.filter(([id])=>['agent-documents', 'manage-agents', 'cognition'].includes(id) ? user.role === 'owner' :
    admin || !['providers','team','infrastructure'].includes(id));
  const params=new URLSearchParams(page.split('?')[1]);
  const screen=page.split('?')[0];
  const searchTerm = command.trim().toLowerCase();
  const matches = visiblePages.filter(([, name]) => name.toLowerCase().includes(searchTerm))
    .sort((left, right) => Number(right[1].toLowerCase() === searchTerm) - Number(left[1].toLowerCase() === searchTerm));
  const label = visiblePages.find(([id]) => screen === id)?.[1] ?? 'Workspace';
  const groups = Object.entries(navigation).map(([group, items]) => ({
    label: group,
    items: Object.entries(items).flatMap(([id, icon]) => {
      const item = visiblePages.find(([pageId]) => pageId === id);
      return item ? [{id, icon, label: item[1]}] : [];
    }),
  }));
  return <>
    <Shell active={screen} title={label} groups={groups} healthy={healthy}
      navigate={navigate} search={() => setSearch(true)}>
      <div className="view">
      <Suspense fallback={<div className="loading-feed" role="status">Loading {label}…</div>}>
      {screen === 'chat' ? <Chat key={page} api={api} user={user} initialProject={params.get('project') ?? ''} initialThread={params.get('thread') ?? ''}/> :
       screen === 'projects' ? <Projects api={api} user={user} openChat={(project,thread) => navigate('chat?'+new URLSearchParams({project,thread:thread ?? ''}))}/> :
       screen === 'files' ? <Files api={api} user={user}/> :
       screen === 'providers' && admin ? <Providers api={api} user={user}/> :
       screen === 'memory' ? <Memory api={api} user={user}/> :
       screen === 'tools' ? <Approvals key={page} api={api} user={user} requestId={params.get('run') ?? undefined} returnTo={'#chat'+query({project:params.get('project') ?? '',thread:params.get('thread') ?? ''})}/> :
       screen === 'automations' ? <Automations api={api} user={user}/> :
       screen === 'integrations' ? <Integrations api={api} user={user}/> :
       screen === 'team' && admin ? <Team api={api} user={user}/> :
       screen === 'infrastructure' && admin ? <Infrastructure api={api} user={user}/> :
       screen === 'agent-directory' ? <AgentDirectory api={api} user={user} open={thread => navigate('chat'+query({thread}))}/> :
       screen === 'cognition' && user.role === 'owner' ? <Cognition api={api}/> :
       screen === 'manage-agents' && user.role === 'owner' ? <ManageAgents api={api}/> :
       screen === 'agent-documents' && user.role === 'owner' ? <AgentDocuments api={api}/> :
       screen === 'agents' ? <Agents key={page} api={api} initialProject={params.get('scope') === 'installation' ? 'installation' : params.get('project') ?? ''} approvals={() => navigate('tools')}/> : screen === 'account' ?
        <Screen title="Account Settings" description="Manage your Atlas session and appearance.">
          <div className="account-layout">
            <section className="account-primary">
              <div className="account-identity"><span className="account-avatar"><UserIcon size={21}/></span>
                <div><strong>Current operator</strong><p className="mono muted">{user.id}</p></div>
                <span className="mono account-role">{user.role}</span>
              </div>
              <DiscordAccountLink api={api} user={user}/>
              <section className="policy-panel"><h2>CLI &amp; Personal Access Tokens</h2>
                <p className="muted">Personal token management is unavailable.</p></section>
              <section className="policy-panel"><h2>Hardware Security Keys &amp; WebAuthn</h2>
                <p className="muted">Security key registration is unavailable.</p></section>
            </section>
            <section className="account-options">
              <div className="policy-panel"><h2>Appearance</h2><p className="muted">Choose a theme for this browser.</p>
                <div className="segments">{themeModes.map(mode => <Button key={mode} aria-pressed={theme === mode} onClick={() => setTheme(mode)}>{mode}</Button>)}</div>
                <label className="field"><span>Palette</span><select aria-label="Palette" value={palette} onChange={event => setPalette(parseThemeSelection(event.target.value, null).name)}>
                  {Object.entries(palettes).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
                </select></label>
              </div>
              <div className="policy-panel"><h2>Browser Session</h2><ErrorNotice message={error}/>
                <a className="button" href="/dashboard/next/licenses/clawui.txt">Third-party licence</a>
                <Button onClick={() => api('browser/logout','POST').then(() => setSession({setup: false,user: null})).catch(failure => setError(errorText(failure)))}>Sign out</Button>
              </div>
            </section>
          </div>
        </Screen> : <section className="settings-page"><h1>Page unavailable</h1><Button onClick={() => navigate('chat')}>Return to chat</Button></section>}
      </Suspense>
      </div>
    </Shell>
    {search && <Modal title="Search workspace" close={() => {setSearch(false);setCommand('');}}>
      <label className="search-field"><Search size={15}/><input autoFocus aria-label="Find a page" placeholder="Find a page…" value={command}
        onChange={event => setCommand(event.target.value)} onKeyDown={event => {
          if (event.key === 'Enter' && matches.length) {event.preventDefault(); navigate(matches[0][0]);}
        }}/></label>
      {!matches.length && <p className="muted">No matching pages.</p>}
      {matches.map(([id,name,Icon]) =>
      <Button key={id} onClick={() => navigate(id)}><Icon size={16}/>{name}</Button>)}
    </Modal>}
  </>;
}

createRoot(document.getElementById('root')!).render(<App/>);
