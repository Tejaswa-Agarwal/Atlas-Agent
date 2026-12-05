import {useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {render} from 'lit';
import {renderShell, type NavigationGroup} from './clawui/shell';

const compactViewport = '(max-width: 1100px)';

function savedGroups(): Record<string, boolean> {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem('atlas.navigation.groups') || '{}');
    if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
      return {Administration: true, ...Object.fromEntries(Object.entries(saved).filter(([, value]) => typeof value === 'boolean'))};
    }
  } catch { /* Start with expanded groups for an invalid local preference. */ }
  return {Administration: true};
}

export function Shell({active, title, groups, version, navigate, search, history, children}: {
  active: string; title: string; groups: NavigationGroup[]; version?: string;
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
  const [groupCollapsed, setGroupCollapsed] = useState(savedGroups);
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
    setDrawer(false); navigate(page);
    if (open) requestAnimationFrame(() => (content as HTMLElement)?.focus());
  }

  useLayoutEffect(() => {
    if (!host.current) return;
    render(renderShell({
      active, title, groups, groupCollapsed, collapsed: !compact && collapsed, compact, drawer, version,
      navigate: openPage,
      toggleGroup: label => setGroupCollapsed(previous => {
        const next = {...previous, [label]: !previous[label]};
        localStorage.setItem('atlas.navigation.groups', JSON.stringify(next));
        return next;
      }),
      toggleNav: () => {
        if (open) closeDrawer();
        else if (compact) setDrawer(true);
        else {
          localStorage.setItem('atlas.navigation.collapsed', String(!collapsed));
          setCollapsed(!collapsed);
        }
      },
      closeDrawer, search, contentRef, historyRef,
    }), host.current);
  });

  useLayoutEffect(() => {
    if (!open) return;
    const nav = host.current?.querySelector('#atlas-nav');
    (nav?.querySelector<HTMLElement>('[aria-current="page"]') ?? nav?.querySelector<HTMLElement>('.nav-collapse-toggle'))?.focus();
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
    return () => document.removeEventListener('keydown', trap);
  }, [open]);

  return <><div className="atlas-shell-host" ref={host}/>{historyHost && createPortal(history(openPage), historyHost)}{content && createPortal(children, content)}</>;
}
