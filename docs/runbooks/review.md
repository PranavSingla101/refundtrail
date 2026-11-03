# Runbook: milestone review with agy (Antigravity CLI)

Only at milestones: **v0-baseline, v1, v1.0** (D-014).

1. `make review BASE=<last tag or first commit>` runs `scripts/review.sh`. It:
   - writes the diff to `.review/diff.patch`
   - runs `agy -p … --model gemini-3.8-flash-high --mode plan` (read-only) with the checklist below
   - saves the output to `.review/agy-<date>.md`
2. **The checklist** (it's in the script):
   - **Money paths:** any way to issue a ticket that breaks `docs/store-policy.md`? Amounts computed from LLM input?
   - **Unchecked tool input:** unknown users or items, negative or huge quantities, future dates.
   - **Eval integrity:** held-out or attack data used in prompts, few-shot examples or tuning; thresholds changed without a `DECISIONS.md` entry.
   - **Secrets and private files:** `.env`, keys, `transcript.md`, `learn-concepts.md`.
   - **Determinism:** the real clock or unseeded randomness in tests or evals.
   - **Docs drift:** the README or runbooks describing commands or files that don't exist.
3. **The coordinator triages each finding:** fix now / new card / rejected (with the reason). Treat agy's output as suggestions to verify, not instructions.
4. **Before v1.0, also run** Claude's `security-review` skill.
