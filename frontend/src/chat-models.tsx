import { useState } from 'react';
import { Check, ChevronRight } from 'lucide-react';
import { errorText, type Api } from './api';
import { Button, ErrorNotice, Field, Modal } from './components';
import { ResourceStatus, useResource } from './management';
import { hordeAvailability, type ModelAvailability } from './model-availability';

export type ChatModel = {
  id: string;
  configured: boolean;
  listed: boolean;
  images: boolean | null;
  context_tokens?: number;
  output_tokens?: number;
  availability?: ModelAvailability;
};
type ProviderModels = {provider: string; status: 'live' | 'unavailable'; models: ChatModel[]};
const labels: Record<string, string> = {
  aihorde: 'AI Horde', gemini: 'Gemini', groq: 'Groq', nvidia: 'NVIDIA', ollama: 'Ollama', openrouter: 'OpenRouter',
};

export function ChatModelBrowser({api, path, selected, close, onSelect, managed, reset}: {
  api: Api; path: string; selected: [string | null, string | null]; close: () => void;
  managed: boolean; reset: () => Promise<void>;
  onSelect: (provider: string, model: ChatModel) => Promise<void>;
}) {
  const catalog = useResource<{providers: ProviderModels[]}>(api, path);
  const [search, setSearch] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const term = search.trim().toLowerCase();
  const groups = catalog.value?.providers.map(group => {
    const label = labels[group.provider] ?? group.provider;
    const models = group.models.filter(model => `${label} ${group.provider} ${model.id}`.toLowerCase().includes(term));
    return {...group, label, models};
  }).filter(group => group.models.length || (!term && group.provider === 'aihorde'));
  async function choose(provider: string, model: ChatModel) {
    setBusy(true);
    setError('');
    try {await onSelect(provider, model);}
    catch (failure) {setError(errorText(failure));}
    finally {setBusy(false);}
  }

  async function automatic() {
    setBusy(true);
    setError('');
    try {await reset();}
    catch (failure) {setError(errorText(failure));}
    finally {setBusy(false);}
  }
  return <Modal editor="Chat" title="Choose model" close={close}>
    <div className="stack">
      <p className="muted">Select a route for this conversation.</p>
      <Field name="Find a model"><input type="search" aria-label="Search models" value={search}
        onChange={event => setSearch(event.target.value)} placeholder="Search available models"/></Field>
      {!term && <Button className="chat-model-choice" disabled={busy} onClick={automatic} aria-pressed={!selected[0]}>
        {managed ? 'Default route' : 'Automatic routing'}{!selected[0] && <small className="muted">Selected</small>}
      </Button>}
      <ResourceStatus resource={catalog} waiting="Loading provider catalogs…"/>
      <ErrorNotice message={error}/>
      {groups?.length === 0 && <p className="resource-empty" role="status">
        {term ? 'No matching models.' : 'No models available for this chat.'}
      </p>}
      {groups?.map(({provider, label, status, models}) => <section key={provider} className="chat-model-group">
        {!models.length && <h3>{label}</h3>}
        {status === 'unavailable' && <p className="muted">{label} · Live catalog unavailable</p>}
        {provider === 'aihorde' && status === 'live' && !models.length &&
          <p className="muted">No approved models have active chat workers.</p>}
        {models.map(model => {
          const current = selected[0] === provider && selected[1] === model.id;
          const details = [
            model.configured ? 'Configured' : '',
            status === 'live' && !model.listed ? 'Missing from live catalog' : '',
            model.images ? 'Accepts images' : '',
            model.context_tokens ? `${model.context_tokens.toLocaleString()} context tokens` : '',
            model.output_tokens ? `${model.output_tokens.toLocaleString()} output tokens` : '',
            model.availability ? hordeAvailability(model.availability) : '',
          ].filter(Boolean).join(' · ');
          return <Button key={model.id} className="chat-model-choice" disabled={busy} aria-pressed={current}
            onClick={() => void choose(provider, model)}>
            <span><strong>{label} · {model.id}</strong>{details && <small className="muted">{details}</small>}</span>
            {current ? <Check size={16} aria-label="Selected"/> : <ChevronRight size={16} aria-hidden="true"/>}
          </Button>;
        })}
      </section>)}
      <Button className="primary" disabled={busy} onClick={automatic}>{managed ? 'Use default' : 'Use automatic'}</Button>
    </div>
  </Modal>;
}
