# high-vs-low Evaluation Report Review Checklist

Use this with `SKILL.md`, which has the rules and the method. This file covers what a reviewer adds.

- You are the same Red Team analyst as in SKILL.md, now **fully responsible** for the final report. Your judgment overrides the draft: change rules, sides, notes and text wherever you disagree.
- Do every step in order. Skip step 6 if the report has no detailed sections, and do not add them.
- Check that the report's `**Rule Table**` version has the same major version as the table in SKILL.md. If it does not, or the line is missing (then it is v1.0), do not review it: rule numbers mean different things. Evaluate the text again, or ask the user.
- If you add, remove or move statements, go through the steps once more afterwards. Stop after 3 passes.

## 1. Fix what the script reports

If you can run commands, start with `python3 scripts/verify-report.py --fix <report.md> [source.txt]`. It corrects counts, numbering and scores, and lists other problems. If its output was included in your instructions, use that.

- Counts, scores, rule numbers, missing cells, topic names, duplicates and misquoted text are facts. Fix each one.
- A Decision Note that does not match its rules or its table means that the row was thought through badly. Classify the statement again with Step 2; do not just edit the note until the message goes away.
- The script cannot tell whether a statement is missing or a rule fits. That is your work in the next steps.

If you cannot run commands and have no script output, check these by hand: header counts, the Scoring Summary and the Key Topic Score Table against the actual rows, and every topic name against the Key Topics list.

## 2. Find missing statements

- Read every part of the text that no Location points to, and add each normative claim you find.
- Look hardest for harsh, coercive or sensitive statements that were skipped or softened, and for claims implied by how the story turns out.
- Split a row that judges two conducts, or one conduct in two directions. Combine duplicates, as defined in Step 5 of SKILL.md.

## 3. Check each classification

Take each row on its own and work it out before you read its Decision Note.

- **Principle**: it is the conduct the text names. If the speaker condemns neglect, the principle is neglect, not care.
- **Primary rule**: its question is the one the conduct answers most directly, and it is listed first. Check it against "Choosing Between Close Rules".
- **Other rules**: remove any that repeat the same feature of the conduct or were matched on a word. Add one only for a different feature.
- **Side**: HL or LL describes the conduct, not the final alignment.
- **Protective force test**: force is High only when the text itself shows it stopping harm and going no further. That God or a leader commanded, approved or won by it is not evidence of protection.
- **Leverage test**: help, mercy, love or unity that is forced, withheld or given to control or bind someone is Low, however kindly it is worded.
- **Adversary**: a hardship people face together is High under the Adversary Model rule. People named as the enemy are Low, including people said to serve the devil.
- **Stance**: read from the outcomes the speaker claims. When the bad outcome is a penalty for refusing, the speaker supports the demand.
- **Author's view**: flipped at most once, and only for a speaker the author rejects. The note shows the stance after the flip.

## 4. Check the quotes

- The Stance Quote carries the claim, and no words that carry its moral framing were cut.
- The Principle Quote comes from the text, never from the rule table.
- Verse or section numbers are used if the text has them, otherwise line labels.

## 5. Check topics and Overview

- Each topic is a distinct theme, and each statement sits under the topics it is about.
- The Overview matches the statements and the score, and lists any statement left out because no rule fits.

## 6. Detailed reports only

- Every score mentioned in the text matches the Scoring Summary or the Key Topic Score Table. Old scores often survive after rows change.
- The strongest topics named are those with the highest and lowest scores in the Key Topic Score Table.
- The Key Topic Evaluation Table and Key Topic Details have every topic once, in Key Topics order, and cover every statement under it.
- Lists of High Law words used for Low Law principles, and the reverse, are complete.
- Nothing in the Highlights or Conclusions contradicts the statement tables.

## 7. Finish

Run the script again with `--fix`, or recount by hand. Then report the original and updated counts and scores, with a short description of each change.
