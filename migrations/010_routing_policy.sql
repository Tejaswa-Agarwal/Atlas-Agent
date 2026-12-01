CREATE TABLE routing_policy (
    id INTEGER PRIMARY KEY CHECK(id=1),
    timeout_seconds INTEGER NOT NULL CHECK(timeout_seconds BETWEEN 1 AND 120),
    retries INTEGER NOT NULL CHECK(retries BETWEEN 0 AND 2),
    cooldown_seconds INTEGER NOT NULL CHECK(cooldown_seconds BETWEEN 1 AND 600)
);
