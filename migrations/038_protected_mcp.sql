ALTER TABLE mcp_grants ADD COLUMN mode TEXT NOT NULL DEFAULT 'read'
    CHECK(mode IN ('read','review'));
ALTER TABLE mcp_grants ADD COLUMN epoch TEXT NOT NULL DEFAULT '';
