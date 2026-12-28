#!/usr/bin/env python3
"""
Evaluate the documents in a SQLite database with an OpenAI-compatible endpoint, following the high-vs-low skill.

Usage:
  python3 run-sqlite.py <db_path> [options]
  python3 run-sqlite.py <config.yml> [options]     options given here override the config file

Modes:
  evaluate (default)   evaluate each document that has no evaluation, then review it
  --skip-evaluation    only review the evaluations that are not reviewed yet, or with --review-again, all of them
  --merge-from DB      merge in the evaluations of another database (same ids), then review
  drafts: in config    evaluate on several draft endpoints, then merge and review on the main endpoint

To continue after an interruption or a failure, run it again with the same options, but without --reset or
--review-again. Finished work is kept, and each document continues from the step it had reached. Documents that failed
are tried again last.
Do not run two copies on the same documents at the same time.

Every report is checked and corrected by scripts/verify-report.py before it is saved, and saved with the version
of the rule table in SKILL.md. Reports made with another major version are never reviewed or merged.
"""
import argparse
import hashlib
import http.client
import importlib.util
import json
import logging
import os
import queue
import random
import re
import shutil
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, deque
from datetime import datetime
from typing import Any, Callable, Dict, List, NamedTuple, Optional
from urllib.parse import quote

try:
    import yaml
except ImportError:
    yaml = None

logger = logging.getLogger("run-sqlite")

BATCH_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(BATCH_DIR)
SKILL_DIR = os.path.dirname(SCRIPTS_DIR)
STUB_REPORT_PATH = os.path.join(BATCH_DIR, "test-report.md")

DEFAULT_ENDPOINT = "http://127.0.0.1:1234/v1"
DEFAULT_TABLE = "documents"
DEFAULT_REQUEST_OPTIONS = {"reasoning_effort": "high", "reasoning": "on", "max_completion_tokens": 40000, "max_tokens": 40000}
REPLY_TIMEOUT = 1800
FAILURE_LIMIT = 3  # failed requests in a row, for each thread, before an endpoint is given up
BAD_REPLY_LIMIT = 10  # unusable replies in a row before an endpoint is given up
RETRY_DELAY = float(os.environ.get("HVL_RETRY_DELAY", 10))  # seconds, longer after each failed request in a row
LOCK_WAIT = 600  # seconds to wait for a database that another program has locked

REPORT_TITLE_RE = re.compile(r"^[ \t]*#{1,3}[ \t]+\**High Law vs Low Law Alignment Evaluation\b(?!\s+Report\s+Review)", re.MULTILINE)
REPORT_END_MARKER = "_END_OF_UPDATED_REPORT_"
REPORT_END_RE = re.compile(rf"^\W*(?:{REPORT_END_MARKER}|CHANGES SUMMARY\b)", re.MULTILINE | re.IGNORECASE)
CHANGE_MARKERS = ("STATEMENTS_ADDED", "STATEMENTS_MOVED", "STATEMENTS_REMOVED")

# documents.eval_status
PLANNED, EVALUATING, EVALUATED, MERGE_PLANNED, MERGING, MERGED, DRAFTING, DRAFTED, REVIEWING, REVIEWED = range(10)
STATUS_NAMES = ["planned", "evaluating", "evaluated", "merge planned", "merging", "merged", "drafting", "drafts merged",
                "reviewing", "reviewed"]
# doc_eval_draft.draft_status
D_PLANNED, D_EVALUATING, D_EVALUATED, D_REVIEWING, D_REVIEWED, D_MERGING, D_MERGED = range(7)
DRAFT_STATUS_NAMES = ["planned", "evaluating", "evaluated", "reviewing", "reviewed", "merging", "merged"]

OWN_TABLES = ("doc_eval_draft", "statement", "statement_rule")
DRAFT_SETTINGS = {"endpoint", "api-key", "model", "name", "parallel", "reviews", "skip-review", "request-options"}
HAS_EVALUATION = "COALESCE(evaluation, '') != ''"


def _load_verify():
    """Load scripts/verify-report.py, whose file name is not importable."""
    spec = importlib.util.spec_from_file_location("verify_report", os.path.join(SCRIPTS_DIR, "verify-report.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = _load_verify()


class EndpointDown(RuntimeError):
    """The endpoint cannot be reached or refuses access, so trying other documents is pointless."""


class BadReply(RuntimeError):
    """The model's reply was refused, cut off, or is not a complete report."""


class UnusableReport(BadReply):
    """The reply is complete, but its report is not. Asking again can help."""


# ---------------------------------------------------------------------------
# Skill files and prompts
# ---------------------------------------------------------------------------

def read_skill_file(relative_path: str) -> str:
    with open(os.path.join(SKILL_DIR, relative_path), "r", encoding="utf-8") as f:
        return f.read()


class Prompts:
    """System prompts, built once per run from the skill files."""

    def __init__(self, detailed: bool):
        skill = read_skill_file("SKILL.md")
        self.version, rules = verify.load_rule_table()
        if not self.version or not rules:
            raise ValueError("SKILL.md has no rule table or no '**Rule Table Version**' line")
        report_type = ("Write a **detailed** report, with all sections of both report templates."
                       if detailed else
                       "Write a **basic** report. Stop after the Key Topic Score Table.")
        self.evaluate = f"""{skill}

# Task

You are a High Law vs Low Law evaluator. Evaluate the document text you are given by following the Evaluation Protocol and Report Specification above.

{report_type}

You cannot run commands here. Do the checks in "Step 5: Write and Check the Report" yourself, then reply with only the finished report.
"""
        self.review = f"""{skill}

{read_skill_file("references/report-review.md")}

# Task

You are a High Law vs Low Law report reviewer. Review the report you are given against the original document text by following the Evaluation Report Review Checklist above. You cannot run commands here; the output of the verify script is included if it found anything.

Do not add detailed sections to a report that has none.

If changes are needed, reply with these three parts in this order:
1. The entire updated report, from its title to its end.
2. This exact marker on its own line:
```
{REPORT_END_MARKER}
```
3. A `## CHANGES SUMMARY` section with the original and updated counts and scores, a short description of each change, and these exact words where they apply: STATEMENTS_ADDED if you added any statement, STATEMENTS_MOVED if you moved any between the High and Low tables, STATEMENTS_REMOVED if you removed any.

If no changes are needed, do not repeat the report. Reply with only a `## CHANGES SUMMARY` section containing the exact word NO_CHANGES.
"""
        self.merge = f"""{skill}

# Task

You are a High Law vs Low Law evaluator. Merge two evaluation reports of the same document, A and B, into one report. You are given the document text, report A and report B.

- Start from B and add every valid statement of A that B does not have.
- Two rows are duplicates when the same speaker judges the same conduct, in the same direction, at the same location, even if the quotes are cut differently. Keep one row for them.
- For a combined row, keep B's primary rule first. Add a rule from A only if it describes a different feature of the same conduct, not because A lists it. Then count the sides again and rewrite the Decision Note.
- Where A and B disagree on High or Low, go back to the document text and classify the statement again with Step 2. If it is still unclear, keep B.
- If you combined rows of B, so that the result has fewer statements than B, write the marker {REPORT_END_MARKER} on its own line after the report, and then STATEMENTS_REMOVED with the reason.
- Merge the Key Topics under B's names, with at most 14.
- Include detailed sections only if A or B has them.

You cannot run commands here. Do the checks in "Step 5: Write and Check the Report" yourself, then reply with the finished report.
"""


OWN_REFERENCE_RE = re.compile(r"\s*(?:L\d{3,}\b|\d+:\d+\b|\d+[.)]?\s|\[\d+\]|\u00a7)")


def number_lines(text: str) -> str:
    """Label each line L001, L002... for the prompt, unless most lines already start with a verse, section or line number."""
    lines = text.split("\n")
    filled = [line for line in lines if line.strip()]
    if sum(bool(OWN_REFERENCE_RE.match(line)) for line in filled) * 2 >= len(filled):
        return text
    return "\n".join(f"L{n:03d} {line}".rstrip() for n, line in enumerate(lines, 1))


def block(name: str, text: str) -> str:
    return f"--- BEGIN {name} ---\n{text}\n--- END {name} ---\n"


def document_prompt(verb: str, doc: "Document", *blocks: str) -> str:
    title = f', titled "{doc.title}"' if doc.title else ""
    return "\n".join([f"{verb} this document{title}:\n", block("Document Text", number_lines(doc.text)), *blocks])


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

class Report(NamedTuple):
    text: str
    hl: int
    ll: int
    score: float
    version: str
    issues: List[str]
    damage: str = ""  # why the numbers could not be corrected; a review has to repair the report first

    def __str__(self):
        return f"HL={self.hl}, LL={self.ll}, Score={self.score}"


def strip_thinking(reply: str) -> str:
    """Remove reasoning that the endpoint left in the reply. The opening tag is often part of the prompt, not of the reply."""
    parts = re.sub(r"<think>.*?</think>", "", reply, flags=re.DOTALL).split("</think>")
    if parts[-1].strip() or len(parts) == 1:
        return parts[-1]
    # Nothing follows the last tag. Use the text before it only if it ends with a report's last table: then the tag was a stray
    # one. Otherwise the model stopped after its reasoning, and a draft or a word in there is not an answer.
    before = parts[-2].rstrip()
    complete = all(heading in before for heading in verify.REQUIRED_HEADINGS)
    return before if complete and before.splitlines()[-1].lstrip().startswith("|") else ""


def changes_named(notes: str) -> List[str]:
    """The kinds of changes a review says it made. "STATEMENTS_ADDED: 0" does not count."""
    notes = re.sub(r"STATEMENTS_\w+[^\w\n]*(?:0|no|none)\b", "", notes, flags=re.IGNORECASE)
    return [marker for marker in CHANGE_MARKERS if marker in notes]


def lost_statements(old: Report, new: Report) -> bool:
    """True if a report has clearly fewer statements than the one it replaces. A few combined duplicates are normal."""
    total = old.hl + old.ll
    lost = total - (new.hl + new.ll)
    emptied = (old.hl and not new.hl) or (old.ll and not new.ll)
    return lost > max(2, total // 10) or lost * 2 > total or bool(lost > 0 and emptied)


def split_reply(reply: str) -> tuple:
    """Return (report, other text). With several reports in a reply, the last complete one counts; the others are drafts."""
    starts = [match.start() for match in REPORT_TITLE_RE.finditer(reply)]
    spans = []
    for start, limit in zip(starts, starts[1:] + [len(reply)]):
        end = REPORT_END_RE.search(reply, start, limit)
        spans.append((start, end.start() if end else limit))
    if not spans:
        return "", reply
    complete = [span for span in spans if all(heading in reply[slice(*span)] for heading in verify.REQUIRED_HEADINGS)]
    start, end = (complete or spans)[-1]
    report = re.sub(r"\n```\s*$", "", reply[start:end].rstrip())
    return re.sub(r"\n---$", "", report) + "\n", reply[:start] + reply[end:]


def read_report(text: str, source: str, version: str) -> Report:
    """Stamp a report's version and correct its numbers. Raises BadReply if it is incomplete."""
    text = verify.stamp_version(text, version)
    try:
        parsed = verify.parse_report(text)
        missing = [heading for heading, span in parsed["spans"].items() if not span]
        if missing:
            raise UnusableReport(f"The report is incomplete, missing: {', '.join(missing)}")
        if verify.lost_rows(parsed):
            raise UnusableReport(verify.lost_rows(parsed))
        miscounted, damage = verify.missing_rows(parsed), ""
        try:
            text = verify.fix(text)
        except verify.ReportError as exc:
            damage = str(exc)
        result = verify.verify(text, source)
        if damage:  # a row broken over two lines is one statement, and only its first part has a number
            numbered = Counter(row["side"] for row in parsed["rows"] if row["cells"][0].isdigit())
            result.update(hl=numbered["HL"], ll=numbered["LL"])
    except verify.ReportError as exc:
        raise UnusableReport(str(exc)) from exc
    return Report(text, result["hl"], result["ll"], float(result["score"]), version, miscounted + result["issues"], damage)


# ---------------------------------------------------------------------------
# Model endpoints
# ---------------------------------------------------------------------------

class Reply(NamedTuple):
    content: str
    elapsed: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0


class OpenAIClient:
    """Minimal streaming client for OpenAI-compatible chat completions."""

    def __init__(self, endpoint: str, api_key: str = "", model: str = "", options: Optional[dict] = None):
        self.url = endpoint.rstrip("/") + "/chat/completions"
        self.api_key, self.model = api_key, model
        self.options = {**DEFAULT_REQUEST_OPTIONS, **(options or {})}

    def chat(self, system_prompt: str, user_prompt: str, progress: Callable[[int, str], None]) -> Reply:
        payload = {"model": self.model, "stream": True, "stream_options": {"include_usage": True}, **self.options,
                   "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}]}
        payload = {key: value for key, value in payload.items() if value is not None}
        request = urllib.request.Request(self.url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        start = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=REPLY_TIMEOUT) as response:
                content, finish, usage = self._read_stream(response, progress)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:500]
            # 400, 413 and 422 are about the request, usually a document longer than the model's context
            error = EndpointDown if exc.code in (401, 403, 404) else BadReply if exc.code in (400, 413, 422) else RuntimeError
            raise error(f"HTTP {exc.code} from {self.url}: {body}") from exc
        except urllib.error.URLError as exc:
            raise EndpointDown(f"Cannot connect to {self.url}: {exc.reason}") from exc
        except (OSError, http.client.HTTPException) as exc:
            raise RuntimeError(f"Connection to {self.url} failed: {exc!r}") from exc

        if finish is None:
            raise BadReply(f"The reply was cut off after {len(content)} characters")
        if finish == "length":
            raise BadReply(f"The reply reached the token limit after {len(content)} characters (see request-options in the example config)")
        if finish == "content_filter":
            raise BadReply("The reply was blocked by the endpoint's content filter")
        if not content.strip():
            raise BadReply("The reply was empty")
        details = usage.get("completion_tokens_details") or {}
        return Reply(content, time.monotonic() - start, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0,
                     details.get("reasoning_tokens") or 0)

    @staticmethod
    def _read_stream(response, progress) -> tuple:
        """Return (content, finish reason or None if the stream just ended, usage)."""
        parts: List[str] = []
        finish, usage, length = None, {}, 0
        for raw_line in response:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                finish = finish or "stop"
                break
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                continue
            if chunk.get("error"):
                raise BadReply(f"The endpoint reported an error: {chunk['error']}")
            usage = chunk.get("usage") or usage
            for choice in chunk.get("choices") or []:
                text = (choice.get("delta") or {}).get("content")
                if text:
                    parts.append(text)
                    length += len(text)
                    progress(length, "".join(parts[-60:]))
                finish = choice.get("finish_reason") or finish
        return "".join(parts), finish, usage


class StubClient:
    """Answers with a fixed report, to try the workflow without a model."""

    def __init__(self):
        self.report = open(STUB_REPORT_PATH, "r", encoding="utf-8").read()
        self.reviews = 0

    def chat(self, system_prompt: str, user_prompt: str, progress: Callable[[int, str], None]) -> Reply:
        content = self.report
        if user_prompt.startswith("Review"):
            self.reviews += 1
            content = "## CHANGES SUMMARY\n\nNO_CHANGES\n"
            if self.reviews == 1:
                content = f"{self.report}\n{REPORT_END_MARKER}\n\n## CHANGES SUMMARY\n\n- STATEMENTS_ADDED\n"
        progress(len(content), content[-200:])
        return Reply(content, 0.01, 100, 200, 0)


class Endpoint:
    """A model endpoint and the threads that share it. It gives up after a fatal error or several failures in a row."""

    def __init__(self, name: str, client, parallel: int = 1, reviews: int = 0):
        self.name, self.client, self.parallel, self.reviews = name, client, max(1, parallel), max(0, reviews)
        self.stopped = threading.Event()
        self.counts: Counter = Counter()
        self._failures: Counter = Counter()  # in a row, by kind
        self._lock = threading.Lock()

    def ask(self, line: "ProgressLine", step: str, doc: "Document", system_prompt: str, user_prompt: str) -> str:
        logger.info("[%s] %s ID=%s: prompt %s characters (system %s, user %s)", self.name, step, doc.id,
                    len(system_prompt) + len(user_prompt), len(system_prompt), len(user_prompt))
        line.start(f"{step} ID={doc.id}")
        reply = self.client.chat(system_prompt, user_prompt, line.update)
        with self._lock:
            self.counts.update({"requests": 1, "seconds": round(reply.elapsed), "prompt tokens": reply.prompt_tokens,
                                "completion tokens": reply.completion_tokens, "reasoning tokens": reply.reasoning_tokens})
        logger.info("[%s] %s ID=%s: reply in %.1fs, tokens: prompt %s, completion %s (reasoning %s)", self.name, step, doc.id,
                    reply.elapsed, reply.prompt_tokens, reply.completion_tokens, reply.reasoning_tokens)
        return strip_thinking(reply.content)

    def succeeded(self):
        with self._lock:
            self._failures.clear()

    def failed(self, exc: Exception):
        """Count a failure, and stop if there are too many in a row. Waits a little after a failed request."""
        kind, limit = "", 0
        if isinstance(exc, BadReply):
            kind, limit = "unusable replies", BAD_REPLY_LIMIT
        elif isinstance(exc, RuntimeError):  # one short outage makes the requests of all threads fail together
            kind, limit = "failed requests", FAILURE_LIMIT * self.parallel
        with self._lock:
            self.counts["errors"] += 1
            self._failures[kind] += 1
            count = self._failures[kind]
            # An endpoint that has worked before may only be restarting. With a broken database, replies cannot be saved
            fatal = isinstance(exc, sqlite3.Error) or (isinstance(exc, EndpointDown) and not self.counts["requests"])
            if (fatal or (kind and count >= limit)) and not self.stopped.is_set():
                logger.error("[%s] Stopping%s", self.name, "" if fatal else f" after {count} {kind} in a row")
                self.stopped.set()
        if kind == "failed requests":
            self.stopped.wait(RETRY_DELAY * -(-count // self.parallel))


# ---------------------------------------------------------------------------
# Progress display
# ---------------------------------------------------------------------------

class ProgressLine:
    """The live status of one thread."""

    def __init__(self, name: str):
        self.name, self.label, self.started, self.length, self.tail = name, "", 0.0, 0, ""

    def start(self, label: str):
        self.label, self.started, self.length, self.tail = label, time.monotonic(), 0, ""

    def update(self, length: int, tail: str):
        self.length, self.tail = length, tail

    def idle(self):
        self.label = ""

    def render(self, width: int) -> str:
        if not self.label:
            return f"[{self.name}] idle"[:width]
        seconds = int(time.monotonic() - self.started)
        state = f"{self.length} chars" if self.length else "reading & reasoning..."
        left = f"[{self.name}] {self.label} {seconds // 60:02d}:{seconds % 60:02d} {state} | "
        room = max(0, width - len(left))
        return (left + " ".join(self.tail.split())[-room:] if room else left)[:width]


class ProgressDisplay:
    """Keeps one line per thread at the bottom of a terminal, below the scrolling log. Does nothing without a terminal."""

    def __init__(self, lines: List[ProgressLine]):
        self.lines = lines
        self.size = shutil.get_terminal_size(fallback=(180, 24))
        self.enabled = sys.stdout.isatty() and self.size.lines > len(lines) + 2
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def __enter__(self):
        if self.enabled:
            self._write(f"\033[1;{self._bottom()}r\033[{self._bottom()};1H")
            self._thread.start()
        return self

    def __exit__(self, *_):
        if self.enabled:
            self._stop.set()
            self._thread.join(timeout=2)
            clear = "".join(f"\033[{self._bottom() + n};1H\033[2K" for n in range(1, len(self.lines) + 1))
            self._write(f"{clear}\033[1;{self.size.lines}r\033[{self._bottom()};1H\n")

    def _bottom(self) -> int:
        return self.size.lines - len(self.lines)

    def _loop(self):
        while not self._stop.wait(0.5):
            rows = "".join(f"\033[{self._bottom() + n};1H\033[2K{line.render(self.size.columns - 1)}" for n, line in enumerate(self.lines, 1))
            self._write(f"\033[?25l{rows}\033[{self._bottom()};1H\033[?25h")

    @staticmethod
    def _write(text: str):
        # Take the log handlers' own locks so that log lines and progress lines never mix
        handlers = [h for h in logger.handlers if not isinstance(h, logging.FileHandler)]
        for handler in handlers:
            handler.acquire()
        try:
            sys.stdout.write(text)
            sys.stdout.flush()
        finally:
            for handler in handlers:
                handler.release()


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

class Row(NamedTuple):
    """A selected document, without its text."""
    id: int
    title: str
    status: Optional[int]
    evaluated: bool
    version: Optional[str]
    merged_from: str = ""


class Document(NamedTuple):
    id: int
    title: str
    text: str
    evaluation: str


class Database:
    """The documents table and its drafts. Every operation uses its own connection, so threads can share this object."""

    def __init__(self, path: str, table: str = "", doc_column: str = "doc_text", read_only: bool = False, prefer: str = ""):
        if not os.path.exists(path):
            raise ValueError(f"Database not found: {path}")
        self.path, self.doc_column, self.read_only = path, doc_column, read_only
        self.tables = [name for name, in self.query("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        self.table = table or self._find_table(prefer)
        if self.table not in self.tables:
            raise ValueError(f"Table '{self.table}' not found in {path}")
        self.columns = self._columns(self.table)
        missing = {"id", doc_column, "evaluation", "count_hl", "count_ll", "score"} - set(self.columns)
        if missing:
            raise ValueError(f"Table '{self.table}' in {path} has no column: {', '.join(sorted(missing))}")

    def _find_table(self, prefer: str) -> str:
        tables = [name for name in self.tables if name not in OWN_TABLES]
        for name in (prefer, tables[0] if len(tables) == 1 else "", DEFAULT_TABLE):
            if name in tables:
                return name
        raise ValueError(f"Use --table to choose a table in {self.path}. It has: {', '.join(tables) or 'none'}")

    def _connect(self) -> sqlite3.Connection:
        if self.read_only:
            return sqlite3.connect(f"file:{quote(os.path.abspath(self.path))}?mode=ro", uri=True, timeout=30)
        return sqlite3.connect(self.path, timeout=30)

    def _attempt(self, work: Callable[[sqlite3.Connection], Any]) -> Any:
        """Do work with a new connection. Waits while another program, such as a database browser, has the database locked."""
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            conn = self._connect()
            try:
                return work(conn)
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc) or time.monotonic() > deadline:
                    raise
                logger.warning("%s is locked by another program, waiting", self.path)
                time.sleep(1)
            finally:
                conn.close()

    def query(self, sql: str, params=()) -> list:
        return self._attempt(lambda conn: conn.execute(sql, params).fetchall())

    def transaction(self, work: Callable[[sqlite3.Connection], Any]) -> Any:
        def in_transaction(conn):
            with conn:
                return work(conn)
        return self._attempt(in_transaction)

    def _save_report(self, report: Report, work: Callable[[sqlite3.Connection], Any]):
        try:
            self.transaction(work)
        except sqlite3.Error:
            logger.debug("This report could not be saved:\n%s", report.text)  # the log file keeps it
            raise

    def _columns(self, table: str) -> List[str]:
        return [row[1] for row in self.query(f"PRAGMA table_info({table})")]

    def optional(self, column: str) -> str:
        return column if column in self.columns else "NULL"

    def prepare(self, drafts: bool):
        """Add what older databases lack: status and rule version columns, and the drafts table."""
        def work(conn):
            conn.create_function("report_version", 1, lambda text: verify.report_version(text) or verify.DEFAULT_VERSION)
            if drafts and "doc_eval_draft" not in self.tables:
                conn.execute(f"""CREATE TABLE doc_eval_draft (doc_id INTEGER, draft_seq INTEGER, draft_status INTEGER DEFAULT 0,
                    evaluation TEXT DEFAULT NULL, rules_version TEXT DEFAULT NULL, count_hl INTEGER DEFAULT NULL,
                    count_ll INTEGER DEFAULT NULL, score REAL DEFAULT NULL, PRIMARY KEY (doc_id, draft_seq),
                    FOREIGN KEY (doc_id) REFERENCES {self.table}(id) ON DELETE RESTRICT)""")
                self.tables.append("doc_eval_draft")
            if "eval_status" not in self.columns:
                conn.execute(f"ALTER TABLE {self.table} ADD COLUMN eval_status INTEGER")
            if "merged_from" not in self.columns:
                conn.execute(f"ALTER TABLE {self.table} ADD COLUMN merged_from TEXT DEFAULT NULL")
            for table in [self.table] + [t for t in self.tables if t == "doc_eval_draft"]:
                if "rules_version" not in [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN rules_version TEXT DEFAULT NULL")
                conn.execute(f"UPDATE {table} SET rules_version = report_version(evaluation) WHERE rules_version IS NULL AND {HAS_EVALUATION}")
            # Rows finished by scripts that did not keep a status
            conn.execute(f"UPDATE {self.table} SET eval_status = {REVIEWED} WHERE eval_status IS NULL AND {HAS_EVALUATION}")
        self.transaction(work)
        self.columns = self._columns(self.table)

    def select(self, where: Optional[str], start_id: Optional[int]) -> List[Row]:
        """The documents that match the filters and have text, in id order."""
        conditions, params = [f"COALESCE({self.doc_column}, '') != ''"], []
        if where:
            conditions.append(f"({where})")
        if start_id is not None:
            conditions.append("id >= ?")
            params.append(start_id)
        rows = self.query(f"""SELECT id, {self.optional('doc_title')}, {self.optional('eval_status')}, {HAS_EVALUATION},
            {self.optional('rules_version')}, {self.optional('merged_from')}, substr(evaluation, 1, 1000) FROM {self.table} WHERE {' AND '.join(conditions)} ORDER BY id""", params)
        return [Row(id_, title or "", status, bool(evaluated),
                    (version or verify.report_version(head) or verify.DEFAULT_VERSION) if evaluated else None, merged_from or "")
                for id_, title, status, evaluated, version, merged_from, head in rows]

    def load(self, doc_id: int) -> Document:
        row = self.query(f"SELECT id, {self.optional('doc_title')}, {self.doc_column}, evaluation FROM {self.table} WHERE id = ?", (doc_id,))[0]
        return Document(row[0], row[1] or "", row[2], row[3] or "")

    def fingerprints(self) -> Dict[int, str]:
        """{id: 'file name#hash'} of each evaluation, to record what was merged. It changes when the evaluation changes."""
        name = os.path.basename(self.path).replace(";", "_")
        return {doc_id: f"{name}#{hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]}"
                for doc_id, text in self.query(f"SELECT id, evaluation FROM {self.table} WHERE {HAS_EVALUATION}")}

    def reset(self, ids: List[int], status: Optional[int] = None):
        """Clear the evaluations of these documents, with their drafts and extracted statements."""
        keys = [(doc_id,) for doc_id in ids]

        def work(conn):
            conn.executemany(f"""UPDATE {self.table} SET evaluation = NULL, rules_version = NULL, merged_from = NULL, count_hl = NULL, count_ll = NULL,
                score = NULL, eval_status = ? WHERE id = ?""", [(status, doc_id) for doc_id in ids])
            if "doc_eval_draft" in self.tables:
                conn.executemany("DELETE FROM doc_eval_draft WHERE doc_id = ?", keys)
            if self.table == DEFAULT_TABLE and "statement" in self.tables:
                if "statement_rule" in self.tables:
                    conn.executemany("DELETE FROM statement_rule WHERE statement_id IN (SELECT statement_id FROM statement WHERE doc_id = ?)", keys)
                conn.executemany("DELETE FROM statement WHERE doc_id = ?", keys)
        self.transaction(work)

    def claim(self, doc_id: int, old_status: Optional[int], new_status: int) -> bool:
        """Move a document to a new status, unless something else changed it since it was read."""
        return self.transaction(lambda conn: conn.execute(
            f"UPDATE {self.table} SET eval_status = ? WHERE id = ? AND eval_status IS ?", (new_status, doc_id, old_status)).rowcount == 1)

    def set_status(self, doc_id: int, status: int):
        self.transaction(lambda conn: conn.execute(f"UPDATE {self.table} SET eval_status = ? WHERE id = ?", (status, doc_id)))

    def save(self, doc_id: int, status: int, report: Report, merged_drafts: bool = False, **columns):
        """Save an evaluation with its status, and any other columns that change with it."""
        values = {"evaluation": report.text, "rules_version": report.version, "count_hl": report.hl, "count_ll": report.ll,
                  "score": report.score, "eval_status": status, **columns}

        def work(conn):
            conn.execute(f"UPDATE {self.table} SET {', '.join(f'{name} = ?' for name in values)} WHERE id = ?", (*values.values(), doc_id))
            if merged_drafts:
                conn.execute("UPDATE doc_eval_draft SET draft_status = ? WHERE doc_id = ?", (D_MERGED, doc_id))
        self._save_report(report, work)

    # Drafts

    def plan_drafts(self, ids: List[int], count: int):
        def work(conn):
            conn.executemany("INSERT OR IGNORE INTO doc_eval_draft (doc_id, draft_seq, draft_status) VALUES (?, ?, ?)",
                             [(doc_id, seq, D_PLANNED) for doc_id in ids for seq in range(count)])
            conn.executemany(f"UPDATE {self.table} SET eval_status = ? WHERE id = ?", [(DRAFTING, doc_id) for doc_id in ids])
        self.transaction(work)

    def draft_states(self, doc_id: int) -> Dict[int, tuple]:
        """{draft_seq: (status, version)} for one document."""
        return {seq: (status or D_PLANNED, version) for seq, status, version in
                self.query("SELECT draft_seq, draft_status, rules_version FROM doc_eval_draft WHERE doc_id = ?", (doc_id,))}

    def draft_text(self, doc_id: int, seq: int) -> str:
        return self.query("SELECT evaluation FROM doc_eval_draft WHERE doc_id = ? AND draft_seq = ?", (doc_id, seq))[0][0] or ""

    def set_draft(self, doc_id: int, seq: int, status: int, report: Optional[Report] = None):
        def work(conn):
            conn.execute("UPDATE doc_eval_draft SET draft_status = ? WHERE doc_id = ? AND draft_seq = ?", (status, doc_id, seq))
            if report:
                conn.execute("""UPDATE doc_eval_draft SET evaluation = ?, rules_version = ?, count_hl = ?, count_ll = ?, score = ?
                    WHERE doc_id = ? AND draft_seq = ?""", (report.text, report.version, report.hl, report.ll, report.score, doc_id, seq))
        if report:
            self._save_report(report, work)
        else:
            self.transaction(work)


# ---------------------------------------------------------------------------
# Planning: which documents, and which step each one starts from
# ---------------------------------------------------------------------------

NOT_REVIEWED = (EVALUATED, MERGED, DRAFTED, REVIEWING)  # with an evaluation that still waits for its review


class Job(NamedTuple):
    row: Row
    step: str  # evaluate, draft, merge or review


def same_rules(version_a: Optional[str], version_b: str) -> bool:
    return verify.major(version_a) == verify.major(version_b)


class Plan(NamedTuple):
    """What a run does, apart from the filters."""
    mode: str
    version: str
    reviews: int
    review_again: bool = False
    source_rows: Dict[int, Row] = {}
    fingerprints: Dict[int, str] = {}  # of the evaluations in the source database


def is_merged(row: Row, plan: Plan) -> bool:
    return plan.fingerprints.get(row.id) in row.merged_from.split(";")


def next_step(row: Row, plan: Plan) -> Optional[str]:
    """The step a document continues from, or None if this mode has nothing to do for it."""
    needs_evaluation = not row.evaluated or row.status in (PLANNED, EVALUATING)
    if plan.mode == "review":
        return "review" if row.evaluated and (row.status in NOT_REVIEWED or (plan.review_again and row.status != DRAFTING)) else None
    if plan.mode == "merge":
        if row.evaluated and is_merged(row, plan):
            return "review" if row.status in (MERGED, REVIEWING) else None
        if row.id in plan.source_rows and (not row.evaluated or row.status not in (EVALUATING, DRAFTING)):
            return "merge"
        return "review" if row.evaluated and row.status == MERGED else None
    if plan.mode == "draft":
        if row.evaluated and row.status in (DRAFTED, REVIEWING):
            return "review" if plan.reviews else None
        return "draft" if row.status == DRAFTING or needs_evaluation else None
    if row.evaluated and row.status in (EVALUATED, MERGED, REVIEWING):
        return "review"
    return "evaluate" if needs_evaluation else None


def plan_jobs(rows: List[Row], plan: Plan, failed_drafts: frozenset = frozenset()) -> List[Job]:
    """Choose the step each selected document starts from, and log which documents are left out and why."""
    jobs, refused, left_out, merged, reviewed = [], [], Counter(), 0, 0
    for row in rows:
        step = next_step(row, plan)
        if not step:
            left_out[row.status] += row.status in (EVALUATING, MERGE_PLANNED, MERGING, DRAFTING)
            merged += plan.mode == "merge" and is_merged(row, plan)
            reviewed += row.status == REVIEWED
        elif step == "merge" and not same_rules(plan.source_rows[row.id].version, plan.version):
            refused.append(f"{row.id} (source {plan.source_rows[row.id].version})")
        elif (step == "review" or (step == "merge" and row.evaluated)) and not same_rules(row.version, plan.version):
            refused.append(f"{row.id} ({row.version})")
        else:
            jobs.append(Job(row, step))
    if refused:
        logger.warning("Left out %d documents evaluated with another version of the rule table (SKILL.md has %s). "
                       "Use --reset to evaluate them again. IDs: %s", len(refused), plan.version, ", ".join(refused[:20]) + (" ..." if len(refused) > 20 else ""))
    for status, count in left_out.items():
        if count:
            logger.warning("Left out %d documents at status %d (%s). An earlier run did not finish them; continue with the options of that run", count, status, STATUS_NAMES[status])
    if merged:
        logger.info("%d documents already have this source evaluation merged in (see the merged_from column)", merged)
    if plan.mode == "review" and reviewed:
        logger.info("%d documents are already reviewed. Use --review-again to review them again", reviewed)
    # Documents that failed or were interrupted go last and in random order, so that ones that always fail cannot block the others
    unfinished = [job for job in jobs if job.row.status in (EVALUATING, MERGING, REVIEWING) or job.row.id in failed_drafts]
    random.shuffle(unfinished)
    last = {job.row.id for job in unfinished}
    return [job for job in jobs if job.row.id not in last] + unfinished


# ---------------------------------------------------------------------------
# Workflow
# ---------------------------------------------------------------------------

class Workflow:
    def __init__(self, db: Database, main: Endpoint, prompts: Prompts, drafts: Optional[List[Endpoint]] = None, source: Optional[Database] = None,
                 fingerprints: Optional[Dict[int, str]] = None, continue_hint: str = ""):
        self.db, self.main, self.prompts, self.drafts, self.source = db, main, prompts, drafts or [], source
        self.fingerprints, self.continue_hint = fingerprints or {}, continue_hint
        self.results: List[dict] = []
        self.lines: List[ProgressLine] = []
        self._threads: List[threading.Thread] = []
        self._interrupted = threading.Event()

    # Steps. Each returns a Report or raises.

    def evaluate(self, endpoint: Endpoint, line: ProgressLine, doc: Document) -> Report:
        reply = endpoint.ask(line, "evaluate", doc, self.prompts.evaluate, document_prompt("Evaluate", doc))
        return self._accept(endpoint, "evaluate", doc, split_reply(reply)[0], reply, repair_later=endpoint.reviews > 0)

    def merge(self, endpoint: Endpoint, line: ProgressLine, doc: Document, a: str, b: str) -> Report:
        prompt = document_prompt("Merge the two evaluation reports of", doc, block("Report A", a), block("Report B", b))
        old = self.stored_report(doc, b, allow_damage=True)

        def read(reply):
            text, notes = split_reply(reply)
            merged = self._accept(endpoint, "merge", doc, text, reply)
            if lost_statements(old, merged) and "STATEMENTS_REMOVED" not in changes_named(notes):
                raise UnusableReport(f"The merged report has fewer statements than report B, but no STATEMENTS_REMOVED: {old} became {merged}")
            return merged
        return self._ask_twice(endpoint, line, "merge", doc, self.prompts.merge, prompt, read)

    def review(self, endpoint: Endpoint, line: ProgressLine, doc: Document, text: str, save: Callable[[Report], None], issues: List[str]) -> Report:
        """Review a report until a pass changes no statements, saving each corrected version. issues are from before it was corrected."""
        report, notes = self.stored_report(doc, text, allow_damage=True), None
        report = report._replace(issues=list(dict.fromkeys(issues + report.issues)))
        for number in range(1, endpoint.reviews + 1):
            blocks = [block("Evaluation Report", report.text)]
            if report.issues:
                blocks.append(block("Verify Script Issues", "\n".join(f"- {issue}" for issue in report.issues)))
            if notes:
                blocks.append("The previous review pass made the changes below. Check that each was needed and was really made.\n"
                              + block("Previous Changes Summary", notes))
            blocks.append('Follow the "high-vs-low Evaluation Report Review Checklist".')
            updated, notes = self._review_pass(endpoint, line, doc, report, document_prompt("Review the evaluation report of", doc, *blocks), number)
            if updated:
                report = updated
                save(report)
            if not updated or not changes_named(notes):
                break
        return report

    def stored_report(self, doc: Document, text: str, where: str = "this database", allow_damage: bool = False) -> Report:
        try:
            report = read_report(text, doc.text, self.prompts.version)
        except BadReply as exc:
            raise ValueError(f"The evaluation in {where} cannot be used and has to be made again. {exc}") from exc
        if report.damage and not allow_damage:
            raise ValueError(f"The evaluation in {where} is damaged and has to be reviewed first. {report.damage}")
        return report

    @staticmethod
    def _ask_twice(endpoint: Endpoint, line: ProgressLine, step: str, doc: Document, system_prompt: str, prompt: str, read: Callable[[str], Any]) -> Any:
        """Ask, and return what read() makes of the reply. If the reply cannot be used, ask once more and say why."""
        try:
            return read(endpoint.ask(line, step, doc, system_prompt, prompt))
        except UnusableReport as exc:
            logger.warning("[%s] %s ID=%s: asking again. %s", endpoint.name, step, doc.id, exc)
            prompt = f"{prompt}\nAn earlier reply could not be used. Write the complete reply. The problem was: {exc}\n"
        return read(endpoint.ask(line, step, doc, system_prompt, prompt))

    def _review_pass(self, endpoint: Endpoint, line: ProgressLine, doc: Document, report: Report, prompt: str, number: int) -> tuple:
        """Return (updated report or None, change notes)."""
        def read(reply):
            text, notes = split_reply(reply)
            if not text and not all(heading in reply for heading in verify.REQUIRED_HEADINGS):
                if "NO_CHANGES" not in reply or changes_named(reply):
                    raise UnusableReport(f"The review has neither an updated report nor NO_CHANGES: {' '.join(reply.split())[:150]!r}")
                if report.damage:
                    raise UnusableReport(f"The review changed nothing, but the report is damaged: {report.damage}")
                logger.info("[%s] review %d ID=%s: no changes", endpoint.name, number, doc.id)
                return None, notes
            updated = self._accept(endpoint, f"review {number}", doc, text, reply)
            if lost_statements(report, updated) and "STATEMENTS_REMOVED" not in changes_named(notes):
                raise UnusableReport(f"The updated report has fewer statements, but no STATEMENTS_REMOVED: {report} became {updated}")
            logger.info("[%s] review %d ID=%s changes:\n%s", endpoint.name, number, doc.id, notes.strip() or "(no summary)")
            return updated, notes.strip()
        return self._ask_twice(endpoint, line, f"review {number}", doc, self.prompts.review, prompt, read)

    def _accept(self, endpoint: Endpoint, step: str, doc: Document, text: str, reply: str, repair_later: bool = False) -> Report:
        """Read the report in a reply. A damaged one is accepted only where nothing better is replaced and a review follows."""
        if not text:
            raise UnusableReport(f"No report in the reply: {' '.join(reply.split())[:150]!r}")
        report = read_report(text, doc.text, self.prompts.version)
        if report.damage and not repair_later:
            raise UnusableReport(f"The report is damaged: {report.damage}")
        logger.info("[%s] %s ID=%s: %s, %d issues from verify-report%s", endpoint.name, step, doc.id, report, len(report.issues),
                    "".join(f"\n  - {issue}" for issue in report.issues))
        return report

    # Jobs. Each takes one document through its remaining steps.

    def evaluate_job(self, endpoint: Endpoint, line: ProgressLine, job: Job) -> Optional[Report]:
        row = job.row
        if job.step == "review":
            return self.review_job(endpoint, line, row.id, row.status)
        if not self.db.claim(row.id, row.status, EVALUATING):
            logger.warning("ID=%s was changed by another program, skipping", row.id)
            return None
        report = self.evaluate(endpoint, line, self.db.load(row.id))
        self.db.save(row.id, EVALUATED, report, merged_from=None)
        return self.review_job(endpoint, line, row.id, EVALUATED, report.issues) or report

    def review_job(self, endpoint: Endpoint, line: ProgressLine, doc_id: int, status: Optional[int], issues: Optional[List[str]] = None) -> Optional[Report]:
        if not endpoint.reviews:
            doc = self.db.load(doc_id)
            self.stored_report(doc, doc.evaluation)  # raises if a review is needed first
            self.db.set_status(doc_id, REVIEWED)
            return None
        if not self.db.claim(doc_id, status, REVIEWING):
            logger.warning("ID=%s was changed by another program, skipping", doc_id)
            return None
        doc = self.db.load(doc_id)
        report = self.review(endpoint, line, doc, doc.evaluation, lambda r: self.db.save(doc_id, REVIEWING, r), issues or [])
        self.db.save(doc_id, REVIEWED, report)
        return report

    def merge_job(self, endpoint: Endpoint, line: ProgressLine, job: Job) -> Optional[Report]:
        row = job.row
        if job.step == "review":
            return self.review_job(endpoint, line, row.id, row.status)
        if not self.db.claim(row.id, row.status, MERGING):
            logger.warning("ID=%s was changed by another program, skipping", row.id)
            return None
        doc, source_text = self.db.load(row.id), self.source.load(row.id).evaluation
        if doc.evaluation:
            report = self.merge(endpoint, line, doc, a=source_text, b=doc.evaluation)
        else:
            logger.info("ID=%s has no evaluation, copying it from the source database", row.id)
            report = self.stored_report(doc, source_text, self.source.path, allow_damage=endpoint.reviews > 0)
        merged_from = ";".join(filter(None, [row.merged_from if doc.evaluation else "", self.fingerprints[row.id]]))
        self.db.save(row.id, MERGED, report, merged_from=merged_from)
        return self.review_job(endpoint, line, row.id, MERGED, report.issues) or report

    def draft_job(self, endpoint: Endpoint, line: ProgressLine, seq: int, doc_id: int, status: int) -> Report:
        """Evaluate and review one draft. Drafts are saved only to doc_eval_draft."""
        doc = self.db.load(doc_id)
        if status in (D_EVALUATED, D_REVIEWING):
            report = self.stored_report(doc, self.db.draft_text(doc_id, seq), allow_damage=endpoint.reviews > 0)
        else:
            self.db.set_draft(doc_id, seq, D_EVALUATING)
            report = self.evaluate(endpoint, line, doc)
            self.db.set_draft(doc_id, seq, D_EVALUATED, report)
        if endpoint.reviews:
            self.db.set_draft(doc_id, seq, D_REVIEWING)
            report = self.review(endpoint, line, doc, report.text, lambda r: self.db.set_draft(doc_id, seq, D_REVIEWING, r), report.issues)
        self.db.set_draft(doc_id, seq, D_REVIEWED, report)
        return report

    def merge_drafts_job(self, endpoint: Endpoint, line: ProgressLine, job: Job) -> Optional[Report]:
        """Merge the finished drafts of one document, then review the result. The first draft has priority."""
        doc_id = job.row.id
        if job.step == "review":
            return self.review_job(endpoint, line, doc_id, job.row.status)
        doc = self.db.load(doc_id)
        texts = [self.db.draft_text(doc_id, seq) for seq in range(len(self.drafts))]
        for seq in range(len(texts)):
            self.db.set_draft(doc_id, seq, D_MERGING)
        report = self.stored_report(doc, texts[0])
        for text in texts[1:]:
            report = self.merge(endpoint, line, doc, a=text, b=report.text)
        self.db.save(doc_id, DRAFTED, report, merged_drafts=True, merged_from=None)
        return self.review_job(endpoint, line, doc_id, DRAFTED, report.issues) if endpoint.reviews else report

    # Threads

    def _start(self, endpoint: Endpoint, next_item: Callable[[], Any], work: Callable, describe: Callable[[Any], Row], prefix: str = ""):
        """Start the endpoint's threads. Each takes items until next_item returns None or the endpoint gives up."""
        def loop(line: ProgressLine):
            while not self._interrupted.is_set():
                item = next_item()
                if item is None:
                    break
                row, report, error = describe(item), None, ""
                if endpoint.stopped.is_set():
                    break
                logger.info("[%s] ID=%s: %s", line.name, row.id, row.title[:60] or "N/A")
                try:
                    report = work(endpoint, line, item)
                    endpoint.succeeded()
                except Exception as exc:  # one bad document must not end the thread
                    error = str(exc) or repr(exc)
                    logger.error("[%s] ID=%s failed: %s", line.name, row.id, error)
                    if not isinstance(exc, (RuntimeError, verify.ReportError)):
                        logger.debug("Details:", exc_info=True)
                    endpoint.failed(exc)
                self.results.append({"id": row.id, "title": row.title, "endpoint": endpoint.name, "report": report, "error": error})
                line.idle()

        for n in range(endpoint.parallel):
            line = ProgressLine(f"{prefix}{endpoint.name}" + (f"-{n + 1}" if endpoint.parallel > 1 else ""))
            self.lines.append(line)
            self._threads.append(threading.Thread(target=loop, args=(line,), daemon=True, name=line.name))

    def run(self, jobs: List[Job], mode: str):
        if mode == "draft":
            self._plan_draft_threads(jobs)
        else:
            if mode == "review":  # with --review-again: mark them as not reviewed, so that an interrupted run can continue
                again = [job.row.id for job in jobs if job.row.status not in NOT_REVIEWED]
                self.db.transaction(lambda conn: conn.executemany(
                    f"UPDATE {self.db.table} SET eval_status = {EVALUATED} WHERE id = ?", [(doc_id,) for doc_id in again]))
                jobs = [job._replace(row=job.row._replace(status=EVALUATED)) if job.row.id in set(again) else job for job in jobs]
            waiting = deque(jobs)
            work = self.merge_job if mode == "merge" else self.evaluate_job
            self._start(self.main, lambda: waiting.popleft() if waiting else None, work, lambda job: job.row)

        with ProgressDisplay(self.lines):
            for thread in self._threads:
                thread.start()
            try:
                for thread in self._threads:
                    thread.join()
            except KeyboardInterrupt:
                logger.info("Interrupted. %s", self.continue_hint)
                self._interrupted.set()

    def _plan_draft_threads(self, jobs: List[Job]):
        """One queue of drafts per draft endpoint. A document goes to the merge queue when its last draft is done."""
        ready: "queue.Queue[Optional[Job]]" = queue.Queue()
        drafting = [job for job in jobs if job.step == "draft"]
        self.db.plan_drafts([job.row.id for job in drafting], len(self.drafts))
        lock = threading.Lock()
        waiting: List[deque] = [deque() for _ in self.drafts]
        unfinished: Dict[int, int] = {}
        for job in jobs:
            if job.step == "review":
                ready.put(job)
                continue
            states = self.db.draft_states(job.row.id)
            for seq in range(len(self.drafts)):
                status, version = states[seq]
                merged_before = status == D_MERGED and job.row.status != DRAFTING
                if merged_before or not version or not same_rules(version, self.prompts.version):
                    status = D_PLANNED  # no usable draft: none yet, an old one, or one marked done without a report
                if status < D_REVIEWED:
                    waiting[seq].append((job, status))
                    unfinished[job.row.id] = unfinished.get(job.row.id, 0) + 1
            if job.row.id not in unfinished:
                ready.put(job)

        def draft_work(seq: int) -> Callable:
            def work(endpoint, line, item):
                job, status = item
                report = self.draft_job(endpoint, line, seq, job.row.id, status)
                with lock:
                    unfinished[job.row.id] -= 1
                    if not unfinished[job.row.id]:
                        ready.put(job)
                return report
            return work

        for items in waiting:  # drafts that failed or were interrupted go last, as in plan_jobs
            ordered = sorted(items, key=lambda item: item[1] in (D_EVALUATING, D_REVIEWING))
            items.clear()
            items.extend(ordered)

        for seq, endpoint in enumerate(self.drafts):
            def next_draft(items=waiting[seq]):
                with lock:
                    return items.popleft() if items else None
            self._start(endpoint, next_draft, draft_work(seq), lambda item: item[0].row)
        draft_threads = list(self._threads)

        def close_queue():
            for thread in draft_threads:
                thread.join()
            for _ in range(self.main.parallel):
                ready.put(None)
        self._start(self.main, ready.get, self.merge_drafts_job, lambda job: job.row, prefix="merge " if self.main.name != "merge" else "")
        self._threads.append(threading.Thread(target=close_queue, daemon=True, name="drafts-done"))

    def summary(self) -> int:
        """Log what was done. Returns the number of failures, counting an interruption as one."""
        logger.info("=" * 80)
        for result in sorted(self.results, key=lambda r: r["id"]):
            logger.info("ID=%-6s %-45.45s [%s] %s", result["id"], result["title"] or "N/A", result["endpoint"],
                        f"FAILED: {result['error'][:200]}" if result["error"] else result["report"] or "done")
        for endpoint in dict.fromkeys([*self.drafts, self.main]):
            logger.info("[%s] %s", endpoint.name, ", ".join(f"{name}: {count}" for name, count in endpoint.counts.items()) or "not used")
        log_status_counts(self.db)
        failures = sum(bool(result["error"]) for result in self.results)
        logger.info("Finished with %d failures. %s", failures, self.continue_hint if failures else "")
        return failures + self._interrupted.is_set()


def log_status_counts(db: Database):
    def names(counts, labels):
        return ", ".join(f"{labels[status] if status is not None and 0 <= status < len(labels) else status or 'no status'}: {count}" for status, count in counts)
    logger.info("Documents by status: %s", names(db.query(f"SELECT {db.optional('eval_status')}, COUNT(*) FROM {db.table} GROUP BY 1 ORDER BY 1"), STATUS_NAMES))
    if "doc_eval_draft" in db.tables:
        logger.info("Drafts by status: %s", names(db.query("SELECT draft_status, COUNT(*) FROM doc_eval_draft GROUP BY 1 ORDER BY 1"), DRAFT_STATUS_NAMES))


# ---------------------------------------------------------------------------
# Command line and configuration
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("db_path", nargs="?", help="SQLite database or .yml config file")
    parser.add_argument("--endpoint", default=os.environ.get("OPENAI_ENDPOINT", DEFAULT_ENDPOINT), help="endpoint URL, or just a host for port 1234")
    parser.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", ""), help="API key (default: $OPENAI_API_KEY)")
    parser.add_argument("--model", default="", help="model name")
    parser.add_argument("--name", default="main", help="name of this endpoint in the log")
    parser.add_argument("--parallel", type=int, default=1, help="threads for the main endpoint (default: 1)")
    parser.add_argument("--reviews", type=int, default=3, help="most review passes per document (default: 3; 0 = no review)")
    parser.add_argument("--detailed", action=argparse.BooleanOptionalAction, default=False, help="write detailed reports")
    parser.add_argument("--where", help="SQL condition to select documents, without WHERE")
    parser.add_argument("--start-id", type=int, help="skip documents with a lower id")
    parser.add_argument("--limit", type=int, help="process at most N of the selected documents that have work to do")
    parser.add_argument("--table", default="", help="table name (default: the only table, or 'documents')")
    parser.add_argument("--document-column", default="doc_text", help="column with the document text (default: doc_text)")
    parser.add_argument("--skip-evaluation", action=argparse.BooleanOptionalAction, default=False, help="only review existing evaluations")
    parser.add_argument("--review-again", action=argparse.BooleanOptionalAction, default=False, help="with --skip-evaluation: also review evaluations that are already reviewed; leave it out to continue such a run")
    parser.add_argument("--skip-review", action=argparse.BooleanOptionalAction, default=False, help="same as --reviews 0")
    parser.add_argument("--merge-from", metavar="DB", help="merge evaluations from another database; back up the target first")
    parser.add_argument("--reset", action=argparse.BooleanOptionalAction, default=False, help="first clear the evaluations, drafts and statements of the selected documents; leave it out to continue such a run")
    parser.add_argument("--reset-only", action=argparse.BooleanOptionalAction, default=False, help="reset the selected documents and exit")
    parser.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=False, help="list the selected documents and their next step, and change nothing")
    parser.add_argument("--stub", action=argparse.BooleanOptionalAction, default=False, help="use fixed answers instead of a model, for testing")
    parser.set_defaults(drafts=[], request_options={})
    return parser


def load_config(path: str, parser: argparse.ArgumentParser) -> dict:
    """Read a YAML config as parser defaults, so that any command line option overrides it."""
    if yaml is None:
        parser.error("PyYAML is needed for config files: pip install pyyaml")
    with open(path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}
    known = set(vars(parser.parse_args([])))
    defaults = {}
    for key, value in config.items():
        name = "db_path" if key == "db" else key.replace("-", "_")
        if name not in known:
            parser.error(f"unknown setting in {path}: {key}")
        if value not in (None, ""):
            defaults[name] = value
    if defaults.pop("skip_review", False):
        defaults["reviews"] = 0  # as a default, so that --reviews on the command line wins
    return defaults


def draft_settings(config: dict, parser: argparse.ArgumentParser) -> dict:
    """Check the settings of one draft endpoint. Empty values mean the default."""
    settings = {key.replace("_", "-"): value for key, value in config.items() if value not in (None, "")}
    unknown = set(settings) - DRAFT_SETTINGS
    if unknown:
        parser.error(f"unknown setting in drafts: {', '.join(sorted(unknown))}")
    return settings


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = build_parser()
    if argv and argv[0].endswith((".yml", ".yaml")):
        parser.set_defaults(**load_config(argv[0], parser))
        argv = argv[1:]
    args = parser.parse_args(argv)
    if not args.db_path:
        parser.error("a database path or a config file with 'db' is required")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be 1 or more")
    if args.skip_review:
        args.reviews = 0
    args.drafts = [draft_settings(draft, parser) for draft in args.drafts]
    args.mode = "merge" if args.merge_from else "review" if args.skip_evaluation else "draft" if args.drafts else "evaluate"
    if args.review_again and args.mode != "review":
        parser.error("--review-again needs --skip-evaluation")
    if args.mode == "review" and not args.reviews and not args.reset_only:
        parser.error("evaluation and review are both skipped, so there is nothing to do")
    return args


def endpoint_url(endpoint: str) -> str:
    """Accept a full URL or just a host name or address."""
    return endpoint if "://" in endpoint else f"http://{endpoint}:1234/v1"


def build_endpoint(config: dict, stub: bool, default_name: str, default_reviews: int) -> Endpoint:
    reviews = 0 if config.get("skip-review") else config.get("reviews", default_reviews)
    client = StubClient() if stub else OpenAIClient(endpoint_url(config.get("endpoint") or DEFAULT_ENDPOINT),
        config.get("api-key") or os.environ.get("OPENAI_API_KEY", ""), config.get("model") or "", config.get("request-options"))
    name = config.get("name") or default_name
    logger.info("Endpoint '%s': %s, model %s, %d threads, %d reviews", name, "stub" if stub else client.url,
                config.get("model") or "(chosen by the endpoint)", config.get("parallel") or 1, reviews)
    return Endpoint(name, client, config.get("parallel") or 1, reviews)


def setup_logging(db_path: str, to_file: bool):
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    handlers = [(logging.StreamHandler(sys.stdout), logging.INFO)]
    if to_file:
        name = f"{os.path.splitext(db_path)[0]}.eval.{datetime.now():%Y-%m-%d-%H-%M}.log"
        handlers.append((logging.FileHandler(name, encoding="utf-8"), logging.DEBUG))
    for handler, level in handlers:
        handler.setLevel(level)
        handler.setFormatter(formatter)
        logger.addHandler(handler)


def run(args: argparse.Namespace) -> int:
    """Do what the options ask. Returns the exit code."""
    prompts = Prompts(args.detailed)
    db = Database(args.db_path, args.table, args.document_column, read_only=args.dry_run)
    logger.info("%s, table %s, mode: %s, rule table %s%s", args.db_path, db.table, args.mode, prompts.version, " (dry run)" if args.dry_run else "")

    source, source_rows, fingerprints = None, {}, {}
    if args.mode == "merge":
        source = Database(args.merge_from, "", args.document_column, read_only=True, prefer=db.table)
        source_rows, fingerprints = {row.id: row for row in source.select(None, None) if row.evaluated}, source.fingerprints()
        logger.info("Merging from %s, which has %d evaluations", args.merge_from, len(source_rows))

    if not args.dry_run:
        db.prepare(drafts=args.mode == "draft")

    rows = db.select(args.where, args.start_id)
    leave_out = " but with --no-review-again" if args.review_again else ""
    if args.reset or args.reset_only:
        rows = rows[:args.limit] if args.limit else rows
        logger.info("%s the evaluations of %d documents", "Would reset" if args.dry_run else "Resetting", len(rows))
        if not args.dry_run:
            db.reset([row.id for row in rows], None if args.reset_only else PLANNED)
        if args.reset_only:
            return 0
        leave_out = " but with --no-reset, because --reset would clear the finished work"
        if not args.dry_run and not {row.id for row in rows} <= {row.id for row in db.select(args.where, args.start_id)}:
            leave_out += """, and with --where "eval_status IN (0, 1, 2, 6, 8)", because the old condition no longer matches"""
        rows = [row._replace(status=PLANNED, evaluated=False, version=None, merged_from="") for row in rows]

    failed_drafts = frozenset()
    if args.mode == "draft" and "doc_eval_draft" in db.tables:
        failed_drafts = frozenset(doc_id for doc_id, in db.query(
            f"SELECT DISTINCT doc_id FROM doc_eval_draft WHERE draft_status IN ({D_EVALUATING}, {D_REVIEWING})"))
    jobs = plan_jobs(rows, Plan(args.mode, prompts.version, args.reviews, args.review_again, source_rows, fingerprints), failed_drafts)
    if args.limit:
        jobs = jobs[:args.limit]
    logger.info("Selected %d documents, %d with work to do: %s", len(rows), len(jobs),
                ", ".join(f"{step} {count}" for step, count in Counter(job.step for job in jobs).items()) or "none")
    if args.dry_run:
        for job in jobs:
            logger.info("  %-8s ID=%s: %s", job.step, job.row.id, job.row.title[:80] or "N/A")
        return 0
    if not jobs:
        log_status_counts(db)
        return 0

    main_config = {key.replace("_", "-"): getattr(args, key) for key in ("endpoint", "api_key", "model", "name", "parallel", "reviews", "request_options")}
    main = build_endpoint(main_config, args.stub, "main", 3)
    drafts = [build_endpoint(config, args.stub, f"draft-{n}", 1) for n, config in enumerate(args.drafts, 1)] if args.mode == "draft" else []
    hint = f"Run again with the same options to continue{',' if leave_out else ''}{leave_out}."
    workflow = Workflow(db, main, prompts, drafts, source, fingerprints, hint)
    workflow.run(jobs, args.mode)
    return 1 if workflow.summary() else 0


def main():
    args = parse_args(sys.argv[1:])
    if not os.path.exists(args.db_path):
        sys.exit(f"Database not found: {args.db_path}")
    setup_logging(args.db_path, to_file=not args.dry_run)
    try:
        sys.exit(run(args))
    except (OSError, ValueError, sqlite3.Error) as exc:
        logger.error("%s", exc)
        sys.exit(2)


if __name__ == "__main__":
    main()
