ALTER TABLE mcp_grants ADD COLUMN allow_reuse INTEGER NOT NULL DEFAULT 0
    CHECK (allow_reuse IN (0,1));
ALTER TABLE write_proposals ADD COLUMN reusable_digest TEXT;

CREATE TABLE reusable_tool_reviews (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tool_name TEXT NOT NULL,
    argument_digest TEXT NOT NULL,
    label TEXT NOT NULL,
    expires INTEGER NOT NULL,
    UNIQUE (owner_id,tool_name,argument_digest)
);
