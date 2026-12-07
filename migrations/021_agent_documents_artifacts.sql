CREATE TABLE agent_documents (
    name TEXT PRIMARY KEY COLLATE NOCASE,
    content TEXT NOT NULL CHECK (length(content) <= 4000),
    active INTEGER NOT NULL CHECK (active IN (0, 1))
);

CREATE TABLE chat_artifacts (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES chat_runs(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    content BLOB NOT NULL CHECK (length(content) <= 65536),
    UNIQUE (run_id, name COLLATE NOCASE)
);
