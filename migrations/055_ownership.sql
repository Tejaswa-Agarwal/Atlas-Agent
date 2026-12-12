CREATE TABLE transferable_users (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner','admin','member','viewer')),
    token_hash TEXT UNIQUE,
    discord_id TEXT UNIQUE,
    suspended_at INTEGER,
    CHECK (role!='owner' OR suspended_at IS NULL)
);
INSERT INTO transferable_users SELECT id,name,role,token_hash,discord_id,suspended_at FROM users;
DROP TABLE users;
ALTER TABLE transferable_users RENAME TO users;
CREATE UNIQUE INDEX single_owner ON users(role) WHERE role='owner';
ALTER TABLE installation ADD COLUMN token_retired INTEGER NOT NULL DEFAULT 0;
CREATE TABLE ownership_offer (
    id INTEGER PRIMARY KEY CHECK(id=1),
    session_digest TEXT NOT NULL REFERENCES web_sessions(digest) ON DELETE CASCADE,
    recipient TEXT NOT NULL REFERENCES web_accounts(user_id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE TRIGGER cancel_transfer_on_password AFTER UPDATE ON web_accounts
BEGIN
    DELETE FROM ownership_offer WHERE recipient=NEW.user_id;
END;
CREATE TRIGGER cancel_transfer_on_suspension AFTER UPDATE OF suspended_at ON users
BEGIN
    DELETE FROM ownership_offer WHERE recipient=NEW.id;
END;
