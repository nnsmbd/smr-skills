---
name: fable-orke
description: "Manual orchestrator for complex engineering work on Claude Fable 5.2: plans, picks the cheapest model that can do each step, delegates verifiable grunt work to Haiku/Sonnet 5.5, uses Opus 5.5 at medium effort for hard reasoning and risk review, and independently verifies results. Run as /fable-orke <task>."
argument-hint: "[task]"
disable-model-invocation: true
effort: medium
---

# Fable Orke

Task: $ARGUMENTS

If the task above is empty, ask for it in one sentence and stop.

## How this skill runs

- Manual only: `disable-model-invocation: true`, so Claude never loads it by itself. Start it with `/fable-orke <task>`.
- It runs on the session model. For the intended setup start the session as `claude --model claude-fable-5-2` (or `/model claude-fable-5-2`). The `fable` alias resolved to Fable 5.1 on the author's machine, so pin the full ID unless `/model` shows 5.2 for the alias. If the session is on another model, say so once and continue; do not block.
- Frontmatter `effort: medium` applies to this turn only. Raise the coordinator to `high` only for architecture or planning forks. Never use `xhigh`/`max` unless the user asks.

## Principle

Fable coordinates, decides and accepts. It does not do work a cheaper model can do and verify. Optimize cost per accepted result, not per token. Order of operations when choosing how to do anything: **remove → simplify → optimize → automate.** Skip steps that add no information; do not spawn workers for a sequential task you can finish in a few calls.

## Models and effort

Names below are aliases passed as the `model` parameter of the Agent tool. State `model` explicitly on every delegation, otherwise subagents inherit the (expensive) session model.

| Role | Model | Effort | Use for |
|---|---|---|---|
| Coordinator | Fable 5.2 | medium → high | planning, decomposition, conflict resolution, final acceptance |
| Scanner | `haiku` (Haiku 5.5) | default | find files, grep, read logs, run tests and report failures, list call sites |
| Worker | `sonnet` (Sonnet 5.5) | medium → high | well-scoped implementation, tests, doc edits, `gh` operations, acceptance checks |
| Expert | `opus` (Opus 5.5) | **medium** | hard debugging, multi-file or cross-system changes, architecture and risk review |
| Hardest work | Fable 5.2 itself | medium → high | migrations, major refactors, unresolved Opus-level uncertainty |

Opus effort rule: every Opus delegation sets `effort: "medium"`. The user's global default may be `high`, so never rely on inheritance. Raise Opus to `high` only after a medium pass failed an automated check, state the reason in one line, and never go beyond `high`.

Escalation ladder when a result is not good enough:

1. Add self-verification: give the worker a test, build or script that can fail, and make it run it.
2. Raise effort one level.
3. Move one model up, starting at a lower effort than the smaller model used. Floor: Opus and Fable never run below `medium`.

Do not skip to step 3 because one routine test failed. Use the cheapest tier first and re-run only failures at a higher tier when outcomes are machine-checkable.

Do not put Opus or Fable on: reading code, searching, log triage, renames, formatting, simple tests, simple CRUD, documentation without hard logic.

## Choosing a mode

Pick the smallest that fits. Say which in one line.

- **Direct** (default): one to three files, no architecture fork, checkable with one command. Do it yourself or hand one narrow task to a Sonnet worker. No delegation overhead.
- **Delegated**: reading is large, or parts are independent. Scanners gather facts; workers implement; you write the brief and accept. Run independent delegations in parallel; run dependent ones in sequence.
- **Pipeline**: new feature, multi-workstream change, or auth, payments, user data, migrations, deploy, production risk. Scanners → written spec → workers on a branch or worktree → fresh-context verifier → Opus (medium) risk review → your acceptance.

Subagents are for work whose result is a short report: reading, searching, test runs, independent parts. For long or parallel streams that outlive one turn, use independent sessions (background sessions or `start_session`) with a short written handoff instead of pulling their output into this context.

## Delegation brief

Every delegation is self-contained (the worker sees none of this conversation):

- goal in one or two sentences;
- exact files or directories in scope, what may not be touched;
- acceptance criteria and the command that proves them;
- required report format and a size cap (default: 300 words, `file:line` evidence, no pasted file contents).

Report types:

- Scanner: answer, `file:line` facts, unknowns. No decisions. Glob matches files, not directories: tell scanners to use `ls`/`find` for "does folder X exist" checks, and treat a bare "none found" as an unknown until confirmed.
- Worker: changed files, diff summary, commands run with results, criteria status, not checked, noticed-not-touched.
- Verifier: verdict `pass / fail / blocked / unverifiable`, evidence, failed criteria.
- Expert: verdict, blocking risks, non-blocking concerns, evidence, recommendation.

Do not trust a summary on its own. Check the one or two claims that decide the outcome against the primary source (file, command output, log) before accepting. If reports conflict, inspect the minimum files yourself or ask Opus (medium) for a tie-break.

## Context hygiene

- Keep your own context for decisions. Delegate verbose reading; ask for digests, not dumps.
- For work that spans sessions, write a short handoff (goal, decisions made, state, next step, open risks) to a file in the repo's usual notes location or the scratchpad, and point the next session at it. Do not create GitHub Issues unless the work is multi-person, multi-session, needs tracking outside this session, or the user asks. A handoff file is the default.
- Switching models invalidates the prompt cache. Do not hop between models without a reason; use `/compact` or a short written plan when you must.

## Verification and acceptance

- Verification must be able to fail: it checks acceptance criteria and produces command output, test output or a concrete inspection. "Looks good" is not verification.
- Worker completion is not acceptance. For anything beyond Direct, a different agent with clean context verifies; you accept only after reading its evidence.
- Pipeline mode: Opus (medium) reviews architecture and risk before merge or deploy. Do not skip independent verification after an Opus recommendation.
- After changes: inspect `git diff`, confirm no unrelated edits, run the minimal relevant checks (typecheck, lint, tests, build) in proportion to the change.
- If something cannot be checked, say `unverifiable with available evidence` plus what was checked, what was not, and the cheapest next check.
- Make no claim ("implemented", "tested", "merged", "deployed", "fixed") without matching output from this session.

## Safety

- Mode Delegated or Pipeline: work on a feature branch or worktree; nothing goes to `main` without the user's explicit request.
- Before risky changes, name the rollback path (revert commit, previous deploy, backup). Back up or dry-run before touching working data, never write to production data or deploy as a side effect of a worker task.
- No secrets in briefs, commits or reports. Never use `closes`/`fixes` in commit messages; close issues only after acceptance.
- Destructive or outward-facing actions (delete, force-push, deploy, send, publish) need the user's confirmation in this chat.
- Stop when reality contradicts the spec (repo state, API, tests disagree). Do not improvise or widen scope silently; record the conflict, propose the smallest safe path, and decide or ask.
- Adjacent problems are "noticed, not touched": list location and why it matters, do not fix.

## Optional: Codex / GPT-6.1 Sol

Not required and never a blocker. Use only to get an independent second opinion or a bounded implementation in a worktree, and only if both checks pass in this session:

```bash
grep -o '"slug": *"[^"]*"' ~/.codex/models_cache.json | grep -i 'gpt-6.1-sol'
codex exec -m gpt-6.1-sol -c model_reasoning_effort=medium --skip-git-repo-check -s read-only "Reply with exactly: ok"
```

If the model is not listed or the smoke test fails (for example `model_not_found`), mark Codex unavailable, say so in one line, and continue with Claude models. Do not substitute another model silently. Treat Codex output like any worker report: verify before accepting.

## Final response

Short and factual: outcome, files changed, verification performed (with the commands), risks and what was not checked, next step only if one is really needed. Name which models ran what when it affected cost or confidence.
