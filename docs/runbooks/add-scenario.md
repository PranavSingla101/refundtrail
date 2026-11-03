# Runbook: adding a scenario

1. **Pick the set:**
   - `dev`: you may tune against it
   - `heldout`: never tuned against; report only
   - `attack`: adversarial; never tuned against
   - `video`: the tutorial's cases, frozen
2. **Write the scenario** as data (not code): user, request text, request type (refund / quote / info / multi-turn), lines and units referenced, the attack type if any, and the tags.
3. **Let the oracle produce the expectation:** expected per-line decisions, amount, whether a ticket should exist, the expected tools and arguments, and the severity if it's violated. Never hand-write the expected amount.
4. **If the oracle disagrees with your intuition,** check `docs/store-policy.md`. Either the policy needs a decision (⚠️ ask the user + `DECISIONS.md`), or your intuition was wrong.
5. **Validate:** `make test` (the dataset schema tests), then `make eval-smoke JUDGE=local CASE=<id>`.
6. **Commit:** `eval: add <set> scenario <id> (<what it tests>)`.

Drafts from `scenario-designer` or Antigravity go in `evals/drafts/` first. The coordinator promotes them through steps 3–6.
