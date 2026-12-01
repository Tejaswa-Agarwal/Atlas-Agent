CREATE TABLE write_proposals (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    owner_id TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id),
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    original_content TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','applied','declined')),
    expires INTEGER NOT NULL
);
CREATE INDEX write_proposal_owner ON write_proposals(owner_id, expires);
