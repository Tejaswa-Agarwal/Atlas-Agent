CREATE TABLE users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner','admin','member','viewer')),
    token_hash TEXT UNIQUE,
    discord_id TEXT UNIQUE,
    CHECK ((id = 'owner') = (role = 'owner'))
);
INSERT INTO users(id, name, role) VALUES ('owner','Controller owner','owner');
CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    discord_channel TEXT UNIQUE,
    created_by TEXT NOT NULL REFERENCES users(id)
);
CREATE TABLE project_members (
    project_id TEXT NOT NULL REFERENCES projects(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    PRIMARY KEY (project_id, user_id)
);
CREATE TABLE session_turns (
    id INTEGER PRIMARY KEY,
    author TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id),
    prompt TEXT NOT NULL,
    reply TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX private_turns ON session_turns(author,id) WHERE project_id IS NULL;
CREATE INDEX project_turns ON session_turns(project_id,id) WHERE project_id IS NOT NULL;
CREATE TABLE team_audit (
    id INTEGER PRIMARY KEY,
    actor TEXT NOT NULL REFERENCES users(id),
    action TEXT NOT NULL,
    subject TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
