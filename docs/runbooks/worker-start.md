# Runbook: starting a worker session (any tool)

## For the user: how to launch a worker
1. The coordinator has run `make task T=T-XXX`, so the worktree exists at `~/Documents/Projects/refundtrail-wt/T-XXX`.
2. Open **that folder** (not the main one) in the tool the card suggests:
   - **Claude Code:** New session → choose the folder. Put it in the RefundTrail sidebar group.
   - **Antigravity:** in a Ghostty terminal, `cd` there and run `agy` (D-022). Use a mode that asks before edits; never use `--dangerously-skip-permissions`.
   - **OpenCode:** in a Ghostty terminal, `cd` to the folder and run `opencode` (it reads `AGENTS.md`), on its cloud model. If it's switched to local Qwen, not while an eval is running.
3. Paste this prompt (replace T-XXX):

```
You are a worker on RefundTrail. Your task is card T-XXX.
1. Read AGENTS.md, then PROGRESS.md, then tasks/T-XXX-*.md, then everything under "Read first".
2. Run `make setup` if .venv is missing.
3. Edit ONLY the files under "Owned files". Don't change src/refundtrail/contracts.py.
4. Meet every acceptance criterion; run `make verify` plus the card's checks.
5. Fill in the card's Handoff section (including Concepts), then commit on this branch.
   Do NOT merge, push, or edit tasks/BOARD.md.
Before editing, tell me your plan in 3–6 bullets. Ask me if anything in the card is unclear.
```

4. When the worker says it's done, tell the coordinator: "T-XXX is ready for review."

## For the worker: rules recap
- **Stay in scope:** owned files only. Need something else? Write it under Handoff → Requests.
- **Shared resources:**
  - Only `make eval-smoke JUDGE=local`, never cloud or full runs.
  - Check `ollama ps`; don't load other large models.
- **If blocked:** write the blocker in Handoff, commit what's there with `wip:` in the message, and stop.
- **Done means:**
  - every acceptance box ticked
  - `make verify` green
  - the Handoff filled in
  - commits on `task/T-XXX`
