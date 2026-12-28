#!/usr/bin/env python3
"""
Test how a model applies the Distinction Rule Table to the statements in rule-statements.jsonl.

Run a model and score it against the expected answers:
    python3 tests/run-rule-test.py --endpoint http://127.0.0.1:1234/v1 --model NAME --out results-NAME.json

Compare two saved results (how consistently two models, or two runs, cite the same rules):
    python3 tests/run-rule-test.py --compare results-A.json results-B.json

The rule text comes from SKILL.md, so the same command tests any later wording change.
Standard library only.
"""
import argparse
import http.client
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from itertools import combinations

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_PATH = os.path.join(os.path.dirname(TESTS_DIR), "SKILL.md")
STATEMENTS_PATH = os.path.join(TESTS_DIR, "rule-statements.jsonl")

INSTRUCTIONS = """

# Task

Apply Step 2 above, exactly as written, to each statement the user sends. Treat each as a complete statement by the Author of a text, with no other context, unless it names another speaker.

Reply with only a JSON array, one object per statement:
[{"id": "X01", "rules": ["19-LL", "29-LL"], "alignment": "LL"}]
- rules: the rules that apply with the side of the conduct, primary rule first
- alignment: the final alignment after the map, HL or LL
"""


def load_statements():
    with open(STATEMENTS_PATH, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def build_system_prompt():
    with open(SKILL_PATH, "r", encoding="utf-8") as f:
        skill = f.read()
    start, end = skill.find("# Distinction Rules"), skill.find("## Step 3")
    if start == -1 or end == -1:
        sys.exit("Could not find the rule and Step 2 sections in SKILL.md")
    return skill[start:end] + INSTRUCTIONS


def ask(args, system_prompt, statements):
    payload = {"model": args.model, "stream": False, "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n".join(f'{s["id"]} {s["text"]}' for s in statements)}]}
    headers = {"Content-Type": "application/json"}
    if args.api_key:
        headers["Authorization"] = f"Bearer {args.api_key}"
    request = urllib.request.Request(args.endpoint.rstrip("/") + "/chat/completions",
                                     data=json.dumps(payload).encode("utf-8"), headers=headers)
    with urllib.request.urlopen(request, timeout=args.timeout) as response:
        content = json.load(response)["choices"][0]["message"]["content"] or ""
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)
    start, end = content.find("["), content.rfind("]")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON array in the reply: {content[:200]!r}")
    return json.loads(content[start:end + 1])


def rule_numbers(rating):
    """Rule numbers in the order cited; the first is the primary rule."""
    numbers = []
    for rule in rating.get("rules") or []:
        match = re.fullmatch(r"\s*(\d+)\s*-\s*(HL|LL)\s*", str(rule))
        if match and int(match.group(1)) not in numbers:
            numbers.append(int(match.group(1)))
    return numbers


def score(ratings, statements):
    """Print how one set of ratings compares with the expected answers. Returns True if nothing was missed."""
    wrong, missed, absent, cited = [], [], [], 0
    for s in statements:
        rating = ratings.get(s["id"])
        if rating is None:
            absent.append(s["id"])
            continue
        numbers = rule_numbers(rating)
        cited += len(numbers)
        if rating.get("alignment") != s["alignment"]:
            wrong.append(f'{s["id"]}: expected {s["alignment"]}, got {rating.get("alignment")} {rating.get("rules")} | {s["text"]}')
        if s["primary"] and (not numbers or numbers[0] not in s["primary"]):
            missed.append(f'{s["id"]}: expected {s["primary"]}, got {rating.get("rules")} | {s["text"]}')
    answered = len(statements) - len(absent)
    print(f"Answered {answered}/{len(statements)}, {cited / max(answered, 1):.1f} rules per statement")
    for title, items in (("Not answered", absent), ("Unexpected High/Low call", wrong), ("Unexpected primary rule", missed)):
        print(f"{title}: {len(items)}")
        for item in items:
            print(f"  {item}")
    return not (absent or wrong or missed)


def compare(a, b):
    """Print how far two sets of ratings agree with each other."""
    ids = [i for i in a if i in b]
    if not ids:
        sys.exit("The two results have no statements in common")
    align = primary = overlap = 0
    pairs, differences = Counter(), []
    for i in ids:
        x, y = rule_numbers(a[i]), rule_numbers(b[i])
        same_align = a[i].get("alignment") == b[i].get("alignment")
        same_primary = x[:1] == y[:1]
        align += same_align
        primary += same_primary
        overlap += len(set(x) & set(y)) / max(len(set(x) | set(y)), 1)
        for numbers in (x, y):
            pairs.update(combinations(sorted(numbers), 2))
        if not (same_align and same_primary):
            differences.append(f'{i}: {a[i].get("alignment")} {a[i].get("rules")} / {b[i].get("alignment")} {b[i].get("rules")}')
    print(f"Compared {len(ids)} statements")
    print(f"Same High/Low call: {align / len(ids):.0%}")
    print(f"Same primary rule: {primary / len(ids):.0%}")
    print(f"Overlap of all cited rules: {overlap / len(ids):.0%}")
    print("Rules most often cited together:", ", ".join(f"{p}+{q} ({n})" for (p, q), n in pairs.most_common(8)))
    for difference in differences:
        print(f"  {difference}")


def load_results(path):
    with open(path, "r", encoding="utf-8") as f:
        return {rating["id"]: rating for rating in json.load(f)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--endpoint", default=os.environ.get("OPENAI_ENDPOINT", "http://127.0.0.1:1234/v1"))
    parser.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", ""))
    parser.add_argument("--model", default="")
    parser.add_argument("--batch", type=int, default=20, help="statements per request (default: 20)")
    parser.add_argument("--timeout", type=int, default=1800, help="seconds to wait for each reply (default: 1800)")
    parser.add_argument("--out", help="save the ratings to this JSON file")
    parser.add_argument("--score", metavar="RESULTS", help="score a saved result instead of calling a model")
    parser.add_argument("--compare", nargs=2, metavar=("A", "B"), help="compare two saved results instead of calling a model")
    args = parser.parse_args()

    if args.compare:
        compare(load_results(args.compare[0]), load_results(args.compare[1]))
        return
    statements = load_statements()
    if args.score:
        sys.exit(0 if score(load_results(args.score), statements) else 1)

    system_prompt, ratings = build_system_prompt(), []
    for start in range(0, len(statements), args.batch):
        batch = statements[start:start + args.batch]
        print(f'{batch[0]["id"]} to {batch[-1]["id"]}...', file=sys.stderr)
        try:
            ratings.extend(r for r in ask(args, system_prompt, batch) if isinstance(r, dict) and "id" in r)
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError) as exc:
            print(f"  failed: {exc!r}", file=sys.stderr)
        if args.out:  # after every batch, so that a later problem loses nothing
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(ratings, f, indent=1)
    sys.exit(0 if score({r["id"]: r for r in ratings}, statements) else 1)


if __name__ == "__main__":
    main()
