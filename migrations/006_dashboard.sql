CREATE TABLE provider_preferences (
    name TEXT PRIMARY KEY,
    priority INTEGER NOT NULL UNIQUE CHECK(priority >= 0),
    max_tokens INTEGER NOT NULL CHECK(max_tokens > 0)
);
CREATE INDEX chat_requests_time ON chat_requests(created_at);
