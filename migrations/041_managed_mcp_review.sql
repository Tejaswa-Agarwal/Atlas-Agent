ALTER TABLE agent_mcp_grants ADD COLUMN mode TEXT NOT NULL DEFAULT 'read'
    CHECK (mode IN ('read','review'));
