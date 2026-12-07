CREATE TABLE agent_settings_identity (
    user_id TEXT UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    project_id TEXT UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    tone TEXT CHECK (tone IN ('technical', 'concise', 'socratic')),
    instructions TEXT CHECK (length(instructions) BETWEEN 1 AND 2000),
    name TEXT CHECK (length(name) BETWEEN 1 AND 60),
    purpose TEXT CHECK (length(purpose) BETWEEN 1 AND 400),
    CHECK (user_id IS NULL OR project_id IS NULL),
    CHECK (tone IS NOT NULL OR instructions IS NOT NULL OR name IS NOT NULL OR purpose IS NOT NULL)
);
INSERT INTO agent_settings_identity(user_id,project_id,tone,instructions)
SELECT user_id,project_id,tone,instructions FROM agent_settings;
DROP TABLE agent_settings;
ALTER TABLE agent_settings_identity RENAME TO agent_settings;
CREATE UNIQUE INDEX agent_settings_installation ON agent_settings ((1))
WHERE user_id IS NULL AND project_id IS NULL;
