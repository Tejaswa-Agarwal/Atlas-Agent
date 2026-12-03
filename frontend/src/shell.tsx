import {useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {render} from 'lit';
import {renderShell, type NavigationGroup} from './clawui/shell';
import type {ThemeMode} from './clawui/theme';

const compactViewport = '(max-width: 1100px)';

function savedGroups(): Record<string, boolean> {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem('atlas.navigation.groups') || '{}');
    if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
      return Object.fromEntries(Object.entries(saved).filter(([, value]) => typeof value === 'boolean'));
    }
  } catch { /* Start with expanded groups for an invalid local preference. */ }
  return {};
}

export function Shell({active, title, groups, mode, healthy, navigate, search, setMode, children}: {
  active: string; title: string; groups: NavigationGroup[]; mode: ThemeMode; healthy: boolean | null;
  navigate: (page: string) => void; search: () => void; setMode: (mode: ThemeMode) => void; children: ReactNode;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [content, setContent] = useState<Element>();
  const contentRef = useCallback((element?: Element) => setContent(element), []);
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

  useLayoutEffect(() => {
    if (!host.current) return;
    render(renderShell({
      active, title, groups, groupCollapsed, collapsed: !compact && collapsed, compact, drawer, mode, healthy,
      navigate: page => {setDrawer(false); navigate(page); if (open) requestAnimationFrame(() => (content as HTMLElement)?.focus());},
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
      closeDrawer, search, setMode, contentRef,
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
        const items = Array.from(nav?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href]') ?? [])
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

  return <><div className="atlas-shell-host" ref={host}/>{content && createPortal(children, content)}</>;
}
