CREATE TABLE registration_policy (
    id INTEGER PRIMARY KEY CHECK(id=1),
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    account_limit INTEGER NOT NULL CHECK(account_limit BETWEEN 2 AND 10000)
);
INSERT INTO registration_policy VALUES(1,0,100);
CREATE TABLE registration_requests (
    email TEXT PRIMARY KEY COLLATE NOCASE,
    digest TEXT NOT NULL UNIQUE,
    expires INTEGER NOT NULL
);
