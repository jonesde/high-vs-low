#!/usr/bin/env python3
"""
Copy the statement rows of the evaluation reports in a documents table into the statement and statement_rule tables.

Usage: python3 scripts/db_stmt_extract.py <database.db>

Safe to run again: documents whose statements have not changed are left alone, and changed ones are replaced.
Every statement is stored with the rule table version of its report. Do not combine versions when counting by rule.
"""
import importlib.util
import os
import re
import sqlite3
import sys

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(SCRIPTS_DIR, "batch", "default-tables.sql")
COLUMNS = ["law_group", "doc_group_seq", "rules_version", "location", "rules", "decision_notes", "key_topics", "speaker",
           "stance_quote", "principle_quote"]
# Older reports sometimes add a comment after a rule, as in "10-HL (primary)"
RULE_RE = re.compile(r"(\d+)\s*[-\u2010-\u2015\u2212]\s*(HL|LL)\b", re.IGNORECASE)

spec = importlib.util.spec_from_file_location("verify_report", os.path.join(SCRIPTS_DIR, "verify-report.py"))
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


def parse_rules(cell):
    """Return ({rule number: 1 for HL or 0 for LL}, [entries that are not rules])."""
    rules, rejected = {}, []
    for entry in filter(None, (e.strip() for e in cell.split(","))):
        match = RULE_RE.match(entry)
        if match:
            rules.setdefault(int(match.group(1)), int(match.group(2).upper() == "HL"))
        else:
            rejected.append(entry)
    return rules, rejected


def extract_statements(evaluation, version):
    """Return ([values in COLUMNS order], [problems])."""
    statements, problems = [], []
    for row in verify.parse_report(evaluation)["rows"]:
        cells = row["cells"]
        if len(cells) != len(verify.COLUMNS):
            problems.append(f"{row['label']} has {len(cells)} columns, skipped")
            continue
        rejected = parse_rules(cells[verify.RULES])[1]
        if rejected:
            problems.append(f"{row['label']} has entries that are not rules: {', '.join(rejected)}")
        statements.append((int(row["side"] == "HL"), row["n"], version, *cells[1:]))
    return statements, problems


def store(conn, doc_id, statements):
    """Replace the stored statements of one document if they differ. Returns 'unchanged', 'stored' or 'kept'."""
    stored = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM statement WHERE doc_id = ? ORDER BY law_group DESC, doc_group_seq", (doc_id,)).fetchall()
    if stored == statements:
        return "unchanged"
    old_rules = "statement_id IN (SELECT statement_id FROM statement WHERE doc_id = ?)"
    if conn.execute(f"SELECT 1 FROM statement_rule WHERE {old_rules} AND COALESCE(comments, '') != ''", (doc_id,)).fetchone():
        return "kept"
    conn.execute(f"DELETE FROM statement_rule WHERE {old_rules}", (doc_id,))
    conn.execute("DELETE FROM statement WHERE doc_id = ?", (doc_id,))
    for values in statements:
        cursor = conn.execute(f"INSERT INTO statement (doc_id, {', '.join(COLUMNS)}) VALUES ({', '.join('?' * (len(COLUMNS) + 1))})", (doc_id, *values))
        conn.executemany("INSERT INTO statement_rule (statement_id, rule_id, law_align) VALUES (?, ?, ?)",
                         [(cursor.lastrowid, rule, side) for rule, side in parse_rules(values[COLUMNS.index("rules")])[0].items()])
    return "stored"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.strip())
    if not os.path.exists(sys.argv[1]):
        sys.exit(f"Database not found: {sys.argv[1]}")

    conn = sqlite3.connect(sys.argv[1])
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'documents'").fetchone():
        sys.exit("The database has no documents table")
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())  # creates only the tables that do not exist
    for table, column in (("documents", "rules_version"), ("statement", "rules_version"), ("statement", "location")):
        if column not in [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT DEFAULT NULL")

    counts = {"stored": 0, "unchanged": 0, "kept": 0, "unreadable": 0}
    total = 0
    documents = conn.execute("SELECT id, evaluation, rules_version FROM documents WHERE COALESCE(evaluation, '') != '' ORDER BY id").fetchall()
    for doc_id, evaluation, version in documents:
        version = version or verify.report_version(evaluation) or verify.DEFAULT_VERSION
        try:
            statements, problems = extract_statements(evaluation, version)
        except verify.ReportError as exc:
            counts["unreadable"] += 1
            print(f"ID={doc_id}: {exc}")
            continue
        with conn:
            result = store(conn, doc_id, statements)
        counts[result] += 1
        total += len(statements)
        if result == "kept":
            print(f"ID={doc_id}: the report changed, but its old statements have comments, so they were kept")
        for problem in problems:
            print(f"ID={doc_id}: {problem}")
    conn.close()
    print(f"{len(documents)} evaluations with {total} statements: " + ", ".join(f"{count} {name}" for name, count in counts.items()))


if __name__ == "__main__":
    main()
