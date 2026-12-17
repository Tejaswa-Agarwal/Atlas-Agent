// Adapted from ClawUI src/ui/app-render.ts and app-render.helpers.ts (MIT).
import {html, nothing} from 'lit';
import {ref} from 'lit/directives/ref.js';
import {icons} from './icons';

export type NavigationItem = {id: string; label: string; icon: keyof typeof icons};
export type NavigationGroup = {label: string; items: NavigationItem[]};

type ShellState = {
  displayName?:string; role: string; active: string; title: string; groups: NavigationGroup[]; panel: string;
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
  const accountOpen = drawer && state.panel === 'Account';
  const chat = state.active === 'chat';
  const workspace = state.groups.find(group => group.label === 'Workspace');
  const sections = state.groups.filter(group => group !== workspace);
  const panel = sections.find(group => group.label === state.panel);
  const admin = sections.find(group=>group.label==='Administration');
  const groupLink = (label:string) => html`<button class="group-link" aria-label=${label==='Assistant'?'Settings':label} title=${label==='Assistant'?'Settings':label}
    aria-current=${drawer && !panel && sections.some(group => group.label === label && group.items.some(item => item.id === state.active)) ? 'page' : nothing}
    aria-expanded=${label==='Assistant'?nothing:panel?.label===label}
    @click=${()=>label==='Assistant'?state.navigate('account?section=preferences'):state.toggleGroup(label)}>
    ${label==='Administration' ? icons.shield : icons.settings}<span>${label==='Assistant'?'Settings':label}</span></button>`;
  const toggle = html`<button type="button" class="nav-collapse-toggle" aria-controls="atlas-nav"
    aria-label=${drawer ? 'Close navigation' : state.collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
    title=${drawer ? 'Close navigation' : state.collapsed ? 'Expand sidebar' : 'Collapse sidebar'} @click=${state.toggleNav}>
    <span class="nav-collapse-toggle__icon" aria-hidden="true">${drawer ? '×' : state.collapsed ? icons.panelLeftOpen : icons.panelLeftClose}</span>
  </button>`;
  const search = html`<button type="button" aria-label="Open command palette" title="Search pages (Ctrl K)" @click=${state.search}>${icons.search}</button>`;
  const initials=state.displayName?.trim().split(/\s+/).slice(0,2).map(word=>word[0]).join('').toUpperCase();
  const avatar=html`<span class="account-mark">${initials || icons.terminal}</span>`;
  const account = html`<button type="button" aria-label="Account settings" title="Account settings" aria-pressed=${state.active === 'account'}
    @click=${() => state.navigate('account')}>${avatar}</button>`;
  const category = admin?.items.some(item=>item.id===state.active) ? 'Administration'
    : state.active==='memory' ? 'Settings' : state.active==='automations' ? 'Workspace' : '';
  const rail = html`<nav class="atlas-rail" aria-label="Workspace">
            <span class="atlas-brand-mark" title="Atlas" aria-label="Atlas">${icons.terminal}</span>
            ${workspace?.items.map(item => renderTab(item,state))}
            <div class="rail-space"></div>
            ${admin ? groupLink(admin.label) : nothing}
            ${groupLink('Assistant')}${account}
            ${state.collapsed ? toggle : nothing}
          </nav>`;
  return html`
    <div data-page=${state.active} class="shell ${chat ? 'shell--chat' : ''} ${state.collapsed ? 'shell--nav-collapsed' : ''} ${drawer ? 'shell--nav-drawer-open' : ''}">
      ${state.compact && !drawer ? rail : nothing}
      <button type="button" class="shell-nav-backdrop" aria-label="Dismiss navigation" tabindex="-1"
        ?disabled=${!drawer} @click=${state.closeDrawer}></button>
      <header class="topbar" ?inert=${drawer}>
        <div class="topnav-shell">
          <button type="button" class="topbar-nav-toggle" aria-label="Open navigation" aria-controls="atlas-nav"
            aria-expanded=${drawer} @click=${state.toggleNav}>
            <span class="nav-collapse-toggle__icon" aria-hidden="true">${icons.menu}</span>
          </button>
          <div class="surface-title" ${ref(state.panelRef)}></div>
          ${!chat && state.compact ? html`<strong class="mobile-title">${category || state.title}</strong>` : nothing}
          ${category && state.compact && !drawer ? html`<button class="hy-close-screen" aria-label="Return to chat"
            @click=${()=>state.navigate('chat')}>×</button>` : nothing}
          ${state.compact && !drawer && !chat ? html`<div class="mobile-utilities">${search}${account}</div>` : nothing}
        </div>
      </header>
      <div class="shell-nav" id="atlas-nav" ?inert=${state.compact && !drawer}>
        <aside class="sidebar ${state.collapsed ? 'sidebar--collapsed' : ''}" role=${drawer ? 'dialog' : 'complementary'}
          aria-label="Navigation" aria-modal=${drawer ? 'true' : nothing}>
          ${!state.compact ? rail : nothing}
          <div class="sidebar-shell" id="atlas-context" ?hidden=${state.collapsed}>
            <div class="sidebar-shell__header">
              <strong>${accountOpen ? 'Account' : drawer ? html`<span class="atlas-brand-mark">${icons.terminal}</span> Atlas` : panel?.label ?? ({account:'Personal',projects:'Projects',files:'Locations',automations:'Automations'}[state.active] ?? 'Chats')}</strong>
              ${!state.collapsed ? toggle : nothing}
            </div>
            <div class="sidebar-shell__body">
              <div class="sidebar-history" ?hidden=${!!panel || accountOpen} ${ref(state.historyRef)}></div>
              ${accountOpen ? html`<div class="drawer-profile">
                <strong>${state.displayName || 'Account'}</strong>
                <small>Personal account</small>
                <button class="group-link" @click=${()=>state.navigate('account')}>${icons.settings} Account settings</button>
              </div>` : nothing}
              ${panel ? html`<nav class="context-links" aria-label=${panel.label}>
                ${drawer ? html`<button class="group-link" @click=${()=>state.toggleGroup(panel.label)}>← Chats</button>` : nothing}
                ${panel.items.map(item => renderTab(item,state))}
              </nav>` : nothing}
            </div>
            ${drawer && !accountOpen ? html`<div class="drawer-footer">${admin ? groupLink(admin.label) : nothing}${groupLink('Assistant')}
            <div class="drawer-identity"><button class="drawer-account" aria-label="Account settings" @click=${()=>state.navigate('account')}>${avatar}<span>${state.displayName || 'Account'}<br><small>${state.role}</small></span></button>
            <button class="drawer-options" aria-label="Account options" @click=${()=>state.toggleGroup('Account')}>⋯</button></div></div>` : nothing}
          </div>
        </aside>
      </div>
      <main class="content atlas-content ${chat ? 'content--chat' : ''}" ?inert=${drawer} ${ref(state.contentRef)} tabindex="-1"></main>
    </div>
  `;
}
