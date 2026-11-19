@AGENTS.md

# Claude Code specifics

Everything in AGENTS.md applies. This file adds what only Claude Code can use.

## If you're the coordinator
Start from `PROGRESS.md` (the first-sitting kickoff prompt is private and gitignored). Your loop for each sitting:

1. Read `PROGRESS.md` and `tasks/BOARD.md`. Pick the next cards from `PLAN.md`.
2. **Write and assign cards:** fill a card from `tasks/_TEMPLATE.md`, set it to `ready` on `BOARD.md`, and run `make task T=T-XXX`. Then tell the user which tool to open it in, with the exact worker prompt from `docs/runbooks/worker-start.md`.
3. **Merge:** for each card the user says is done, follow `docs/runbooks/coordinator-merge.md`.
4. **Evals:** run them only through the `eval-run` skill, with the lock.
5. **End of sitting:** run the `wrap-up` skill.

## Subagents (`.claude/agents/`)
| Agent | Use for |
|---|---|
| `test-writer` | pytest tests for pure code (tools, clock, policy, oracle). Never calls an LLM |
| `scenario-designer` | drafting dataset or attack scenarios into `evals/drafts/` |
| `eval-analyst` | reading a run's results and traces, classifying each failure (agent / dataset / rubric / judge). Read-only |
| `reviewer` | milestone reviews: runs `scripts/review.sh` and the checklist review (D-030). Read-only |

## Skills (`.claude/skills/`)
`eval-run`, `eval-compare`, `add-scenario`, `milestone-review`, `wrap-up`. Each one is a thin wrapper around the matching runbook in `docs/runbooks/`, so other tools can follow the same steps.

## Claude-only guardrails
- `.claude/settings.json`:
  - allows routine commands
  - asks before `git push`, `ollama pull`, `uv add` and `gh`
  - denies reading `.env` and force-pushes
- A PostToolUse hook formats edited Python files with ruff.
