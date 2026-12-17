import {createContext, useContext} from 'react';
import {useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {render} from 'lit';
import {renderShell, type NavigationGroup} from './clawui/shell';

const compactViewport = '(max-width: 1199px)';

export function Shell({displayName,role, active, title, groups, version, navigate, search, history, children}: {
  displayName?:string; role: string; active: string; title: string; groups: NavigationGroup[]; version?: string;
  navigate: (page: string) => void; search: () => void; history: (open: (page: string) => void) => ReactNode; children: ReactNode;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [content, setContent] = useState<Element>();
  const contentRef = useCallback((element?: Element) => setContent(element), []);
  const [historyHost, setHistoryHost] = useState<Element>();
  const historyRef = useCallback((element?: Element) => setHistoryHost(element), []);
  const [compact, setCompact] = useState(() => matchMedia(compactViewport).matches);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('atlas.navigation.collapsed') === 'true');
  const [drawer, setDrawer] = useState(false);
  const section = active === 'account' ? '' : groups.find(group => group.label !== 'Workspace' && group.items.some(item => item.id === active))?.label ?? '';
  const [panel, setPanel] = useState(section);
  const [header, setHeader] = useState<Element>();
  const panelRef = useCallback((element?: Element) => setHeader(element), []);
  useLayoutEffect(() => setPanel(section), [section, active]);
  const open = compact && drawer;

  useEffect(() => {
    const media = matchMedia(compactViewport);
    const change = (event: MediaQueryListEvent) => {
      setCompact(event.matches);
      if (!event.matches) setDrawer(false);
    };
    media.addEventListener('change', change);
    return () => media.removeEventListener('change', change);
  }, []);

  function closeDrawer() {
    setDrawer(false);
    requestAnimationFrame(() => host.current?.querySelector<HTMLButtonElement>('.topbar-nav-toggle')?.focus());
  }

  function openPage(page: string) {
    setDrawer(false);
    if (page.split('?')[0] === 'chat') setPanel('');
    if (open && window.history.state?.atlasDrawer) {
      window.history.replaceState(null,'',location.pathname+location.search+'#'+page);
    }
    navigate(page);
    if (open) requestAnimationFrame(() => (content as HTMLElement)?.focus());
  }

  function railPage(page: string) {
    if (page === 'chat' && active === 'chat' && !new URLSearchParams(location.hash.split('?')[1]).has('history')) {
      setPanel('');
      if (compact && !open) setDrawer(true);
      if (collapsed && !compact) {
        setCollapsed(false);
        localStorage.setItem('atlas.navigation.collapsed', 'false');
      }
      return;
    }
    openPage(page);
  }

  useLayoutEffect(() => {
    if (!host.current) return;
    render(renderShell({
      active, title, groups, role, displayName, panel, panelRef, collapsed: !compact && collapsed, compact, drawer, version,
      navigate: railPage,
      toggleGroup: label => {
        if (compact && !open) {setDrawer(true);setPanel(label);return;}
        setPanel(previous => previous === label && !collapsed ? '' : label);
        if (collapsed) {
          setCollapsed(false);
          localStorage.setItem('atlas.navigation.collapsed', 'false');
        }
      },
      toggleNav: () => {
        if (open) closeDrawer();
        else if (compact) {setPanel('');setDrawer(true);}
        else {
          localStorage.setItem('atlas.navigation.collapsed', String(!collapsed));
          setCollapsed(!collapsed);
        }
      },
      closeDrawer, search: () => {setDrawer(false);search();}, contentRef, historyRef,
    }), host.current);
  });

  useLayoutEffect(() => {
    if (open && panel === 'Account') {
      host.current?.querySelector<HTMLElement>('.drawer-profile button')?.focus();
    }
  }, [open, panel]);

  useLayoutEffect(() => {
    if (!open) return;
    window.history.pushState({...window.history.state,atlasDrawer:true}, '');
    const back = () => closeDrawer();
    window.addEventListener('popstate',back);
    const nav = host.current?.querySelector('#atlas-nav');
    nav?.querySelector<HTMLElement>('.nav-collapse-toggle')?.focus();
    function trap(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeDrawer();
      } else if (event.key === 'Tab') {
        const items = Array.from(nav?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled)') ?? [])
          .filter(element => element.getClientRects().length > 0);
        if (!items.length) return;
        const first = items[0], last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) {event.preventDefault();last.focus();}
        if (!event.shiftKey && document.activeElement === last) {event.preventDefault();first.focus();}
      }
    }
    document.addEventListener('keydown', trap);
    return () => {
      document.removeEventListener('keydown', trap);
      window.removeEventListener('popstate',back);
      if(window.history.state?.atlasDrawer) window.history.back();
    };
  }, [open]);

  const settingsHost = !compact && !collapsed && ['account','projects','files','automations'].includes(active) && !['Assistant','Administration'].includes(panel) ? historyHost : undefined;
  return <>
    <div className="atlas-shell-host" ref={host}/>
    {historyHost && !settingsHost && createPortal(history(openPage), historyHost)}
    {content && createPortal(
      <TitleHost.Provider value={header}>
        <SettingsHost.Provider value={settingsHost}>{children}</SettingsHost.Provider>
      </TitleHost.Provider>, content)}
  </>;
}

const TitleHost = createContext<Element | undefined>(undefined);
export function SurfaceTitle({children}: {children: ReactNode}) {
  const host = useContext(TitleHost);
  return host ? createPortal(children, host) : null;
}

export const SettingsHost = createContext<Element | undefined>(undefined);
