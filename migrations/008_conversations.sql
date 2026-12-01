CREATE TABLE conversations (
    id TEXT PRIMARY KEY,
    creator TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id),
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 100),
    archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1))
);
CREATE INDEX conversation_scope ON conversations(project_id, archived, name COLLATE NOCASE);
ALTER TABLE session_turns ADD COLUMN conversation_id TEXT REFERENCES conversations(id) ON DELETE CASCADE;
CREATE INDEX conversation_turns ON session_turns(conversation_id,id);
