ALTER TABLE web_sessions ADD COLUMN public_id TEXT;
ALTER TABLE web_sessions ADD COLUMN issued_at INTEGER;
ALTER TABLE web_sessions ADD COLUMN device TEXT NOT NULL DEFAULT 'Browser';
UPDATE web_sessions SET public_id=lower(hex(randomblob(16))) WHERE public_id IS NULL;
CREATE UNIQUE INDEX web_session_public_id ON web_sessions(public_id);
CREATE INDEX web_session_user_expiry ON web_sessions(user_id,expires);
