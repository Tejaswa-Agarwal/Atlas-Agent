CREATE TABLE cognitive_policies (
    agent_id TEXT PRIMARY KEY REFERENCES agents(id) ON DELETE CASCADE,
    mode TEXT NOT NULL CHECK(mode IN ('off','paused','active')),
    settings TEXT NOT NULL CHECK(json_valid(settings))
);
CREATE TABLE cognitive_goals (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL REFERENCES cognitive_policies(agent_id) ON DELETE CASCADE,
    parent_id TEXT,
    depends_on TEXT,
    objective TEXT NOT NULL,
    criterion TEXT NOT NULL,
    priority INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','paused','complete','abandoned')),
    progress TEXT NOT NULL DEFAULT '',
    pending TEXT CHECK(pending IS NULL OR json_valid(pending)),
    used_steps INTEGER NOT NULL DEFAULT 0,
    failures INTEGER NOT NULL DEFAULT 0,
    next_run INTEGER,
    lease TEXT,
    updated_at INTEGER NOT NULL,
    UNIQUE(agent_id,id),
    FOREIGN KEY(agent_id,parent_id) REFERENCES cognitive_goals(agent_id,id),
    FOREIGN KEY(agent_id,depends_on) REFERENCES cognitive_goals(agent_id,id)
);
CREATE INDEX cognition_due ON cognitive_goals(status,next_run,priority) WHERE next_run IS NOT NULL;
CREATE INDEX cognition_goals_agent ON cognitive_goals(agent_id,updated_at DESC);
CREATE UNIQUE INDEX cognition_child ON cognitive_goals(parent_id) WHERE parent_id IS NOT NULL;

CREATE TABLE cognitive_evidence (
    id INTEGER PRIMARY KEY,
    goal_id TEXT NOT NULL REFERENCES cognitive_goals(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK(kind IN ('owner','observed','inferred','job')),
    content TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE(goal_id,kind,content)
);
CREATE INDEX cognition_evidence_goal ON cognitive_evidence(goal_id,id DESC);
CREATE TABLE cognitive_activity (
    id INTEGER PRIMARY KEY,
    agent_id TEXT NOT NULL REFERENCES cognitive_policies(agent_id) ON DELETE CASCADE,
    goal_id TEXT REFERENCES cognitive_goals(id) ON DELETE CASCADE,
    phase TEXT NOT NULL,
    summary TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    created_at INTEGER NOT NULL
);
CREATE INDEX cognition_activity_agent ON cognitive_activity(agent_id,id DESC);
CREATE TABLE cognitive_usage (
    agent_id TEXT NOT NULL REFERENCES cognitive_policies(agent_id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    attempts INTEGER NOT NULL,
    reserved_tokens INTEGER NOT NULL,
    reported_attempts INTEGER NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(agent_id,day)
);
CREATE TABLE cognitive_profiles (
    agent_id TEXT PRIMARY KEY REFERENCES cognitive_policies(agent_id) ON DELETE CASCADE,
    interests TEXT NOT NULL,
    learned_guidance TEXT NOT NULL
);
