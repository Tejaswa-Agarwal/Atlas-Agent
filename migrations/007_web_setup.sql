CREATE TABLE installation (
    id INTEGER PRIMARY KEY CHECK(id=1),
    state TEXT NOT NULL CHECK(state IN ('legacy','unclaimed','claimed'))
);
INSERT INTO installation VALUES(1,'legacy');
CREATE TABLE web_accounts (
    user_id TEXT PRIMARY KEY REFERENCES users(id), login TEXT NOT NULL UNIQUE COLLATE NOCASE,
    salt BLOB NOT NULL, verifier BLOB NOT NULL
);
CREATE TABLE web_sessions (
    digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE INDEX web_session_expiry ON web_sessions(expires);
CREATE TABLE invitations (
    digest TEXT PRIMARY KEY, user_id TEXT NOT NULL UNIQUE REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE TABLE managed_providers (
    name TEXT PRIMARY KEY, base_url TEXT NOT NULL, model TEXT NOT NULL,
    encrypted_key BLOB, enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
);
