import {useEffect, useState} from 'react';
import type {Api} from './api';
import {Button, Field, Modal} from './components';
import {ActionForm, ResourceStatus, Screen, useResource} from './management';

type Mode = 'off' | 'paused' | 'active';
type Status = 'active' | 'paused' | 'complete' | 'abandoned';
type Goal = {
  id: string; parent_id: string | null; depends_on: string | null; objective: string; criterion: string;
  priority: number; status: Status; progress: string; used_steps: number; failures: number;
  next_run: number | null; running: number; checkpoint: number; workspace_target: string | null;
  origin: 'owner' | 'autonomous'; topic: string | null; no_progress: number; replans: number;
  recovery: string | null;
};
const controls = [
  ['curiosity', 'Curiosity', 0, 100], ['initiative', 'Initiative', 0, 100],
  ['task_motivation', 'Task motivation', 0, 100], ['reflection', 'Reflection', 0, 100],
  ['confidence_prior', 'Initial knowledge confidence', 0, 100], ['idle_seconds', 'Minimum wait in seconds', 15, 3600],
  ['attempts_per_day', 'Provider attempts per day', 1, 48],
] as const;
const tiers = ['lightweight', 'primary', 'advanced'] as const;
type Tier = typeof tiers[number];
type InferenceLimits = {
  output_tokens: number | null; thinking: 'provider' | 'off' | 'on'; reasoning_budget: number | null;
  attempt_seconds: number | null; deadline_seconds: number;
};
const optionalNumber = (data: FormData, field: string) => {
  const value = data.get(field);
  return value ? Number(value) : null;
};
function inferenceSettings(data: FormData) {
  return Object.fromEntries(tiers.map(tier => {
    const thinking = data.get(tier + '_thinking');
    return [tier, {
      thinking,
      output_tokens: optionalNumber(data, tier + '_output'),
      reasoning_budget: thinking === 'on' ? optionalNumber(data, tier + '_reasoning') : null,
      attempt_seconds: optionalNumber(data, tier + '_attempt'),
      deadline_seconds: Number(data.get(tier + '_deadline')),
    }];
  }));
}

function TierFields({tier, limits}: {tier: Tier; limits: InferenceLimits}) {
  const [thinking, setThinking] = useState(limits.thinking);
  const title = tier[0].toUpperCase() + tier.slice(1);
  return <details>
    <summary>{title} inference limits</summary>
    <div className="stack mt-3">
      <Field name={title + ' output tokens'}><input name={tier + '_output'} type="number" min={1} max={32768}
        defaultValue={limits.output_tokens ?? ''} placeholder="Agent default"/></Field>
      <Field name={title + ' thinking'}><select name={tier + '_thinking'} value={thinking}
        onChange={event => setThinking(event.target.value as InferenceLimits['thinking'])}>
        <option value="provider">Route default</option><option value="off">Disable where supported</option>
        <option value="on">Enable where supported</option>
      </select></Field>
      {thinking === 'on' && <Field name={title + ' reasoning tokens'}><input name={tier + '_reasoning'}
        type="number" min={1} max={32768} defaultValue={limits.reasoning_budget ?? ''} placeholder="Automatic within output cap"/></Field>}
      <Field name={title + ' attempt timeout in seconds'}><input name={tier + '_attempt'} type="number" min={1} max={120}
        defaultValue={limits.attempt_seconds ?? ''} placeholder="Route timeout"/></Field>
      <Field name={title + ' overall deadline in seconds'}><input name={tier + '_deadline'} type="number" min={1} max={600}
        required defaultValue={limits.deadline_seconds}/></Field>
    </div>
  </details>;
}

type Settings = Record<typeof controls[number][0], number> & Record<Tier, InferenceLimits> & {
  workspace_writes: boolean; observe_jobs: boolean; notify_discord: boolean; light_route: string[]; advanced_route: string[];
  self_goals: boolean; independent_notes: boolean; autonomous_research: boolean; learn_from_evidence: boolean;
  research_topics: string[]; research_per_day: number;
};
type Proposal = {id: string; goal_id: string; name: string; status: string; expires_at: number};
type WorkspaceFile = {name: string; revision: string; updated_at: number};
type Overview = {
  proposals: Proposal[]; files: WorkspaceFile[];
  profile: {interests: string; learned_guidance: string}; mode: Mode; agent_paused: boolean; goals: Goal[]; settings: Settings; routes: string[][];
  experimental: boolean; research_requests: number;
  reliability: {provider: string; model: string; attempts: number; responses: number; validated: number;
    actions: number; cooldown_until: number; last_latency_ms: number | null; last_actual_model: string | null;
    last_finish_reason: string | null}[];
  exploration: {progress: string; next_run: number | null; running: number; recovery: string | null} | null;
  discoveries: {goal_id: string; topic: string; sources: {title: string; url: string; snippet: string}[]; created_at: number}[];
  lessons: {goal_id: string; insight: string; created_at: number}[];
  motivations: Record<string, number>; usage: {attempts: number; reserved_tokens: number; reported_attempts: number; input_tokens: number; output_tokens: number};
  timeline: {id: number; goal_id: string | null; phase: string; summary: string; provider: string | null; model: string | null; created_at: number}[];
  evidence: {id: number; goal_id: string; kind: 'observed' | 'inferred' | 'owner' | 'job'; content: string; created_at: number}[];
};
type Agents = {agents: {id: string; name: string; archived: boolean}[]};
const time = (seconds: number) => new Date(seconds * 1000).toLocaleString();
const labels = {observed:'Verified observation', inferred:'Inference', owner:'Owner supplied', job:'Job status'};

export default function Cognition({api}: {api: Api}) {
  const agents = useResource<Agents>(api, 'agents/manage');
  const [selected, setSelected] = useState('');
  const listed = agents.value?.agents.filter(agent => !agent.archived) ?? [];
  const aid = listed.find(agent => selected === agent.id)?.id ?? listed[0]?.id;
  return <Screen title="Cognition" description="Authorize goals and review independent background activity.">
    <ResourceStatus resource={agents}/>
    {agents.value && !aid && <p className="resource-empty">Create a managed agent before enabling cognition.</p>}
    {aid && <>
      <Field name="Cognitive agent"><select aria-label="Cognitive agent" value={aid} onChange={event => setSelected(event.target.value)}>
        {listed.map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
      </select></Field>
      <AgentCognition key={aid} api={api} aid={aid}/>
    </>}
  </Screen>;
}

function AgentCognition({api, aid}: {api: Api; aid: string}) {
  const path = 'agents/manage/' + aid + '/cognition';
  const overview = useResource<Overview>(api, path);
  const [dialog, setDialog] = useState<'settings' | 'profile' | 'goal' | 'signal' | 'stop'>();
  const [target, setTarget] = useState<Goal>();
  const {value, reload} = overview;
  const running = value?.goals.find(goal => goal.running);
  const earliest = value?.goals
    .filter(goal => goal.status === 'active' && goal.next_run !== null && (!goal.depends_on ||
      value.goals.some(dependency => dependency.id === goal.depends_on && dependency.status === 'complete')))
    .reduce<number | null>((first, goal) => first === null ? goal.next_run : Math.min(first, goal.next_run!), null);
  useEffect(() => {
    if (value?.mode !== 'active') return;
    const timer = window.setTimeout(reload, 3500);
    return () => window.clearTimeout(timer);
  }, [value, reload]);
  const done = () => {setDialog(undefined); reload();};
  function action(url: string, label: string, body = {}, method = 'PUT') {
    return <ActionForm action={label} onSubmit={async () => {await api(path + url, method, {...body, confirm:true}); reload();}}>
      {null}
    </ActionForm>;
  }
  function go(next: typeof dialog, goal?: Goal) {
    setTarget(goal); setDialog(next);
  }
  return <>
    <ResourceStatus resource={overview}/>
    {value && <>
      <section className="policy-panel">
        <h2>Controller</h2>
        <p role="status">{value.agent_paused ? 'Agent paused' : value.mode === 'off' ? 'Disabled' : value.mode === 'paused' ? 'Paused' :
          running ? 'Working on ' + running.objective : value.exploration?.running ? 'Choosing an independent goal' : 'Waiting for eligible work'}</p>
        {value.mode === 'active' && !value.agent_paused && <>
          {earliest != null && <p className="muted">Next eligible goal cycle · {time(earliest)}</p>}
          {earliest == null && value.exploration?.next_run && <p className="muted">Next exploration cycle · {time(value.exploration.next_run)}</p>}
          {value.exploration?.progress && <p className="muted">{value.exploration.progress}</p>}
        </>}
        <div className="command-row mt-3">
          {value.mode === 'active' ? action('/mode', 'Pause cognition', {mode:'paused'})
            : !value.agent_paused && action('/mode', value.mode === 'off' ? 'Enable cognition' : 'Resume cognition', {mode:'active'})}
          {value.mode !== 'off' && action('/mode', 'Disable cognition', {mode:'off'})}
          <Button onClick={() => go('settings')}>Settings</Button>
          <Button onClick={() => go('stop')}>Emergency stop</Button>
          <Button onClick={reload}>Refresh activity</Button>
        </div>
      </section>
      <div className="agent-layout">
        <section className="policy-panel">
          <header className="command-row"><h2>Goals</h2><Button className="primary" onClick={() => go('goal')}>Authorize goal</Button></header>
          {value.goals.length === 0 && <p className="muted">No goals authorized.</p>}
          {value.goals.map(goal => {
            const dependency = value.goals.find(g => g.id === goal.depends_on);
            const ended = goal.status === 'complete' || goal.status === 'abandoned';
            return <article className="policy-panel" key={goal.id}>
              <h3>{goal.objective}</h3>
              {goal.origin === 'autonomous' && <p className="muted">Self-generated · {goal.topic}</p>}
              <p className="muted">Completion criterion · {goal.criterion}</p>
              {goal.workspace_target && <p className="muted">Workspace target · {goal.workspace_target}</p>}
              <p>{goal.running ? 'Running' : goal.checkpoint ? 'Decision checkpointed' : goal.status === 'complete' ? 'Completed by agent assessment' : goal.status}
                {' · '}{goal.used_steps} actions
                {!ended && dependency && dependency.status !== 'complete' ? ' · Waiting for ' + dependency.objective : ''}
                {!ended && goal.next_run ? ' · Eligible ' + time(goal.next_run) : ''}</p>
              {goal.progress && <p>{goal.progress}</p>}
              {(goal.no_progress > 0 || goal.replans > 0) && <p className="muted">
                {goal.no_progress} recent actions without verified progress · {goal.replans} replans
              </p>}
              {goal.recovery && <p className="muted">{goal.recovery === 'configuration'
                ? 'Provider configuration requires attention. A later retry is scheduled.'
                : goal.recovery === 'decision' ? 'Waiting to retry an invalid or incomplete decision.'
                : goal.recovery === 'budget' ? 'Waiting for the daily allowance to reset.'
                : 'Waiting to retry provider activity.'}</p>}
              {!ended ? <div className="command-row">
                <Button onClick={() => go('goal', goal)}>Revise</Button>
                <Button onClick={() => go('signal', goal)}>Add evidence</Button>
                {goal.status === 'active' ? action('/goals/' + goal.id + '/status', 'Pause goal', {status:'paused'})
                  : action('/goals/' + goal.id + '/status', 'Resume goal', {status:'active'})}
                {action('/goals/' + goal.id + '/status', 'Abandon', {status:'abandoned'})}
              </div> : !value.goals.some(g => (g.status === 'active' || g.status === 'paused') &&
                (g.depends_on === goal.id || g.parent_id === goal.id)) &&
                action('/goals/' + goal.id, 'Delete goal', {}, 'DELETE')}
            </article>;
          })}
        </section>
        <section className="policy-panel">
          <h2>Motivation and usage</h2>
          <dl className="agent-values">
            {Object.entries(value.motivations).map(([name, level]) => <div key={name}>
              <dt>{name.replaceAll('_', ' ')}</dt><dd>{level} / 100</dd>
            </div>)}
            <div><dt>Provider attempts today (UTC)</dt><dd>{value.usage.attempts} / {value.settings.attempts_per_day}</dd></div>
            <div><dt>Reserved output tokens today (UTC)</dt><dd>{value.usage.reserved_tokens.toLocaleString()}</dd></div>
            {value.settings.autonomous_research && <div><dt>Autonomous searches today (UTC)</dt>
              <dd>{value.research_requests} / {value.settings.research_per_day}</dd></div>}
          </dl>
          {value.usage.reported_attempts > 0 && <p>Provider-reported tokens for {value.usage.reported_attempts} of {value.usage.attempts} attempts
            {' · '}{value.usage.input_tokens.toLocaleString()} input and {value.usage.output_tokens.toLocaleString()} output.</p>}
          <p className="muted">Cost estimates are unavailable.</p>
        </section>
        <WorkspaceReview api={api} path={path} proposals={value.proposals} files={value.files}
          active={value.mode === 'active' && !value.agent_paused} reload={reload}/>
        {value.experimental && <section className="policy-panel">
          <h2>Research and learned interests</h2>
          {value.discoveries.length === 0 && <p className="muted">No autonomous searches recorded.</p>}
          {value.discoveries.map(item => <article key={item.goal_id}>
            <h3>{item.topic}</h3><p className="muted">{time(item.created_at)}</p>
            {item.sources.length ? <ul>{item.sources.map((source, index) => <li key={index}>
              <strong>{source.title || 'Public search result'}</strong>
              <p className="muted break-all">{source.url}</p>
            </li>)}</ul> : <p className="muted">No usable sources returned.</p>}
          </article>)}
          {value.lessons.map(lesson => <div className="note-row" key={lesson.goal_id}>
            <div><strong>Inferred lesson</strong><p>{lesson.insight}</p><small>{time(lesson.created_at)}</small></div>
          </div>)}
        </section>}
        <section className="policy-panel">
          <h2>Activity timeline</h2>
          {value.timeline.length === 0 && <p className="muted">No activity recorded.</p>}
          <ol>{value.timeline.map(event => <li className="note-row" key={event.id}>
            <div><strong>{event.phase}</strong><p>{event.summary}</p>
              <small>{time(event.created_at)}{event.provider ? ' · ' + event.provider + ' / ' + event.model : ''}</small>
            </div>
          </li>)}</ol>
        </section>
        {!!value.reliability?.length && <section className="policy-panel">
          <h2>Cognitive route reliability</h2>
          {value.reliability.map(item => <div className="note-row" key={item.provider + '/' + item.model}>
            <div><strong className="break-all">{item.provider} / {item.model}</strong>
              <p>{item.attempts} attempts · {item.responses} responses · {item.validated} valid decisions · {item.actions} actions</p>
              {item.last_actual_model && <p className="muted break-all">Last model · {item.last_actual_model}</p>}
              {item.last_finish_reason && <p className="muted">Last finish reason · {item.last_finish_reason}</p>}
              {item.last_latency_ms !== null && <p className="muted">Last latency · {(item.last_latency_ms / 1000).toFixed(1)}s</p>}
              {item.cooldown_until > Date.now() / 1000 && <p className="muted">Cooling down until {time(item.cooldown_until)}</p>}
            </div>
          </div>)}
        </section>}
        <section className="policy-panel">
          <h2>Evidence and reflections</h2>
          <Button onClick={() => go('profile')}>Edit learned profile</Button>
          {value.profile.interests && <p>Interests · {value.profile.interests}</p>}
          {value.profile.learned_guidance && <p>Guidance · {value.profile.learned_guidance}</p>}
          {value.evidence.length === 0 && <p className="muted">No evidence recorded.</p>}
          <ol>{value.evidence.map(entry => <li className="note-row" key={entry.id}>
            <div><strong>{labels[entry.kind]}</strong><p>{entry.content}</p><small>{time(entry.created_at)}</small></div>
          </li>)}</ol>
        </section>
      </div>
      {dialog === 'settings' && <SettingsDialog api={api} path={path} done={done}/>}
      {dialog === 'profile' && <Modal title="Learned profile" close={done}>
        <p className="muted">Review evidence and choose which interests or lessons to carry into future decisions. Core identity and tool permissions remain in Manage Agents.</p>
        <ActionForm action="Save learned profile" onSubmit={async data => {
          await api(path + '/profile', 'PUT', {interests:data.get('interests'),
            learned_guidance:data.get('learned_guidance'), confirm:true});
          done();
        }}>
          <Field name="Interests"><textarea name="interests" maxLength={200} defaultValue={value.profile.interests}/></Field>
          <Field name="Learned guidance"><textarea name="learned_guidance" maxLength={350} defaultValue={value.profile.learned_guidance}/></Field>
        </ActionForm>
      </Modal>}
      {dialog === 'goal' && <Modal title={target ? 'Revise goal' : 'Authorize goal'} close={done}>
        <ActionForm action={target ? 'Save revision' : 'Authorize'} onSubmit={async data => {
          await api(path + '/goals' + (target ? '/' + target.id : ''), target ? 'PUT' : 'POST', {
            objective: data.get('objective'), criterion: data.get('criterion'), priority: Number(data.get('priority')),
            depends_on: data.get('dependency') || null, workspace_target: data.get('workspace_target') || null, confirm:true,
          });
          done();
        }}>
          <Field name="Authorized objective"><textarea name="objective" required maxLength={360} defaultValue={target?.objective}/></Field>
          <Field name="Completion criterion"><textarea name="criterion" required maxLength={360} defaultValue={target?.criterion}/></Field>
          <Field name="Priority"><input name="priority" type="number" min={1} max={5} required defaultValue={target?.priority ?? 3}/></Field>
          <Field name="Workspace filename (optional)"><input name="workspace_target" maxLength={76}
            defaultValue={target?.workspace_target ?? ''} placeholder="release-notes.md"/></Field>
          <Field name="Depends on"><select name="dependency" defaultValue={target?.depends_on ?? ''}>
            <option value="">No dependency</option>
            {value.goals.filter(g => g.id !== target?.id && (!target || g.parent_id !== target.id) && g.status !== 'abandoned').map(g =>
              <option key={g.id} value={g.id}>{g.objective}</option>)}
          </select></Field>
        </ActionForm>
      </Modal>}
      {dialog === 'signal' && target && <Modal title="Add goal evidence" close={done}>
        <ActionForm action="Submit evidence" onSubmit={async data => {
          await api(path + '/goals/' + target.id + '/signal', 'POST', {evidence:data.get('evidence'),confirm:true});
          done();
        }}>
          <Field name="Evidence"><textarea name="evidence" maxLength={500} required/></Field>
        </ActionForm>
      </Modal>}
      {dialog === 'stop' && <Modal title="Emergency stop" close={done}>
        <p>Disable cognition, pause active goals, and discard pending decisions and workspace proposals for this agent.</p>
        <ActionForm action="Stop autonomous activity" onSubmit={async () => {
          await api(path + '/mode', 'PUT', {mode:'stop', confirm:true}); done();
        }}>{null}</ActionForm>
      </Modal>}
    </>}
  </>;
}

function SettingsDialog({api, path, done}: {api: Api; path: string; done: () => void}) {
  const resource = useResource<Overview>(api, path);
  const {value} = resource;
  return <Modal title="Cognitive settings" close={done}>
    <ResourceStatus resource={resource}/>
    {value && <ActionForm action="Save cognitive settings" onSubmit={async data => {
      await api(path + '/settings', 'PUT', {
        ...Object.fromEntries(controls.map(([key]) => [key, Number(data.get(key))])),
        ...inferenceSettings(data),
        light_route: JSON.parse(String(data.get('light_route'))), advanced_route: JSON.parse(String(data.get('advanced_route'))),
        workspace_writes: data.has('workspace_writes'), observe_jobs: data.has('observe_jobs'), notify_discord: data.has('notify_discord'), confirm:true,
        self_goals: data.has('self_goals'), independent_notes: data.has('independent_notes'),
        autonomous_research: data.has('autonomous_research'), learn_from_evidence: data.has('learn_from_evidence'),
        research_topics: String(data.get('research_topics') ?? '').split('\n').map(topic => topic.trim()).filter(Boolean),
        research_per_day: Number(data.get('research_per_day') ?? value.settings.research_per_day),
      });
      done();
    }}>
      {controls.map(([key, title, min, max]) => <Field key={key} name={title}>
        <input name={key} type="number" required min={min} max={max} defaultValue={value.settings[key]}/>
      </Field>)}
      {([['light_route','Lightweight route'], ['advanced_route','Advanced route']] as const).map(([key, title]) =>
        <Field name={title} key={key}><select name={key} defaultValue={JSON.stringify(value.settings[key])}>
          <option value="[]">Agent model chain</option>
          {value.routes.map(pair => <option key={JSON.stringify(pair)} value={JSON.stringify(pair)}>{pair.join(' / ')}</option>)}
        </select></Field>)}
      <p className="muted">Tier output limits apply only to cognition. Provider caps and daily agent quotas still apply.
        The overall deadline includes retries and fallback. Reasoning controls apply on supported NVIDIA and Gemini routes.</p>
      {tiers.map(tier => <TierFields key={tier} tier={tier} limits={value.settings[tier]}/>)}
      <label><input type="checkbox" name="workspace_writes" defaultChecked={value.settings.workspace_writes}/> Allow workspace proposals for review</label>
      <label><input type="checkbox" name="observe_jobs" defaultChecked={value.settings.observe_jobs}/> Observe managed job status</label>
      <label><input type="checkbox" name="notify_discord" defaultChecked={value.settings.notify_discord}/> Notify linked owner on Discord when a goal completes</label>
      {value.experimental && <fieldset className="stack">
        <legend>Independent activity</legend>
        <label><input type="checkbox" name="self_goals" defaultChecked={value.settings.self_goals}/> Generate primary goals from approved topics</label>
        <label><input type="checkbox" name="independent_notes" defaultChecked={value.settings.independent_notes}/> Read and write private journal and research notes</label>
        <label><input type="checkbox" name="autonomous_research" defaultChecked={value.settings.autonomous_research}/> Search approved public topics through SearXNG</label>
        <label><input type="checkbox" name="learn_from_evidence" defaultChecked={value.settings.learn_from_evidence}/> Carry evidence-linked lessons into future decisions</label>
        <Field name="Approved research topics (one per line)"><textarea name="research_topics" rows={4}
          defaultValue={value.settings.research_topics.join('\n')}/></Field>
        <Field name="Search requests per day"><input name="research_per_day" type="number" min={1} max={10}
          defaultValue={value.settings.research_per_day} required/></Field>
      </fieldset>}
    </ActionForm>}
  </Modal>;
}

function WorkspaceReview({api, path, proposals, files, active, reload}: {
  api: Api; path: string; proposals: Proposal[]; files: WorkspaceFile[]; active: boolean; reload: () => void;
}) {
  const [selected, setSelected] = useState<{kind: 'proposal' | 'file'; key: string}>();
  const detailPath = selected ? path + (selected.kind === 'proposal' ? '/write-proposals/' : '/workspace/') + encodeURIComponent(selected.key) : '';
  const detail = useResource<{name: string; content: string; revision?: string; status?: string; original_content?: string | null}>(api, detailPath);
  const [confirmation, setConfirmation] = useState<'approve' | 'decline' | 'delete'>();
  const [notice, setNotice] = useState('');
  const done = () => {setSelected(undefined); setConfirmation(undefined); reload();};

  return <section className="policy-panel">
    <h2>Agent workspace</h2>
    {notice && <p role="status">{notice}</p>}
    {files.length === 0 && <p className="muted">No approved documents.</p>}
    {files.map(file => <div className="note-row" key={file.name}>
      <span>{file.name}</span><Button onClick={() => setSelected({kind:'file',key:file.name})}>Open {file.name}</Button>
    </div>)}
    <h3>Write proposals</h3>
    {proposals.length === 0 && <p className="muted">No proposals to review.</p>}
    {proposals.map(item => <div className="note-row" key={item.id}>
      <span>{item.name} · {item.status}</span>
      <Button onClick={() => setSelected({kind:'proposal',key:item.id})}>Review {item.name}</Button>
    </div>)}
    {selected && <Modal title={selected.kind === 'proposal' ? 'Review cognitive workspace change' : 'Workspace document'} close={done}>
      <ResourceStatus resource={detail}/>
      {detail.value && <>
        <h3>{detail.value.name}</h3>
        {selected.kind === 'proposal' && <div className="review-comparison">
          <section><h4>Original content</h4>{detail.value.original_content === null ? <p>New document</p> :
            <pre className="file-content">{detail.value.original_content}</pre>}</section>
          <section><h4>Proposed content</h4><pre className="file-content">{detail.value.content}</pre></section>
        </div>}
        {selected.kind === 'file' && <pre className="file-content">{detail.value.content}</pre>}
        {confirmation && <ActionForm key={confirmation} action={confirmation === 'approve' ? 'Confirm approval' :
          confirmation === 'decline' ? 'Confirm rejection' : 'Confirm removal'} onSubmit={async () => {
          if (confirmation === 'delete') {
            await api(detailPath, 'DELETE', {revision:detail.value?.revision,confirm:true});
            setNotice('Workspace document removed.');
          } else {
            const result = await api<{status: string}>(detailPath + '/decision', 'POST',
              {approve:confirmation === 'approve',confirm:true});
            setNotice(result.status === 'applied' ? 'Workspace change applied.' : result.status === 'conflict'
              ? 'The file changed since the draft. Atlas kept the newer version.' : 'Workspace proposal rejected.');
          }
          done();
        }}>
          <p>{confirmation === 'approve' ? 'Apply the displayed text to this agent’s workspace?' :
            confirmation === 'decline' ? 'Reject this proposed text?' : 'Remove this document from the agent’s workspace?'}</p>
          <Button onClick={() => setConfirmation(undefined)}>Back</Button>
        </ActionForm>}
        {!confirmation && selected.kind === 'file' && <div className="command-row">
          <a className="button" href={'/v1/' + detailPath + '?download=true'}>Download</a>
          <Button onClick={() => setConfirmation('delete')}>Remove document</Button>
        </div>}
        {!confirmation && detail.value.status === 'pending' && <div className="command-row">
          <Button onClick={() => setConfirmation('decline')}>Reject proposal</Button>
          <Button className="primary" disabled={!active} onClick={() => setConfirmation('approve')}>Approve proposal</Button>
        </div>}
        {detail.value.status && detail.value.status !== 'pending' && <p className="muted">Status · {detail.value.status}</p>}
      </>}
    </Modal>}
  </section>;
}
