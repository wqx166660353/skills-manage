---
name: correct-from-memory
description: "Bridge pstack's `correct` skill with claude-mem: mine claude-mem's bugfix / change / decision observations into repeated mistake classes, then fix each class at the highest enforced level (architecture, then types/lint, then tests, then docs) and record each rule in BOTH the repo's agent-instruction file and claude-mem's My Rules list so the loop closes. Use when real corrections are piling up in memory and you want them to become machine-enforced constraints instead of prose admonitions; use for /correct when claude-mem is available."
---

# Correct, from memory

`pstack:correct` assumes it already knows which mistakes keep repeating, but it has no evidence store: it re-reads commits and review comments each time. claude-mem does not enforce anything: it has an evidence store (bugfix / change / refactor / decision observations, per-file links, verbatim quotes) that never turns into a constraint. This skill supplies the missing half to each side.

**Division of labour.** claude-mem answers *which mistakes and how often*; `correct` answers *what repo change makes each impossible*. Neither half is optional: without evidence the fix is guesswork, and without an enforcement level the evidence stays a story.

Load `correct` first (or read `~/.dsh/skills/correct/SKILL.md`) — this skill adds the evidence pipeline and the write-back, and defers the four enforcement levels and the "a class counts after it happens twice" rule to it.

## When to run

- The operator corrected an agent again for something that "feels familiar" → there is probably a bugfix observation from last time.
- A bugfix keeps returning with a different symptom but the same root cause.
- Before starting a milestone, to convert the backlog of corrections accumulated in memory into enforced constraints.

Do **not** run it on a repo with no claude-mem history: with fewer than two occurrences of a pattern, nothing qualifies as a class, and the result is guessing dressed as rigor.

## Step 1 — Pull evidence, don't recall it

Query claude-mem directly rather than trusting the session-start timeline alone. Prefer the `mem-search` skill's three steps; if you must go to the DB, the schema is:

| Purpose | Query |
|---|---|
| Class candidates | `SELECT id, title, type, project, created_at FROM observations WHERE type IN ('bugfix','change','refactor') AND project=? ORDER BY created_at DESC` |
| Full detail of a class | `get_observations([ids])` — read `narrative`, `facts` (a JSON array), `concepts`, `files_read`, `files_modified` |
| Which files keep breaking | `SELECT files_modified FROM observations WHERE type='bugfix' AND project=?` — the same path appearing across classes is a hotspot |
| Searched corrections | `mem-search` with the recurring symptom as the query, then `timeline({anchor})` |

Ignore `discovery` observations here: they tell you what the agent learned, not what it got wrong. The signal is `bugfix` first, then `change`/`refactor` that reverted a previous mistake.

**Group into classes.** Two rules from `correct` apply verbatim: a class counts only after it has **happened twice**, and a class is the *mistake*, not the *symptom*. Two different slides both having wrong page counts is one class ("counts are hand-maintained in two places"), not two.

As you group, label each class with its evidence: observation IDs, dates, the files involved, and the repeated natural-language phrasing in the operator's corrections (the `narrative` quotes). This is the `correct` skill's "each class with its evidence" — and it is why claude-mem changes the answer: the evidence is already written down.

## Step 2 — Classify the mistake, not the symptom

Before choosing a level, name the *kind* of mistake, because the kind predicts which level will hold:

| Kind (seen in real bugfix observations) | Example from memory | Best level |
|---|---|---|
| Duplicate / drifting identifier | two step IDs `install` vs `run-install`; badge number vs title number | architecture (single source of truth) |
| Hand-maintained count | page total 11 vs actual 12; kicker number 10 | architecture (derive, don't type) |
| Manual re-derivation of a value | file-map column widths set twice, then drift | architecture (one table, one width) |
| Cosmetic drift caught after render | dark-theme contrast, PDF print colors | test (snapshot / visual check) |
| Encoding / escaping hazard | inline `python -c` breaks on CJK full-width quotes | tooling constraint + lint |
| Missing precondition | dump fails because output dir absent | types / guard (make bad state unwritable) |

A class that recurs across *unrelated files* almost always belongs at architecture or tooling, never at docs — a reminder did not stop the second occurrence, so it will not stop the third.

## Step 3 — Fix at the highest level that works (delegate to `correct`)

Apply `correct`'s ladder unchanged: **architecture → types/lint whose error names the fix → tests → docs last**. For each class:

1. Try to eliminate the class structurally (one owner per piece of state, one supported way per task, delete the dead copy an agent would imitate).
2. If bad code still compiles, add a lint/CI check that fails only on *new* occurrences of a widespread pattern, and whose message names the file/type/function to use instead.
3. Fix or delete tests that pass while the behavior they claim to check is broken.
4. Write prose rules **only** for judgment calls that cannot fail automatically.

**Prove each check fails on a real past mistake.** claude-mem is what makes this provable: open the observation that recorded the original bug, reproduce its condition, and show the new check fails on it. A check that has never been seen to fail is a guess.

## Step 4 — Write the rule back to both stores

This is the step plain `correct` cannot do, and it is what makes the loop close.

**4a. Repo side — the rule table.** In the repo's agent-instruction file (e.g. `AGENTS.md`), keep the table `correct` requires, one row per class:

```
| Rule | Enforced by |
|---|---|
| Slide page counts derive from the slide list | build script fails on a hard-coded total |
```

Every rule must name its enforcement. A rule with an empty "Enforced by" cell is a repeat waiting to happen.

**4b. Memory side — the My Rules list.** Persist the same rules to claude-mem so the next agent sees them at session start, before it can repeat the mistake. For the local worker, a rule is a work-state entry in a list whose name is exactly `my-rules`, each entry's `task` starting with the literal prefix `Rule: `. Write it with `work_state_write` (preferred) or, when that tool is absent, the worker API. Keep the rule text identical to the repo table so the two cannot drift.

> Do not duplicate into a separate `MY-RULES.md` by hand. On this install `CLAUDE_MEM_WORK_VIEW_SHARED_STATE=false` and `work_state_entries` is empty, so there is no generated `MY-RULES.md` and hand-writing one creates a third copy that drifts. Pick the work-state list as the single owner.

**4c. Close the loop.** When the operator corrects an agent and the rule already existed but nothing enforced it, that is a **repeat**: raise that rule's level in the same change (architecture or lint, not a louder note). When a mistake can no longer happen, delete the rule from both stores. `correct`'s own instruction — "drop a rule once its mistake can't happen" — applies to the memory side too, or My Rules becomes a graveyard.

## Step 5 — Record the run in memory

Save one observation so the next run has evidence it can cite: which classes were found, which observations backed them, which level won, and why a higher level did not. Use `save_memory` (local worker) or `observation_add` (server) with type `change` and concepts `["correct","structural-fix"]`. This entry becomes Step 1's input next time — the pipeline feeds itself.

## Pitfalls

- **Evidence ≠ rule.** A bugfix observation describes what went wrong once; it does not yet deserve a rule. Two occurrences, or two files, before it becomes a class.
- **Strong vs suggested.** Learner-originated rules (`setBy: learned`, `status: suggested`) are *proposals*, not enforcement. Do not cite a suggested rule as if it were a guardrail; promote it through the review flow first.
- **Don't substitute lint for architecture.** A lint that flags every existing occurrence will be disabled within a week. If the pattern is already widespread, gate on additions only, or remove the cause structurally.
- **Don't write CJK-quote scripts inline.** The memory already records this class (`python -c` + full-width quotes). Write scripts to a file and run the file.
- **The timeline is a hint, not the corpus.** Step 1 queries, it does not skim the session-start list; the list is truncated and undated at the edges.

## Output

Reply with, per class: the observation IDs and dates that prove it, the mistake kind, the level chosen and the artifact added, why a higher level did not work, and the two places the rule now lives (repo table row + `my-rules` entry). Then the saved run observation ID.
