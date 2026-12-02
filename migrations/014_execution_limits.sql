CREATE TABLE execution_limits (
    user_id TEXT UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    project_id TEXT UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    turns INTEGER CHECK (turns >= 1),
    calls INTEGER CHECK (calls >= 0),
    CHECK (user_id IS NULL OR project_id IS NULL),
    CHECK (turns IS NOT NULL OR calls IS NOT NULL)
);
CREATE UNIQUE INDEX installation_execution_limits ON execution_limits ((1))
WHERE user_id IS NULL AND project_id IS NULL;
