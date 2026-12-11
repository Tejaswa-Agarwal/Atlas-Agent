CREATE TABLE account_totp (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    encrypted_secret BLOB NOT NULL,
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    expires INTEGER,
    last_step INTEGER NOT NULL DEFAULT -1
);
CREATE TABLE account_recovery_codes (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    digest TEXT NOT NULL,
    PRIMARY KEY(user_id,digest)
);
