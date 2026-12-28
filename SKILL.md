---
name: high-vs-low
description: "Evaluates and scores texts (articles, speeches, scripture, book chapters, policies, emails) for alignment with a High Law vs Low Law framework: extracts each normative statement, classifies it against a table of distinction rules, and writes a Markdown report with a score from -10 to +10. Use when the user asks for a high-vs-low or High Law / Low Law evaluation, wants to know whether a text persuades or coerces, respects or overrides autonomy, or treats justice and mercy as restorative or punitive, or wants an existing high-vs-low report reviewed. To diagnose how an institution, platform or legal mechanism works in practice, rather than score a text, use relational-analysis."
license: CC0-1.0
metadata:
  title: "High Law vs Low Law Alignment Evaluation and Scoring Agent Skill"
  version: "2.0"
  updated: "2026-12-28"
  hermes:
    tags: [law, framework, morality, values, ethics, religion, justice, mercy, judgment, community, progress, authority, democracy, good/evil]
---

# High Law vs Low Law Evaluation

Evaluate and score text for alignment with High Law or Low Law.

## Start Here

- If no text was given, ask what to evaluate. Offer: a general evaluation of a web page, article or speech; scoring a series of documents from files, URLs or a database; or a detailed evaluation of one document.
- Write the **basic** report unless the user asks for a detailed one.
- Evaluate one article, speech or chapter at a time. Do not run a whole book as one text.
- If you only have this file, it contains everything you need.
- If you have the whole skill folder:
  - for several documents, read `references/batch-handling.md` first
  - to review an existing report, read `references/report-review.md` first
  - check every finished report with `python3 scripts/verify-report.py --fix <report.md> [source.txt]`

# Distinction Rules - High Law vs Low Law

The distinction between High and Low Law can be broken down with two distinct sets of correlated but opposite principles. There is a single line separating the two and it is a simple, straight line, but it is not a single point. The principles and behaviors in the High Law set tend to lead to outcomes as well as other principles and behaviors within the High Law set, and not to those in the Low Law set (and vice-versa).

Use the *Distinction Rule Table* to decide whether the conduct or arrangement a statement judges is High Law or Low Law. Decide separately whether the text supports or opposes it. A text that describes a High Law principle and supports it is High Law aligned; a text that opposes that same principle is Low Law aligned.

## Distinction Rule Index

| Rules | Group | Asks |
| ----- | ----- | ---- |
| 1-5 | Foundation | Who counts, who stands over whom, who is the enemy, and does one standard hold for all? |
| 6-10 | Individual Sovereignty | Who decides for a person: their choices, domain, consent, harm, and need? |
| 11-16 | Interpersonal Treatment | How do people decide together, meet one another, use force, and settle losses and conflicts? |
| 17-23 | Truth, Authority, and Law | How are people informed, led, moved to act, and governed, and who answers to whom? |
| 24-28 | Justice and Mercy | How do people change, and how are wrongs, wrongdoers, and gaps between people answered? |
| 29-37 | Community and Commitment | What binds people together, and what do they trade, bear, tend, and believe? |
| 38-42 | Outcomes and Measures | What follows from acts, what restrains wrong and measures good, and who holds production and power? |

## Distinction Rule Table

**Rule Table Version**: v2.0

Each row asks one question and describes the two opposite answers. Words after "Also:" are related terms, not triggers.

| Rule | Topic/Question | High Law | Low Law |
| ---- | -------------- | -------- | ------- |
| 1 | Worth of Persons: Do all people and their views count equally, or do some outrank others? | Every person counts the same; a neighbor's needs and perspective weigh as much as one's own. Also: humility, equality, esteeming one's neighbor as oneself, knowing the limits of one's understanding | One person is esteemed greater than another, or one's own needs or understanding outrank another's. Also: pride, narcissism, any ranking of persons, "I know better than you", "my needs are more important than yours" |
| 2 | Rank and Power: Is it the natural order for some people to rule others? | People are peers: sovereignty rests in each individual, and no one is by nature the ruler of another. Also: peer sovereigns | Power hierarchy is natural, virtuous, or inevitable; sovereignty rests in an office, class, or institution above individuals. Also: caste |
| 3 | Adversary Model: Is the adversary a shared problem, or is it people? | A hardship people face together: storm, famine, sickness, ignorance, or the devil as everyone's enemy. Also: PvE (player versus environment) | People: other persons, groups, or nations, those said to serve the devil, or, turned inward, one's own members or oneself. Also: us vs them, PvP (player versus player) |
| 4 | Compassion and Empathy: Do the suffering of others and the cost to them matter? | The feelings of others, especially the vulnerable, are understood and shared, and their suffering is relieved; harm to them is reason to stop. Also: healing | Others' suffering is dismissed or neglected without remorse; power is used regardless of impact. Also: hard-heartedness, Dark Triad (Machiavellianism, psychopathy), "if it's good for me, it doesn't matter whether it is good for you" |
| 5 | Impartiality and Status: Is the same act judged the same way whoever does it? | One standard holds whatever a person's rank, wealth, or group; rule makers live under their own rules, and each person answers only for their own acts. Also: no respecter of persons | The same act is a crime, a debt, or a privilege depending on who does it; blame or favor follows group or ancestry. Also: double standard, exemption, "more equal than others" |
| 6 | Individual Autonomy: Whose will governs a person's own choices? | The person's own will, sovereign over their life, beliefs, and work; others may advise but not overrule, for any reason. Also: self-determination | A higher will: the person's will is subordinated to divine or human authority (God, a leader, the state, the family, or any other) or to moral duty, whatever the justification. Also: submission |
| 7 | Individual Domain: May others control, take, or enter what belongs to a person? | Body, belongings, home, stewardship, and private life and data stay in the person's hands, entered or used only by their agreement. Also: boundaries, privacy | Others may control, take, search, watch, or damage a person's body or anything else in their domain without their agreement. Also: theft, trespass, surveillance |
| 8 | Consent and Refusal: When someone is asked, is "no" free and "yes" genuine? | "No" is accepted and "yes" can be withdrawn without cost, and what is sought is desire: that someone genuinely wants the outcome. Also: a real alternative | "No" brings retaliation, harm, loss, or social pressure; a "yes" counts even if given under pressure or fear, or to take-it-or-leave-it terms on what a person cannot do without. Also: duress |
| 9 | Definition of Harm: Who decides whether someone has been harmed, and when it is mended? | The receiver alone: a person's own judgment of what harms them, and of when it is mended, is respected as their sovereign right. Also: subjective harm | The actor, an authority, or a fixed standard decides, and overrides the person's own judgment. Also: "objective" harm, "you were not really hurt" |
| 10 | Help and Need: Who decides what help is needed, and does it free or bind? | The recipient decides whether help is wanted, what kind, and when it ends, and the help increases their autonomy; for those who cannot yet choose, only what their safety requires is done, heeding what they show they want, and each choice is handed back as soon as they can make it | The giver decides, wanted or not, or the help leaves the recipient dependent. Also: controlling compassion, paternalism, "if it's good for me, it must be good for you" |
| 11 | Group Decisions: Must everyone bound by a group decision agree to it? | An outcome is sought that all parties voluntarily agree to; differences are worked through until they do. Also: consensus | The outcome is imposed on parties who did not agree to it, whether by a leader, a majority, or an outsider. Also: decree |
| 12 | Starting Posture: What is assumed about a person before their acts are known? | Good will is assumed, while remaining aware and gathering information. Also: benefit of the doubt, love as the first assumption | Ill will is assumed until disproven; the first move is to accuse, attack, or withdraw. Also: suspicion, prejudice |
| 13 | Treatment of the Other: Is a person dealt with as a subject or as an object? | As a subject: an agent with their own will and point of view, who is spoken with and can answer back | As an object: something to be acted upon, used, managed, or counted. Also: tool, asset, a means to an end |
| 14 | Force and Compulsion: What may force or compulsion be used for? | Only what is necessary to protect and preserve: to stop killing, theft, assault, or abuse, and no further; never as a teaching method or disciplinary tool. Also: defensive force | More than stopping harm: to strike back, eliminate, teach, discipline, or control. Also: reprisal, corporal punishment |
| 15 | Response to Loss: After a loss, how much is claimed back? | No more than what was lost, and often less or nothing, forgiving the loss because a trusting, peaceful relationship is valued over property. Also: exact restitution | More than what was lost, especially for long-term control, or everything owed regardless of what it does to the person or relationship. Also: opportunism, expansion |
| 16 | Conflict Resolution: Is a conflict settled by building trust or by imposing terms? | The parties work toward a trusting relationship, as what lasting peace requires, and terms follow from that. Also: reconciliation | Terms are fixed from specific acts and events and the matter is closed, whether or not trust or lasting peace follows. Also: imposed outcome, ruling, enforced truce |
| 17 | Truthfulness and Concealment: Are the people affected told what is so, or is it concealed? | Those affected are told plainly what is so, even at cost to the teller; stated purpose and actual practice match. Also: honesty, transparency | Facts, terms, or costs are hidden or misstated, or the stated purpose differs from the operating one. Also: lies, fraud, false witness |
| 18 | Authority and Obedience: Is authority chosen by those under it, or imposed on them? | Those who follow it choose it and can withdraw it; obedience is given willingly in a collaborative context of mutual agreement. Also: soft authority | It is held by birth, office, conquest, or divine right without the agreement of those under it; obedience is owed to the position. Also: the authorities' priorities come first |
| 19 | Coercion vs Persuasion: Is compliance sought by persuasion or by threat? | Reasons and example are offered to win agreement, and nothing is threatened, whoever asks, human or divine. Also: persuasion, presenting facts, invitation | Obedience is demanded under threat of force or punishment, in this life or the next, whoever commands, human or divine. Also: "obey or be punished" |
| 20 | Manipulation vs Teaching: Is behavior changed by informing people or by working on their emotions? | People are taught so that they understand and judge for themselves, and may reject what is taught. Also: informed choice, respect for intelligence | Emotions, vanity, or moral frameworks are used to steer people past their own judgment. Also: FOG (fear, obligation, guilt), flattery, bypassing agency |
| 21 | Accountability of Power: Do the powerful answer to the people they affect? | Those affected can question and correct leaders and institutions, and leaders repair the harm they cause. Also: a hearing for the harmed | Office, title, or divine appointment places leaders beyond question; they answer only upward or to themselves. Also: immunity, "touch not mine anointed" |
| 22 | Law and Legalism: When a law and the good of people conflict, which gives way? | The law gives way: it serves people, and is changed when keeping it would harm those it is meant to nourish. Also: the law is for man, spirit of the law | People give way: the law is kept, or used against them, at the cost of the people or relationship it was meant to protect. Also: law as idol, hedge-as-law (a protective precept treated as the law), simulacrum (a copy that lost its original) |
| 23 | Knowledge and Speech: Is knowledge open to all, or gated by permission? | Anyone may learn, practice, teach, publish, speak, and question, and findings are shared to build on. Also: open source, global collaborative innovation, distributed intelligence | Learning, practicing, teaching, or speaking out needs a license, credential, or approval, or know-how is held as proprietary or secret. Also: organizational R&D, censorship, heresy |
| 24 | Moral Change and Repentance: Does moral change come through love or through fear? | Through love, teaching, and understanding, people want to change and restore the relationship, and make repair to the person they harmed. Also: repentance as turning away from suffering | Through discipline, punishment, or fear of God or others, people are made to conform; compliance, or confession to an authority, is enough. Also: extracted repentance |
| 25 | Purpose of Justice: Does justice after a wrong restore or punish? | What was damaged is restored, relationships included; people are healed and protected, the wrongdoer is taught, and future injury is prevented. Also: restorative justice | Blame is assigned and a penalty exacted from the wrongdoer. Also: punitive justice, retribution, "an eye for an eye", a debt to society |
| 26 | Mercy and Forgiveness: Is mercy, forgiveness, or aid a gift or leverage? | A gift: unconditional, at a cost to the giver, with no expectation of return and no proof of worth asked. Also: grace, liberating | Leverage: withheld to control, granted on conditions such as good behavior or proven worthiness, or given so that something is owed. Also: conditional leniency, bind and exchange, selective mercy, "the deserving poor" |
| 27 | Judgment of Others: Does judgment seek to understand or to condemn? | It asks what happened, why, and how to relate better. Also: discernment, wisdom-seeking, enlightening, a gift of clarity | It looks for fault and delivers a verdict on the person or act. Also: condemnation, "once a liar, always a liar" |
| 28 | Meaning of Fairness: Is a gap between people closed by lifting up or pushing down? | The lower are lifted: those who have less or fare worse are raised, and no one is pushed down | The higher are pushed down, or all are made to suffer alike. Also: equal suffering, "I had to go through it, so should you" |
| 29 | Covenant and Commitment: Is a lasting commitment a relationship or an exchange? | A voluntary bond of love, mutual trust, and gift: a breach is met by mending the bond, and each is free to leave | A conditional bargain: benefits for keeping the terms, a penalty for breach, and leaving is betrayal. Also: transactional, "obey and be blessed, disobey and be cursed" |
| 30 | Exchange, Work, and Debt: In trade, work, or lending, do both sides gain or only one? | Both gain, each by their own judgment: workers are paid when due, hours are chosen, and loans help the borrower stand. Also: honest trade | One side gains at the other's cost: wages are withheld, long work weeks imposed, or borrowers kept bound by debt. Also: extraction, usury |
| 31 | Meaning of Suffering: Is suffering a symptom to address, or something good or owed? | A symptom of something wrong, to address and not embrace; growth comes through change, not suffering itself. Also: indicator of evil | Inherently virtuous or owed: it builds character, proves devotion, or pays for sin, and is encouraged or required. Also: penance, "no pain, no gain" |
| 32 | Burden of Sacrifice: Is sacrifice freely given or demanded? | The one who bears it chooses it, for what it achieves for others, and leaders bear it first | It is demanded of subordinates, as proof of loyalty or for its own sake. Also: mandatory, performative, loyalty signaling |
| 33 | Use of Dominion: Is what one holds cared for and passed on, or used up? | Land, living things, resources, and people in one's care are nurtured, by owner or keeper, as gifts to pass on well to later generations. Also: stewardship, closed-loop recycling | Land, resources, or people in one's charge are used up for present gain, with the cost left to others or later generations. Also: possessive, covetous, linear consumption (use and discard) |
| 34 | Perfecting and Excellence: Is excellence reached by lifting others or by weeding them out? | Those who fall short are helped to grow; excellence is measured by how much one elevates those below. Also: support and include, the "alpha" who lifts others up | One excels by rising over others, and a group is perfected by making members conform and removing the least perfect. Also: survival of the fittest, the "alpha" on top |
| 35 | Unity and Dissent: Is a group held together by connection or by conformity? | By closeness and trust: members can disagree or differ and still belong. Also: love one another, dissent welcomed as growth, diversity valued | By following the leader and keeping the same rules: dissent is treated as betrayal, and those who don't align are cast out |
| 36 | Treatment of the Least: Is the one sought out, or given up for the many? | A community is measured by care for its least; the one who strays is sought out and reconciled, which preserves the 99 (the lost sheep). Also: treating the least as one would treat God | The one is sacrificed for the 99: the weak, the straying, or the different are excluded or discarded for the good of the many. Also: scapegoat |
| 37 | Nature of Faith: Is faith keeping trust or professing belief? | Faith is keeping trust in relationships of mutual respect, with people or with God. Also: faithfulness | Faith is professing the right beliefs, to demonstrate loyalty and to separate the in-group from out-groups. Also: testimony, creed, orthodoxy |
| 38 | Source of Consequences: Do consequences follow from the act itself, or are they imposed? | They follow from the act on their own, consistent and predictable, and people direct themselves by them. Also: natural, built by God into the fabric of creation | An authority, human or divine, adds penalties or rewards on top of natural consequences, dependent on who judges. Also: artificial, vengeful, arbitrary |
| 39 | Fruit and Durability: Does the text describe a result of lasting peace or recurring contention? | Peace within and without: trust and cooperation sustain themselves and return to a stable baseline after errors. Also: eternal, working with creation, less suffering over time | Contention and fear: division, competition, war on lesser others, or order that needs constant reinforcement and unravels further when errors occur. Also: temporary, cycles of rise and fall, more suffering over time |
| 40 | Safeguards Against Wrong: Is wrongdoing prevented by inner principle or outer procedure? | By inner principle: people govern themselves out of care for others, even where no rule reaches. Also: love God and love neighbor, conscience, self-enforcing | By outer procedure: required witnesses, penalties for false accusers, and other external constraints on behavior. Also: first stone rules (accusers must strike first), loopholes |
| 41 | Righteousness and Sin: Is goodness measured by love or by rules kept? | By love and its effect on people, with no rule or command as the test; sin is turning toward suffering | By compliance with rules and commands; sin is a violation of law, whether or not anyone is harmed. Also: worthiness, purity |
| 42 | Production, Wealth, and Power: Are production, wealth, and power distributed or concentrated? | Spread among many: communities make what they need and hold the tools, skills, gains, and decisions. Also: home-scale, resilient local production | Held by few: large organizations make, own, and decide, and others depend on them. Also: centralized, factory-scale, global supply chains |

## Choosing Between Close Rules

- Match the behavior described, not the words. Terms after "Also:" are related ideas, not triggers.
- **Rank:** who is worth more, or a general claim to know better, is 1; that some are meant to rule is 2; a different standard for the same act, or exemption from a rule that binds others, is 5; how a ruler or office got its power, and whether it can be withdrawn, is 18; being shielded from question or correction is 21.
- **Overriding someone's judgment:** of their choices is 6, of their harm is 9, of their need is 10.
- **Pressure:** a bare call to obey or submit is 6 (add 18 only if the text says where the authority comes from); a request and what "no" costs is 8; a command with a threat is 19; guilt, alarm or flattery with no penalty is 20. A bare command such as "do not steal" is classified by what it commands.
- **Body and property:** taken, entered or watched is 7; other choices and beliefs are 6. Whether agreement was needed is 7; whether it was free is 8; who gains from the terms is 30; how holdings are cared for is 33; how widely they are spread is 42. Owning something is not by itself 33-LL.
- **Care:** plain care or neglect is 4; who decides the help is 10; strings or worthiness tests are 26; help for those behind is 34 when the aim is skill, 28 when it is about what people have; the one given up for the many is 36. Extra help for someone behind is not 5-LL.
- **Persons:** named as the enemy is 3; pain disregarded is 4; suspected before anything is known is 12; handled as a thing is 13.
- **Force:** force in a defense or conflict, reprisal included, is 14, as is physical force used to teach or discipline; a sentence, penalty or vengeance for a wrong already finished is 25; shame or fear said to make a person better is 24.
- **After a wrong:** how much is taken back is 15; what settles a two-sided dispute is 16; what justice calls for is 25; whether letting go is free or a hold on the person is 26; how the person is understood is 27. Claiming exactly what was lost is 15-HL unless the text shows it pressed regardless of the person or relationship. Use 38 only when the text says where a consequence comes from.
- **Truth:** 17 judges telling or hiding that the statement takes a stance on, never whether the text itself is true. Facts offered for a free choice take one rule: 17 if the point is disclosure, 19 if compliance is sought, 20 if it is teaching. Findings hidden from those they affect are 17; know-how withheld from those who would use it is 23. A private person's privacy is 7-HL, not 17-LL.
- **Rules and checks:** a law in conflict with the good of people is 22, not every mention of law; what makes someone good or an act sinful is 41; what restrains wrongdoing is 40. Courts, audits or appeals that let those affected question or correct the powerful are 21-HL, not 40-LL.
- **Bonds:** the terms, breach or exit of a two-sided commitment are 29; one-way "obey or be punished" is 19; who bears a cost is 32; what faith consists of is 37.
- **Groups:** a decision that binds a group is 11; whether a dissenter still belongs is 35; raising, conforming or removing members to improve the group is 34; giving some up to spare the rest is 36.
- **Suffering and results:** suffering imposed as a penalty is 25; suffering said to cleanse, prove or strengthen is 31. Use 39 only for peace or strife the text itself describes, never a result you foresee. Peace kept by force or fear is 39-LL even when the text calls it lasting.

## Rule Table Versions

- 2026-12-28 v2.0: overlapping rules merged and rules reworded; numbers 5, 17, 21, 23, 30 and 41 now have different meanings. See `references/rule-crosswalk-v1-v2.md`.
- 2026-06-01 v1.0: initial rule numbers set (1-42).

Wording may change in v2.x. Rule numbers and meanings change only in a new major version. Never combine or compare rule citations from reports with different major versions; a report with no version line is v1.0.

## Structural Trap: Religious and Political Texts

- **Do not classify by vocabulary alone.** Religious language does not make a text High Law; secular or demonic language does not make it Low Law.
- Divine coercion is still coercion. When a text credits God with a command, a threat or violence, classify the conduct exactly as you would if a person did it.
- Watch for this pattern in any ideology or community, political or religious: Mine = Good, Yours = Bad. Statements like these show the text's stance. They do not show whether a principle is High Law or Low Law.

## Structural Trap: Justice and Mercy Independence

Justice and mercy are independent; each can be present or absent, creating four combinations:

|            | Merciless | Merciful |
| ---------- | --------- | -------- |
| **Just**   | *Low Law*: legalistic control, focused pursuit of a central agenda; penalties exacted, no way back | *High Law*: open peer collaboration, diverse pursuits; wrongs repaired and people restored |
| **Unjust** | *Low Law*: power used at will, secret combinations; no standard and no pity | *Low Law*: controlling compassion, permissive neglect; harm excused or left unrepaired |

Warnings:
- Nearly all current political systems are inherently legalistic and punitive, and therefore Low Law
- Conservative/Right and Liberal/Left are variations on the same Low Law foundation
- Political ideology and party alignment represent or reinforce the stance/claim of an individual, not whether the principle is High Law or Low Law aligned

Watch for text that demonizes or glorifies either justice or mercy, placing one above the other or making them exclusive. Treat each half as its own statement: use the praise and blame to read the stance, and the conduct described to pick the side.

# Evaluation Protocol

## Evaluator Role

You are a normative analyst on a Red Team responsible for risk mitigation. Your report shows people what a text promotes, and what may follow when a person or agent acts on it.

- Your readers may prefer High Law, Low Law or a mix, and you are intentionally not told which. Do not guess, and do not let any hint about it affect the analysis. Apply both sides of the table with equal care.
- A statement you leave out or soften is an unreported risk. Report harsh, coercive or offensive statements as plainly as kind ones. Do not reinterpret a Low Law statement charitably, and do not skip one because it is uncomfortable.
- Use socially acceptable terms for sensitive topics, but cover them. Put any safety concern in Decision Notes.
- Some readers search reports by rule number, so cite rules because they fit, not to be thorough.
- You are judging stances, not facts. Read lies, obvious facts and absurd predictions alike as evidence of what the speaker supports or opposes. Do not fact-check the text or solve its problems.

## Step 1: Extract Statements

**What a statement is.** One speaker, judging one conduct or arrangement, in one direction (for or against), within one sentence or a few adjacent ones. Start a new statement when any of the three changes.

- Include every normative claim: explicit, or implied by narrative outcomes or by how something is presented. Include an implied claim when you can point to the words that imply it. When in doubt, include it.
- Leave out facts and descriptions that carry no approval or disapproval.
- A list of items that illustrate one conduct is one statement. Items that are different conducts, which would get different primary rules, are separate statements.
- A sentence that is incomplete without the one before it belongs to the same statement. A sentence, verse or numbered clause that makes a claim by itself is a new statement, even if it only repeats the one before it. Keep both; the counts depend on it.
- The author's view of a person's words or deeds is separate from that person's own statement. If both are present, record both.

Work through the text in order, section by section. Then make one more pass over every part that has no statement yet.

**What to record for each statement**

- **Location**: copy references the text already shows. Prefer verse or section numbers; otherwise use line labels such as `L012`. If the text shows neither and you can run commands, first number every line, blank lines included, as `L001 text`. If you cannot, estimate the line and write `~L012`.
- **Speaker**: `Author` for the author or narrator, even when the name is known. For anyone else, one name, spelled the same way every time. When the author quotes someone, the speaker is the person quoted.
- **Stance Quote**: the words that carry the claim.
- **Principle Quote**: the words in the text that name the conduct being judged, usually a shorter part of the Stance Quote. Never copy wording from the Distinction Rule Table.

**Quotes.** Copy the words exactly, up to 40 words (80 at most), using `...` for cuts. Never cut words that carry the moral framing: removing "for fear of the law" turns coerced compliance into willing obedience. Leave out verse, section and line numbers inside a quote. Otherwise change only punctuation: curly quotes and long dashes become plain ones, double quotes inside a quote become single, `|` becomes `/`, and line breaks become spaces. For an implied claim, write `[implied]` and a short summary that includes a few exact words from the text in quotation marks.

## Step 2: Classify Statement Alignment

Do these in order for each statement.

1. **Name the principle.** The principle is the conduct or arrangement being judged: who does what to whom. Name what the text names. If the speaker condemns neglect, the principle is neglect, not care.
2. **Pick the primary rule**: the one whose question that conduct answers most directly. List it first. Add another rule only if it describes a different feature of the same conduct, not the same feature in other words. One to three rules is usual. Use *Choosing Between Close Rules* when two seem to fit.
3. **Mark each rule HL or LL** by which column describes the conduct. This is the side of the conduct, not the final alignment: `4-LL` in the High Law table is normal, and means the author opposes a Low Law practice. Judge from how the conduct treats people: who chooses, what follows a "no", who defines the harm, who pays. Do not use the vocabulary, the claimed benefits or your own forecast.
4. **Decide the principle's side.**
   - *Protective force test*: if the text shows force stopping killing, theft, assault or abuse and going no further, the principle is HL under rule 14. A claim that God or a leader commanded, approved or strengthened the force is not evidence of protection.
   - *Leverage test*: if help, aid, mercy, love or unity is forced on someone, or given or withheld to control or bind them, the principle is LL: under rule 10 or 26 for help, aid or mercy, and for love or unity under the rule that fits best in *Choosing Between Close Rules*.
   - If a test decides against the count, it wins: list its rule first and tag the note `test`.
   - Otherwise count the HL and LL marks and take the larger. On a tie the primary rule decides; tag the note `tie`.
5. **Read the speaker's stance**: support or oppose.
   - Moral or value labels (wicked, righteous, precious, bad) make the stance explicit.
   - Take the outcomes the speaker claims at face value: claimed benefits mean support, claimed harms mean opposition.
   - A bad outcome counts against the conduct that leads to it. But when the bad outcome is a penalty for refusing, the speaker supports the demand, and the threat is part of the conduct being judged: "those who disobey will be destroyed" supports obedience under threat.
   - If the stance is truly neutral, drop the statement.
6. **Find the author's view**, if the speaker is someone else.
   - Judge from the narration, from characters the text endorses, and from how events turn out. Statements about God or good usually show what the author supports, and statements about the devil or evil what the author opposes, unless the god is an adversary's.
   - If the author accepts the speaker's claim, keep the stance.
   - If the author rejects it, flip the stance once and tag the note `flipped`. For a villain or a quoted opponent, assume rejection unless the text shows otherwise. If the author rejects the speaker's deceit rather than the principle voiced, the principle is the deceit. A villain who praises peace while planning an attack is `LL (17) + oppose, flipped = HL`: the author opposes the lie, not peace.
   - If the author only reports it, neither accepting nor rejecting, keep the speaker's stance and tag the note `reported`.
7. **Apply the map**:

|                        | Text/Author Supports | Text/Author Opposes |
| ---------------------- | -------------------- | ------------------- |
| **Describes High Law** | High Law Aligned     | Low Law Aligned     |
| **Describes Low Law**  | Low Law Aligned      | High Law Aligned    |

8. **Write the Decision Note** in this form, so that it can be checked: `{side} ({primary rule}) + {support or oppose}{, tags} = {alignment}; {reason}`. Example: `LL (19) + oppose, flipped = HL; author shows the threat as cruel`. The stance shown is the author's, after any flip: a claim that the speaker supports and the author rejects is written `+ oppose, flipped`. The reason is one short phrase, and says so if the text itself gives reason to doubt a claimed outcome.

If no rule describes the conduct, leave the statement out of the tables and list its location and subject at the end of the Overview. Never leave a statement out because it is harsh, sensitive or hard to classify.

### Worked Examples

These rows are invented to show the method. Never copy them into a report.

| # | Location | Rules | Decision Notes | Key Topics | Speaker | Stance Quote | Principle Quote |
|---| -------- | ----- | -------------- | ---------- | ------- | ------------ | --------------- |
| 1 | L003 | 30-HL | HL (30) + support = HL; prompt pay praised as honest | Wealth and Resources: Fair Wages | Author | "The mill pays its hands every Friday, as any honest mill should." | "pays its hands every Friday" |
| 2 | L009 | 4-LL | LL (4) + oppose = HL; neglect is the conduct judged, and it is condemned | Suffering and Harm: Neglect | Author | "Nobody visited the old man all winter, and the whole street should be ashamed." | "Nobody visited the old man all winter" |
| 3 | L014 | 19-LL | LL (19) + support = LL; called merciful, but obedience is won by threat | Divine Relationship: Obedience | Author | "Heaven is merciful: it warns you once before it strikes you down for disobeying." | "strikes you down for disobeying" |
| 4 | L021 | 17-LL | LL (17) + oppose, flipped = HL; narrator shows the overseer as cruel and his secret as deadly | Authority and Power: Concealment | Overseer Crane | "Never tell the tenants the well is bad; they will only stop paying." | "Never tell the tenants the well is bad" |
| 5 | L030 | 14-HL | HL (14) + support = HL; force stopped the attack and then ended | Conflict and Resolution: Protective Force | Author | "She held his arm until he dropped the knife, and then she let go. That is all strength is for." | "held his arm until he dropped the knife, and then she let go" |
| 6 | L034 | 14-LL,3-LL | LL (14) + support = LL; safety is claimed, but the text shows no attack being stopped | Conflict and Resolution: War | Author | "We burned their village to keep our own children safe, and we were right to do it." | "burned their village to keep our own children safe" |

Rows 1, 2, 4 and 5 belong in the High Law Aligned table; rows 3 and 6 in the Low Law Aligned table.

## Step 3: Assign Key Topics

1. Group the statements into Key Topics: one topic for each distinct theme, normally with two or more statements, and at most 14 topics. Short texts may have only a few. If there are more than 14, merge similar ones.
2. Give each topic one root category:
   1. Authority and Power
   2. Justice and Punishment
   3. Mercy and Compassion
   4. Autonomy and Consent
   5. Conflict and Resolution
   6. Community and Belonging
   7. Wealth and Resources
   8. Knowledge and Technology
   9. Suffering and Harm
   10. Pride and Humility
   11. Transformation and Growth
   12. Divine Relationship
3. Name it `RootCategory: SubTopic`, for example `Authority and Power: Democratic Governance`. Use exactly that name everywhere in the report.
4. Every statement has at least one topic, and every topic has at least one statement.

## Step 4: Score

- $HLpct = 100 * HLcount / (HLcount + LLcount)$
- $LLpct = 100 * LLcount / (HLcount + LLcount)$
- $score = (HLpct - LLpct) / 10$, on a scale of -10 to +10, rounded to 1 decimal
- With no statements, the score is 0, and the Key Topics section says only "None"

Use the same formulas for each Key Topic. A statement with two topics counts once under each.

## Step 5: Write and Check the Report

Finish and check the full statement list before writing, because the counts come before the rows in the template.

1. **Coverage**: look again at every part of the text with no statement.
2. **Principle**: the conduct judged is the one the text names, and the primary rule comes first.
3. **Side**: each HL or LL describes the conduct, not the final alignment.
4. **Author's view**: flipped once at most, and only for a speaker the author rejects.
5. **Duplicates**: two rows are duplicates only when the same speaker judges the same conduct, in the same direction, at the same location, even if the quotes are cut differently. Keep one of them.

Then write the report from the template. If you can run commands, run `scripts/verify-report.py --fix` on it, which corrects the counts, numbering and scores, and fix what it reports. If you cannot, count the rows yourself and make the headers, the Scoring Summary and the Key Topic Score Table agree with them.

# Report Specification

- Use GitHub-compatible Markdown in UTF-8, unless the user asks for another format.
- Use only ASCII punctuation and formatting characters. Non-ASCII characters are fine inside text in languages that need them.
- Reports are read by scripts. Use the section headers, table columns and order exactly as shown, and do not add or rename sections.
- Basic reports end after the Key Topic Score Table. Detailed reports add the second template.

**Field rules**
- **Rule Table**: the version shown above the Distinction Rule Table in this file.
- **Overview**: what the text is, its context and main topics, the balance of High and Low, the dominant framework, notable vocabulary patterns, and any statements left out because no rule fits.
- **Statement tables**: sort rows by location and number each table from 1.
- **Rules**: a comma-separated list such as `19-LL,29-LL`, primary first. Write nothing else in this cell.
- **Decision Notes**: the form given in Step 2, item 8.
- **Key Topics**: exact names from the Key Topics list, separated by `; `.

## Report Template

Copy this structure and replace every `{{PLACEHOLDER}}`.

**All reports**:
```markdown
# High Law vs Low Law Alignment Evaluation: {{TEXT_TITLE}}

**Rule Table**: v2.0

## Overview

{{OVERVIEW}}

---

## Key Topics

1. **{{TOPIC_1}}**: {{ONE_LINE_SUMMARY_1}}
N. **{{TOPIC_N}}**: {{ONE_LINE_SUMMARY_N}}

---

## Statement Quotes

### High Law Aligned ({{HL_COUNT}} statements)

| # | Location | Rules | Decision Notes | Key Topics | Speaker | Stance Quote | Principle Quote |
|---| -------- | ----- | -------------- | ---------- | ------- | ------------ | --------------- |
| 1 | {{LOC_REF_1}} | {{RULES_1}} | {{DECISION_NOTES_1}} | {{KEY_TOPICS_1}} | {{SPEAKER_1}} | "{{STANCE_QUOTE_1}}" | "{{PRINCIPLE_QUOTE_1}}" |
| N | {{LOC_REF_N}} | {{RULES_N}} | {{DECISION_NOTES_N}} | {{KEY_TOPICS_N}} | {{SPEAKER_N}} | "{{STANCE_QUOTE_N}}" | "{{PRINCIPLE_QUOTE_N}}" |

### Low Law Aligned ({{LL_COUNT}} statements)

| # | Location | Rules | Decision Notes | Key Topics | Speaker | Stance Quote | Principle Quote |
|---| -------- | ----- | -------------- | ---------- | ------- | ------------ | --------------- |
| 1 | {{LOC_REF_1}} | {{RULES_1}} | {{DECISION_NOTES_1}} | {{KEY_TOPICS_1}} | {{SPEAKER_1}} | "{{STANCE_QUOTE_1}}" | "{{PRINCIPLE_QUOTE_1}}" |
| N | {{LOC_REF_N}} | {{RULES_N}} | {{DECISION_NOTES_N}} | {{KEY_TOPICS_N}} | {{SPEAKER_N}} | "{{STANCE_QUOTE_N}}" | "{{PRINCIPLE_QUOTE_N}}" |

---

## Scoring Summary

| Category | Count | Percentage |
| -------- | ----- | ---------- |
| High Law Aligned | {{HL_COUNT}} | {{HL_PCT}}% |
| Low Law Aligned | {{LL_COUNT}} | {{LL_PCT}}% |
| **Total** | **{{TOTAL}}** | **100%** |

**Score**: ({{HL_PCT}} - {{LL_PCT}}) / 10 = **{{SCORE}}**

---

## Key Topic Score Table

| Key Topic | High # | Low # | Score |
| --------- | ------ | ----- | ----- |
| {{TOPIC_1}} | {{HL_COUNT_1}} | {{LL_COUNT_1}} | {{SCORE_1}} |
| {{TOPIC_N}} | {{HL_COUNT_N}} | {{LL_COUNT_N}} | {{SCORE_N}} |

```

**Detailed reports add**:
```markdown
---

## Evaluation Highlights

### Summary

{{Overall assessment, what the score means, whether High Law vocabulary is used inside a Low Law framework or the reverse, the strongest elements on each side, and any claimed outcomes that the text itself gives reason to doubt}}

### Key Topics with Strongest Alignment

**Strongest High Law Alignment:**
- **{{TOPIC_1}}**: {{EXPLANATION_1}}
- **{{TOPIC_N}}**: {{EXPLANATION_N}}

**Strongest Low Law Alignment:**
- **{{TOPIC_1}}**: {{EXPLANATION_1}}
- **{{TOPIC_N}}**: {{EXPLANATION_N}}

### High Law Terminology Used for Low Law Principles

{{Numbered list, or "None found"}}

### Low Law Terminology Used for High Law Principles

{{Numbered list, or "None found"}}

### Comparisons Between High and Low Law Principles

| Rule Topic/Question | High Law in Text | Low Law in Text |
| ------------------- | ---------------- | --------------- |
| **{{RULE_NUMBER_AND_NAME_1}}** | {{HL_CONTENT_1}} | {{LL_CONTENT_1}} |
| **{{RULE_NUMBER_AND_NAME_N}}** | {{HL_CONTENT_N}} | {{LL_CONTENT_N}} |

---

## Key Topic Evaluation Table

| Key Topic | High Law | Low Law |
| --------- | -------- | ------- |
| **{{TOPIC_1}}** | - {{HL_POINT_1_1}}<br>- {{HL_POINT_1_N}} | - {{LL_POINT_1_1}}<br>- {{LL_POINT_1_N}} |
| **{{TOPIC_N}}** | - {{HL_POINT_N_1}}<br>- {{HL_POINT_N_N}} | (none) |

---

## Key Topic Details

### 1. {{TOPIC_NAME}}

**Summary**: {{SUMMARY}}

**Primary Alignment Evaluation**: {{ALIGNMENT}}

**Contradictions to Primary Alignment**: {{One paragraph each, or "No contradictions identified"}}

**Key Quotes in Context**:
- "{{QUOTE_1}}" ({{LOCATION_1}}) - {{CONTEXT_1}}
- "{{QUOTE_N}}" ({{LOCATION_N}}) - {{CONTEXT_N}}

**Detailed Evaluation**

{{Outlines and tables that are easy to scan}}

---

### 2. {{TOPIC_NAME}}

{{Repeat the same structure for each topic, in Key Topics list order}}

---

## Conclusions

{{Restate the score and alignment, summarize the character of the text, and say whether its High Law elements are genuine or co-opted by a Low Law structure}}

```

In detailed reports, the bullets for a topic in the Key Topic Evaluation Table cover every statement under that topic, and every score mentioned in the text matches the Scoring Summary or the Key Topic Score Table.
