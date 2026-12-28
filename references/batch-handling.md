# Batch & Scale Operations

How to evaluate more than one document. There are two ways:
- **Agents** (below): you delegate each document to a subagent.
- **The batch script** (at the end): a program sends each document to a model endpoint. Use it only when the user asks for it.

## Any set of documents

1. Keep a to-do list with one entry per document. A chapter, article or speech is one document.
2. Give each document to its own subagent, and tell it to load the high-vs-low skill. Never put two documents in one task.
3. If the subagent can reach the file, URL or database itself, have it read and write there directly. Do not paste the text into its instructions.
4. Check the first result before starting the rest. Then you may run several subagents at once, if each one writes only to its own document.
5. To give one score for a series, add up the High Law and Low Law counts of its documents and calculate the score from the totals. Do not average scores: a short document would count as much as a long one.
6. Never combine or compare rule numbers from different major versions of the rule table. Each report states its version; a report without a `**Rule Table**` line is v1.0. See `rule-crosswalk-v1-v2.md`.

## Database of documents (SQLite or similar)

`../scripts/batch/default-tables.sql` is the schema. A database made for this skill has these columns in `documents`:

| Columns | Purpose |
|---------|---------|
| `id`, `doc_text` | The document. Required |
| `evaluation`, `rules_version`, `count_hl`, `count_ll`, `score`, `eval_status` | The results |
| `doc_title`, `doc_num`, `volume`, `series`, `type`, `year`, `author_name`, `author_title`, `source_name`, `source_url` | Description, for filtering and analysis. Optional |

**Database Delegation Workflow**

1. **Schema**: check the table and column names. If result columns are missing, ask the user before adding them.
2. **Preview**: check the id range, text lengths, which rows have an evaluation, and their `rules_version`. Do not read the texts yourself.
3. **Evaluate**: one subagent per record, with the instructions below.
4. **Review**: one new subagent per record, unless the user wants no review.
5. **Check** each result: `evaluation`, `rules_version`, `count_hl`, `count_ll` and `score` are filled in and agree with each other.
6. **Report**: what was done, any problems and how they were handled, and the scores of each record before and after review.

**Instructions for an evaluation subagent** (fill in the parts in braces):

> 1. Read {skill folder}/SKILL.md.
> 2. Read `doc_text` of record {id} in table {documents} of {database}, and save it as {temp folder}/{id}-source.txt.
> 3. Evaluate the text yourself by following the skill, and write a {basic} report to {temp folder}/{id}-report.md.
> 4. Run `python3 {skill folder}/scripts/verify-report.py --fix {temp folder}/{id}-report.md {temp folder}/{id}-source.txt`. Fix what it lists and run it again until it finds nothing.
> 5. In one short transaction, update only record {id}: `evaluation` = the report, `rules_version` = its Rule Table version, `count_hl`, `count_ll` and `score` = the values the script printed, and `eval_status` = 2.
> 6. Reply with the id, both counts and the score.

**Instructions for a review subagent**:

> 1. Read {skill folder}/SKILL.md and {skill folder}/references/report-review.md.
> 2. Read `doc_text` and `evaluation` of record {id} in table {documents} of {database}, and save them as {temp folder}/{id}-source.txt and {temp folder}/{id}-report.md.
> 3. Review the report by following the Evaluation Report Review Checklist. Edit the file; do not write the whole report again.
> 4. Run `python3 {skill folder}/scripts/verify-report.py --fix {temp folder}/{id}-report.md {temp folder}/{id}-source.txt` until it finds nothing.
> 5. In one short transaction, update only record {id}: `evaluation`, `rules_version`, `count_hl`, `count_ll` and `score` as above, and `eval_status` = 9.
> 6. Reply with the id, the old and new counts and scores, and what you changed.

## The batch script

`scripts/batch/run-sqlite.py` runs the same evaluation and review over a SQLite database through any OpenAI-compatible endpoint, such as LM Studio or llama.cpp. If you are an agent, use it only when the user asks.

```
python3 scripts/batch/run-sqlite.py <db_path or config.yml> [options]
```

`--help` lists every option, and `run-example-config.yml` explains every setting. A config file is needed for draft endpoints and request options.

| Task | Options |
|------|---------|
| See what would be done, changing nothing | `--dry-run` |
| Do the next 10 documents | `--limit 10` |
| Do part of the database | `--where "year = 1975"` |
| Evaluate part of it again | `--reset --where "year = 1975"` |
| Only review evaluations that are not reviewed yet | `--skip-evaluation` |
| Review finished evaluations again | `--skip-evaluation --review-again` |
| Merge evaluations made by another model | `--merge-from other.db`, after making a backup copy |
| Try the workflow without a model | `--stub`, on a copy of the database |

- To continue after an interruption or a failure, run it again with the same options, but without `--reset` or `--review-again`, which would start over. If the config file turns one of them on, add `--no-reset` or `--no-review-again`. The last lines of the log say what to use. Documents that failed are tried again last.
- It saves only complete reports, after correcting their counts with `verify-report.py`. One exception: a new evaluation with a damaged table row is kept for its review to repair, so trust an evaluation only when its `eval_status` is 9 (or 7, for drafts without a final review).
- A review or merge that loses statements without saying so, as models do when they write "rows 2-14 unchanged", is asked for again and never replaces the saved evaluation.
- It stops at once if the endpoint cannot be reached or refuses the login, and after several failures in a row. It waits while another program has the database locked, for up to 10 minutes.
- `--reset` also clears the drafts and extracted statements of the selected documents. This cannot be undone.
- It does not review or merge reports made with another major version of the rule table. Evaluate those again with `--reset`.
- **Merging**: where both databases have an evaluation, the model merges them, and the target database has priority. Where only the other one has it, it is copied. The `merged_from` column records what was merged into each evaluation, so that running it again never merges the same evaluation twice.
- **Drafts**: with `drafts:` in the config, several models each evaluate every document, and the main endpoint merges the results and reviews them. The first draft in the list has priority, so list the best model first.
- The prompts include SKILL.md and report-review.md as they are, so edits to those files take effect on the next run. Lines are numbered in the prompt only, unless the text has its own verse or section numbers.

`scripts/db_stmt_extract.py <db_path>` then copies the statement rows into the `statement` and `statement_rule` tables, for analysis by rule, speaker or topic.
