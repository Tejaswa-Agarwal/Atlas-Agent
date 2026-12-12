CREATE TABLE executable_grants (
    profile TEXT NOT NULL,
    scope TEXT NOT NULL CHECK (scope IN ('personal','project')),
    subject TEXT NOT NULL,
    version TEXT NOT NULL,
    epoch TEXT NOT NULL,
    PRIMARY KEY (profile,scope,subject)
);
