CREATE TABLE agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    avatar TEXT NOT NULL,
    purpose TEXT NOT NULL,
    identity_md TEXT NOT NULL,
    soul_md TEXT NOT NULL,
    knowledge_md TEXT NOT NULL,
    routes TEXT NOT NULL CHECK(json_valid(routes)),
    grants TEXT NOT NULL CHECK(json_valid(grants)),
    visibility TEXT NOT NULL DEFAULT 'private' CHECK(visibility IN ('private','restricted','public')),
    published INTEGER NOT NULL DEFAULT 0 CHECK(published IN (0,1)),
    paused INTEGER NOT NULL DEFAULT 0 CHECK(paused IN (0,1)),
    archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)),
    memory_enabled INTEGER NOT NULL DEFAULT 0 CHECK(memory_enabled IN (0,1)),
    context_tokens INTEGER NOT NULL DEFAULT 8192 CHECK(context_tokens BETWEEN 2048 AND 32000),
    experimental INTEGER NOT NULL DEFAULT 0 CHECK(experimental IN (0,1)),
    concurrency INTEGER NOT NULL CHECK(concurrency BETWEEN 1 AND 8),
    max_tokens INTEGER NOT NULL CHECK(max_tokens BETWEEN 1 AND 8192),
    daily_tokens INTEGER NOT NULL CHECK(daily_tokens BETWEEN 1 AND 10000000),
    turns INTEGER NOT NULL CHECK(turns BETWEEN 1 AND 8),
    calls INTEGER NOT NULL CHECK(calls BETWEEN 0 AND 10),
    deleted INTEGER NOT NULL DEFAULT 0 CHECK(deleted IN (0,1))
);
CREATE TABLE agent_access (
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY(agent_id,user_id)
) WITHOUT ROWID;
CREATE TABLE agent_default (
    id INTEGER PRIMARY KEY CHECK(id=1),
    agent_id TEXT REFERENCES agents(id) ON DELETE SET NULL
);
INSERT INTO agent_default(id,agent_id) VALUES(1,NULL);
CREATE TABLE agent_daily_usage (
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    reserved_tokens INTEGER NOT NULL,
    attempts INTEGER NOT NULL,
    PRIMARY KEY(agent_id,day)
) WITHOUT ROWID;
ALTER TABLE conversations ADD COLUMN agent_id TEXT REFERENCES agents(id);
CREATE INDEX conversations_agent ON conversations(agent_id,id);

ALTER TABLE job_schedules ADD COLUMN agent_id TEXT REFERENCES agents(id);
ALTER TABLE jobs ADD COLUMN agent_id TEXT REFERENCES agents(id);
CREATE UNIQUE INDEX schedule_managed_agent ON job_schedules(agent_id) WHERE agent_id IS NOT NULL;
CREATE INDEX jobs_managed_agent ON jobs(agent_id,status) WHERE agent_id IS NOT NULL;
DROP TRIGGER enqueue_scheduled_run;
CREATE TRIGGER enqueue_scheduled_run AFTER UPDATE OF next_run ON job_schedules
WHEN NEW.enabled=1 AND NEW.next_run>OLD.next_run AND (NEW.agent_id IS NULL OR NOT EXISTS(
    SELECT 1 FROM jobs WHERE agent_id=NEW.agent_id AND status IN ('queued','running')
)) BEGIN
    INSERT INTO jobs(id,owner_id,project_id,schedule_id,spec,kind,run_at,agent_id)
    VALUES(lower(hex(randomblob(16))),NEW.owner_id,NEW.project_id,NEW.id,NEW.spec,
           json_extract(NEW.spec,'$.kind'),OLD.next_run,NEW.agent_id);
END;

CREATE TABLE agent_memories (
    id INTEGER PRIMARY KEY,
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(agent_id,user_id,kind,content)
);
CREATE INDEX agent_memories_recent ON agent_memories(agent_id,user_id,id DESC);
