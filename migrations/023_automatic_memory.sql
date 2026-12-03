CREATE TABLE memory_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
    frequency INTEGER NOT NULL DEFAULT 1 CHECK(frequency BETWEEN 1 AND 20),
    context_tokens INTEGER NOT NULL DEFAULT 16000 CHECK(context_tokens BETWEEN 2048 AND 64000),
    max_memories INTEGER NOT NULL DEFAULT 4 CHECK(max_memories BETWEEN 0 AND 20),
    retention_days INTEGER NOT NULL DEFAULT 90 CHECK(retention_days BETWEEN 1 AND 365),
    turns INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE memory_automatic (
    memory_id INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
    source_turn INTEGER REFERENCES session_turns(id) ON DELETE SET NULL,
    source_key TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('core','user','project','daily','task')),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    reviewed INTEGER NOT NULL DEFAULT 0 CHECK(reviewed IN (0,1)),
    updated_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE INDEX memory_auto_key ON memory_automatic(source_key);
CREATE INDEX memory_auto_expiry ON memory_automatic(expires_at);
