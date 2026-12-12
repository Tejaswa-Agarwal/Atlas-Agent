CREATE TABLE agent_http_grants (
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    name TEXT NOT NULL REFERENCES custom_http_tools(id) ON DELETE CASCADE,
    definition TEXT NOT NULL,
    epoch TEXT NOT NULL,
    PRIMARY KEY (agent_id,name)
);

CREATE TABLE agent_executable_grants (
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    definition TEXT NOT NULL,
    epoch TEXT NOT NULL,
    PRIMARY KEY (agent_id,name)
);
