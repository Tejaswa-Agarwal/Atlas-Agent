CREATE TABLE tool_restrictions (
    permission TEXT NOT NULL,
    user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
    project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
    CHECK (user_id IS NULL OR project_id IS NULL)
);
CREATE UNIQUE INDEX personal_tool_restrictions ON tool_restrictions(user_id, permission) WHERE user_id IS NOT NULL;
CREATE UNIQUE INDEX project_tool_restrictions ON tool_restrictions(project_id, permission) WHERE project_id IS NOT NULL;
CREATE UNIQUE INDEX installation_tool_restrictions ON tool_restrictions(permission) WHERE user_id IS NULL AND project_id IS NULL;
