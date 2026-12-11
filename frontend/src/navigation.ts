import { Bot, Folder, FolderOpen, MessageSquare, Network, Settings, Server, Brain, Cable, Shield, Users, Activity } from 'lucide-react';
import type { User } from './api';
import type { NavigationItem } from './clawui/shell';

const operators = ['owner', 'admin'] as const;
const owners = ['owner'] as const;

const destinations = [
  {id:'chat', label:'Chat', group:'Workspace', icon:'messageSquare', Icon:MessageSquare, description:'Start or reopen a conversation', keywords:'messages history conversation'},
  {id:'projects', label:'Projects', group:'Workspace', icon:'folder', Icon:Folder, description:'Shared work and conversations', keywords:'shared workspace'},
  {id:'files', label:'Files', group:'Workspace', icon:'fileText', Icon:FolderOpen, description:'Browse workspace files', keywords:'documents uploads artifacts'},
  {id:'memory', label:'Memory', group:'Workspace', icon:'brain', Icon:Brain, description:'Review saved context', keywords:'notes knowledge'},
  {id:'agent-directory', label:'Agent Directory', group:'Assistant', icon:'terminal', Icon:Bot, description:'Choose an available assistant', keywords:'bots agents'},
  {id:'agents', label:'Assistant Settings', group:'Assistant', icon:'settings', Icon:Bot, description:'Configure assistant behavior', keywords:'identity personality execution limits'},
  {id:'automations', label:'Automations', group:'Assistant', icon:'zap', Icon:Network, description:'Manage jobs and schedules', keywords:'cron tasks background queue'},
  {id:'tools', label:'Approvals', group:'Assistant', icon:'wrench', Icon:Shield, description:'Review requested actions', keywords:'permissions tool approvals'},
  {id:'account', label:'Settings', group:'Assistant', icon:'settings', Icon:Settings, description:'Change appearance or sign out', keywords:'account profile theme appearance dark light sign out'},
  {id:'manage-agents', label:'Manage Agents', group:'Administration', icon:'wrench', Icon:Bot, description:'Configure managed agents and access', keywords:'publish configure bots', roles:owners},
  {id:'agent-documents', label:'Agent Documents', group:'Administration', icon:'fileText', Icon:FolderOpen, description:'Edit assistant identity documents', keywords:'soul identity instructions', roles:owners},
  {id:'cognition', label:'Cognition', group:'Administration', icon:'brain', Icon:Brain, description:'Review experimental agent activity', keywords:'autonomy goals', roles:owners},
  {id:'providers', label:'Model Providers', group:'Administration', icon:'radio', Icon:Server, description:'Configure models and routing', keywords:'api key inference fallback nvidia openrouter', roles:operators},
  {id:'integrations', label:'Integrations', group:'Administration', icon:'link', Icon:Cable, description:'Manage connected services and tools', keywords:'discord github searxng search', roles:operators},
  {id:'team', label:'Team', group:'Administration', icon:'globe', Icon:Users, description:'Manage users and invitations', keywords:'people member invite access', roles:operators},
  {id:'infrastructure', label:'Infrastructure', group:'Administration', icon:'barChart', Icon:Activity, description:'Review system health and activity', keywords:'logs diagnostics monitoring audit', roles:operators},
] satisfies (NavigationItem & {group:string; Icon:typeof Bot; description:string; keywords:string; roles?:readonly User['role'][]})[];

export function availableDestinations(role: User['role']) {
  return destinations.filter(page => !page.roles || (page.roles as readonly User['role'][]).includes(role));
}

export function findDestinations(pages: ReturnType<typeof availableDestinations>, search: string, role: User['role']) {
  const term = search.trim().toLowerCase();
  const words = term.split(/\s+/).filter(Boolean);
  return pages.filter(page => {
    const ownerTerms = page.id === 'integrations' && role === 'owner' ? ' mcp skills sandbox executables http tools' : '';
    const text = (page.label + ' ' + page.description + ' ' + page.keywords + ownerTerms).toLowerCase();
    return words.every(word => text.includes(word));
  }).sort((a, b) => rank(a.label) - rank(b.label));

  function rank(label: string) {
    const value = label.toLowerCase();
    return value === term ? 0 : value.startsWith(term) ? 1 : value.includes(term) ? 2 : 3;
  }
}
