import { Bot, Folder, FolderOpen, MessageSquare, Network, Settings, Server, Brain, Cable, Shield, Users, Activity } from 'lucide-react';
import type { User } from './api';
import type { NavigationItem } from './clawui/shell';

const operators = ['owner', 'admin'] as const;
const owners = ['owner'] as const;

const destinations = [
  {id:'chat', label:'Chat', group:'Workspace', icon:'messageSquare', Icon:MessageSquare, description:'Start or reopen a conversation', keywords:'messages history conversation'},
  {id:'projects', label:'Projects', group:'Workspace', icon:'folder', Icon:Folder, description:'Shared work and conversations', keywords:'shared workspace'},
  {id:'files', label:'Files', group:'Workspace', icon:'fileText', Icon:FolderOpen, description:'Browse workspace files', keywords:'documents uploads artifacts'},
  {id:'memory', label:'Memory', group:'Assistant', icon:'brain', Icon:Brain, description:'Review saved context', keywords:'notes knowledge'},
  {id:'agent-directory', label:'Agent Directory', group:'Assistant', icon:'terminal', Icon:Bot, description:'Choose an available assistant', keywords:'bots agents'},
  {id:'agents', label:'Assistant Settings', group:'Assistant', icon:'settings', Icon:Bot, description:'Configure assistant behavior', keywords:'identity personality execution limits'},
  {id:'automations', label:'Automations', group:'Workspace', icon:'zap', Icon:Network, description:'Manage jobs and schedules', keywords:'cron tasks background queue'},
  {id:'tools', label:'Approvals', group:'Assistant', icon:'wrench', Icon:Shield, description:'Review requested actions', keywords:'permissions tool approvals'},
  {id:'account', label:'Settings', group:'Assistant', icon:'settings', Icon:Settings, description:'Change appearance or sign out', keywords:'account profile theme appearance dark light sign out'},
  {id:'administration', label:'Overview', group:'Administration', icon:'monitor', Icon:Activity, description:'Administration overview', keywords:'controller health users requests', roles:operators},
  {id:'manage-agents', label:'Manage Agents', group:'Administration', icon:'wrench', Icon:Bot, description:'Configure managed agents and access', keywords:'publish configure bots', roles:owners},
  {id:'agent-documents', label:'Agent Documents', group:'Administration', icon:'fileText', Icon:FolderOpen, description:'Edit assistant identity documents', keywords:'soul identity instructions', roles:owners},
  {id:'cognition', label:'Cognition', group:'Administration', icon:'brain', Icon:Brain, description:'Review experimental agent activity', keywords:'autonomy goals', roles:owners},
  {id:'providers', label:'Providers', group:'Administration', icon:'radio', Icon:Server, description:'Configure models and routing', keywords:'api key inference fallback nvidia openrouter', roles:operators},
  {id:'integrations', label:'Integrations', group:'Administration', icon:'link', Icon:Cable, description:'Manage connected services and tools', keywords:'connections services extensions', roles:operators},
  {id:'team', label:'Team', group:'Administration', icon:'globe', Icon:Users, description:'Manage users and invitations', keywords:'people member invite access', roles:operators},
  {id:'infrastructure', label:'Infrastructure', group:'Administration', icon:'barChart', Icon:Activity, description:'Review system health and activity', keywords:'logs diagnostics monitoring audit', roles:operators},
] satisfies (NavigationItem & {group:string; Icon:typeof Bot; description:string; keywords:string; roles?:readonly User['role'][]})[];

export function isKnownDestination(id: string) {
  return destinations.some(item => item.id === id);
}

export function availableDestinations(role: User['role']) {
  return destinations.filter(page => !page.roles || (page.roles as readonly User['role'][]).includes(role));
}

const integrationSections = [
  {id:'connections',label:'Connections',description:'Discord, GitHub and SearXNG search',keywords:'messaging discord github searxng search',Icon:Cable},
  {id:'mcp',label:'MCP servers',description:'Manage servers, tools and access grants',keywords:'model context protocol connectors',Icon:Server,ownerOnly:true},
  {id:'skills',label:'Skills',description:'Review and grant skills',keywords:'import zip git templates scripts',Icon:Brain,ownerOnly:true},
  {id:'http',label:'HTTP tools',description:'Configure approved API tools',keywords:'custom http api',Icon:Network,ownerOnly:true},
  {id:'sandbox',label:'Sandbox',description:'Manage approved executables',keywords:'python shell scripts execution',Icon:Shield,ownerOnly:true},
  {id:'capabilities',label:'Capability access',description:'Inspect effective tool permissions',keywords:'inventory grants risk policy',Icon:Settings,ownerOnly:true},
];

export function visibleIntegrationSections(role: User['role']) {
  return integrationSections.filter(section => !section.ownerOnly || role === 'owner');
}

export function findDestinations(pages: ReturnType<typeof availableDestinations>, search: string, role: User['role']) {
  const term = search.trim().toLowerCase();
  const words = term.split(/\s+/).filter(Boolean);
  const sections = term && pages.some(page => page.id === 'integrations')
    ? visibleIntegrationSections(role).map(section => ({
        ...section, id:'integrations-' + section.id, target:'integrations?section=' + section.id,
      })) : [];
  return [...pages.filter(page => term || page.id !== 'cognition').map(page => ({...page,target:page.id})),...sections].filter(page => {
    const text = (page.label + ' ' + page.description + ' ' + page.keywords).toLowerCase();
    return words.every(word => text.includes(word));
  }).sort((a,b) => rank(a.label) - rank(b.label));

  function rank(label: string) {
    const value = label.toLowerCase();
    return value === term ? 0 : value.startsWith(term) ? 1 : value.includes(term) ? 2 : 3;
  }
}
