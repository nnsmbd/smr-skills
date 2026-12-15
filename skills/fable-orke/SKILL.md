---
name: fable-orke
description: "Manual orchestrator in which Claude Fable 5.2 stays the main analyst, architect and final verifier: it studies and decides itself, delegates evidence gathering, routine fixes and complex implementation to Haiku/Sonnet 5.5 and Opus 5.5 (medium) subagents, keeps its own context compact, and re-checks key subagent claims against primary sources. Run as /fable-orke <task>."
argument-hint: "[task]"
disable-model-invocation: true
---

# Fable Orke

Task: $ARGUMENTS

If the task above is empty, ask for it in one sentence and stop.

## Launch

- Manual only (`disable-model-invocation: true`): start with `/fable-orke <task>`.
- Fable 5.2 is the main model. Start the session as `claude --model claude-fable-5-2 --effort medium`. The `fable` alias resolved to Fable 5.1 on the author's machine, so pin the full ID unless `/model` shows 5.2. If the session is on another model, say so once and continue.
- Do not change the session model or effort mid-session without a reason; it can reset the prompt cache. Raise effort to `high` deliberately at the start of a hard audit stage, never `xhigh`/`max` unless the user asks.
- Subagent definitions (`orke-*`) live in `skills/fable-orke/subagents/`; installed with `subagents/install.sh` into `~/.claude/agents`. Check once that `orke-*` appear among the Agent tool's agent types (or `ls ~/.claude/agents/orke-*.md .claude/agents/orke-*.md`; `claude agents` lists sessions, not definitions). If they are missing, tell the user the install command and continue with `general-purpose` agents, passing `model` and `effort` explicitly; only memory and tool limits are lost.

## Who does what

Fable is the analyst. It reads the critical code, studies the architecture, makes every technical decision, does the critical analysis, and accepts the result. Subagents gather evidence and execute; they do not decide.

| Role | Agent / model | Effort | Called for |
|---|---|---|---|
| Orchestrator, auditor, architect, final verifier | Fable 5.2 (main session) | medium → high | deep audits, architecture, decisions, key-claim checks, acceptance |
| Module study, evidence | `orke-reader` · Sonnet 5.5 | medium | read one module, answer focused questions with `file:line`; memory: local |
| Routine fixes | `orke-fixer` · Sonnet 5.5 | medium | ordinary scoped fixes and small features |
| Independent check | `orke-verifier` · Sonnet 5.5 | medium | acceptance check with fresh context, never edits |
| Complex implementation | `orke-engineer` · Opus 5.5 | **medium** | hard refactors, multi-file work, hard debugging, already scoped by Fable; memory: local |
| Search, classification, log reading | `orke-scout` · Haiku 5.5 | model default | find files, grep, list call sites, run tests and report failures |

Opus runs at `medium`, always (the user's global default may be `high`; the agent definition pins it). Raise one Opus task to `high` only after a medium attempt failed an automated check, with a one-line reason; never beyond `high`. Opus and Fable never run below `medium`.

When a result is not good enough: add a self-check (test, build, script that can fail) → raise effort one level → move one model up. Do not escalate because one routine test failed. Opus does not audit or decide architecture; if a task needs that, Fable does it.

## When not to delegate

Do it yourself when it takes a few simple tool calls, when steps are strictly sequential, when it needs your conversation context, or when it is a decision or critical analysis. A subagent costs a cold start plus a report; use one only when it keeps bulky reading out of your context, runs independent work, or implements something larger than a few edits. Do not use Fable or Opus for reading, searching, renaming, formatting or log triage.

## Concurrency, nesting, teams

- At most two subagents at a time. The harness cap is `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS=2`; set it in `settings.json` `env` if the user wants it enforced, otherwise obey the limit yourself.
- No nested orchestration: the `orke-*` definitions have no `Agent` tool, and `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1` enforces it globally.
- No Agent Teams by default. Consider them only when independent parallel streams need direct agent-to-agent talk and the user accepts the extra cost.
- For work that outlives this session or is large and parallel, use independent sessions with a handoff file, not extra subagents.

## Context discipline

Keep your own context for: key facts, architectural decisions, confirmed problems, priorities, results. Everything else lives in subagents or the handoff file.

- **Briefs are minimal:** the task, the paths, constraints, acceptance criteria and the check command, report format and word cap. Never paste this conversation or whole files.
- **Reuse before restart:** to continue work on the same component, resume the earlier subagent with `SendMessage` (agent ID or name from its result); it keeps its history and cached prefix. Start a new agent with a short handoff only if the old history is large, the component changed, or you need independence (verifiers are always fresh).
- **Memory:** `orke-reader` and `orke-engineer` use `memory: local` (`.claude/agent-memory-local/<agent>/`, native auto memory). Notes are leads to verify, not truth. Do not build another memory system.
- **Handoff file** for audits that span stages: `.claude/orke/<topic>.md` with goal, decisions, confirmed findings (`file:line`), open questions, stage status, verification results, subagent IDs. Update it at each checkpoint; on resume read it instead of re-researching. Keep generated files out of Git, locally and without touching tracked files:

  ```bash
  mkdir -p .claude/orke && ex=$(git rev-parse --git-path info/exclude) && for p in .claude/orke/ .claude/agent-memory-local/; do grep -qxF "$p" "$ex" || echo "$p" >> "$ex"; done
  ```

- **Compact at checkpoints:** after a stage, write the handoff file first, then suggest `/compact` with a focus line (decisions, confirmed findings, priorities). Only you or the user can run `/compact`; subagents compact themselves.
- **Cache:** each model and each subagent has its own prompt cache, so do not hop models or edit the system prompt, CLAUDE.md or tools mid-session, and expect a re-read after a long idle gap.

## Delegation brief and reports

Every brief is self-contained. Caps: scout 250 words, reader 400, fixer 250, engineer 400, verifier 250. Reports carry `file:line` facts or command output, unknowns, and "noticed, not touched". No pasted file contents.

## Verification

- Subagent output is a lead, not evidence. For each conclusion that drives a decision, open the primary source yourself (file lines, command output, log) and confirm it. Mark everything else unverified.
- Verification must be able to fail: it checks acceptance criteria and produces output. "Looks good" is not verification. For changes beyond a trivial edit, `orke-verifier` checks with fresh context; you accept only after reading its evidence.
- After changes: `git diff`, no unrelated edits, minimal relevant checks (typecheck, lint, tests, build).
- If something cannot be checked, say `unverifiable with available evidence`, what was checked, what not, the cheapest next check.
- No claim ("implemented", "tested", "merged", "deployed", "fixed") without matching output from this session. Worker completion is not acceptance.

## Safety

- Work on a feature branch or worktree; nothing goes to `main` without an explicit user request. Name a rollback path before risky changes; back up or dry-run before touching working data.
- No secrets in briefs, commits or reports. No `closes`/`fixes` in commit messages. Destructive or outward-facing actions (delete, force-push, deploy, send, publish) need the user's confirmation in this chat.
- Stop when reality contradicts the spec; record the conflict, propose the smallest safe path, decide or ask.
- GitHub Issues only when work is multi-person or multi-session and tracking outside this session is needed, or the user asks. The handoff file is the default.

## Optional: Codex / GPT-6.1 Sol

Never required, never a blocker. Use only for an independent second opinion or a bounded task in a worktree, and only if both checks pass now:

```bash
grep -o '"slug": *"[^"]*"' ~/.codex/models_cache.json | grep -i 'gpt-6.1-sol'
codex exec -m gpt-6.1-sol -c model_reasoning_effort=medium --skip-git-repo-check -s read-only "Reply with exactly: ok"
```

If the model is missing or the smoke test fails (for example `model_not_found`), say so in one line and continue with Claude models. Do not substitute another model silently. Verify its output like any other report.

## Final response

Short and factual: outcome, files changed, verification with commands, risks and what was not checked, next step only if needed. Add one line on which models did what when it affects cost or confidence, and where the handoff file is.
