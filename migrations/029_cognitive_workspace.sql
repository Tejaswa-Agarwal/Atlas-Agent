ALTER TABLE cognitive_goals ADD COLUMN workspace_target TEXT;
ALTER TABLE cognitive_goals ADD COLUMN workspace_base_revision TEXT;

CREATE TABLE cognitive_workspace_files (
    agent_id TEXT NOT NULL REFERENCES agents(id),
    name TEXT NOT NULL,
    content TEXT NOT NULL CHECK(length(CAST(content AS BLOB))<=16384),
    revision TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY(agent_id,name)
) WITHOUT ROWID;

CREATE TABLE cognitive_write_proposals (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    goal_id TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL CHECK(length(CAST(content AS BLOB))<=16384),
    original_content TEXT,
    original_revision TEXT,
    status TEXT NOT NULL CHECK(status IN ('pending','applied','declined','cancelled','expired','conflict')),
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    decided_at INTEGER,
    applied_revision TEXT,
    FOREIGN KEY(agent_id,goal_id) REFERENCES cognitive_goals(agent_id,id) ON DELETE CASCADE
);
CREATE INDEX cognitive_writes_agent ON cognitive_write_proposals(agent_id,created_at DESC);
CREATE UNIQUE INDEX cognitive_write_pending ON cognitive_write_proposals(goal_id) WHERE status='pending';
