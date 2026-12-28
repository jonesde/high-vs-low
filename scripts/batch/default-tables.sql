-- high-vs-low table definitions (for SQLite)

-- How run-sqlite.py uses the status columns. An interrupted run leaves a document at an "in progress" status, and the
-- next run repeats that step.
-- 1. Evaluate (default)
--    - eval_status: NULL/0 -> 1 (evaluating) -> 2 (evaluated) -> 8 (reviewing) -> 9 (reviewed)
-- 2. Merge from another database
--    - eval_status: any finished status -> 4 (merging) -> 5 (merged) -> 8 -> 9 (3, merge planned, is from older versions)
--    - merged_from lists the evaluations merged in so far as "file name#hash", separated by ";", so that none is merged twice
-- 3. Drafts
--    - eval_status: NULL/0 -> 6 (drafting) -> 7 (all drafts merged) -> 8 -> 9; ends at 7 when reviews are off
--    - draft_status, for each draft endpoint: 0 -> 1 (evaluating) -> 2 (evaluated) -> 3 (reviewing) -> 4 (reviewed) -> 5 (merging) -> 6 (merged)
--    - a document is merged when all of its drafts are at 4; draft_seq 0, the first draft in the config, has priority
-- A document without review (reviews: 0) goes straight to 9, except in the drafts workflow.

-- rules_version is the version of the Distinction Rule Table that a report was made with, such as v2.0. Rule numbers mean
-- different things in different major versions, so do not combine rows of v1 and v2 when counting by rule.
-- run-sqlite.py and db_stmt_extract.py add the rules_version, merged_from and location columns to databases that lack them.

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT, -- reference id, no meaning
    doc_text TEXT,
    count_hl INTEGER DEFAULT NULL,
    count_ll INTEGER DEFAULT NULL,
    score REAL DEFAULT NULL,
    evaluation TEXT DEFAULT NULL,
    rules_version TEXT DEFAULT NULL,
    merged_from TEXT DEFAULT NULL,
    -- eval_status: NULL/0=planned, 1=eval-in-progress, 2=eval-complete, 3=merge-planned, 4=merge-in-progress, 5=merge-complete, 6=drafts-in-progress, 7=drafts-complete, 8=review-in-progress, 9=review-complete
    eval_status INTEGER,
    type TEXT, -- book, scripture, speech, article, whitepaper, etc
    author_name TEXT,
    author_title TEXT DEFAULT NULL,
    series TEXT DEFAULT NULL, -- Bible, Book of Mormon, LDS General Conference, etc
    volume TEXT DEFAULT NULL, -- Isaiah, 2 Nephi, April 1977, etc; if more than one populate series
    doc_title TEXT, -- always populate, if more than one chapter populate volume
    doc_num INTEGER DEFAULT NULL, -- document (chapter) number within a volume
    year INTEGER DEFAULT NULL,
    source_name TEXT DEFAULT NULL,
    source_url TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS doc_eval_draft (
    doc_id INTEGER,
    draft_seq INTEGER,
    -- draft_status: NULL/0=planned, 1=draft-in-progress, 2=draft-complete, 3=review-in-progress, 4=review-complete, 5=merge-in-progress, 6=merge-complete
    draft_status INTEGER DEFAULT 0,
    evaluation TEXT DEFAULT NULL,
    rules_version TEXT DEFAULT NULL,
    count_hl INTEGER DEFAULT NULL,
    count_ll INTEGER DEFAULT NULL,
    score REAL DEFAULT NULL,

    PRIMARY KEY (doc_id, draft_seq),
    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS statement (
    statement_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER,
    law_group INTEGER, -- HL=1 / LL=0
    doc_group_seq INTEGER,
    rules_version TEXT DEFAULT NULL,
    location TEXT DEFAULT NULL,
    rules TEXT,
    decision_notes TEXT,
    key_topics TEXT,
    speaker TEXT,
    stance_quote TEXT,
    principle_quote TEXT,
    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE RESTRICT
);

-- join table between statement and rule (no rule table or FK for now, to add later if/when needed)
CREATE TABLE IF NOT EXISTS statement_rule (
    statement_id INTEGER,
    rule_id INTEGER,
    law_align INTEGER, -- HL=1 / LL=0
    comments TEXT,
    PRIMARY KEY (statement_id, rule_id),
    FOREIGN KEY (statement_id) REFERENCES statement(statement_id) ON DELETE RESTRICT
);

