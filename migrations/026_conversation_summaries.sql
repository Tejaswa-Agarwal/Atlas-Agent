CREATE TABLE conversation_summaries (
    conversation_id TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    through_turn INTEGER NOT NULL CHECK(through_turn > 0),
    entries TEXT NOT NULL CHECK(json_valid(entries) AND length(entries) <= 16000),
    updated_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
