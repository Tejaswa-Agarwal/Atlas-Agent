ALTER TABLE cognitive_goals ADD COLUMN decision_provider TEXT;
ALTER TABLE cognitive_goals ADD COLUMN decision_model TEXT;
CREATE TABLE cognitive_route_reliability (
    agent_id TEXT NOT NULL REFERENCES cognitive_policies(agent_id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    responses INTEGER NOT NULL DEFAULT 0,
    validated INTEGER NOT NULL DEFAULT 0,
    actions INTEGER NOT NULL DEFAULT 0,
    invalid_streak INTEGER NOT NULL DEFAULT 0,
    cooldown_until INTEGER NOT NULL DEFAULT 0,
    last_latency_ms INTEGER,
    last_actual_model TEXT,
    last_finish_reason TEXT,
    PRIMARY KEY(agent_id,provider,model)
);
