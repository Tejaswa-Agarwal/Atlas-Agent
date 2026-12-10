CREATE TABLE skill_versions (
    id INTEGER PRIMARY KEY,
    skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
    settings TEXT NOT NULL CHECK (json_valid(settings)),
    archived_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
CREATE INDEX skill_versions_by_skill ON skill_versions(skill_id,id);
