CREATE TABLE decision_request (
    id TEXT PRIMARY KEY NOT NULL,
    agent TEXT NOT NULL,
    requested_at TEXT NOT NULL,
    question TEXT NOT NULL,
    cleared_at TEXT
);
--> statement-breakpoint
CREATE INDEX decision_pending ON decision_request(cleared_at, requested_at);
