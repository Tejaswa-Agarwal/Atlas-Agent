CREATE TABLE account_mail (
    id INTEGER PRIMARY KEY CHECK (id=1),
    host TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('tls','starttls')),
    sender TEXT NOT NULL,
    username TEXT NOT NULL,
    encrypted_password BLOB NOT NULL,
    public_origin TEXT NOT NULL
);
CREATE TABLE account_emails (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    verified_at INTEGER NOT NULL
);
CREATE TABLE account_email_challenges (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    address TEXT NOT NULL,
    digest TEXT NOT NULL UNIQUE,
    expires INTEGER NOT NULL
);
