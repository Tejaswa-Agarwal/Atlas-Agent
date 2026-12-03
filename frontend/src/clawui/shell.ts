// Adapted from ClawUI src/ui/app-render.ts and app-render.helpers.ts (MIT).
import {html, nothing} from 'lit';
import {ref} from 'lit/directives/ref.js';
import {icons} from './icons';
import {themeModes, type ThemeMode} from './theme';

export type NavigationItem = {id: string; label: string; icon: keyof typeof icons};
export type NavigationGroup = {label: string; items: NavigationItem[]};

type ShellState = {
  active: string; title: string; groups: NavigationGroup[]; groupCollapsed: Record<string, boolean>;
  collapsed: boolean; compact: boolean; drawer: boolean; mode: ThemeMode; healthy: boolean | null;
  navigate: (page: string) => void; toggleGroup: (label: string) => void; toggleNav: () => void;
  closeDrawer: () => void; search: () => void; setMode: (mode: ThemeMode) => void;
  contentRef: (element?: Element) => void;
};

function renderTab(item: NavigationItem, state: ShellState) {
  return html`
    <a href=${'#' + item.id} class="nav-item ${state.active === item.id ? 'nav-item--active' : ''}"
      aria-current=${state.active === item.id ? 'page' : nothing} aria-label=${item.label} title=${item.label}
      @click=${(event: MouseEvent) => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        state.navigate(item.id);
      }}>
      <span class="nav-item__icon" aria-hidden="true">${icons[item.icon]}</span>
      ${!state.collapsed ? html`<span class="nav-item__text">${item.label}</span>` : nothing}
    </a>
  `;
}

function renderThemeModeToggle(state: ShellState) {
  const modeIcon = {system: icons.monitor, light: icons.sun, dark: icons.moon};
  return html`
    <div class="topbar-theme-mode" role="group" aria-label="Color mode">
      ${themeModes.map(mode => html`
        <button type="button" class="topbar-theme-mode__btn ${mode === state.mode ? 'topbar-theme-mode__btn--active' : ''}"
          title=${mode} aria-label=${'Color mode: ' + mode} aria-pressed=${mode === state.mode}
          @click=${() => state.setMode(mode)}>${modeIcon[mode]}</button>
      `)}
    </div>
  `;
}

export function renderShell(state: ShellState) {
  const drawer = state.compact && state.drawer;
  const chat = state.active === 'chat';
  const connection = state.healthy === null ? 'Checking controller' : state.healthy ? 'Controller reachable' : 'Controller unavailable';
  return html`
    <div class="shell ${chat ? 'shell--chat' : ''} ${state.collapsed ? 'shell--nav-collapsed' : ''} ${drawer ? 'shell--nav-drawer-open' : ''}">
      <button type="button" class="shell-nav-backdrop" aria-label="Dismiss navigation" tabindex="-1"
        ?disabled=${!drawer} @click=${state.closeDrawer}></button>
      <header class="topbar" ?inert=${drawer}>
        <div class="topnav-shell">
          <button type="button" class="topbar-nav-toggle" aria-label="Open navigation" aria-controls="atlas-nav"
            aria-expanded=${drawer} @click=${state.toggleNav}>
            <span class="nav-collapse-toggle__icon" aria-hidden="true">${icons.menu}</span>
          </button>
          <div class="topnav-shell__content">
            <div class="dashboard-header"><div class="atlas-breadcrumb"><span>Atlas</span><span aria-hidden="true">/</span><strong>${state.title}</strong></div></div>
          </div>
          <div class="topnav-shell__actions">
            <button type="button" class="topbar-search" aria-label="Open command palette" @click=${state.search}>
              <span class="atlas-search-icon" aria-hidden="true">${icons.search}</span>
              <span class="topbar-search__label">Search or jump to…</span><kbd class="topbar-search__kbd">⌘K</kbd>
            </button>
            <div class="topbar-status">${renderThemeModeToggle(state)}</div>
            <button type="button" class="atlas-account" aria-label="Account settings" @click=${() => state.navigate('account')}>${icons.settings}</button>
          </div>
        </div>
      </header>
      <div class="shell-nav" id="atlas-nav" ?inert=${state.compact && !drawer}>
        <aside class="sidebar ${state.collapsed ? 'sidebar--collapsed' : ''}" role=${drawer ? 'dialog' : 'complementary'}
          aria-label="Navigation" aria-modal=${drawer ? 'true' : nothing}>
          <div class="sidebar-shell">
            <div class="sidebar-shell__header">
              <div class="sidebar-brand">
                ${state.collapsed ? nothing : html`
                  <span class="sidebar-brand__logo atlas-brand-mark" aria-hidden="true">${icons.terminal}</span>
                  <span class="sidebar-brand__copy"><span class="sidebar-brand__title">Atlas</span></span>`}
              </div>
              <button type="button" class="nav-collapse-toggle" aria-controls="atlas-nav"
                aria-label=${drawer ? 'Close navigation' : state.collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                title=${state.collapsed ? 'Expand sidebar' : 'Collapse sidebar'} @click=${state.toggleNav}>
                <span class="nav-collapse-toggle__icon" aria-hidden="true">${state.collapsed ? icons.panelLeftOpen : icons.panelLeftClose}</span>
              </button>
            </div>
            <div class="sidebar-shell__body">
              <nav class="sidebar-nav" aria-label="Workspace">
                ${state.groups.map(group => {
                  const show = state.collapsed || group.items.some(item => item.id === state.active) || !state.groupCollapsed[group.label];
                  const containsActive = group.items.some(item => item.id === state.active);
                  return html`
                    <section class="nav-section ${show ? '' : 'nav-section--collapsed'}">
                      ${state.collapsed ? nothing : html`
                        <button type="button" class="nav-section__label" aria-expanded=${show} ?disabled=${containsActive}
                          @click=${() => state.toggleGroup(group.label)}>
                          <span class="nav-section__label-text">${group.label}</span>
                          <span class="nav-section__chevron" aria-hidden="true">${icons.chevronDown}</span>
                        </button>`}
                      <div class="nav-section__items" ?hidden=${!show}>${group.items.map(item => renderTab(item, state))}</div>
                    </section>
                  `;
                })}
              </nav>
            </div>
            <div class="sidebar-shell__footer">
              <div class="sidebar-utility-group">
                <div class="sidebar-mode-switch">${renderThemeModeToggle(state)}</div>
                <div class="sidebar-version" title=${connection}>
                  <span class="sidebar-version__status ${state.healthy === null ? '' : state.healthy ? 'sidebar-connection-status--online' : 'sidebar-connection-status--offline'}"
                    role="img" aria-label=${connection}></span>
                  ${state.collapsed ? nothing : html`<span class="sidebar-version__label">${connection}</span>`}
                </div>
              </div>
            </div>
          </div>
        </aside>
      </div>
      <main class="content atlas-content ${chat ? 'content--chat' : ''}" ?inert=${drawer} ${ref(state.contentRef)} tabindex="-1"></main>
    </div>
  `;
}
