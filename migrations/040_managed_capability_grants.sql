CREATE TABLE agent_mcp_grants (
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    server_id TEXT NOT NULL REFERENCES mcp_servers(id) ON DELETE CASCADE,
    tool_name TEXT NOT NULL,
    definition TEXT NOT NULL,
    epoch TEXT NOT NULL,
    PRIMARY KEY (agent_id,server_id,tool_name)
);

CREATE TABLE agent_skill_grants (
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    skill_id TEXT NOT NULL,
    definition TEXT NOT NULL,
    epoch TEXT NOT NULL,
    PRIMARY KEY (agent_id,skill_id)
);
