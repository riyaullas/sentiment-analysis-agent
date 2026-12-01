-- Sentiment Analysis Agent — SQLite schema (proof of concept).
-- Demonstration data (synthetic tickets) and research data (TWCS) live in separate tables and are
-- tagged by `source` in shared tables. Model predictions are never stored as ground truth: human
-- labels live only in `annotations`.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tickets (
    number              TEXT PRIMARY KEY,
    opened_at           TEXT NOT NULL,
    caller_id           TEXT,
    department          TEXT,
    location            TEXT,
    contact_type        TEXT,
    category            TEXT NOT NULL,
    subcategory         TEXT,
    issue_key           TEXT,
    cmdb_ci             TEXT,
    short_description   TEXT NOT NULL,
    description         TEXT,
    impact              INTEGER CHECK (impact BETWEEN 1 AND 3),
    urgency             INTEGER CHECK (urgency BETWEEN 1 AND 3),
    priority            TEXT,
    state               TEXT,
    assignment_group    TEXT,
    assigned_to         TEXT,
    sla_hours           REAL,
    sla_breached        INTEGER,
    reopen_count        INTEGER DEFAULT 0,
    resolved_at         TEXT,
    closed_at           TEXT,
    close_code          TEXT,
    close_notes         TEXT,
    customer_comment    TEXT,
    customer_comment_at TEXT,
    gen_intended_tone   TEXT,          -- generator metadata only; NOT a human label
    data_origin         TEXT NOT NULL DEFAULT 'synthetic_demo',
    ingested_at         TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_tickets_opened ON tickets(opened_at);
CREATE INDEX IF NOT EXISTS ix_tickets_category ON tickets(category);

CREATE TABLE IF NOT EXISTS twcs_messages (
    tweet_id            INTEGER PRIMARY KEY,
    created_at          TEXT NOT NULL,
    brand               TEXT,
    conversation_id     INTEGER,
    depth               INTEGER,
    has_company_reply   INTEGER,
    text_masked         TEXT NOT NULL,  -- @handles and URLs masked; never published
    sample_name         TEXT NOT NULL   -- e.g. 'research_random_v1'
);
CREATE INDEX IF NOT EXISTS ix_twcs_brand ON twcs_messages(brand);

CREATE TABLE IF NOT EXISTS model_runs (
    run_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at     TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at    TEXT,
    model_name     TEXT NOT NULL,
    rule_version   TEXT NOT NULL,
    target         TEXT NOT NULL,
    n_items        INTEGER,
    config_json    TEXT
);

CREATE TABLE IF NOT EXISTS predictions (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                 INTEGER NOT NULL REFERENCES model_runs(run_id),
    source                 TEXT NOT NULL CHECK (source IN ('ticket', 'twcs')),
    item_id                TEXT NOT NULL,
    field                  TEXT NOT NULL,
    category               TEXT NOT NULL CHECK (category IN ('positive','neutral','negative','highly_unsatisfied')),
    model_label            TEXT NOT NULL CHECK (model_label IN ('positive','neutral','negative')),
    p_negative             REAL, p_neutral REAL, p_positive REAL,
    confidence             REAL,
    dissatisfaction_score  INTEGER,
    reasons                TEXT,
    created_at             TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (run_id, source, item_id, field)
);
CREATE INDEX IF NOT EXISTS ix_pred_item ON predictions(source, item_id, field);

-- Human labels only (TWCS research ground truth).
CREATE TABLE IF NOT EXISTS annotations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source        TEXT NOT NULL DEFAULT 'twcs' CHECK (source = 'twcs'),
    item_id       TEXT NOT NULL,
    annotator_id  TEXT NOT NULL,
    label         TEXT NOT NULL CHECK (label IN ('positive','neutral','negative','highly_unsatisfied','unclear')),
    notes         TEXT,
    batch_name    TEXT,
    imported_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (item_id, annotator_id, batch_name)
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    model_run_id  INTEGER REFERENCES model_runs(run_id),
    subset        TEXT NOT NULL,
    n_items       INTEGER,
    metrics_json  TEXT NOT NULL
);

-- Latest prediction per (source, item, field).
CREATE VIEW IF NOT EXISTS latest_predictions AS
SELECT p.* FROM predictions p
JOIN (SELECT source, item_id, field, MAX(run_id) AS run_id
      FROM predictions GROUP BY source, item_id, field) m
  ON p.source = m.source AND p.item_id = m.item_id AND p.field = m.field AND p.run_id = m.run_id;

-- One sentiment per ticket: the customer's follow-up comment if present, else the description.
CREATE VIEW IF NOT EXISTS ticket_sentiment AS
SELECT t.*,
       COALESCE(c.category, d.category)                 AS sentiment,
       COALESCE(c.model_label, d.model_label)           AS model_label,
       COALESCE(c.confidence, d.confidence)             AS confidence,
       COALESCE(c.p_negative, d.p_negative)             AS p_negative,
       COALESCE(c.dissatisfaction_score, d.dissatisfaction_score) AS dissatisfaction_score,
       COALESCE(c.reasons, d.reasons)                   AS reasons,
       CASE WHEN c.category IS NOT NULL THEN 'customer_comment' ELSE 'description' END AS sentiment_field,
       d.category                                       AS description_sentiment
FROM tickets t
LEFT JOIN latest_predictions c ON c.source='ticket' AND c.item_id=t.number AND c.field='customer_comment'
LEFT JOIN latest_predictions d ON d.source='ticket' AND d.item_id=t.number AND d.field='description';
