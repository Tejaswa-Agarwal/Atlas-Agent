ALTER TABLE mcp_servers ADD COLUMN auth_kind TEXT NOT NULL DEFAULT 'static'
    CHECK (auth_kind IN ('static','oauth'));
