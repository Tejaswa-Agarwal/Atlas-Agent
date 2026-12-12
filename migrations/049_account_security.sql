ALTER TABLE users ADD COLUMN suspended_at INTEGER;
CREATE TABLE account_recovery (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    digest TEXT NOT NULL UNIQUE,
    expires INTEGER NOT NULL
);
