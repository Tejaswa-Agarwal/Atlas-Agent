CREATE TABLE custom_http_tools (
    id TEXT PRIMARY KEY,
    revision TEXT NOT NULL,
    target TEXT NOT NULL,
    description TEXT NOT NULL,
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    timeout_seconds INTEGER NOT NULL,
    input_schema TEXT NOT NULL CHECK(json_valid(input_schema)),
    output_schema TEXT NOT NULL CHECK(json_valid(output_schema)),
    credential BLOB
);

CREATE TABLE custom_http_grants (
    tool_id TEXT NOT NULL REFERENCES custom_http_tools(id) ON DELETE CASCADE,
    scope TEXT NOT NULL CHECK(scope IN ('personal','project')),
    subject TEXT NOT NULL,
    revision TEXT NOT NULL,
    PRIMARY KEY(tool_id,scope,subject)
);

CREATE TABLE custom_http_activity (
    id INTEGER PRIMARY KEY,
    tool_id TEXT NOT NULL REFERENCES custom_http_tools(id) ON DELETE CASCADE,
    outcome TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    created_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
