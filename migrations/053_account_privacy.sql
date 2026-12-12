CREATE TABLE account_avatars (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    image BLOB NOT NULL
);
