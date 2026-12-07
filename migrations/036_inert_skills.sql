CREATE TABLE skills (
    id TEXT PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
    settings TEXT NOT NULL CHECK(json_valid(settings))
);

CREATE TABLE skill_grants (
    skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    scope TEXT NOT NULL CHECK(scope IN ('personal','project')),
    subject TEXT NOT NULL,
    PRIMARY KEY(skill_id,scope,subject)
);
