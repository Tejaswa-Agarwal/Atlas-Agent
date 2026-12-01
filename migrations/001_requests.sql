CREATE TABLE chat_requests (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    outcome TEXT NOT NULL CHECK (outcome IN ('success', 'unavailable', 'rejected')),
    provider TEXT,
    model TEXT,
    duration_ms INTEGER NOT NULL CHECK (duration_ms >= 0)
);
