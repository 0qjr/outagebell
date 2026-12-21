CREATE TABLE IF NOT EXISTS sites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL,
    expected_text TEXT NOT NULL DEFAULT '',
    is_public INTEGER NOT NULL DEFAULT 0,
    is_paused INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'unknown' CHECK (status IN ('unknown', 'up', 'down')),
    failure_count INTEGER NOT NULL DEFAULT 0,
    first_failure_at INTEGER,
    certificate_expires_at INTEGER,
    next_check_at INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY,
    site_id INTEGER NOT NULL REFERENCES sites (id) ON DELETE CASCADE,
    checked_at INTEGER NOT NULL,
    is_successful INTEGER NOT NULL,
    status_code INTEGER,
    response_ms INTEGER,
    failure_cause TEXT
);

CREATE INDEX IF NOT EXISTS checks_by_site ON checks (site_id, checked_at);
CREATE INDEX IF NOT EXISTS checks_by_date ON checks (checked_at);

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites (id) ON DELETE CASCADE,
    started_at INTEGER NOT NULL,
    ended_at INTEGER,
    failure_cause TEXT NOT NULL,
    status_code INTEGER
);

CREATE INDEX IF NOT EXISTS incidents_by_site ON incidents (site_id, started_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_incident ON incidents (site_id) WHERE ended_at IS NULL;

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites (id) ON DELETE CASCADE,
    event_key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('down', 'up', 'certificate')),
    details TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'sent', 'abandoned')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS alerts_by_state ON alerts (state, id);
