CREATE TABLE account_deletions (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    requested_at INTEGER NOT NULL,
    completed_at INTEGER
);
