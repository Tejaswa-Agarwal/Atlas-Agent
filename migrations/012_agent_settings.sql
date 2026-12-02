CREATE TABLE agent_settings (
    user_id TEXT UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    project_id TEXT UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    tone TEXT CHECK (tone IN ('technical', 'concise', 'socratic')),
    instructions TEXT CHECK (length(instructions) BETWEEN 1 AND 2000),
    CHECK (user_id IS NULL OR project_id IS NULL),
    CHECK (tone IS NOT NULL OR instructions IS NOT NULL)
);
CREATE UNIQUE INDEX agent_settings_installation ON agent_settings ((1))
WHERE user_id IS NULL AND project_id IS NULL;
