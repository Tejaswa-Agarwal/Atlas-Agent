import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Search, User as UserIcon } from 'lucide-react';
import { Access } from './access';
import { Chat } from './chat';
import { ChatHistory } from './chat-history';
import { Files, Projects, Providers, Screen } from './management';
import { Brand, Button, ErrorNotice, Modal } from './components';
import { client, errorText, query, type Session } from './api';
import '@fontsource-variable/geist/wght.css';
import '@fontsource-variable/jetbrains-mono/wght.css';
import { Shell } from './shell';
import { palettes, parseThemeSelection, resolveTheme, themeModes, type ThemeName, type ThemeMode } from './clawui/theme';
import { availableDestinations, findDestinations } from './navigation';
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

function App() {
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
  function closeSearch() {setSearch(false);setCommand('');setSelection(0);}
  function navigate(target: string) {location.hash = target;setPage(target);closeSearch();}
  const visiblePages = availableDestinations(user.role);
  const params = new URLSearchParams(page.split('?')[1]);
  const screen = visiblePages.find(item => item.id === page.split('?')[0])?.id;
  const matches = findDestinations(visiblePages,command,user.role);
  const label = visiblePages.find(item => item.id === screen)?.label ?? 'Workspace';
  const groups = [...new Set(visiblePages.map(item => item.group))].map(group => ({
    label:group, items:visiblePages.filter(item => item.group === group),
  }));
  return <>
    <Shell active={screen ?? ''} title={label} groups={groups} version={session.version}
      navigate={navigate} search={() => setSearch(true)}
      history={open => <ChatHistory key={params.get('project') ?? ''} api={api} project={params.get('project') ?? ''}
        thread={params.get('thread') ?? ''} earlier={params.get('earlier') === '1'} writable={user.role !== 'viewer'} revision={historyRevision} open={open}/> }>
      <div className="view">
      <Suspense fallback={<div className="loading-feed" role="status">Loading {label}…</div>}>
      {screen === 'chat' ? <Chat key={page} api={api} user={user} initialProject={params.get('project') ?? ''} initialThread={params.get('thread') ?? ''}
        earlierHistory={params.get('earlier') === '1'} historyChanged={refreshHistory}/> :
       screen === 'projects' ? <Projects api={api} user={user} openChat={(project,thread) => navigate('chat?'+new URLSearchParams({project,thread:thread ?? ''}))}/> :
       screen === 'files' ? <Files api={api} user={user}/> :
       screen === 'providers' ? <Providers api={api} user={user}/> :
       screen === 'memory' ? <Memory api={api} user={user}/> :
       screen === 'tools' ? <Approvals key={page} api={api} user={user} requestId={params.get('run') ?? undefined} returnTo={'#chat'+query({project:params.get('project') ?? '',thread:params.get('thread') ?? ''})}/> :
       screen === 'automations' ? <Automations api={api} user={user}/> :
       screen === 'integrations' ? <Integrations api={api} user={user} section={params.get('section') ?? ''}/> :
       screen === 'team' ? <Team api={api} user={user}/> :
       screen === 'infrastructure' ? <Infrastructure api={api} user={user}/> :
       screen === 'agent-directory' ? <AgentDirectory api={api} user={user} open={thread => navigate('chat'+query({thread}))}/> :
       screen === 'cognition' ? <Cognition api={api}/> :
       screen === 'manage-agents' ? <ManageAgents api={api}/> :
       screen === 'agent-documents' ? <AgentDocuments api={api}/> :
       screen === 'agents' ? <Agents key={page} api={api} initialProject={params.get('scope') === 'installation' ? 'installation' : params.get('project') ?? ''} approvals={() => navigate('tools')}/> : screen === 'account' ?
        <Screen title="Account Settings" description="Manage your Atlas session and appearance.">
          <div className="account-layout">
            <section className="account-primary">
              <div className="account-identity"><span className="account-avatar"><UserIcon size={21}/></span>
                <div><strong>Your account</strong></div>
                <span className="mono account-role">{user.role}</span>
              </div>
              <DiscordAccountLink api={api} user={user}/>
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
