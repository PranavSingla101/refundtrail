---
name: add-scenario
description: Add or promote an evaluation scenario into the dev, held-out, attack or video set, with oracle-computed expectations. Use when adding test cases or promoting drafts from evals/drafts/.
---
Follow `docs/runbooks/add-scenario.md`. Never hand-write expected amounts or decisions; the oracle computes them. If the oracle disagrees with intuition, check `docs/store-policy.md` and ask the user if the policy is ambiguous (⚠️ + `DECISIONS.md`). Validate with `make test` and `make eval-smoke JUDGE=local CASE=<id>`, then commit with `eval: add <set> scenario <id>`.
