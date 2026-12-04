ALTER TABLE cognitive_goals ADD COLUMN origin TEXT NOT NULL DEFAULT 'owner'
    CHECK(origin IN ('owner','autonomous','planner'));
ALTER TABLE cognitive_goals ADD COLUMN topic TEXT;
ALTER TABLE cognitive_goals ADD COLUMN no_progress INTEGER NOT NULL DEFAULT 0;
ALTER TABLE cognitive_goals ADD COLUMN replans INTEGER NOT NULL DEFAULT 0;
ALTER TABLE cognitive_goals ADD COLUMN last_action TEXT;
ALTER TABLE cognitive_goals ADD COLUMN reflected_at INTEGER NOT NULL DEFAULT 0;
ALTER TABLE cognitive_goals ADD COLUMN recovery TEXT;
CREATE UNIQUE INDEX cognition_planner_agent ON cognitive_goals(agent_id) WHERE origin='planner';
CREATE TABLE cognitive_topics (
    agent_id TEXT NOT NULL REFERENCES cognitive_policies(agent_id) ON DELETE CASCADE,
    topic TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY(agent_id,topic)
);
CREATE TABLE cognitive_discoveries (
    goal_id TEXT PRIMARY KEY REFERENCES cognitive_goals(id) ON DELETE CASCADE,
    topic TEXT NOT NULL,
    sources TEXT NOT NULL CHECK(json_valid(sources)),
    created_at INTEGER NOT NULL
);
CREATE TABLE cognitive_research_usage (
    agent_id TEXT NOT NULL REFERENCES cognitive_policies(agent_id) ON DELETE CASCADE,
    day INTEGER NOT NULL,
    requests INTEGER NOT NULL,
    PRIMARY KEY(agent_id,day)
);
CREATE TABLE cognitive_lessons (
    goal_id TEXT PRIMARY KEY REFERENCES cognitive_goals(id) ON DELETE CASCADE,
    evidence_id INTEGER NOT NULL,
    insight TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
UPDATE cognitive_goals SET next_run=CAST(strftime('%s','now') AS INTEGER),
    recovery='retry' WHERE status='active' AND failures>=3 AND used_steps<8 AND next_run IS NULL;
