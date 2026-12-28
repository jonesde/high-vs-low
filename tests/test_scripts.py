#!/usr/bin/env python3
"""
Tests for verify-report.py, db_stmt_extract.py and run-sqlite.py. Standard library only; needs no model.

Usage: python3 tests/test_scripts.py

run-sqlite.py is run as a real command against a small local server that answers like an OpenAI-compatible endpoint.
"""
import importlib.util
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "scripts", "batch", "run-sqlite.py")
EXTRACT = os.path.join(ROOT, "scripts", "db_stmt_extract.py")
VERIFY = os.path.join(ROOT, "scripts", "verify-report.py")
MARKER = "_END_OF_UPDATED_REPORT_"

try:
    import yaml  # noqa: F401  run-sqlite.py needs it for config files
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


def read(*path):
    with open(os.path.join(ROOT, *path), "r", encoding="utf-8") as f:
        return f.read()


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = load("verify_report", "scripts", "verify-report.py")

REPORT, SOURCE = read("scripts", "batch", "test-report.md"), read("tests", "texts", "villain-speech.txt")
REPORT_V1 = REPORT.replace("**Rule Table**: v2.0\n\n", "")
DDL = read("scripts", "batch", "default-tables.sql")
ROWS = re.search(r"\| 1 \| L005 .*?\n\n", REPORT, re.DOTALL).group(0)  # the 14 rows of the High Law table
EMPTY_TABLE = verify.LL_HEADING + REPORT.split(verify.LL_HEADING)[1].split("\n\n---")[0]
SHORTENED = [REPORT.replace(ROWS, new + "\n\n") for new in (
    "(14 rows, unchanged from the original report)",
    ROWS.split("\n")[0] + "\n| ... | (rows 2-14 unchanged) |",
    ROWS.split("\n")[0] + "\n| ... | ... | ... | ... | ... | ... | ... | ... |",
    "\n".join(ROWS.split("\n")[:8]) + "\n(rows 9-14 unchanged)",
    "\n".join(ROWS.split("\n")[:7]) + "\n| ... | ... | ... | ... | ... | ... | ... | ... |")]


def keep_rows(count):
    """The report with only its first rows, and correct numbers."""
    return verify.fix(REPORT.replace(ROWS, "\n".join(ROWS.split("\n")[:count]) + "\n\n").replace("(14 statements)", f"({count} statements)"))


class VerifyReportTest(unittest.TestCase):
    def issues(self, old="", new="", source=None):
        self.assertIn(old, REPORT)
        return "\n".join(verify.verify(REPORT.replace(old, new, 1), source)["issues"])

    def test_good_report(self):
        self.assertEqual(self.issues(source=SOURCE), "")
        self.assertEqual(verify.fix(REPORT), REPORT)

    def test_rule_cells(self):
        self.assertIn("rule 99 does not exist", self.issues("| 4-LL |", "| 99-LL |"))
        self.assertIn("not in the form", self.issues("| 4-LL |", "| 4-XX |"))
        self.assertIn("not in the form", self.issues("| 4-LL |", "| banana |"))
        self.assertIn("listed 2 times", self.issues("| 4-LL |", "| 4-LL,4-LL |"))

    def test_decision_notes(self):
        note = "LL (4) + oppose, flipped = HL;"
        self.assertIn("gives HL, but the note says LL", self.issues(note, "LL (4) + oppose, flipped = LL;"))
        self.assertIn("the row is in the HL table", self.issues(note, "LL (4) + support = LL;"))
        self.assertIn("names rule 5 as primary", self.issues(note, "LL (5) + oppose, flipped = HL;"))
        self.assertIn("principle should be LL", self.issues(note, "HL (4) + support, flipped = HL;"))
        self.assertNotIn("principle should be", self.issues(note, "HL (4) + support, test, flipped = HL;"))
        self.assertIn("do not start like", self.issues(note, "because it is good"))

    def test_cells(self):
        self.assertIn("9 columns", self.issues('"\'You call me hard', '"\'You | call me hard'))
        self.assertIn("empty Decision Notes", self.issues(re.search(r"LL \(4\) \+ oppose, flipped[^|]*", REPORT).group(0), " "))

    def test_quotes_and_locations(self):
        self.assertIn("not in the source text", self.issues("You are not here to ask why", "You are not here to question", SOURCE))
        self.assertIn("location is L013", self.issues("| 3 | L005 |", "| 3 | L013 |", SOURCE))

    def test_counts_are_checked_and_fixed(self):
        broken = REPORT.replace("(14 statements)", "(11 statements)").replace("**Score**: (100.0 - 0.0) / 10 = **10.0**", "**Score**: (80.0 - 20.0) / 10 = **6.0**")
        self.assertGreaterEqual(len(verify.verify(broken)["issues"]), 2)
        self.assertEqual(verify.fix(broken), REPORT)

    def test_fix_refuses_damaged_reports(self):
        for old, new in (("| 3 | L005 |", "| 3 |"), ("## Scoring Summary", "## Scores")):
            with self.assertRaises(verify.ReportError):
                verify.fix(REPORT.replace(old, new, 1))

    def test_fix_refuses_shortened_tables(self):
        for report in SHORTENED:
            with self.assertRaises(verify.ReportError):
                verify.fix(report)

    def test_placeholder_rows_are_not_statements(self):
        for row in ("| (none) |  |  |  |  |  |  |  |", "| (none) | - | - | - | - | - | - | - |", "| N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |",
                    "| ... | ... | ... | ... | ... | ... | ... | ... |", "| - | - | - | *No Low Law statements found* | - | - | - | - |",
                    '| - | - | - | - | - | - | "None" | "None" |', "| 1 | (none) | - | - | - | - | - | - |", "\nNo Low Law statements remain."):
            report = REPORT.replace(EMPTY_TABLE, EMPTY_TABLE.rstrip() + "\n" + row)
            if "remain." in row:
                self.assertEqual(verify.lost_rows(verify.parse_report(report)), "")
                continue
            self.assertNotEqual(report, REPORT)
            self.assertEqual((verify.verify(report)["ll"], verify.fix(report)), (0, REPORT), row)

    def test_scores_before_the_statement_tables(self):
        report = REPORT.replace(EMPTY_TABLE, EMPTY_TABLE.rstrip() + "\n| (none) |  |  |  |  |  |  |  |")
        start, end = report.index("## Statement Quotes"), report.index("## Scoring Summary")
        moved = report[:start] + report[end:].rstrip() + "\n\n---\n\n" + report[start:end].rstrip("\n-") + "\n"
        fixed = verify.fix(moved)
        self.assertEqual((verify.verify(fixed)["issues"], fixed.count("| L0"), "(none)" in fixed), ([], 14, False))

    def test_notes_under_a_table_are_not_shortened_rows(self):
        for note in ("*No Low Law aligned statements were found. The remaining statements are all High Law aligned.*",
                     "*Note: duplicate rows were omitted.*", "*Statements by Crane are flipped, as above.*"):
            report = REPORT.replace(EMPTY_TABLE, EMPTY_TABLE.rstrip() + "\n\n" + note)
            self.assertEqual((verify.verify(report)["issues"], verify.fix(report)), ([], report))

    def test_small_miscounts_are_corrected(self):
        self.assertEqual(verify.fix(REPORT.replace("(0 statements)", "(2 statements)")), REPORT)

    def test_other_table_headers(self):
        for header in ("| **#** | **Location** |", "| No. | Location |", "| Nr | Location |"):
            self.assertEqual(verify.verify(REPORT.replace("| # | Location |", header))["hl"], 14)

    def test_tables_without_outer_pipes(self):
        report = "\n".join(line.strip("| ") if line.startswith("|") else line for line in REPORT.split("\n"))
        self.assertEqual((verify.verify(report)["hl"], verify.fix(report).count("| L0")), (14, 14))

    def test_rows_without_outer_pipes(self):
        rows = "\n".join(line.strip("| ") for line in ROWS.rstrip().split("\n")) + "\n\n"
        self.assertEqual(verify.fix(REPORT.replace(ROWS, rows)), REPORT)

    def test_report_without_statements(self):
        empty = REPORT.replace(ROWS, "\n").replace("(14 statements)", "(0 statements)")
        empty = re.sub(r"(## Key Topics\n).*?\n---", r"\1\nNone\n\n---", empty, flags=re.DOTALL)
        result = verify.verify(verify.fix(empty))
        self.assertEqual((result["issues"], str(result["score"])), ([], "0.0"))

    def test_location_ranges_and_quotes_across_verses(self):
        self.assertEqual(self.issues("| 3 | L005 |", "| 3 | L003-L005 |", SOURCE), "")
        self.assertIn("location is", self.issues("| 3 | L005 |", "| 3 | L009-L011 |", SOURCE))
        verses = verify.SourceText("16 For he loved the world,\n17 and sent his son to heal it.")
        self.assertEqual((verses.find("the world, and sent his son"), verses.find("17 and sent")), ([1], [2]))

    def test_two_conducts_in_one_quote_are_not_duplicates(self):
        row = ROWS.split("\n")[0]
        self.assertIn("same Location", "\n".join(verify.verify(REPORT.replace(row, row + "\n" + row))["issues"]))
        other = row.rsplit("|", 2)[0] + '| "myself honest" |'
        self.assertNotIn("same Location", "\n".join(verify.verify(REPORT.replace(row, row + "\n" + other))["issues"]))

    def test_missing_section_and_topics(self):
        self.assertIn("Missing section: ## Overview", self.issues("## Overview", "## Introduction"))
        other_topic = re.sub(r"(\| 1 \| L005 \|[^|]*\|[^|]*\|)[^|]*\|", r"\1 Other: Topic |", REPORT, count=1)
        self.assertIn("not in the Key Topics list: Other: Topic", "\n".join(verify.verify(other_topic)["issues"]))

    def test_v1_reports_do_not_get_rule_errors(self):
        result = verify.verify(REPORT_V1.replace("| 4-LL |", "| 4-LL (primary) |"))
        self.assertEqual((result["version"], result["issues"]), ("v1.0", []))

    def test_scores_round_half_up(self):
        self.assertEqual([str(verify.calc_score(*c)) for c in ((9, 7), (7, 9), (0, 0), (3, 0))], ["1.3", "-1.3", "0.0", "10.0"])


class FakeModel:
    """A local endpoint. answer(kind, title, n) returns the reply text, or a dict to misbehave in other ways."""

    def __init__(self, answer=None):
        self.answer = answer or (lambda kind, title, n: "## CHANGES SUMMARY\nNO_CHANGES" if kind == "review" else REPORT)
        self.calls, self.prompts = [], []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                prompt = body["messages"][1]["content"]
                kind = prompt.split()[0].lower()
                title = re.search(r'titled "(.*?)"', prompt).group(1)
                fake.calls.append((kind, title))
                fake.prompts.append(prompt)
                reply = fake.answer(kind, title, sum(c == (kind, title) for c in fake.calls))
                reply = reply if isinstance(reply, dict) else {"text": reply}
                if reply.get("drop"):
                    self.close_connection = True
                    return
                self.send_response(reply.get("status", 200))
                self.end_headers()
                if reply.get("status", 200) != 200:
                    self.wfile.write(b"no")
                    return
                chunks = [{"choices": [{"delta": {"content": reply.get("text", "")}}], "usage": None}]
                if "error" in reply:
                    chunks.append({"error": {"message": reply["error"]}})
                elif reply.get("finish", "stop"):
                    chunks.append({"choices": [{"delta": {}, "finish_reason": reply.get("finish", "stop")}],
                                   "usage": {"prompt_tokens": 5, "completion_tokens": 7, "completion_tokens_details": None}})
                for chunk in chunks:
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                if reply.get("finish", "stop") and "error" not in reply:
                    self.wfile.write(b"data: [DONE]\n\n")

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class RunSqliteTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.db = self.make_db("docs.db", [(n, None, None) for n in range(1, 6)])

    def make_db(self, name, rows, ddl=DDL):
        """rows: (id, evaluation, eval_status); the year is 1970 + id."""
        path = os.path.join(self.folder, name)
        conn = sqlite3.connect(path)
        conn.executescript(ddl)
        conn.executemany("INSERT INTO documents (id, doc_title, year, doc_text, evaluation, eval_status) VALUES (?, ?, ?, ?, ?, ?)",
                         [(n, f"Doc {n}", 1970 + n, SOURCE, evaluation, status) for n, evaluation, status in rows])
        conn.commit()
        conn.close()
        return path

    def model(self, answer=None):
        model = FakeModel(answer)
        self.addCleanup(model.close)
        return model

    def sql(self, query, db=None):
        conn = sqlite3.connect(db or self.db)
        try:
            with conn:
                return conn.execute(query).fetchall()
        finally:
            conn.close()

    def run_batch(self, *options, first=None, code=0):
        result = subprocess.run([sys.executable, RUN, first or self.db, *map(str, options)], capture_output=True, text=True, timeout=60,
                                env={**os.environ, "HVL_RETRY_DELAY": "0"})
        self.assertEqual(result.returncode, code, result.stdout[-3000:] + result.stderr[-2000:])
        return result.stdout + result.stderr

    def statuses(self):
        return dict(self.sql("SELECT id, eval_status FROM documents"))

    def write_config(self, text):
        path = os.path.join(self.folder, "config.yml")
        with open(path, "w") as f:
            f.write(text)
        return path

    # Evaluating and selecting

    def test_evaluates_and_reviews(self):
        model = self.model()
        self.run_batch("--endpoint", model.url, "--limit", 2)
        self.assertEqual(model.calls, [("evaluate", "Doc 1"), ("review", "Doc 1"), ("evaluate", "Doc 2"), ("review", "Doc 2")])
        self.assertEqual(self.sql("SELECT id, eval_status, count_hl, count_ll, score, rules_version FROM documents WHERE evaluation IS NOT NULL"),
                         [(1, 9, 14, 0, 10.0, "v2.0"), (2, 9, 14, 0, 10.0, "v2.0")])
        self.assertIn("L005 ", model.prompts[0])

    def test_filters_apply_together(self):
        model = self.model()
        self.run_batch("--endpoint", model.url, "--where", "year = 1971 OR year = 1974", "--start-id", 2, "--reviews", 0)
        self.assertEqual(model.calls, [("evaluate", "Doc 4")])

    def test_threads_share_the_work(self):
        model = self.model()
        self.run_batch("--endpoint", model.url, "--parallel", 3, "--reviews", 0)
        self.assertEqual(sorted(model.calls), [("evaluate", f"Doc {n}") for n in range(1, 6)])

    def test_finished_work_is_not_repeated(self):
        model = self.model()
        self.run_batch("--endpoint", model.url)
        count = len(model.calls)
        self.run_batch("--endpoint", model.url)
        self.assertEqual(len(model.calls), count)

    def test_dry_run_changes_nothing(self):
        def state():
            with open(self.db, "rb") as f:
                return f.read(), os.listdir(self.folder)
        before = state()
        output = self.run_batch("--dry-run", "--reset", "--limit", 2)
        self.assertIn("evaluate ID=2", output)
        self.assertNotIn("ID=3", output)
        self.assertEqual(state(), before)

    def test_reset_clears_only_selected_documents(self):
        model = self.model()
        self.run_batch("--endpoint", model.url, "--reviews", 0)
        subprocess.run([sys.executable, EXTRACT, self.db], check=True, capture_output=True, timeout=60)
        self.run_batch("--reset-only", "--start-id", 2, "--limit", 2)
        self.assertEqual(self.sql("SELECT id FROM documents WHERE evaluation IS NULL"), [(2,), (3,)])
        self.assertEqual(self.sql("SELECT DISTINCT doc_id FROM statement"), [(1,), (4,), (5,)])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM statement_rule WHERE statement_id NOT IN (SELECT statement_id FROM statement)"), [(0,)])

    def test_review_only(self):
        self.db = self.make_db("review.db", [(1, REPORT, None), (2, None, None), (3, REPORT, 9)])
        model = self.model()
        self.assertIn("Use --review-again", self.run_batch("--endpoint", model.url, "--skip-evaluation"))
        self.assertEqual(model.calls, [])
        self.run_batch("--endpoint", model.url, "--skip-evaluation", "--review-again")
        self.assertEqual(model.calls, [("review", "Doc 1"), ("review", "Doc 3")])
        self.run_batch("--skip-evaluation", "--skip-review", code=2)

    def test_older_database_is_upgraded(self):
        ddl = "CREATE TABLE documents (id INTEGER PRIMARY KEY, doc_text TEXT, doc_title TEXT, year INTEGER, evaluation TEXT, count_hl INTEGER, count_ll INTEGER, score REAL, eval_status INTEGER)"
        self.db = self.make_db("old.db", [(1, REPORT_V1, None), (2, REPORT, 2), (3, None, None)], ddl)
        model = self.model()
        self.run_batch("--endpoint", model.url, "--reviews", 0)
        self.assertEqual(self.sql("SELECT id, eval_status, rules_version FROM documents"), [(1, 9, "v1.0"), (2, 9, "v2.0"), (3, 9, "v2.0")])
        self.assertEqual(model.calls, [("evaluate", "Doc 3")])

    # Replies that must not be saved

    def test_unusable_replies_are_not_saved(self):
        bad = {"Doc 1": "I can't help with that.", "Doc 2": {"text": REPORT[:3000], "finish": None}, "Doc 3": REPORT,
               "Doc 4": {"text": REPORT, "finish": "length"}, "Doc 5": {"text": REPORT, "error": "overloaded"}}
        model = self.model(lambda kind, title, n: bad[title])
        output = self.run_batch("--endpoint", model.url, "--reviews", 0, code=1)
        self.assertEqual(self.sql("SELECT id FROM documents WHERE evaluation IS NOT NULL"), [(3,)])
        self.assertEqual(self.statuses(), {1: 1, 2: 1, 3: 9, 4: 1, 5: 1})
        for text in ("No report in the reply", "cut off", "token limit", "overloaded"):
            self.assertIn(text, output)
        model.answer = lambda kind, title, n: REPORT
        self.run_batch("--endpoint", model.url, "--reviews", 0)
        self.assertEqual(set(self.statuses().values()), {9})

    def test_stops_after_failures_in_a_row_or_a_refused_login(self):
        model = self.model(lambda kind, title, n: {"status": 500})
        self.run_batch("--endpoint", model.url, code=1)
        self.assertEqual(len(model.calls), 3)
        model = self.model(lambda kind, title, n: {"status": 401})
        self.run_batch("--endpoint", model.url, code=1)
        self.assertEqual(len(model.calls), 1)
        self.assertIn("Cannot connect", self.run_batch("--endpoint", "http://127.0.0.1:9/v1", code=1))

    def test_wrong_counts_are_corrected_before_saving(self):
        model = self.model(lambda kind, title, n: "Here it is:\n" + REPORT.replace("(14 statements)", "(3 statements)").replace("v2.0", "v7.7"))
        self.run_batch("--endpoint", model.url, "--reviews", 0, "--limit", 1)
        self.assertEqual(self.sql("SELECT evaluation, count_hl FROM documents WHERE id = 1"), [(REPORT, 14)])

    # Reviews

    def test_review_changes_are_saved_and_reviewed_again(self):
        shorter = verify.fix(re.sub(r"\| 14 \| L015.*\n", "", REPORT))
        def answer(kind, title, n):
            if kind == "evaluate":
                return REPORT
            return f"{shorter}\n{MARKER}\n## CHANGES SUMMARY\n- STATEMENTS_REMOVED one" if n == 1 else "## CHANGES SUMMARY\nNO_CHANGES"
        model = self.model(answer)
        self.run_batch("--endpoint", model.url, "--limit", 1)
        self.assertEqual([kind for kind, _ in model.calls], ["evaluate", "review", "review"])
        self.assertEqual(self.sql("SELECT count_hl, eval_status FROM documents WHERE id = 1"), [(13, 9)])
        self.assertIn("STATEMENTS_REMOVED one", model.prompts[2])

    def test_lost_review_is_asked_for_again(self):
        def answer(kind, title, n):
            return REPORT if kind == "evaluate" else "## CHANGES SUMMARY\nSTATEMENTS_ADDED" if n == 1 else "NO_CHANGES"
        model = self.model(answer)
        self.run_batch("--endpoint", model.url, "--limit", 1)
        self.assertEqual((len(model.calls), self.statuses()[1]), (3, 9))

    def test_review_that_never_answers_is_not_marked_done(self):
        model = self.model(lambda kind, title, n: REPORT if kind == "evaluate" else "I would rather not.")
        self.run_batch("--endpoint", model.url, "--limit", 1, code=1)
        self.assertEqual(self.statuses()[1], 8)
        model.answer = lambda kind, title, n: "NO_CHANGES"
        self.run_batch("--endpoint", model.url, "--where", "id = 1")
        self.assertEqual((self.statuses()[1], model.calls[-1]), (9, ("review", "Doc 1")))

    # Rule table versions

    def test_reports_of_another_version_are_left_alone(self):
        self.db = self.make_db("mixed.db", [(1, REPORT_V1, 2), (2, REPORT, 2)])
        source = self.make_db("source.db", [(1, REPORT, 9), (2, REPORT_V1, 9)])
        model = self.model()
        self.assertIn("another version", self.run_batch("--endpoint", model.url))
        self.assertEqual(model.calls, [("review", "Doc 2")])
        self.run_batch("--endpoint", model.url, "--merge-from", source)
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(self.sql("SELECT evaluation, eval_status FROM documents WHERE id = 1"), [(REPORT_V1, 2)])

    # Merging

    def test_merge_from_database(self):
        self.db = self.make_db("target.db", [(1, REPORT, 9), (2, None, None), (3, REPORT, None), (4, REPORT, 9)])
        source = self.make_db("source.db", [(1, REPORT, 9), (2, REPORT, None), (3, REPORT, 9), (4, None, None)])
        model = self.model()
        self.run_batch("--endpoint", model.url, "--merge-from", source, "--parallel", 2)
        self.assertEqual(sorted(model.calls), [("merge", "Doc 1"), ("merge", "Doc 3"), ("review", "Doc 1"), ("review", "Doc 2"), ("review", "Doc 3")])
        self.assertEqual(self.statuses(), {1: 9, 2: 9, 3: 9, 4: 9})

    def test_merge_continues_and_never_repeats(self):
        rows = [(1, REPORT, 9), (2, REPORT, 5), (3, REPORT, 4), (4, REPORT, 3), (5, None, 1)]
        self.db = self.make_db("target.db", rows)
        source = self.make_db("source.db", [(n, REPORT, 9) for n in range(1, 6)])
        model = self.model(lambda kind, title, n: "no" if (kind, title) == ("review", "Doc 4") else "NO_CHANGES" if kind == "review" else REPORT)
        merges = lambda: sorted(title for kind, title in model.calls if kind == "merge")
        self.run_batch("--endpoint", model.url, "--merge-from", source, "--limit", 1)
        self.assertEqual(merges(), ["Doc 1"])
        self.run_batch("--endpoint", model.url, "--merge-from", source, code=1)
        self.assertEqual((merges(), self.statuses()), (["Doc 1", "Doc 2", "Doc 3", "Doc 4"], {1: 9, 2: 9, 3: 9, 4: 8, 5: 9}))
        model.answer, model.calls[:] = (lambda kind, title, n: "NO_CHANGES" if kind == "review" else REPORT), []
        self.run_batch("--endpoint", model.url, "--merge-from", source)
        self.assertEqual(model.calls, [("review", "Doc 4")])
        self.assertIn("5 documents already have", self.run_batch("--endpoint", model.url, "--merge-from", source))
        self.assertEqual(len(model.calls), 1)

    def test_sources_with_the_same_file_name(self):
        self.db = self.make_db("target.db", [(1, REPORT, 9)])
        model = self.model()
        for folder, report in (("a", REPORT), ("b", keep_rows(13))):
            os.mkdir(os.path.join(self.folder, folder))
            self.run_batch("--endpoint", model.url, "--merge-from", self.make_db(f"{folder}/docs.db", [(1, report, 9)]), "--reviews", 0)
        self.assertEqual(model.calls, [("merge", "Doc 1")] * 2)

    def test_merge_must_not_lose_statements(self):
        self.db = self.make_db("target.db", [(1, REPORT, 9)])
        source = self.make_db("source.db", [(1, REPORT, 9)])
        model = self.model(lambda kind, title, n: keep_rows(8) if n == 1 else REPORT)
        self.assertIn("fewer statements than report B", self.run_batch("--endpoint", model.url, "--merge-from", source, "--reviews", 0))
        self.assertIn("could not be used", model.prompts[1])
        self.assertEqual(self.sql("SELECT count_hl, eval_status FROM documents"), [(14, 9)])

    def test_source_table_may_have_another_name(self):
        source = self.make_db("source.db", [(1, REPORT, 9)])
        self.sql("ALTER TABLE documents RENAME TO papers")
        self.run_batch("--merge-from", source, "--table", "papers", "--reviews", 0)
        self.assertEqual(self.sql("SELECT id, merged_from LIKE 'source.db#%' FROM papers WHERE evaluation IS NOT NULL"), [(1, 1)])

    # Replies that would damage a good evaluation

    def test_shortened_replies_never_replace_an_evaluation(self):
        for report in SHORTENED:
            self.db = self.make_db("short.db", [(1, REPORT, 2), (2, REPORT, 9)])
            source = self.make_db("source.db", [(2, REPORT, 9)])
            model = self.model(lambda kind, title, n: f"{report}\n{MARKER}\n## CHANGES SUMMARY\n- fixed a note")
            self.run_batch("--endpoint", model.url, code=1)
            self.run_batch("--endpoint", model.url, "--merge-from", source, code=1)
            self.assertEqual(self.sql("SELECT DISTINCT evaluation, count_hl FROM documents"), [(REPORT, None)])
            os.remove(self.db)
            os.remove(source)

    def test_review_must_say_that_it_removed_statements(self):
        for notes, count in (("- fixed a note", 14), ("- STATEMENTS_REMOVED: 0", 14), ("- STATEMENTS_REMOVED: six duplicates", 8)):
            self.db = self.make_db("short.db", [(1, REPORT, 2)])
            model = self.model(lambda kind, title, n: f"{keep_rows(8)}\n{MARKER}\n## CHANGES SUMMARY\n{notes}")
            self.run_batch("--endpoint", model.url, "--reviews", 1, code=int(count == 14))
            self.assertEqual(self.sql("SELECT evaluation FROM documents"), [(keep_rows(count),)])
            os.remove(self.db)

    def test_small_tables_are_protected_too(self):
        few = keep_rows(2)
        empty = few.replace("\n".join(ROWS.split("\n")[:2]) + "\n", "").replace("(2 statements)", "(0 statements)")
        self.assertNotEqual(few.count("| L0"), empty.count("| L0"))
        self.db = self.make_db("few.db", [(1, few, 2)])
        source = self.make_db("source.db", [(1, REPORT, 9)])
        model = self.model(lambda kind, title, n: f"{empty}\n{MARKER}\n## CHANGES SUMMARY\n- reworded the Overview")
        self.run_batch("--endpoint", model.url, code=1)
        self.run_batch("--endpoint", model.url, "--merge-from", source, code=1)
        self.assertEqual(self.sql("SELECT evaluation FROM documents"), [(few,)])

    def test_merge_may_combine_duplicates_if_it_says_so(self):
        self.db = self.make_db("target.db", [(1, REPORT, 9)])
        source = self.make_db("source.db", [(1, REPORT, 9)])
        model = self.model(lambda kind, title, n: f"{keep_rows(10)}\n{MARKER}\n- STATEMENTS_REMOVED: 4 duplicates")
        self.run_batch("--endpoint", model.url, "--merge-from", source, "--reviews", 0)
        self.assertEqual(self.sql("SELECT evaluation, eval_status FROM documents"), [(keep_rows(10), 9)])

    def test_review_that_names_the_tables_without_changes(self):
        summary = "## CHANGES SUMMARY\n\nNO_CHANGES\n\n### High Law Aligned\n- Original: 14, updated: 14\n\n### Low Law Aligned\n- 0"
        model = self.model(lambda kind, title, n: REPORT if kind == "evaluate" else summary)
        self.run_batch("--endpoint", model.url, "--limit", 1)
        self.assertEqual((len(model.calls), self.statuses()[1]), (2, 9))

    def test_rows_broken_over_two_lines_can_be_repaired(self):
        note = re.compile(r"(?m)^(\| [1-6] \| L0\d\d \|[^|]*\|[^|]*\|)")
        broken = note.sub(r"\1\n", REPORT)
        self.assertNotEqual(broken, REPORT)
        model = self.model(lambda kind, title, n: broken if kind == "evaluate" else REPORT + f"{MARKER}\n- joined the broken rows")
        self.run_batch("--endpoint", model.url, "--limit", 1)
        self.assertEqual(self.sql("SELECT evaluation, eval_status FROM documents WHERE id = 1"), [(REPORT, 9)])

    def test_reasoning_without_an_answer(self):
        thoughts = {"evaluate": f"{keep_rows(5)}\nI still have to add the rest.\n</think>\n\n", "review": "If all were right I would reply NO_CHANGES.\n</think>\n\n"}
        self.db = self.make_db("thoughts.db", [(1, None, None), (2, REPORT, 2)])
        model = self.model(lambda kind, title, n: thoughts[kind])
        self.run_batch("--endpoint", model.url, code=1)
        self.assertEqual(self.statuses(), {1: 1, 2: 8})

    def test_reviewer_is_told_about_missing_rows(self):
        model = self.model(lambda kind, title, n: REPORT.replace("(0 statements)", "(3 statements)") if kind == "evaluate" else "NO_CHANGES")
        self.run_batch("--endpoint", model.url, "--limit", 1)
        self.assertIn("said 3 statements, but the table had 0", model.prompts[1])

    def test_zero_counts_in_a_review_are_not_changes(self):
        model = self.model(lambda kind, title, n: REPORT if kind == "evaluate" else "NO_CHANGES\n- STATEMENTS_ADDED: 0\n- STATEMENTS_MOVED: none")
        self.run_batch("--endpoint", model.url, "--limit", 1)
        self.assertEqual(len(model.calls), 2)

    def test_other_ways_to_write_the_title_and_summary(self):
        title = REPORT.split(":")[0]
        for new in (title + " Report", "#" + title, " " + title):
            self.db = self.make_db("title.db", [(1, None, None)])
            replies = {"evaluate": REPORT.replace(title, new, 1) + "\n</think>\n",
                       "review": f"{keep_rows(13).replace(title, new, 1)}\n---\n\n**CHANGES SUMMARY**\n- rows 1-13: NO_CHANGES\n- STATEMENTS_REMOVED: row 14"}
            model = self.model(lambda kind, title, n: "NO_CHANGES" if n > 1 else replies[kind])
            self.run_batch("--endpoint", model.url)
            text, count = self.sql("SELECT evaluation, count_hl FROM documents")[0]
            self.assertEqual((count, "SUMMARY" in text.upper().replace("SCORING SUMMARY", ""), len(model.calls)), (13, False, 3))
            os.remove(self.db)

    def test_damaged_evaluation_needs_a_review(self):
        damaged = REPORT.replace("| 3 | L005 |", "| 3 |", 1)
        model = self.model(lambda kind, title, n: damaged if kind == "evaluate" else "NO_CHANGES")
        self.run_batch("--endpoint", model.url, "--limit", 1, code=1)
        self.run_batch("--endpoint", model.url, "--where", "id = 1", "--reviews", 0, code=1)
        self.assertEqual(self.statuses()[1], 8)
        source, self.db = self.db, self.make_db("target.db", [(1, None, None)])
        self.run_batch("--merge-from", source, "--reviews", 0, code=1)
        self.assertEqual(self.sql("SELECT evaluation FROM documents"), [(None,)])

    def test_only_the_final_report_of_a_reply_counts(self):
        shorter = verify.fix(re.sub(r"\| 14 \| L015.*\n", "", REPORT))
        heading = "# High Law vs Low Law Alignment Evaluation Report Review\n\n"
        replies = {
            "Doc 1": f"Draft:\n{shorter}\nWait, I missed one.\n</think>\n{REPORT}",
            "Doc 2": f"{shorter}\n\nNow the final report:\n\n```markdown\n{REPORT}```",
            "Doc 3": f"{heading}Row 14 was added.\n\n{REPORT}\n---\n\n## CHANGES SUMMARY\n\n- none"}
        model = self.model(lambda kind, title, n: replies[title] if kind == "evaluate" else f"{heading}## CHANGES SUMMARY\nNO_CHANGES")
        self.run_batch("--endpoint", model.url, "--limit", 3)
        self.assertEqual(self.sql("SELECT DISTINCT evaluation, eval_status FROM documents WHERE id < 4"), [(REPORT, 9)])

    def test_no_changes_in_the_reasoning_is_not_an_answer(self):
        model = self.model(lambda kind, title, n: REPORT if kind == "evaluate" else "Should I say NO_CHANGES? No.</think>I corrected row 3." if n == 1 else "NO_CHANGES")
        self.run_batch("--endpoint", model.url, "--limit", 1)
        self.assertEqual(len(model.calls), 3)

    # Continuing after problems

    def test_documents_that_always_fail_do_not_block_the_others(self):
        self.db = self.make_db("eight.db", [(n, None, None) for n in range(1, 9)])
        model = self.model(lambda kind, title, n: {"text": REPORT, "finish": "length"} if title in ("Doc 1", "Doc 3", "Doc 5") else REPORT)
        self.run_batch("--endpoint", model.url, "--reviews", 0, "--limit", 6, code=1)
        self.run_batch("--endpoint", model.url, "--reviews", 0, code=1)
        self.assertEqual([n for n, status in self.statuses().items() if status == 9], [2, 4, 6, 7, 8])

    def test_too_long_documents_do_not_end_the_run(self):
        model = self.model(lambda kind, title, n: {"status": 400} if title < "Doc 5" else REPORT)
        self.run_batch("--endpoint", model.url, "--reviews", 0, code=1)
        self.assertEqual(self.statuses(), {1: 1, 2: 1, 3: 1, 4: 1, 5: 9})

    def test_one_outage_does_not_end_the_run(self):
        self.db = self.make_db("ten.db", [(n, None, None) for n in range(1, 11)])
        model = self.model(lambda kind, title, n: {"drop": True} if len(model.calls) <= 3 else REPORT)
        self.run_batch("--endpoint", model.url, "--reviews", 0, "--parallel", 3, code=1)
        self.assertEqual(sorted(self.statuses().values()), [1] * 3 + [9] * 7)

    def test_unfinished_documents_of_other_modes(self):
        self.db = self.make_db("mixed.db", [(1, None, 3), (2, None, 4), (3, None, 6), (4, REPORT, 4)])
        model = self.model()
        self.assertIn("Left out 1 documents at status 4 (merging)", self.run_batch("--endpoint", model.url, "--reviews", 0))
        self.assertEqual(self.statuses(), {1: 9, 2: 9, 3: 9, 4: 4})

    def test_review_only_continues(self):
        self.db = self.make_db("review.db", [(n, REPORT, 9) for n in range(1, 5)])
        model = self.model(lambda kind, title, n: "hm" if title == "Doc 3" else "NO_CHANGES")
        self.assertIn("--no-review-again", self.run_batch("--endpoint", model.url, "--skip-evaluation", "--review-again", code=1))
        model.answer, model.calls[:] = (lambda kind, title, n: "NO_CHANGES"), []
        self.run_batch("--endpoint", model.url, "--skip-evaluation", "--review-again", "--no-review-again")
        self.assertEqual(model.calls, [("review", "Doc 3")])

    def test_unusable_v1_report_does_not_block_reviews(self):
        self.db = self.make_db("review.db", [(1, REPORT_V1, 2), (2, REPORT, 9)])
        model = self.model()
        self.run_batch("--endpoint", model.url, "--skip-evaluation", "--review-again")
        self.assertEqual(model.calls, [("review", "Doc 2")])

    def test_waits_for_a_locked_database(self):
        run_sqlite = load("run_sqlite", "scripts", "batch", "run-sqlite.py")
        db = run_sqlite.Database(self.db)
        db._connect = lambda: sqlite3.connect(self.db, timeout=0.1)
        other = sqlite3.connect(self.db, check_same_thread=False, isolation_level=None)
        other.execute("BEGIN IMMEDIATE")
        threading.Timer(0.5, lambda: (other.rollback(), other.close())).start()
        start = time.monotonic()
        db.set_status(1, 2)
        self.assertEqual(self.statuses()[1], 2)
        self.assertGreater(time.monotonic() - start, 0.4)

    # Options

    def test_reset_and_continue(self):
        self.db = self.make_db("reset.db", [(n, REPORT, 9) for n in range(1, 4)])
        model = self.model(lambda kind, title, n: {"status": 500} if title == "Doc 2" else REPORT)
        self.assertIn("--no-reset", self.run_batch("--endpoint", model.url, "--reviews", 0, "--reset", code=1))
        model.answer, model.calls[:] = (lambda kind, title, n: REPORT), []
        self.run_batch("--endpoint", model.url, "--reviews", 0, "--reset", "--no-reset")
        self.assertEqual(model.calls, [("evaluate", "Doc 2")])

    def test_continue_a_reset_that_selected_by_result(self):
        self.db = self.make_db("reset.db", [(n, REPORT_V1, 9) for n in range(1, 4)])
        model = self.model(lambda kind, title, n: "no" if title == "Doc 2" else REPORT)
        output = self.run_batch("--endpoint", model.url, "--reviews", 0, "--reset", "--where", "rules_version = 'v1.0'", code=1)
        condition = re.search(r'--where "(.*?)"', output).group(1)
        model.answer, model.calls[:] = (lambda kind, title, n: REPORT), []
        self.run_batch("--endpoint", model.url, "--reviews", 0, "--no-reset", "--where", condition)
        self.assertEqual(model.calls, [("evaluate", "Doc 2")])

    def test_limit_must_be_positive(self):
        for limit in ("0", "-1"):
            self.run_batch("--reset-only", "--limit", limit, code=2)

    # Configuration and drafts

    @unittest.skipUnless(HAS_YAML, "needs PyYAML")
    def test_command_line_overrides_config(self):
        model = self.model()
        config = self.write_config(f"db: {self.db}\nendpoint: '{model.url}'\nreviews: 0\nlimit: 1\n")
        self.run_batch("--reviews", 3, "--limit", 2, first=config)
        self.assertEqual([kind for kind, _ in model.calls], ["evaluate", "review", "evaluate", "review"])
        self.assertIn("unknown setting", self.run_batch(first=self.write_config("db: x.db\nreview: 1\n"), code=2))

    @unittest.skipUnless(HAS_YAML, "needs PyYAML")
    def test_config_values(self):
        model = self.model()
        self.run_batch("--reviews", 1, "--limit", 1, first=self.write_config(f"db: {self.db}\nendpoint: '{model.url}'\nskip-review: true\n"))
        self.assertEqual([kind for kind, _ in model.calls], ["evaluate", "review"])
        draft = "db: {}\nstub: true\nlimit: 1\ndrafts:\n  - {{name: one, reviews: , {}}}\n"
        self.run_batch(first=self.write_config(draft.format(self.db, "api_key: ''")))
        self.assertIn("unknown setting in drafts: paralel", self.run_batch(first=self.write_config(draft.format(self.db, "paralel: 3")), code=2))

    def draft_config(self, main, first, second, reviews=1, table="documents"):
        return self.write_config(f"""db: {self.db}
table: {table}
endpoint: '{main.url}'
reviews: {reviews}
limit: 2
drafts:
  - {{name: one, endpoint: '{first.url}', reviews: 1, parallel: 2}}
  - {{name: two, endpoint: '{second.url}', reviews: 0}}
""")

    @unittest.skipUnless(HAS_YAML, "needs PyYAML")
    def test_drafts_are_merged_and_reviewed(self):
        self.sql("ALTER TABLE documents RENAME TO papers")
        self.sql("DROP TABLE doc_eval_draft")
        main, one, two = self.model(), self.model(), self.model()
        self.run_batch(first=self.draft_config(main, one, two, table="papers"))
        self.assertEqual(sorted(one.calls), [("evaluate", "Doc 1"), ("evaluate", "Doc 2"), ("review", "Doc 1"), ("review", "Doc 2")])
        self.assertEqual(sorted(two.calls), [("evaluate", "Doc 1"), ("evaluate", "Doc 2")])
        self.assertEqual(sorted(main.calls), [("merge", "Doc 1"), ("merge", "Doc 2"), ("review", "Doc 1"), ("review", "Doc 2")])
        self.assertEqual(self.sql("SELECT id, eval_status FROM papers WHERE evaluation IS NOT NULL"), [(1, 9), (2, 9)])
        self.assertEqual(self.sql("SELECT draft_status, COUNT(*) FROM doc_eval_draft GROUP BY 1"), [(6, 4)])
        self.sql("DROP TABLE statement_rule")
        self.sql("DROP TABLE statement")
        self.assertIn("table papers", self.run_batch("--dry-run"))

    @unittest.skipUnless(HAS_YAML, "needs PyYAML")
    def test_failed_draft_waits_and_the_next_run_continues(self):
        main, one = self.model(), self.model()
        two = self.model(lambda kind, title, n: "no" if title == "Doc 2" else REPORT)
        config = self.draft_config(main, one, two)
        self.run_batch(first=config, code=1)
        self.assertEqual((self.statuses()[1], self.statuses()[2]), (9, 6))
        self.assertEqual(self.sql("SELECT evaluation FROM documents WHERE id = 2"), [(None,)])
        two.answer, calls = (lambda kind, title, n: REPORT), len(one.calls)
        self.run_batch("--where", "id = 2", first=config)
        self.assertEqual((self.statuses()[2], len(one.calls)), (9, calls))

    @unittest.skipUnless(HAS_YAML, "needs PyYAML")
    def test_failing_drafts_do_not_block_the_others(self):
        main, one = self.model(), self.model()
        two = self.model(lambda kind, title, n: "no" if title in ("Doc 1", "Doc 2") else REPORT)
        config = self.draft_config(main, one, two, reviews=0)  # with limit: 2
        self.run_batch(first=config, code=1)
        self.run_batch(first=config)
        self.assertEqual(self.statuses(), {1: 6, 2: 6, 3: 7, 4: 7, 5: None})

    @unittest.skipUnless(HAS_YAML, "needs PyYAML")
    def test_drafts_marked_done_without_a_report_are_redone(self):
        self.sql("UPDATE documents SET eval_status = 6 WHERE id = 1")
        self.sql("INSERT INTO doc_eval_draft (doc_id, draft_seq, draft_status) VALUES (1, 0, 4), (1, 1, 4)")
        main, one, two = self.model(), self.model(), self.model()
        self.run_batch("--limit", 1, first=self.draft_config(main, one, two, reviews=0))
        self.assertEqual((one.calls[0], two.calls[0], self.statuses()[1]), (("evaluate", "Doc 1"), ("evaluate", "Doc 1"), 7))

    def test_stub(self):
        self.run_batch("--stub")
        self.assertEqual(set(self.statuses().values()), {9})


class ExtractTest(RunSqliteTest):
    """Uses the database helpers of RunSqliteTest."""

    def extract(self):
        return subprocess.run([sys.executable, EXTRACT, self.db], check=True, capture_output=True, text=True, timeout=60).stdout

    def test_extract_twice(self):
        self.db = self.make_db("statements.db", [(1, REPORT, 9), (2, REPORT_V1.replace("| 4-LL |", "| 10-HL (primary), 4-LL |"), 9)])
        self.assertIn("2 stored", self.extract())
        self.assertIn("2 unchanged", self.extract())
        self.assertEqual(load("extract", "scripts", "db_stmt_extract.py").parse_rules("1-HL/6-LL; 35-LL, banana"), ({1: 1, 6: 0, 35: 0}, ["banana"]))
        self.assertEqual(self.sql("SELECT doc_id, rules_version, COUNT(*) FROM statement GROUP BY 1, 2"), [(1, "v2.0", 14), (2, "v1.0", 14)])
        self.assertEqual(self.sql("SELECT location, r.rule_id, r.law_align FROM statement s JOIN statement_rule r USING (statement_id) WHERE doc_id = 2 AND doc_group_seq = 1 ORDER BY r.rule_id DESC"),
                         [("L005", 10, 1), ("L005", 4, 0)])


class RuleTestTest(unittest.TestCase):
    def test_a_bad_batch_loses_nothing(self):
        rule_test = load("run_rule_test", "tests", "run-rule-test.py")
        answers = iter([[{"id": "S01", "rules": None, "alignment": "LL"}], LookupError("no choices"), ValueError("cut off"), []])

        def ask(*_):
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer
        rule_test.ask = ask
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()):
            path = os.path.join(folder, "out.json")
            sys.argv = ["run-rule-test.py", "--out", path]
            with self.assertRaises(SystemExit):
                rule_test.main()
            self.assertEqual([rating["id"] for rating in rule_test.load_results(path).values()], ["S01"])
        self.assertIn("Answered 1/80", output.getvalue())


def load_tests(loader, _tests, _pattern):
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(VerifyReportTest))
    suite.addTests(loader.loadTestsFromTestCase(RunSqliteTest))
    suite.addTest(ExtractTest("test_extract_twice"))
    suite.addTests(loader.loadTestsFromTestCase(RuleTestTest))
    return suite


if __name__ == "__main__":
    unittest.main()
