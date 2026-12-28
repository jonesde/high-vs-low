#!/usr/bin/env python3
"""
Check a high-vs-low evaluation report, and optionally correct its counts and scores.

Usage: python3 scripts/verify-report.py [--fix] <report.md> [source.txt]

--fix       Recompute the table headers, row numbers, Scoring Summary and Key Topic Score Table from the
            statement rows and rewrite the report file. Refuses if a row or a required section is damaged.
source.txt  The evaluated text. When given, quotes and line locations are checked against it.

Rule numbers, rule sides and the form of Decision Notes are checked only when the report uses the same major
version of the rule table as SKILL.md. A report with no "**Rule Table**" line is treated as v1.0.
Of the DETAILED sections only the scores they mention are checked.

Exit code: 0 no issues, 1 issues found, 2 the report could not be read or fixed.
"""
import argparse
import os
import re
import sys
from bisect import bisect_right
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

SKILL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SKILL.md")

COLUMNS = ["#", "Location", "Rules", "Decision Notes", "Key Topics", "Speaker", "Stance Quote", "Principle Quote"]
LOCATION, RULES, NOTES, TOPICS, SPEAKER, STANCE, PRINCIPLE = range(1, 8)
HL_HEADING, LL_HEADING = "### High Law Aligned", "### Low Law Aligned"
SUMMARY_HEADING, SCORE_TABLE_HEADING = "## Scoring Summary", "## Key Topic Score Table"
REQUIRED_HEADINGS = ["## Overview", "## Key Topics", "## Statement Quotes", HL_HEADING, LL_HEADING,
                     SUMMARY_HEADING, SCORE_TABLE_HEADING]
ROOT_CATEGORIES = {"Authority and Power", "Justice and Punishment", "Mercy and Compassion", "Autonomy and Consent",
                   "Conflict and Resolution", "Community and Belonging", "Wealth and Resources",
                   "Knowledge and Technology", "Suffering and Harm", "Pride and Humility",
                   "Transformation and Growth", "Divine Relationship"}
MAX_TOPICS, MAX_QUOTE_WORDS = 14, 80
DEFAULT_VERSION = "v1.0"

VERSION_RE = re.compile(r"^\*\*Rule Table\*\*:\s*(v\d+(?:\.\d+)*)[ \t]*$", re.MULTILINE)
RULE_RE = re.compile(r"(\d+)-(HL|LL)")
LOCATION_RE = re.compile(r"(~?)L(\d+)(?:\s*[-\u2010-\u2015]\s*~?L?(\d+))?")
# Text that a model writes in place of rows it did not repeat, such as "(rows 9-14 unchanged)"
SHORTENED_RE = re.compile(r"\brows?\b.*\b(?:unchanged|omitted|same as|as before|as above|not shown)\b|"
                          r"\bstatements?\b.*\b(?:unchanged|same as|as before|as above)\b|"
                          r"\bremaining (?:rows|statements)\b|^\W*(?:\.\.\.|\u2026)", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"(?:|-+|[\u2010-\u2015]+|n/?a|none\b.*|no .*(?:statements?|rows?)\b.*)", re.IGNORECASE)
NOTE_RE = re.compile(r"(HL|LL)\s*\((\d+)\)\s*\+\s*(support|oppose)((?:\s*,\s*(?:test|tie|flipped|reported))*)\s*=\s*(HL|LL)\b")


class ReportError(Exception):
    """The report is too damaged to read or fix."""


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def load_rule_table(path=SKILL_PATH):
    """Return (version, {rule number: "Name: question"}) from SKILL.md, or (None, {}) if it is not available."""
    if not os.path.exists(path):
        return None, {}
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    version = re.search(r"^\*\*Rule Table Version\*\*:\s*(v\d+(?:\.\d+)*)", text, re.MULTILINE)
    table = text.split("## Distinction Rule Table", 1)[-1].split("\n## ", 1)[0]
    rules = {}
    for line in table.split("\n"):
        cells = split_row(line)
        if cells and len(cells) == 4 and cells[0].isdigit():
            rules[int(cells[0])] = cells[1]
    return (version.group(1) if version else None), rules


def major(version):
    return version.lstrip("v").split(".")[0] if version else None


def report_version(text):
    """The rule table version the report states, or None."""
    match = VERSION_RE.search(text)
    return match.group(1) if match else None


def stamp_version(text, version):
    """Put the rule table version under the title, replacing any version line the model wrote."""
    line = f"**Rule Table**: {version}"
    if VERSION_RE.search(text):
        return VERSION_RE.sub(line, text, count=1)
    title, _, rest = text.partition("\n")
    return f"{title}\n\n{line}\n\n{rest.lstrip()}"


def split_row(line):
    """Split a table row on unescaped pipes, keeping empty cells. None if the line is not a table row."""
    line = line.strip()
    cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)]
    if not line.startswith("|"):  # Markdown allows rows without outer pipes
        return cells if len(cells) > 3 else None
    return cells[1:-1] if cells[-1] == "" else cells[1:]


def _is_placeholder(cells):
    """True for a row without content, such as '| (none) | | | |' or '| ... | ... |'."""
    return all(PLACEHOLDER_RE.fullmatch(cell.strip("*_() .\u2026\"'\u201c\u201d")) for cell in cells[1:]) and (
        cells[0].isdigit() or bool(PLACEHOLDER_RE.fullmatch(cells[0].strip("*_() .\u2026"))))


def _section(lines, heading):
    """Return (heading index, end index) of a section, ending at the next heading or rule, or None."""
    for i, line in enumerate(lines):
        if re.fullmatch(re.escape(heading) + r"(?: \(.*\))?\s*", line):
            end = i + 1
            while end < len(lines) and not re.match(r"#{1,6} (?!\s*\|)|---\s*$", lines[end]):  # "# | Location" is a table header
                end += 1
            return i, end
    return None


def _data_rows(lines, span):
    """Return (line index, cells) for each table row that is not a header or separator."""
    rows, separated = [], False
    for i in range(span[0] + 1, span[1]):
        cells = split_row(lines[i])
        if cells is None:
            continue
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            if any(cells) and not separated:
                separated = True
                rows = [row for row in rows if row[0] != i - 1]  # the header, however it is written
        elif cells[0].strip("* ").lower() not in ("#", "no.", "key topic", "category"):
            rows.append((i, cells))
    return rows


def parse_report(text):
    """Read the parts of a report that can be checked. Raises ReportError if a statement table is missing."""
    lines = text.split("\n")
    spans = {h: _section(lines, h) for h in REQUIRED_HEADINGS}
    if not spans[HL_HEADING] or not spans[LL_HEADING]:
        raise ReportError("The report has no High Law Aligned or Low Law Aligned table")
    rows, placeholders = [], []
    for side, heading in (("HL", HL_HEADING), ("LL", LL_HEADING)):
        found = _data_rows(lines, spans[heading])
        if found and all(_is_placeholder(cells) for _, cells in found):
            placeholders.extend(i for i, _ in found)
            continue
        for n, (i, cells) in enumerate(found, 1):
            rows.append({"side": side, "line": i, "cells": cells, "label": f"{side} row {n}", "n": n})
    topics = []
    if spans["## Key Topics"]:
        for line in lines[slice(*spans["## Key Topics"])]:
            match = re.match(r"\s*\d+\.\s+\*\*(.+?)\*\*", line)
            if match:
                topics.append(match.group(1).strip().rstrip(":"))
    return {"lines": lines, "spans": spans, "rows": rows, "placeholders": placeholders, "topics": topics, "version": report_version(text)}


def _stated_count(report, heading):
    match = re.search(r"\((\d+) statements?\)", report["lines"][report["spans"][heading][0]])
    return int(match.group(1)) if match else None


def lost_rows(report):
    """Return a message if a statement table seems to have been shortened, or an empty string."""
    total = Counter(r["side"] for r in report["rows"])
    for side, heading in (("HL", HL_HEADING), ("LL", LL_HEADING)):
        for row in report["rows"]:
            if row["side"] == side and _is_placeholder(row["cells"]):
                return f"{row['label']} is a placeholder, so rows of '{heading}' seem to be left out"
        for line in report["lines"][slice(*report["spans"][heading])][1:]:
            if _stated_count(report, heading) != total[side] and split_row(line) is None and SHORTENED_RE.search(line):
                return f"'{heading}' seems to be shortened: {line.strip()[:80]}"
        stated = _stated_count(report, heading) or 0
        if stated - total[side] > 3 and total[side] * 2 < stated:
            return (f"'{heading}' says {stated} statements, but the table has {total[side]}, so rows seem to be missing. "
                    "If none are, correct the number in the heading")
    return ""


def missing_rows(report):
    """Return a message for each table with fewer rows than its heading states. fix() removes this sign of a lost statement."""
    total = Counter(r["side"] for r in report["rows"])
    stated = {heading: (_stated_count(report, heading) or 0, total[side]) for side, heading in (("HL", HL_HEADING), ("LL", LL_HEADING))}
    return [f"'{heading}' said {count} statements, but the table had {rows}. Check whether a statement was left out"
            for heading, (count, rows) in stated.items() if count > rows]


def _row_topics(row):
    return [t.strip() for t in row["cells"][TOPICS].split(";") if t.strip()]


def _tally(report):
    """Count HL and LL rows overall and for each topic."""
    good = [r for r in report["rows"] if len(r["cells"]) == len(COLUMNS)]
    total = Counter(r["side"] for r in report["rows"])
    by_topic = {t: Counter() for t in report["topics"]}
    for row in good:
        for topic in set(_row_topics(row)):
            if topic in by_topic:
                by_topic[topic][row["side"]] += 1
    return total, by_topic


def _round(value):
    return Decimal(value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def calc_score(hl, ll):
    """The -10 to +10 score, computed from the counts and rounded once."""
    return _round(Decimal(10 * (hl - ll)) / (hl + ll)) if hl + ll else Decimal("0.0")


def calc_percent(part, total):
    return _round(Decimal(100 * part) / total) if total else Decimal("0.0")


# ---------------------------------------------------------------------------
# Checking
# ---------------------------------------------------------------------------

def _check_rules(row, rules):
    """Check the Rules and Decision Notes cells of one row against the rule table."""
    issues, label = [], row["label"]
    entries = [e.strip() for e in row["cells"][RULES].split(",") if e.strip()]
    if not entries:
        return [f"{label}: no rules listed"]
    parsed = []
    for entry in entries:
        match = RULE_RE.fullmatch(entry)
        if not match:
            issues.append(f"{label}: rule '{entry}' is not in the form 19-LL")
        elif int(match.group(1)) not in rules:
            issues.append(f"{label}: rule {match.group(1)} does not exist")
        else:
            parsed.append((int(match.group(1)), match.group(2)))
    for number, count in Counter(n for n, _ in parsed).items():
        if count > 1:
            issues.append(f"{label}: rule {number} is listed {count} times")

    note = NOTE_RE.match(row["cells"][NOTES])
    if not note:
        if row["cells"][NOTES]:
            issues.append(f"{label}: Decision Notes do not start like 'LL (19) + oppose = HL; reason'")
        return issues
    side, primary, stance, tags, result = note.groups()
    tags = {t.strip() for t in tags.split(",") if t.strip()}
    expected = side if stance == "support" else {"HL": "LL", "LL": "HL"}[side]
    if result != expected:
        issues.append(f"{label}: {side} + {stance} gives {expected}, but the note says {result}")
    if result != row["side"]:
        issues.append(f"{label}: the note says {result}, but the row is in the {row['side']} table")
    if tags & {"flipped", "reported"} and row["cells"][SPEAKER] == "Author":
        issues.append(f"{label}: tagged {'/'.join(sorted(tags & {'flipped', 'reported'}))}, but the speaker is the Author")
    if issues or not parsed:
        return issues
    if int(primary) != parsed[0][0]:
        issues.append(f"{label}: the note names rule {primary} as primary, but {parsed[0][0]} is listed first")
    count = Counter(s for _, s in parsed)
    tied = count["HL"] == count["LL"]
    if "tie" in tags and not tied:
        issues.append(f"{label}: tagged tie, but the rules are {count['HL']} HL and {count['LL']} LL")
    if "test" not in tags:
        counted = parsed[0][1] if tied else count.most_common(1)[0][0]
        if side != counted:
            why = "the primary rule decides a tie" if tied else f"the rules are {count['HL']} HL and {count['LL']} LL"
            issues.append(f"{label}: the principle should be {counted} ({why}), but the note says {side}")
    return issues


def _words(text):
    """Reduce text to its words, so that punctuation, case and line breaks do not matter."""
    return " ".join(re.findall(r"\w+", text.lower()))


class SourceText:
    """The evaluated text, searchable by quote."""

    def __init__(self, text, keep_numbers=True):
        self.text, self.starts, self.lines = " ", [], []
        self.unnumbered = SourceText(text, keep_numbers=False) if keep_numbers else None
        for n, line in enumerate(text.split("\n"), 1):
            label = re.match(r"L(\d{3,}):?(?:\s|$)", line)
            if label:
                n, line = int(label.group(1)), line[label.end():]
            if not keep_numbers:  # so that a quote can run from one verse into the next
                line = re.sub(r"^\s*(?:\d+:)?\d+[.)]?\s+", "", line)
            words = _words(line)
            if words:
                self.starts.append(len(self.text))
                self.lines.append(n)
                self.text += words + " "

    def find(self, quote):
        """Return the numbers of the lines where the quote starts, or [] if it is not in the text."""
        pieces = [f" {_words(p)} " for p in quote.replace("\u2026", "...").split("...") if _words(p)]
        found, start = [], self.text.find(pieces[0]) if pieces else -1
        while start != -1:
            end = start + len(pieces[0]) - 1
            for piece in pieces[1:]:
                end = self.text.find(piece, end)
                if end == -1:
                    break
                end += len(piece) - 1
            if end != -1:
                found.append(self.lines[bisect_right(self.starts, start + 1) - 1])
            start = self.text.find(pieces[0], start + 1)
        return found or (self.unnumbered.find(quote) if self.unnumbered else [])


def _check_quotes(row, source):
    issues = []
    lines = []
    for column in (STANCE, PRINCIPLE):
        cell, name = row["cells"][column], COLUMNS[column]
        if cell.lstrip("\"'").startswith("[implied]"):
            summary = cell.lstrip("\"'")[len("[implied]"):]
            quotes = re.findall(r'"([^"]+)"', summary) or re.findall(r"(?<!\w)'(.+?)'(?!\w)", summary)
        else:
            quotes = [cell]
        for quote in quotes:
            where = source.find(quote)
            if not where:
                issues.append(f"{row['label']}: {name} is not in the source text: {quote[:80]}")
            elif column == STANCE:
                lines = lines or where
    location = LOCATION_RE.match(row["cells"][LOCATION])
    if location and lines:
        slack, first = 5 if location.group(1) else 1, int(location.group(2))
        last = int(location.group(3) or first)
        if not any(first - slack <= n <= last + slack for n in lines):
            issues.append(f"{row['label']}: location is {row['cells'][LOCATION]}, but the Stance Quote is at L{lines[0]:03d}")
    return issues


def _near(text, expected):
    """True if a number in the report is within rounding distance of the computed value."""
    try:
        return abs(Decimal(text.replace("+", "")) - expected) <= Decimal("0.1")
    except ArithmeticError:
        return False


def _check_numbers(report, total, by_topic):
    issues, lines, spans = [], report["lines"], report["spans"]
    hl, ll = total["HL"], total["LL"]
    for heading, count in ((HL_HEADING, hl), (LL_HEADING, ll)):
        stated = _stated_count(report, heading)
        if stated is None:
            issues.append(f"'{heading}' has no '(N statements)' count")
        elif stated != count:
            issues.append(f"'{heading}' says {stated}, but the table has {count} rows")

    score = calc_score(hl, ll)
    if spans[SUMMARY_HEADING]:
        body = "\n".join(lines[slice(*spans[SUMMARY_HEADING])]).replace("*", "")
        for name, count in (("High Law Aligned", hl), ("Low Law Aligned", ll)):
            found = re.search(name + r"\s*\|\s*(\d+)\s*\|\s*([\d.]+)", body)
            if not found:
                issues.append(f"Scoring Summary has no row for {name}")
            else:
                if int(found.group(1)) != count:
                    issues.append(f"Scoring Summary {name} count is {found.group(1)}, should be {count}")
                if not _near(found.group(2), calc_percent(count, hl + ll)):
                    issues.append(f"Scoring Summary {name} is {found.group(2)}%, should be {calc_percent(count, hl + ll)}%")
        found = re.search(r"Total\s*\|\s*(\d+)", body)
        if not found or int(found.group(1)) != hl + ll:
            issues.append(f"Scoring Summary total is {found.group(1) if found else 'missing'}, should be {hl + ll}")
        found = re.search(r"^Score:.*=\s*([+-]?\d+(?:\.\d+)?)\s*$", body, re.MULTILINE)
        if not found or not _near(found.group(1), score):
            issues.append(f"Score is {found.group(1) if found else 'missing'}, should be {score}")

    if spans[SCORE_TABLE_HEADING]:
        seen = []
        for _, cells in _data_rows(lines, spans[SCORE_TABLE_HEADING]):
            topic = cells[0].strip("* ")
            seen.append(topic)
            if topic not in by_topic:
                issues.append(f"Score Table topic is not in the Key Topics list: {topic}")
                continue
            t_hl, t_ll = by_topic[topic]["HL"], by_topic[topic]["LL"]
            if cells[1:3] != [str(t_hl), str(t_ll)]:
                issues.append(f"Score Table '{topic}' has {'/'.join(cells[1:3])}, should be {t_hl}/{t_ll}")
            elif len(cells) < 4 or not _near(cells[3], calc_score(t_hl, t_ll)):
                issues.append(f"Score Table '{topic}' score is {cells[3] if len(cells) > 3 else 'missing'}, should be {calc_score(t_hl, t_ll)}")
        for topic in report["topics"]:
            if topic not in seen:
                issues.append(f"Score Table has no row for: {topic}")

    # Scores repeated in prose go stale when statements change
    known = [score] + [calc_score(c["HL"], c["LL"]) for c in by_topic.values()]
    for heading in ("## Overview", "### Summary", "## Conclusions"):
        span = _section(lines, heading)
        for value in re.findall(r"\bscor(?:e|es|ed|ing)\b[^.|\n]{0,40}?([+-]?\d+\.\d)\b", "\n".join(lines[slice(*span)]) if span else "", re.IGNORECASE):
            if not any(_near(value, k) for k in known):
                issues.append(f"'{heading}' mentions a score of {value}, but the score is {score}")
    return issues


def verify(text, source=None, skill_path=SKILL_PATH):
    """Check a report. Returns {"issues", "notes", "hl", "ll", "score", "version"}. Raises ReportError."""
    report = parse_report(text)
    skill_version, rules = load_rule_table(skill_path)
    issues, notes = [], []
    for heading in REQUIRED_HEADINGS:
        if not report["spans"][heading]:
            issues.append(f"Missing section: {heading}")
        elif sum(line.rstrip() == heading for line in report["lines"]) > 1:
            issues.append(f"Repeated section: {heading}")

    version = report["version"] or DEFAULT_VERSION
    check_rules = bool(rules) and major(version) == major(skill_version)
    if not report["version"]:
        notes.append(f"No '**Rule Table**' line, so this is treated as a {DEFAULT_VERSION} report")
    if not check_rules:
        notes.append(f"Rules were not checked: the report uses {version} and SKILL.md has {skill_version or 'no rule table'}")

    if lost_rows(report):
        issues.append(lost_rows(report))
    seen, topic_use = {}, set()
    source_text = SourceText(source) if source else None
    for row in report["rows"]:
        cells, label = row["cells"], row["label"]
        if len(cells) != len(COLUMNS):
            issues.append(f"{label}: {len(cells)} columns, should be {len(COLUMNS)} (is there an unescaped | in a cell?)")
            continue
        if cells[0] != str(row["n"]):
            issues.append(f"{label}: numbered '{cells[0]}'")
        for column in range(1, len(COLUMNS)):
            if not cells[column].strip("\"' "):
                issues.append(f"{label}: empty {COLUMNS[column]}")
        for column in (STANCE, PRINCIPLE):
            words = len(cells[column].split())
            if words > MAX_QUOTE_WORDS:
                issues.append(f"{label}: {COLUMNS[column]} is {words} words, the limit is {MAX_QUOTE_WORDS}")
        key = (cells[LOCATION], _words(cells[STANCE]), _words(cells[PRINCIPLE]))
        if key in seen:
            issues.append(f"{label}: same Location, Stance Quote and Principle Quote as {seen[key]}")
        seen.setdefault(key, label)
        for topic in _row_topics(row):
            topic_use.add(topic)
            if topic not in report["topics"]:
                issues.append(f"{label}: topic is not in the Key Topics list: {topic}")
        if check_rules:
            issues.extend(_check_rules(row, rules))
            principle = _words(cells[PRINCIPLE])
            if any(_words(name.split(":", 1)[-1]) in principle for name in rules.values()):
                issues.append(f"{label}: Principle Quote is copied from the rule table, not from the text")
        if source_text and source_text.starts:
            issues.extend(_check_quotes(row, source_text))

    for topic, count in Counter(report["topics"]).items():
        if count > 1:
            issues.append(f"Key Topics lists this topic {count} times: {topic}")
        if topic not in topic_use:
            issues.append(f"Key Topic has no statements: {topic}")
        if topic.split(":")[0].strip() not in ROOT_CATEGORIES or ":" not in topic:
            issues.append(f"Key Topic does not start with a root category: {topic}")
    if len(report["topics"]) > MAX_TOPICS:
        issues.append(f"{len(report['topics'])} Key Topics, the limit is {MAX_TOPICS}")

    total, by_topic = _tally(report)
    issues.extend(_check_numbers(report, total, by_topic))
    return {"issues": issues, "notes": notes, "hl": total["HL"], "ll": total["LL"],
            "score": calc_score(total["HL"], total["LL"]), "version": version}


# ---------------------------------------------------------------------------
# Fixing
# ---------------------------------------------------------------------------

def fix(text):
    """Return the report with headers, row numbers and scores recomputed from its rows. Raises ReportError."""
    report = parse_report(text)
    lines, spans = report["lines"], report["spans"]
    missing = [h for h in REQUIRED_HEADINGS if not spans[h]]
    if missing:
        raise ReportError(f"Missing section: {', '.join(missing)}")
    if report["rows"] and not report["topics"]:
        raise ReportError("The Key Topics list is empty")
    if lost_rows(report):
        raise ReportError(lost_rows(report))
    for row in report["rows"]:
        if len(row["cells"]) != len(COLUMNS):
            raise ReportError(f"{row['label']} has {len(row['cells'])} columns, should be {len(COLUMNS)}")

    total, by_topic = _tally(report)
    hl, ll = total["HL"], total["LL"]
    for i in report["placeholders"]:
        lines[i] = None  # removed at the end, so that the other line numbers stay valid
    for row in report["rows"]:
        lines[row["line"]] = "| " + " | ".join([str(row["n"])] + row["cells"][1:]) + " |"
    lines[spans[HL_HEADING][0]] = f"{HL_HEADING} ({hl} statements)"
    lines[spans[LL_HEADING][0]] = f"{LL_HEADING} ({ll} statements)"

    hl_pct, ll_pct = calc_percent(hl, hl + ll), calc_percent(ll, hl + ll)
    summary = ["", "| Category | Count | Percentage |", "| -------- | ----- | ---------- |",
               f"| High Law Aligned | {hl} | {hl_pct}% |", f"| Low Law Aligned | {ll} | {ll_pct}% |",
               f"| **Total** | **{hl + ll}** | **100%** |", "",
               f"**Score**: ({hl_pct} - {ll_pct}) / 10 = **{calc_score(hl, ll)}**", ""]
    table = ["", "| Key Topic | High # | Low # | Score |", "| --------- | ------ | ----- | ----- |"]
    for topic in report["topics"]:
        t_hl, t_ll = by_topic[topic]["HL"], by_topic[topic]["LL"]
        table.append(f"| {topic} | {t_hl} | {t_ll} | {calc_score(t_hl, t_ll)} |")
    table.append("")
    # Replace the later section first so the earlier line numbers stay valid
    for start, end, body in sorted([(*spans[SUMMARY_HEADING], summary), (*spans[SCORE_TABLE_HEADING], table)], reverse=True):
        lines[start + 1:end] = body
    return "\n".join(line for line in lines if line is not None)


def main():
    parser = argparse.ArgumentParser(description="Check a high-vs-low evaluation report.")
    parser.add_argument("--fix", action="store_true", help="recompute counts, numbering and scores, and rewrite the report")
    parser.add_argument("report")
    parser.add_argument("source", nargs="?", help="the evaluated text, to check quotes and locations")
    args = parser.parse_args()

    try:
        with open(args.report, "r", encoding="utf-8") as f:
            text = f.read()
        source = None
        if args.source:
            with open(args.source, "r", encoding="utf-8") as f:
                source = f.read()
        if args.fix:
            fixed = fix(text)
            if fixed != text:
                with open(args.report, "w", encoding="utf-8") as f:
                    f.write(fixed)
                print("Fixed: counts, numbering and scores were recomputed from the rows")
            text = fixed
        result = verify(text, source)
    except (OSError, UnicodeDecodeError, ReportError) as exc:
        print(f"ERROR: {exc}")
        sys.exit(2)

    print(f"HL={result['hl']}, LL={result['ll']}, Total={result['hl'] + result['ll']}, Score={result['score']}, Rule Table={result['version']}")
    for note in result["notes"]:
        print(f"NOTE: {note}")
    if result["issues"]:
        print(f"\nISSUES FOUND ({len(result['issues'])}):")
        for issue in result["issues"]:
            print(f"  - {issue}")
        sys.exit(1)
    print("\nALL CHECKS PASSED!")


if __name__ == "__main__":
    main()
