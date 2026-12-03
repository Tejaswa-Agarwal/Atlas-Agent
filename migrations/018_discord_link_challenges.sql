CREATE TABLE discord_link_challenges (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    expected_discord_id TEXT NOT NULL,
    code_hash TEXT NOT NULL UNIQUE,
    expires_at INTEGER NOT NULL
);
