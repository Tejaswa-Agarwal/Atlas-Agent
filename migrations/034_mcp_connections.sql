CREATE TABLE mcp_servers (
    id TEXT PRIMARY KEY,
    transport TEXT NOT NULL CHECK(transport IN ('http','stdio')),
    target TEXT NOT NULL,
    encrypted_credentials BLOB,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
    connect_seconds INTEGER NOT NULL,
    execution_seconds INTEGER NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    catalog TEXT CHECK(catalog IS NULL OR json_valid(catalog)),
    checked_at INTEGER,
    last_error TEXT
);

CREATE TABLE mcp_grants (
    server_id TEXT NOT NULL REFERENCES mcp_servers(id) ON DELETE CASCADE,
    tool_name TEXT NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('personal','project')),
    subject TEXT NOT NULL,
    PRIMARY KEY(server_id,tool_name,scope,subject)
);

CREATE TABLE mcp_activity (
    id INTEGER PRIMARY KEY,
    server_id TEXT NOT NULL REFERENCES mcp_servers(id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    outcome TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    created_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
