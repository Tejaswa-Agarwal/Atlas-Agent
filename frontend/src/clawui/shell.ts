// Adapted from ClawUI src/ui/app-render.ts and app-render.helpers.ts (MIT).
import {html, nothing} from 'lit';
import {ref} from 'lit/directives/ref.js';
import {icons} from './icons';

export type NavigationItem = {id: string; label: string; icon: keyof typeof icons};
export type NavigationGroup = {label: string; items: NavigationItem[]};

type ShellState = {
  active: string; title: string; groups: NavigationGroup[]; panel: string;
  collapsed: boolean; compact: boolean; drawer: boolean; version?: string;
  navigate: (page: string) => void; panelRef: (element?: Element) => void; toggleGroup: (label: string) => void; toggleNav: () => void;
  closeDrawer: () => void; search: () => void;
  contentRef: (element?: Element) => void;
  historyRef: (element?: Element) => void;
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
      <span class="nav-item__text">${item.label}</span>
    </a>
  `;
}

export function renderShell(state: ShellState) {
  const drawer = state.compact && state.drawer;
  const chat = state.active === 'chat';
  const workspace = state.groups.find(group => group.label === 'Workspace');
  const sections = state.groups.filter(group => group !== workspace);
  const panel = sections.find(group => group.label === state.panel);
  const toggle = html`<button type="button" class="nav-collapse-toggle" aria-controls="atlas-nav"
    aria-label=${drawer ? 'Close navigation' : state.collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
    title=${drawer ? 'Close navigation' : state.collapsed ? 'Expand sidebar' : 'Collapse sidebar'} @click=${state.toggleNav}>
    <span class="nav-collapse-toggle__icon" aria-hidden="true">${state.collapsed ? icons.panelLeftOpen : icons.panelLeftClose}</span>
  </button>`;
  const search = html`<button type="button" aria-label="Open command palette" title="Search pages (Ctrl K)" @click=${state.search}>${icons.search}</button>`;
  const account = html`<button type="button" aria-label="Account settings" title="Account settings" aria-pressed=${state.active === 'account'}
    @click=${() => state.navigate('account')}>${icons.settings}</button>`;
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
          <div class="surface-title" ${ref(state.panelRef)}></div>
          ${!chat && state.compact ? html`<strong class="mobile-title">${state.title}</strong>` : nothing}
          ${state.compact && !drawer ? html`<div class="mobile-utilities">${search}${account}</div>` : nothing}
        </div>
      </header>
      <div class="shell-nav" id="atlas-nav" ?inert=${state.compact && !drawer}>
        <aside class="sidebar ${state.collapsed ? 'sidebar--collapsed' : ''}" role=${drawer ? 'dialog' : 'complementary'}
          aria-label="Navigation" aria-modal=${drawer ? 'true' : nothing}>
          <nav class="atlas-rail" aria-label="Workspace">
            <span class="atlas-brand-mark" title="Atlas" aria-label="Atlas">${icons.terminal}</span>
            ${workspace?.items.map(item => renderTab(item,state))}
            ${sections.map(group => html`<button aria-label=${group.label} title=${group.label}
              aria-expanded=${!state.collapsed && group === panel} aria-controls="atlas-context"
              @click=${() => state.toggleGroup(group.label)}>
              ${group.label === 'Assistant' ? icons.wrench : icons.monitor}
            </button>`)}
            <div class="rail-space"></div>
            ${search}${account}
            ${state.collapsed ? toggle : nothing}
          </nav>
          <div class="sidebar-shell" id="atlas-context" ?hidden=${state.collapsed}>
            <div class="sidebar-shell__header">
              <strong>${panel?.label ?? (state.active === 'account' && !state.compact ? 'Settings' : 'Chats')}</strong>
              ${!state.collapsed ? toggle : nothing}
            </div>
            <div class="sidebar-shell__body">
              <div class="sidebar-history" ?hidden=${!!panel} ${ref(state.historyRef)}></div>
              ${panel ? html`<nav class="context-links" aria-label=${panel.label}>
                ${panel.items.map(item => renderTab(item,state))}
              </nav>` : nothing}
            </div>
            ${state.version ? html`<div class="sidebar-shell__footer">v${state.version}</div>` : nothing}
          </div>
        </aside>
      </div>
      <main class="content atlas-content ${chat ? 'content--chat' : ''}" ?inert=${drawer} ${ref(state.contentRef)} tabindex="-1"></main>
    </div>
  `;
}
